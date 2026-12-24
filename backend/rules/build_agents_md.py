# ruff: noqa: E501  -- HEADER is markdown; its lines are not wrapped.
"""Builds AGENTS.md (read by Codex and other agents) from rules/*.md.

    uv run python rules/build_agents_md.py

The rule files are the single source. Codex does not follow links or imports, so
AGENTS.md carries every rule in full. Never edit AGENTS.md by hand: edit a rule
file and run this script. `check_rules.py` fails when AGENTS.md is out of date.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"
AGENTS_MD = ROOT / "AGENTS.md"
#: Codex's default `project_doc_max_bytes`: a larger AGENTS.md is cut off.
CODEX_MAX_BYTES = 32 * 1024

HEADER = """\
<!-- GENERATED from rules/*.md by `uv run python rules/build_agents_md.py`. Do not edit by hand. -->

# Instructions for AI coding agents (Codex, Claude Code, Cursor, ...)

This is a FastAPI + Oracle backend built from the team framework. The rules below are
the team's coding standard. They override your defaults, and code that breaks one is
not merged. The same rules live one per file in `rules/`.

## Non-negotiables (short form)

1. **No literals.** No hard-coded strings or numbers in `src/` outside `src/core/artifacts/constants/default.py`. Add a constants class and import it.
2. **One function, one `try/except/finally`, one `Meter`.** The label comes from `default.py`. Call `m.error(exc); raise` in the except, and `m.done()` in `finally`.
3. **Secrets:** read them only through `get_settings()`, named `<APP_CODE>_<VAULT_ENV>_<NAME>` in OCI Vault. Never print, log or commit a value. Never read `os.environ` in feature code.
4. **Logging:** loguru only, with `LOG_*` constants. No secrets, prompts, bodies or personal data.
5. **Pattern matching needs an impact analysis** (regex, fuzzy, keyword lists). Tag each use `# R07: technical - ...` or `# R07: restricted - <approval>`. Restricted matching is deterministic, DB-driven and never the LLM. A business decision from free text is forbidden when a structured field exists.
6. **AI:** never create an LLM, embedding or Document Intelligence client. Use `LLM` / `Embedder` / `DocIntelligence` from `src.core.lib.cognitive`, or subclass `BaseLLM`.
7. **Auth:** every route takes `CurrentUser` (JWT) or `require_roles(...)`, except `/health`, `POST /auth/login` and the device gateway. Tenant scope comes from the token's user row (`tenancy.scope_conds`), never from the request; out-of-scope ids are 404. Every write records one activity-log entry in the same transaction.
8. **Database:** only `src/core/lib/db.py` touches Oracle (python-oracledb). SQL constants use `:binds`, and every call passes `name=<TABLE>.METER_*`.
9. **Schema:** every table or column change ships in the same change with:
   - a numbered DDL script in `src/db/oracle/ddl/` (applied in name order by `python -m src.db.oracle.apply_ddl`)
   - its `DROP TABLE` line in `src/db/oracle/ddl/dev/drop_all.sql`
   - the updated model and SQL
10. **Layers:** routes → service → repository → `db.py`. Services raise `AppError` subclasses, never `HTTPException`.

## Done means

```bash
uv run ruff check . && uv run ruff format --check src rules
uv run python rules/check_rules.py
uv run pytest
```

All three pass. Use `uv add` for dependencies, never `pip install`. Never commit `.env`, `oci-config/` or `*.pem`.

---

# The rules in full
"""


def demote(markdown: str) -> str:
    """Push every heading one level down (outside code blocks) so each rule nests under the title."""
    lines, in_code = [], False
    for line in markdown.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        lines.append("#" + line if not in_code and line.startswith("#") else line)
    return "\n".join(lines).strip()


def build() -> str:
    parts = [HEADER]
    for rule in sorted(RULES.glob("[0-9][0-9]-*.md")):
        parts.append(f"<!-- source: rules/{rule.name} -->\n\n{demote(rule.read_text(encoding='utf-8'))}\n")
    return "\n".join(parts)


def main() -> int:
    text = build()
    size = len(text.encode("utf-8"))
    AGENTS_MD.write_text(text, encoding="utf-8", newline="\n")
    print(f"AGENTS.md written: {size} bytes (Codex limit {CODEX_MAX_BYTES}).")
    return 1 if size > CODEX_MAX_BYTES else 0


if __name__ == "__main__":
    sys.exit(main())
