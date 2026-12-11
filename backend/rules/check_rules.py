"""Checks the machine-checkable rules in rules/*.md against src/.

    uv run python rules/check_rules.py          # exit 1 and one line per violation

Run before every commit (and in CI). Each line
names the rule file to read:  src/app/api/x/routes.py:12: [R05] route has no Meter ...

This is a developer tool, not application code, so the "no literals" rule does
not apply to it.
"""

import ast
import re
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
DEFAULTS = SRC / "core/artifacts/constants/default.py"
DDL = SRC / "db/postgres/ddl"
DROP_ALL = DDL / "dev/drop_all.sql"

#: Structural numbers (indexes, counters) are not configuration.
ALLOWED_NUMBERS = {0, 1, -1}

#: module prefix -> the only files allowed to import it (paths relative to src/).
RESTRICTED_IMPORTS: dict[str, tuple[set[str], str]] = {
    "asyncpg": ({"core/lib/db.py"}, "R10"),
    "psycopg": ({"core/lib/db.py"}, "R10"),
    "oci": ({"core/lib/oci_vault.py"}, "R03"),
    "dotenv": ({"core/lib/secrets.py", "main.py"}, "R04"),
    "redis": ({"core/lib/redis.py"}, "R01"),
    "jwt": ({"core/lib/security.py"}, "R09"),
    "argon2": ({"core/lib/security.py"}, "R09"),
}
#: R07: pattern-matching modules. Allowed anywhere, but every call needs an impact tag.
PATTERN_MODULES = ("re", "regex", "fnmatch", "difflib", "rapidfuzz", "thefuzz", "jellyfish", "Levenshtein")
R07_TAG = re.compile(r"#\s*R07:\s*(technical|restricted)\s*[-–—]\s*\S")
#: AI SDKs: only the cognitive library may build clients.
COGNITIVE_DIR = "core/lib/cognitive/"
AI_SDKS = (
    "openai",
    "anthropic",
    "langchain_openai",
    "langchain_anthropic",
    "langchain_community",
    "langchain_google_genai",
    "azure.ai",
    "google.generativeai",
    "cohere",
    "mistralai",
)
#: Files allowed to read the process environment directly.
ENV_READERS = {"core/config/__init__.py", "core/lib/secrets.py"}
PUBLIC_ROUTE_DIRS = {"app/api/health"}
#: R09: routes that need no signed-in user. The gateway authenticates a device by serial number + secret.
AUTH_EXEMPT_DIRS = {"app/api/health", "app/api/device_gateway"}
AUTH_EXEMPT_ROUTES = {("app/api/auth/routes.py", "login")}
AUTH_NAMES = {"CurrentUser", "get_caller", "require_roles", "AccountsBooks", "feature_books"}

#: SQL keywords are upper case by convention (R10), so prose like "from here" is not SQL.
SQL_TABLE = re.compile(r"\b(?:FROM|JOIN|INTO|UPDATE|TABLE)\s+([A-Z][A-Z0-9_$#]*)\b")
CREATE_TABLE = re.compile(r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:TABLE|VIEW)\s+([A-Z][A-Z0-9_$#]*)", re.IGNORECASE)
SQL_NOT_TABLES = {"SELECT", "SET", "VALUES", "TABLE", "GENERATE_SERIES", "UNNEST"}

violations: list[str] = []


def report(path: Path, line: int, rule: str, message: str) -> None:
    violations.append(f"{path.relative_to(ROOT).as_posix()}:{line}: [{rule}] {message}")


def rel(path: Path) -> str:
    return path.relative_to(SRC if path.is_relative_to(SRC) else ROOT).as_posix()


# ── R02: no literals outside default.py ─────────────────────────────────────


def docstring_ids(tree: ast.AST) -> set[int]:
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                ids.add(id(body[0].value))
    return ids


def literal_exempt(node: ast.AST, parents: dict[int, ast.AST]) -> bool:
    parent = parents.get(id(node))
    stmt = parent
    while stmt is not None and not isinstance(stmt, ast.stmt):
        stmt = parents.get(id(stmt))
    if isinstance(stmt, ast.Assign) and any(
        isinstance(t, ast.Name) and t.id in {"__all__", "__slots__"} for t in stmt.targets
    ):
        return True
    if isinstance(parent, ast.Call) and getattr(parent.func, "id", None) == "TypeVar":
        return True
    return isinstance(parent, ast.Compare) and isinstance(parent.left, ast.Name) and parent.left.id == "__name__"


def check_literals(path: Path, tree: ast.AST, parents: dict[int, ast.AST]) -> None:
    docs = docstring_ids(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or id(node) in docs:
            continue
        value = node.value
        if value is None or value is Ellipsis or isinstance(value, bool):
            continue
        if isinstance(value, int | float) and value in ALLOWED_NUMBERS:
            continue
        if literal_exempt(node, parents):
            continue
        kind = "f-string text" if isinstance(parents.get(id(node)), ast.JoinedStr) else "literal"
        report(path, node.lineno, "R02", f"hard-coded {kind} {value!r} -- move it to default.py")


# ── R01 / R04 / R07 / R08 / R10: imports and environment access ─────────────


def imported_modules(tree: ast.AST) -> Iterator[tuple[str, int]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, node.lineno
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module, node.lineno


def check_imports(path: Path, tree: ast.AST) -> None:
    where = rel(path)
    for module, line in imported_modules(tree):
        for prefix, (allowed, rule) in RESTRICTED_IMPORTS.items():
            if (module == prefix or module.startswith(prefix + ".")) and where not in allowed:
                report(path, line, rule, f"`{module}` may only be imported in {sorted(allowed) or 'no file'}")
        if any(module == sdk or module.startswith(sdk + ".") for sdk in AI_SDKS) and not where.startswith(
            COGNITIVE_DIR
        ):
            report(path, line, "R08", f"`{module}`: use the clients from src.core.lib.cognitive, never build one")


def is_pattern_module(module: str) -> bool:
    return any(module == m or module.startswith(m + ".") for m in PATTERN_MODULES)


def check_pattern_matching(path: Path, tree: ast.AST, lines: list[str]) -> None:
    """R07: each regex / fnmatch / fuzzy call carries `# R07: technical|restricted - <reason>`."""
    modules: set[str] = set()  # local names bound to a pattern module (`import re as r` -> r)
    functions: set[str] = set()  # names imported from one (`from difflib import SequenceMatcher`)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {(a.asname or a.name).split(".")[0] for a in node.names if is_pattern_module(a.name)}
        elif isinstance(node, ast.ImportFrom) and node.module and is_pattern_module(node.module):
            functions |= {a.asname or a.name for a in node.names}
    if not modules and not functions:
        return
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func, root = node.func, node.func
        while isinstance(root, ast.Attribute):
            root = root.value
        hit = (isinstance(func, ast.Attribute) and isinstance(root, ast.Name) and root.id in modules) or (
            isinstance(func, ast.Name) and func.id in functions
        )
        if not hit:
            continue
        nearby = lines[max(node.lineno - 2, 0) : node.lineno]
        if not any(R07_TAG.search(line) for line in nearby):
            report(
                path,
                node.lineno,
                "R07",
                "pattern match without an impact tag: analyse it, then add "
                "`# R07: technical - <what>` or `# R07: restricted - <approval>`",
            )


def check_environment(path: Path, tree: ast.AST) -> None:
    if rel(path) in ENV_READERS:
        return
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "os"
            and node.attr in {"environ", "getenv", "putenv"}
        ):
            report(path, node.lineno, "R04", f"os.{node.attr}: read settings through get_settings()")
        if isinstance(node, ast.ImportFrom) and node.module == "os":
            if any(a.name in {"environ", "getenv"} for a in node.names):
                report(path, node.lineno, "R04", "os.environ/getenv: read settings through get_settings()")


# ── R05: routes ───────────────────────────────────────────────────────


def router_names(tree: ast.Module) -> set[str]:
    """Names of the module-level `x = APIRouter(...)` routers."""
    routers: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            if getattr(node.value.func, "id", None) == "APIRouter":
                routers.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return routers


def has_meter(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for node in func.body:
        if isinstance(node, ast.Try) and node.finalbody:
            for sub in ast.walk(ast.Module(body=node.finalbody, type_ignores=[])):
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and sub.func.attr == "done":
                    return True
    return False


def check_routes(path: Path, tree: ast.Module) -> None:
    where = rel(path)
    if not where.startswith("app/api/") or any(where.startswith(d + "/") for d in PUBLIC_ROUTE_DIRS):
        return
    routers = router_names(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        route_decorators = [
            d
            for d in node.decorator_list
            if isinstance(d, ast.Call)
            and isinstance(d.func, ast.Attribute)
            and isinstance(d.func.value, ast.Name)
            and d.func.value.id in routers
        ]
        if not route_decorators:
            continue
        if not has_meter(node):
            report(path, node.lineno, "R05", f"route `{node.name}` has no try/except/finally with Meter.done()")


def check_columns(path: Path, tree: ast.Module, known: set[str]) -> None:
    """Every `COL.X` used in src exists in default.py (else it is an AttributeError at runtime)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "COL":
            if node.attr not in known:
                report(
                    path,
                    node.lineno,
                    "R02",
                    f"COL.{node.attr} is missing -- run `uv run python rules/build_columns.py`",
                )


def column_constants() -> set[str]:
    tree = ast.parse(DEFAULTS.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "COL":
            return {t.target.id for t in node.body if isinstance(t, ast.AnnAssign) and isinstance(t.target, ast.Name)}
    return set()


def check_route_auth(path: Path, tree: ast.Module) -> None:
    """R09: every route depends on the signed-in caller, except the documented public ones."""
    where = rel(path)
    if not where.startswith("app/api/") or any(where.startswith(d + "/") for d in AUTH_EXEMPT_DIRS):
        return
    routers = router_names(tree)
    # A module-level alias such as `Books = Annotated[X, Depends(feature_books(...))]` carries the dependency.
    auth_names = set(AUTH_NAMES)
    for top in tree.body:
        if isinstance(top, ast.Assign | ast.AnnAssign) and top.value is not None:
            if any(isinstance(n, ast.Name) and n.id in AUTH_NAMES for n in ast.walk(top.value)):
                targets = top.targets if isinstance(top, ast.Assign) else [top.target]
                auth_names |= {t.id for t in targets if isinstance(t, ast.Name)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        decorators = [
            d
            for d in node.decorator_list
            if isinstance(d, ast.Call)
            and isinstance(d.func, ast.Attribute)
            and isinstance(d.func.value, ast.Name)
            and d.func.value.id in routers
        ]
        if not decorators or (where, node.name) in AUTH_EXEMPT_ROUTES:
            continue
        names = {n.id for part in [*decorators, node.args] for n in ast.walk(part) if isinstance(n, ast.Name)}
        if not names & auth_names:
            report(path, node.lineno, "R09", f"route `{node.name}` does not depend on CurrentUser / require_roles")


# ── R12: no SQL built by string handling ────────────────────────────────────

#: Upper-case SQL statement shapes (R10 keeps keywords upper case, so prose does not match).
SQL_STATEMENT = re.compile(
    r"\b(?:SELECT\b.*\bFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|MERGE\s+INTO)\b", re.S
)


def _is_sql_text(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and bool(SQL_STATEMENT.search(node.value))


def check_sql_building(path: Path, tree: ast.AST) -> None:
    """R12: SQL text is never assembled with f-strings, `.format()`, `%` or `+` outside default.py."""
    for node in ast.walk(tree):
        built = (
            (isinstance(node, ast.JoinedStr) and any(_is_sql_text(v) for v in node.values))
            or (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "format"
                and _is_sql_text(node.func.value)
            )
            or (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Mod) and _is_sql_text(node.left))
        )
        if built:
            report(path, node.lineno, "R12", "SQL built by string handling -- use a Pydantic query model and binds")


# ── R11: DDL scripts ────────────────────────────────────────────────────────


def check_ddl() -> None:
    drop_all = DROP_ALL.read_text(encoding="utf-8")
    created: set[str] = set()
    for script in sorted(DDL.glob("[0-9]*.sql")):
        text = script.read_text(encoding="utf-8")
        for match in CREATE_TABLE.finditer(text):
            table = match.group(1).upper()
            created.add(table)
            if not re.search(rf"DROP\s+(?:TABLE|VIEW)\s+(?:IF\s+EXISTS\s+)?{table}\b", drop_all, re.IGNORECASE):
                report(script, 1, "R11", f"table {table} is not dropped in ddl/dev/drop_all.sql")
    # Every table the code's SQL touches must be created by a script.
    tree = ast.parse(DEFAULTS.read_text(encoding="utf-8"))
    docs = docstring_ids(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            for match in SQL_TABLE.finditer(node.value):
                table = match.group(1).upper()
                if (
                    table not in SQL_NOT_TABLES
                    and table not in created
                    and not table.startswith(("PG_", "INFORMATION_SCHEMA"))
                ):
                    report(DEFAULTS, node.lineno, "R11", f"SQL uses table {table} but no DDL script creates it")


# ── AGENTS.md (Codex) is generated from rules/*.md ──────────────────────────


def check_agents_md() -> None:
    sys.path.insert(0, str(Path(__file__).parent))
    import build_agents_md

    agents = build_agents_md.AGENTS_MD
    expected = build_agents_md.build()
    actual = agents.read_text(encoding="utf-8") if agents.exists() else ""
    if actual.replace("\r\n", "\n") != expected:
        report(agents, 1, "AGENTS", "out of date with rules/*.md -- run `uv run python rules/build_agents_md.py`")
    size = len(expected.encode("utf-8"))
    if size > build_agents_md.CODEX_MAX_BYTES:
        report(agents, 1, "AGENTS", f"{size} bytes: over Codex's {build_agents_md.CODEX_MAX_BYTES}; shorten the rules")


def main() -> int:
    check_agents_md()
    known_columns = column_constants()
    for path in sorted([*SRC.rglob("*.py"), ROOT / "main.py"]):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        if path != DEFAULTS:
            check_literals(path, tree, parents)
        check_imports(path, tree)
        check_pattern_matching(path, tree, source.splitlines())
        check_environment(path, tree)
        if path != DEFAULTS:
            check_sql_building(path, tree)
        check_routes(path, tree)
        check_route_auth(path, tree)
        check_columns(path, tree, known_columns)
    check_ddl()
    for line in violations:
        print(line)
    print(f"{len(violations)} violation(s)" if violations else "All rules pass.")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
