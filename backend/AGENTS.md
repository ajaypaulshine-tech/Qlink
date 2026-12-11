<!-- GENERATED from rules/*.md by `uv run python rules/build_agents_md.py`. Do not edit by hand. -->

# Instructions for AI coding agents (Codex, Claude Code, Cursor, ...)

This is a FastAPI + PostgreSQL backend built from the team framework. The rules below are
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
8. **Database:** only `src/core/lib/db.py` touches PostgreSQL (asyncpg). SQL constants use `:binds`, and every call passes `name=<TABLE>.METER_*`.
9. **Schema:** every table or column change ships in the same change with:
   - a numbered DDL script in `src/db/postgres/ddl/` (the Docker postgres image runs them in name order)
   - its `DROP TABLE` line in `src/db/postgres/ddl/dev/drop_all.sql`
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

<!-- source: rules/01-project-structure.md -->

## R01 — Project structure

Every kind of code has exactly one place. Don't invent new top-level folders.

```
main.py                           app factory + entry point (python main.py), at the project root. Don't put features here.
src/
  app/api/router.py               includes every feature router
  app/api/<feature>/
    routes.py                     HTTP only: parse, call the service, return. Thin.
    schemas.py                    Pydantic request / response models
    service.py                    business rules, ownership checks, LLM calls, caching
  core/
    artifacts/constants/default.py    EVERY string / number constant (R02)
    config/__init__.py            Settings: the only reader of env vars / vault secrets (R04)
    exceptions.py                 AppError family -> JSON errors
    lib/security.py               password hashing, JWT, device secrets (R09)
    lib/query.py                  the query builder over the Entity models (R12)
    lib/db.py                     the only PostgreSQL access (R10)
    lib/redis.py                  the only Redis access (cache)
    lib/secrets.py, oci_vault.py  secret resolution (R03, R04)
    lib/cognitive/                the only AI clients (R08)
    utils/                        metering, logging context, audit, ids
  dependencies/auth.py            Caller, CurrentUser, require_roles (R09)
  app/api/common/                 tenancy, activity log, module gate
  db/
    models/<area>.py              Entity models: API shape, read from ATT_<NAME>_V views
    repository/<table>_repository.py   SQL calls for one table (R10)
    postgres/ddl/                 numbered DDL scripts (R11); dev/drop_all.sql
tests/                            one test_<area>.py per area
```

### Layers

`routes.py` → `service.py` → `repository` → `core/lib/db.py`

- A layer calls only the layer below it. A route never calls a repository or `db` directly. A repository never calls a service.
- **Routes** contain no business logic. They call one service function and return its result.
- **Services** hold the rules. They raise `NotFoundError`, `ForbiddenError`, `ConflictError` and the other `AppError` subclasses from `src/core/exceptions.py`. Never build an `HTTPException` in a service.
- **Repositories** hold no rules. Each one is a set of thin `async` functions over one table.

### Adding a feature (in this order)

1. Write the DDL script `src/db/postgres/ddl/NN_<prefix>_<table>.sql` and register it (R11).
2. Add `src/db/models/<table>.py`, with `class Order(AuditFields)`.
3. Add a constants class to `default.py` holding the SQL, messages and meter labels (R02).
4. Write `src/db/repository/<table>_repository.py` (R10).
5. Write `src/app/api/<feature>/schemas.py`, `service.py` and `routes.py` (R05).
6. Include the router in `src/app/api/router.py`.
7. Add tests in `tests/test_<feature>.py`.

### General

- Python 3.12 and `async` throughout. Use the `a*` methods of libraries (`ainvoke`, `aembed_documents`) inside routes.
- Type-hint every function signature. Return Pydantic models or `dict(...)`, not tuples.
- Manage dependencies with `uv add <pkg>` only. Never use `pip install`, and never edit `uv.lock` by hand.
- Only `core/lib/redis.py` imports `redis`. Redis is a cache and never the source of truth.
- Never commit `.env`, `oci-config/` or `*.pem`. `.gitignore` already covers them; don't weaken it.

<!-- source: rules/02-constants-default.md -->

## R02 — Constants in `default.py`

Code files contain **no hard-coded strings or numbers**. Everything lives in
`src/core/artifacts/constants/default.py` and is imported from there. This covers:

- messages and error texts
- log lines and metering labels
- SQL
- URLs, route paths, tags
- header, cookie and JSON field names
- limits, retries and timeouts
- setting defaults

### How

There is one class per consuming module or feature, with every attribute typed `Final`:

```python
# default.py
class ORDERS:
    PREFIX: Final = "/orders"
    TAG: Final = "orders"
    LIST_PATH: Final = ""
    ITEM_PATH: Final = "/{order_id}"
    MAX_PAGE_SIZE: Final = 100
    MSG_NOT_FOUND: Final = "Order {order_id} not found"
    SQL_GET: Final = "SELECT ... WHERE ORDER_ID = :order_id AND " + AUDIT.ACTIVE_FILTER
    METER_LIST: Final = "orders.list"
    METER_GET: Final = "orders.get"
```

```python
# service.py
from src.core.artifacts.constants.default import ORDERS

raise NotFoundError(ORDERS.MSG_NOT_FOUND.format(order_id=order_id))
```

### Naming

| Prefix | Meaning | Example |
|---|---|---|
| `MSG_` | text a user sees (API error detail) | `MSG_NOT_FOUND` |
| `ERR_` | exception text for developers | `ERR_UNKNOWN_PROVIDER` |
| `LOG_` | log line | `LOG_RETRY` |
| `METER_` | metering label, `<feature>.<action>` | `METER_LIST = "orders.list"` |
| `SQL_` | a SQL statement | `SQL_INSERT` |
| `*_PATH` / `PREFIX` / `TAG` | routing | `ITEM_PATH` |
| none | limits, names, keys | `MAX_PAGE_SIZE`, `HEADER_API_KEY` |

- Placeholders are `{named}` and are filled with `.format(name=...)`. Never use f-strings with literal text.
- `CONFIG.*` holds **defaults** for `Settings` fields only. The running value comes from `.env`, the environment or the vault, read through `get_settings()`.
- Shared values (`STATUS`, `TEXT`, `USER_CONTEXT`, `AUDIT`) are reused, not copied.
- `default.py` imports nothing from `src`, so it can never cause an import cycle.

### Allowed inline

- Docstrings and comments.
- `__all__` and `__slots__` entries, `TypeVar("T")` names, and `if __name__ == "__main__"`.
- `None`, `True`, `False`, `0`, `1`, `-1` (indexes and counters), and `...` in type hints.
- Dicts shaped like keywords, written as `dict(key=value)` rather than `{"key": value}`, for kwargs and JSON bodies.

**Checked by:** `rules/check_rules.py` (R02).

<!-- source: rules/03-oci-vault-variables.md -->

## R03 — OCI Vault variables

### Secret names

Every secret is named the same way in OCI Vault and as an environment variable:

```
<APP_CODE>_<VAULT_ENV>_<NAME>          APP_DEV_POSTGRES_PASSWORD
<APP_CODE>_<VAULT_ENV>_<NAME>_<N>      APP_DEV_LLM_API_KEY_1, ..._2   (rotating keys)
```

- **Order: app prefix, then vault environment, then variable name.** Every vault secret, and its env var, follows it: `APP_DEV_POSTGRES_PASSWORD`, never `POSTGRES_PASSWORD` or `POSTGRES_PASSWORD_DEV`.
- **`APP_CODE`** is the short application code, upper case (for example `APP`, `HR`, `FIN`). It is set once in `.env`. Because it comes first, several applications can share one vault without clashing.
- **`VAULT_ENV`** is one of `DEV`, `QA` or `PROD`. A process reads only its own environment's names, so a PROD secret can never be picked up by a DEV process, even in a shared vault.
- **`NAME`** is the upper-cased `Settings` field (`postgres_password` gives `POSTGRES_PASSWORD`).
  - For rotating keys, `NAME` is the base name set in `LLM_API_KEY_SECRET_NAME` / `EMBEDDING_API_KEY_SECRET_NAME`.
  - Rotating keys are numbered from `_1` with no gaps. `LLM_API_KEY_COUNT` says how many to read.
- Use upper case, digits and `_` only. No dots or dashes. The vault's secret name must match exactly.

### Vault connection variables (`.env`, never committed)

| Variable | Meaning |
|---|---|
| `VAULT_ENV` | `DEV` / `QA` / `PROD`. Leave it empty locally: no vault, only plain variables. |
| `OCI_CONFIG_PATH` | Path to the OCI CLI config. If unset, the vault is disabled. |
| `OCI_CONFIG_PROFILE` | Profile in that config (default `DEFAULT`). |
| `OCI_VAULT_ID` | Vault OCID. Its region is used even if the OCI config's region differs. |
| `OCI_COMPARTMENT_ID` | Compartment holding the secrets (falls back to the config's tenancy). |

`oci-config/` (config + `*.pem`) is gitignored. Don't move it, and don't copy the key anywhere committed.

### Adding a secret

1. In OCI Vault, create one secret per environment: `APP_DEV_X`, `APP_QA_X`, `APP_PROD_X`.
2. Add the field to `Settings` with no default value: `x: str | None = None`.
3. Add its field name to `CONFIG.SECRET_FIELDS` in `default.py`.
4. Add `X=` (local fallback) and a commented `# APP_DEV_X=` line to `.env.example`.

Only `src/core/lib/oci_vault.py` imports `oci`. Feature code never talks to the vault (see R04).

**Checked by:** `rules/check_rules.py` (R03: `oci` imported outside `oci_vault.py`).

<!-- source: rules/04-secrets-from-vault.md -->

## R04 — Secrets from the vault

Secrets are resolved **once, at startup, inside `Settings`**. Feature code only ever does:

```python
from src.core.config import get_settings

password = get_settings().postgres_password
```

### Resolution order (already implemented — don't re-implement)

1. OCI Vault secret `<APP_CODE>_<VAULT_ENV>_<NAME>`.
2. An environment variable with that same name.
3. The plain variable (`POSTGRES_PASSWORD`), used for local development with `VAULT_ENV` empty.

Rotating API keys (`..._1`, `..._2`) are resolved by `core/lib/secrets.resolve_numbered_secrets`. The cognitive lib already does this; feature code never needs to.

### Rules

- **Never read the environment directly.**
  - Don't use `os.environ`, `os.getenv` or `dotenv` in feature code.
  - Only `core/config`, `core/lib/secrets.py` and `main.py` may.
  - A new setting is a new `Settings` field, with its default in `CONFIG`.
- **Never log, print, return or raise a secret value.** Not in exceptions, metering labels, API responses or tests.
  - You may log the secret's **name** and where it came from. The startup log does that: `[startup] vault secrets read: APP_DEV_LLM_API_KEY_1, APP_DEV_LLM_API_KEY_2`.
- **Never put a secret in code, `default.py`, `.env.example`, tests, docs or a commit.** `.env.example` holds empty values and commented names only.
- **Never call `get_vault_service()` from feature code.** If a value must come from the vault, make it a `Settings` field (R03, "Adding a secret").
- When an AI assistant is shown a secret value, it must not repeat it, write it to a committed file or send it to any external service.

**Checked by:** `rules/check_rules.py` (R04: `os.environ` / `os.getenv` / `dotenv` outside the allowed files).

<!-- source: rules/05-try-except-metering.md -->

## R05 — try / except / metering

Every function that does real work has **one** `try / except / finally` around its
**whole** body, and a `Meter`:

```python
from src.core.artifacts.constants.default import ORDERS
from src.core.utils.metering import Meter


async def get_order(order_id: int, user: dict) -> Order:
    m = Meter(ORDERS.METER_GET)
    try:
        order = await order_repository.get_order(order_id)
        if order is None:
            raise NotFoundError(ORDERS.MSG_NOT_FOUND.format(order_id=order_id))
        return order
    except Exception as exc:
        m.error(exc)  # logs it (traceback once), marks the call failed
        raise
    finally:
        m.done()  # one line in <APP_CODE>_METERING.log: "orders.get took 0.042s"
```

### Rules

- **Creating the Meter:** `m = Meter(LABEL)` is the first line. The label comes from `default.py` and is named `<feature>.<action>`.
- **One try per function:** no nested `try` blocks and no `try` around only part of the body. Put a separate step in its own function, which then has its own Meter.
- **Re-raise errors:** `except Exception as exc: m.error(exc); raise` is the default. Never swallow an error silently.
- **Handled failures:** use `m.warn(exc)` instead of `m.error` only when the function deliberately recovers (cache miss, fallback value, optional dependency down) and returns normally. That logs one warning line with no traceback.
- **Translating an error:** do it inside the `except`, then `raise NewError(...) from exc`.
- **`m.done()`** always goes in `finally`.
- **Several except clauses:** allowed for different handling (e.g. `except ValueError` → 401, then `except Exception`). Each one calls `m.error` or `m.warn`.
- **Expected errors:** raise `AppError` subclasses, not `HTTPException`, for 4xx/5xx outcomes. `Meter` logs them as warnings without a traceback, and the global handler returns `{"detail", "code", "request_id"}`.
- **Keep the real reason:** when an outside system (OIC, an HTTP API, the LLM) fails, the error you raise carries the upstream status and message (bounded, no secrets) and chains the original with `raise ... from exc`. Never replace it with a generic custom exception (`ValueError("OIC failed")`) that hides why.
- **No `except: pass`:** never write a bare `except:`, `except BaseException` (except in `db.py`'s connection handling) or `pass` in an except.

### Exempt

- Trivial helpers with no I/O that run only inside a caller's `try`, such as pure formatting and property getters. Say so in a comment when it isn't obvious.
- `/health` liveness, which returns a constant.
- Repository functions: they are one-line calls into `db.py`, and `db.py`'s `_run()` meters every statement. Pass `name=<TABLE>.METER_*` so the metering line names the query.

**Checked by:** `rules/check_rules.py` (R05: every route has a `try/finally` calling `Meter.done()`). Reviewers check the rest.

<!-- source: rules/06-logging.md -->

## R06 — Logging

```python
from loguru import logger

logger.info(ORDERS.LOG_APPROVED.format(order_id=order_id))
```

### Rules

- **loguru only.** Never use `print()` or `logging.getLogger()` in `src/`; stdlib logging is already routed into loguru.
- **Texts come from `default.py`** as `LOG_*` constants filled with `.format(...)` (R02).
- **Never log by hand what the framework already logs:**
  - errors (`Meter.error` / `Meter.warn` do it, with the traceback once)
  - timing (`Meter.done()` writes the metering line)
  - requests (the request middleware writes the access log)
  - request id and user email (every line already carries them, via `log_context`)
- **Levels:**

| Level | Use for |
|---|---|
| `debug` | detail useful only while developing |
| `info` | a business event worth seeing in production (order approved, job started) |
| `warning` | something unexpected that the code recovered from (retry, fallback) |
| `error` | only through `Meter.error`, or right before raising when no Meter is present |

- **What may be logged:**
  - IDs, counts, statuses, names of secrets and config keys, and SQL text **without** bind values.
- **What must never be logged:**
  - secret values, API keys, tokens or cookies
  - passwords and bind values
  - request or response bodies
  - LLM prompts or answers
  - document contents
  - personal data beyond the user email that the context already adds
- **Code without an HTTP request** (background jobs) uses `with Logger(user_context) as log:` from `src.core.utils.logger`, so its lines carry the user.
- **Log files** are `logs/<APP_CODE>_APPLICATION.log` and `<APP_CODE>_METERING.log`. They rotate daily and are gitignored. Don't add sinks or change formats outside `core/config/logging.py`.

<!-- source: rules/07-pattern-matching-impact.md -->

## R07 — Pattern matching needs an impact analysis

Pattern matching is **not banned**. Every use must be analysed for what it can affect, and the result written next to the code. If the analysis shows no business impact, the code is fine.

"Pattern matching" means:

- regex (`re`, `regex`)
- `fnmatch`
- fuzzy or similarity matching (`difflib` / `SequenceMatcher`, `rapidfuzz`, `thefuzz`, `jellyfish`, `Levenshtein`)
- keyword lists, `"word" in text`, and `startswith` / `endswith` on user or document text

### The analysis: four questions

1. **What does the result decide?** Is it only a format or display, or does it pick a value, a route, a status or a person?
2. **What if it misses or over-matches?** Think of a phrasing nobody tested, an OCR error, or another language.
3. **Does it change stored data, a name or identity, who or what is included or excluded, or a workflow outcome?**
4. **Does a structured field already exist, or could one exist?** Examples are an enum, a status column, or a role field.

### Classify, then tag the line

| Class | When | What is required | Tag |
|---|---|---|---|
| **Technical** | Parsing or formatting with no business effect: HTML stripping, whitespace, splitting a document layout, format detection, display formatting. Guards that check generated LLM output (for example "no number in the narrative that is not in the source") also count. | Nothing more. | `# R07: technical - <what it does>` |
| **Restricted** | It changes a name or identity, decides who or what is included or excluded, decides entity type or ownership, or changes business data or a workflow outcome. | Deterministic, never the LLM. Lists such as suffixes, titles or locations come from a DB table (R11), not code. Thresholds are named in `default.py` with the reason for the value. The change is approved by the business owner. | `# R07: restricted - <approval ref / ticket>` |
| **Forbidden** | A business decision taken from free text when a structured field exists or could exist. Examples: `"no risk" in description` instead of the status enum, or `\bdirector\b` on a job title instead of a role field. | Redesign: use the field. No tag makes it pass. | — |

Put the tag on the line of the call or the line above it. Tag a compiled pattern once, where `re.compile` is called.

```python
# R07: technical - collapse whitespace in SQL before logging it
return re.sub(DB.SQL_WHITESPACE_PATTERN, DB.SQL_WHITESPACE_REPLACEMENT, sql)

# R07: restricted - CMP-142 approved by the business owner; threshold reason in default.py
same = SequenceMatcher(None, left, right).ratio() >= MATCHING.OWNERSHIP_NAME_RATIO
```

### Better tools, when they fit

| Need | Use |
|---|---|
| Route by a fixed choice the client sends | An `Enum` / `Literal` field, validated by Pydantic |
| Validate input format | Pydantic types and constraints (`EmailStr`, `Field(pattern=...)`) |
| Understand free text where a person reviews the result (intent, summary, first-level review) | The LLM with structured output |
| Lists or thresholds that change | A database table (R11), not code |

Never use the LLM to decide names or identity. Such decisions must give the same result every time and be explainable to an auditor.

**Checked by:** `rules/check_rules.py` (R07: every regex / fnmatch / fuzzy call in `src/` has a `technical` or `restricted` tag with a reason). Reviewers check that the class is right, and they check keyword lists and `in` tests, which the checker cannot see.

<!-- source: rules/08-cognitive-services.md -->

## R08 — Cognitive services come from the lib

The LLM, embeddings and Document Intelligence clients are built **once**, in
`src/core/lib/cognitive/`. That code handles:

- key resolution from the vault
- rotating keys and failover
- retries and timeouts
- metering

Feature code **uses** them and never creates its own.

### In a route (FastAPI dependency)

```python
from src.core.lib.cognitive import LLM, DocIntelligence, Embedder


@router.post(SUMMARY.PATH)
async def summarise(body: SummaryIn, llm: LLM) -> SummaryOut:
    m = Meter(SUMMARY.METER_SUMMARISE)
    try:
        return await summary_service.summarise(body, llm)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
```

### In a service

Pass the client in from the route, or subclass `BaseLLM` for a service with its own prompt:

```python
from src.core.lib.cognitive.llm import BaseLLM, tool


class LeaveAssistant(BaseLLM):
    system_prompt = LEAVE.SYSTEM_PROMPT  # from default.py
    temperature = 0
```

Available methods:

- `ainvoke`, `astream`, `abatch`
- `with_structured_output(Model)`
- `bind_tools([...])` and `arun_tools(...)`
- `with_params(temperature=..., model=...)`
- `as_runnable()` for LCEL

Embeddings: `await embedder.aembed_documents(texts)` / `aembed_query(text)`. Documents: `await docintelligence.analyze(data, model_id=...)`.

### Rules

- **Never build an AI client.**
  - Don't import `openai`, `anthropic`, `langchain_openai`, `langchain_anthropic`, `langchain_community`, `azure.ai.*` and the like outside `src/core/lib/cognitive/`.
  - Don't call an AI REST API with `httpx`.
  - `langchain_core` types (messages, tools, prompts) may be imported anywhere.
- **Never read AI keys or endpoints in feature code.** They are resolved by the lib (R04).
- **Switching provider or model** is done in `.env` (`LLM_PROVIDER`, `LLM_MODEL`, ...), or per call with `with_params(...)`. Never in code.
- **Adding a provider or capability** is done in `src/core/lib/cognitive/` (`llm/factory.py` builds every chat model), with its constants in `default.py`, and is then available to every feature.
- **Prompts** are constants in `default.py` (R02) and are never logged (R06).
- **Token usage** is recorded by the lib for every LLM and embedding call (`<APP_CODE>_USAGE.log` and `APP_TOKEN_USAGE`). Don't count tokens yourself. Wrap a feature's calls in `with track_usage(operation="<feature>.<action>") as used:` to label them and read `used.total_tokens`.
- **Configuration errors:** if a service is not configured, the dependency raises 503 with a clear message. Don't catch that error to hide it.

**Checked by:** `rules/check_rules.py` (R08: AI SDK imports outside `core/lib/cognitive/`).

<!-- source: rules/09-authentication.md -->

## R09 — Authentication and tenancy

Every route needs a signed-in user, except sign-in, `/health` and the device gateway.
Who the caller is, and which company or sub company they may see, comes **only from the
token's user row**, never from the request.

### Rules

- **Every route** has `CurrentUser`, `Depends(get_caller)`, `require_roles(...)` or (Accounts) `AccountsBooks` / `feature_books(...)` in its signature or
  `dependencies=[...]`. Exempt: `/health`, `POST /auth/login`, and `/device-gateway/*` (serial number + secret header).
- **Tokens** are HS256 JWTs with only `sub` and `jti`. Role, tenant and active status are read from the user row on
  every request. Logout revokes the `jti` in Redis until it would have expired.
- **Tenant scope:** `tenancy.scope_conds(caller, ...)` goes into every query; query parameters may only narrow it.
  An id outside the scope is `404`, never `403`.
- **Read-only viewer** (`SUPER_ADMIN_VIEWER`): `403 READ_ONLY_ACCOUNT` on every non-GET, enforced in `get_caller`.
- **Module gate:** `modules.assert_feature` answers `403 FEATURE_DISABLED` when the subscription lacks the feature.
- **Hashing:** only `core/lib/security.py` imports `jwt` or `argon2`. Passwords are argon2id. Device secrets are
  random, stored as SHA-256, shown once.
- **Every write** records one activity-log entry (`activity.record(caller, ..., tx=tx)`) in its own transaction.

**Checked by:** `rules/check_rules.py` (R09: `jwt` / `argon2` imports; a route without a caller dependency).

<!-- source: rules/10-database-db-py.md -->

## R10 — Every DB call goes through `db.py`

`src/core/lib/db.py` is the **only** code that talks to PostgreSQL. It owns:

- the pool, connections and transactions
- execution of every statement
- metering of every query
- logging of failed SQL
- translation of database errors (by SQLSTATE) into API errors:

| SQLSTATE | API error |
|---|---|
| 23505 unique, 23503 foreign key | 409 |
| 23502 not null, 22001 too long, 22P02 bad format ... | 400 |
| class 08 / 53 / 57, refused connection, pool timeout | 503 |

### Repository

```python
# src/db/repository/order_repository.py
from src.core.artifacts.constants.default import ORDERS
from src.core.lib import db
from src.db.models.order import Order


async def get_order(order_id: int) -> Order | None:
    return await db.fetch_one_as(Order, ORDERS.SQL_GET, dict(order_id=order_id), name=ORDERS.METER_GET)


async def list_orders(user_id: str) -> list[Order]:
    return await db.fetch_all_as(Order, ORDERS.SQL_LIST, dict(user_id=user_id), name=ORDERS.METER_LIST)
```

Functions: `fetch_all`, `fetch_one`, `fetch_value`, `fetch_all_as`, `fetch_one_as`,
`execute`, `insert_returning_id`, `execute_many`. Several writes that must succeed
or fail together use one transaction (`execute_many` is already one):

```python
async with db.transaction() as tx:
    order_id = await tx.insert_returning_id(ORDERS.SQL_INSERT, binds, name=ORDERS.METER_CREATE)
    await tx.execute_many(ORDERS.SQL_INSERT_LINE, lines, name=ORDERS.METER_CREATE_LINES)
```

### Rules

- **Only `db.py` imports `asyncpg`.** No other code opens connections, or calls `commit` / `rollback`.
- **SQL lives in `default.py`** in the table's constants class (R02), with upper-case keywords and named `SQL_*`.
- **No retry.** Connecting is bounded by `DB.CONNECT_TIMEOUT_SECONDS`; an unreachable DB fails at once with 503. No retry loops.
- **Bind variables only** (`:order_id`; `db.py` turns them into `$1, $2 ...`). Never put a value into SQL with f-strings, `.format()` or `+`. Dynamic identifiers (sort column) are chosen from a fixed `Literal` / dict in code, never taken from user input.
- **Always pass `name=<TABLE>.METER_*`**, so the metering line says which query ran.
- **Repositories never catch DB errors.** `db.py` already logs them and turns them into 409 / 400 / 503.
- **Reads filter on `AUDIT.ACTIVE_FILTER`.** Deletes are soft (`AUDIT.SOFT_DELETE_SET`). Updates set `AUDIT.UPDATE_AUDIT_SET`. Inserts set `CREATED_BY` / `LAST_UPDATED_BY` from `actor(user)`.
- **Inserts that need the new id** end with `RETURNING <pk>` and run through `insert_returning_id`.
- **Rows come back** as dicts keyed by lower-case column name. Model fields are the snake_case column names, so `fetch_*_as(Model, ...)` validates directly.
- **Every table or column the SQL uses** must exist in a DDL script (R11).

**Checked by:** `rules/check_rules.py` (R10: `asyncpg` imported outside `db.py`; R11: SQL that uses a table no DDL script creates).

<!-- source: rules/11-ddl-scripts.md -->

## R11 — Every table change is a DDL script

The database schema is defined **only** by the scripts in `src/db/postgres/ddl/`.
Running the numbered scripts, in name order, on an empty database must produce exactly
the schema the code expects. A change made by hand in psql or a GUI, without a script, does not exist.
The local Docker postgres runs them automatically the first time its data volume is empty
(`docker compose --profile local down -v` to start over).

### Files

```
src/db/postgres/ddl/
  01_<prefix>_<table>.sql           CREATE TABLE + constraints + indexes + comments
  02_<prefix>_<table>.sql
  ...
  NN_alter_<prefix>_<table>_<what>.sql   a later change to an existing table
  dev/drop_all.sql                  drops every table, reverse order (DEV only; not run on init)
```

### New table

- One script per table, numbered in FK-safe order (parents first).
- Each table carries the six audit columns:

```sql
CREATED_BY              VARCHAR(255) NOT NULL,
CREATION_DATE           TIMESTAMPTZ DEFAULT now() NOT NULL,
LAST_UPDATED_BY         VARCHAR(255) NOT NULL,
LAST_UPDATE_DATE        TIMESTAMPTZ DEFAULT now() NOT NULL,
EFFECTIVE_START_DATE    TIMESTAMPTZ DEFAULT now() NOT NULL,
EFFECTIVE_END_DATE      TIMESTAMPTZ
```

- Use a `BIGINT GENERATED ALWAYS AS IDENTITY` primary key. Name constraints yourself (`<TABLE>_PK`, `<TABLE>_<COL>_FK`, `<TABLE>_<COLS>_UK`) and add a `COMMENT ON` for the table and each column.
- Register it: add `DROP TABLE IF EXISTS <prefix>_<table>;` to the top of `dev/drop_all.sql` (reverse order). The number in the file name is its place in the run order.

### Changing a table

**Never edit a script that has already run in a shared environment** (DEV / QA / PROD). Add a new numbered script instead:

```sql
-- 07_alter_app_orders_add_priority.sql
ALTER TABLE APP_ORDERS ADD COLUMN PRIORITY VARCHAR(10) DEFAULT 'NORMAL' NOT NULL;
COMMENT ON COLUMN APP_ORDERS.PRIORITY IS 'NORMAL | HIGH';
```

Existing databases need it applied by hand (`psql -f`); fresh ones get it on init. Before anything has been deployed, you may edit the CREATE script directly instead.

### In the same pull request as the DDL

1. The model: `src/db/models/<table>.py` (add, rename or remove the field).
2. The SQL constants: `default.py` (every `SQL_*` that selects or writes the column).
3. The repository functions and schemas affected.
4. Tests.

A pull request that changes a model or SQL without a matching DDL script, or adds DDL without updating the model, is incomplete.

**Checked by:** `rules/check_rules.py` (R11):
- every created table is dropped in `dev/drop_all.sql`
- every table used in SQL in `default.py` is created by a script

<!-- source: rules/12-pydantic-queries.md -->

## R12 — Queries are built from Pydantic models

Code does not assemble SQL text by hand. A query with a **variable part** (filters,
column lists, values to insert or update, sort, paging) is described by a Pydantic
model and turned into SQL plus binds by the builder in `src/core/lib/query.py`.

```python
class OrderFilter(QueryModel[Order]):  # src/db/query/order_filter.py
    customer_id: int | None = None
    status: OrderStatus | None = None
    limit: int = Field(default=ORDERS.PAGE_SIZE, le=ORDERS.MAX_PAGE_SIZE)


async def list_orders(flt: OrderFilter) -> list[Order]:
    return await db.fetch_all_as(Order, *flt.select(), name=ORDERS.METER_LIST)  # (sql, binds)
```

- **Identifiers come from the model only.** Table and column names are the model's `__table__` and field names, never a request value or an f-string. A sort or filter field not on the model is a validation error.
- **Values are always binds** (`:name`). Never put a value into SQL text.
- **Validate first.** Parse request data into the model; types, enums, `Literal`s and limits are declared on the fields, so bad input fails with 400 before a query exists.
- **Inserts and updates take a model**, not a loose dict (`model_dump(exclude_unset=True)`).
- **Hand-written SQL is the exception:** only a fixed statement with no variable part, as `SQL_*` in `default.py` (R02), with binds (R10).
- **No f-strings, `%`, `.format()` or `+` that produce SQL** anywhere.

**Checked by:** `rules/check_rules.py` (R12: upper-case SQL built by string handling outside `default.py`).
