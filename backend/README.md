# Base Backend (FastAPI)

The starting point for every new application backend: a generic framework with no
project-specific names, values or secrets.

**What's included:** FastAPI app factory · settings from `.env` + OCI Vault ·
loguru logs (app + metering files, request-id and user email on every line) ·
async Oracle pool (python-oracledb, Autonomous Database) + repository pattern · Redis cache ·
**`BaseLLM`** on LangChain (invoke / ainvoke / stream / astream,
tools, structured output, key rotation; Core42, OpenAI-compatible, Anthropic,
Azure OpenAI) · **embeddings** on LangChain · **Azure Document Intelligence** client ·
uniform JSON errors · health/readiness probes · Docker.

**Coding rules:** [`rules/`](rules/README.md) holds the team's coding standard, R01 to R12.
Codex reads them from `AGENTS.md`, which is generated from `rules/` and contains every rule
in full. Claude Code reads them through `CLAUDE.md`, which imports `AGENTS.md`.
`uv run python rules/check_rules.py` checks the parts a machine can check.

---

## Quick start

```bash
cp .env.example .env          # fill in what you need -- everything is optional locally
docker compose --profile local up -d redis
uv run python -m src.db.oracle.apply_ddl   # creates the tables (needs ORACLE_*)
uv sync                       # creates .venv, installs deps
uv run python main.py     # http://localhost:8000/docs (https with SSL_ENABLED=true)
uv run pytest                 # tests need no Oracle/Redis/keys
uv run ruff check .
```

Startup never crashes on a missing dependency. It logs `SUCCESS / FAILED / SKIPPED`
for Oracle, Redis, LLM, embeddings and document intelligence, and `/health/ready`
shows the live state.

## Starting a new application from this template

1. Copy this folder and rename it.
2. In `pyproject.toml`, set `name` and `description`.
3. In `.env`, set `APP_NAME` and `APP_CODE` (a short upper-case code, e.g. `HR`). `APP_CODE` prefixes the
   secret names (`<APP_CODE>_<VAULT_ENV>_<NAME>`), log files and Redis keys.
4. Set `APP_ENV` (it namespaces Redis keys) and the `ORACLE_*` / `REDIS_URL` connection settings.
5. Add your features (see *Adding a feature*), using your app's table prefix in the DDL.
6. Delete any client in `core/lib/cognitive/` you don't need.

## Folder structure

```
pyproject.toml / uv.lock     dependencies (uv)
main.py                      create_app() + entry point (uvicorn, SSL); lifespan startup checks
src/
  app/api/
    router.py                mounts every feature router under /api/v1
    health/                  /health (liveness), /health/ready (dependencies)
  core/
    config/__init__.py       Settings -- every env var lives here
    config/logging.py        loguru sinks, rotation, stdlib interception
    exceptions.py            AppError, NotFoundError, ServiceUnavailableError... + handlers
    middleware/              request id (X-Request-ID) + access log
    lib/
      db.py                  ALL database access: pool, every query, transactions, ORA code -> API error
      redis.py               cache helpers + key builders
      secrets.py             <APP_CODE>_<VAULT_ENV>_<NAME> resolution (vault -> env)
      oci_vault.py           OCI Vault reader
      cognitive/
        llm/base.py          BaseLLM -- super class: invoke/ainvoke/stream/astream, bind_tools, structured output
        llm/factory.py       the one place LangChain chat models are built (LLM_PROVIDER)
        embeddings.py        EmbeddingClient (a LangChain Embeddings) with key rotation
        document_intelligence.py  Azure Document Intelligence (REST)
        _keys.py             API key resolution + which errors rotate keys
    utils/                   log_context, Logger, metering (Meter: error logging + metering line), audit, ids
  db/
    models/                  Pydantic row models (shared AuditFields)
    repository/              one <table>_repository.py per table: SQL + calls to core/lib/db (see __init__.py)
    oracle/ddl/              numbered CREATE scripts (run by oracle/apply_ddl.py); dev/drop_all.sql
tests/
```

## Adding a feature

```
src/db/oracle/ddl/02_<prefix>_orders.sql      table with the 6 audit columns
src/db/models/order.py                        class Order(AuditFields)
src/db/repository/order_repository.py         SQL constants + async functions
src/app/api/orders/schemas.py                 request/response models
src/app/api/orders/service.py                 rules, ownership, caching; raise AppError subclasses
src/app/api/orders/routes.py                  thin routes
src/app/api/router.py                         api_router.include_router(orders_router)
```

Conventions:
- **Routes are thin.** Services raise `NotFoundError`, `ServiceUnavailableError` and
  similar errors, and the global handler turns them into
  `{"detail", "code", "request_id"}`.
- **SQL uses bind variables only.** Reads filter on `ACTIVE_FILTER`. Deletes are soft
  (`SOFT_DELETE_SET`).
- **All database access goes through `core/lib/db.py`** (see *Database* below).
  Repositories never open connections or cursors and never catch DB errors.
- **Redis is a cache, never the source of truth.** Helpers degrade to a miss on
  failure. Build keys with `cache_key(...)` so they are namespaced by app and
  environment.
- **Every function uses one try/except/finally over its whole body**, with a
  metering line in `finally` (see *Error handling and metering* below).

## Constants

Code files contain **no hard-coded strings or numbers**. Every message, error code,
metering label, URL, path, header / field name, SQL statement, limit and every
setting's default lives in `src/core/artifacts/constants/default.py`, one class per
module (`DB`, `VAULT`, `AUTH`, `LLM`, `DOCINTELLIGENCE`, `APP`, `CONFIG`, ...):

```python
from src.core.artifacts.constants.default import DB

raise ServiceUnavailableError(DB.MSG_UNAVAILABLE.format(code=code))
```

- `MSG_*` / `ERR_*` / `LOG_*` are texts; `{placeholders}` are filled with `.format(...)`.
- `METER_*` are metering labels.
- `CONFIG.*` are setting DEFAULTS; the value used still comes from `.env` / the
  environment / OCI Vault.
- Keyword-shaped dicts (kwargs, JSON bodies) are written `dict(key=value)`, so they need
  no string keys.

For a new feature, add a class (e.g. `ORDERS`) with its SQL, messages and labels, and
import it. Only Python-required text stays inline: docstrings, `__all__`, `__slots__`,
`TypeVar` names and `if __name__ == "__main__"`.

## Database

Every query in the app runs through `src/core/lib/db.py`. It is the only module that
imports `oracledb`, so DB errors are caught in one place, the same way everywhere.
Its error codes, messages, metering labels and limits are in class `DB` of
`src/core/artifacts/constants/default.py` (see "Constants" below).

```python
from src.core.lib import db

rows   = await db.fetch_all(SQL, {"uid": uid}, name="orders.list")    # list[dict], lower-case keys
order  = await db.fetch_one_as(Order, SQL, {"id": 1})                  # Order | None
total  = await db.fetch_value("SELECT COUNT(*) FROM ...")
count  = await db.execute(UPDATE_SQL, binds)                           # commits
new_id = await db.insert_returning_id(INSERT_SQL, binds)               # ... RETURNING pk INTO :generated_id

async with db.transaction() as tx:                                     # one commit; rollback on any error
    order_id = await tx.insert_returning_id(INSERT_ORDER, binds)
    await tx.execute_many(INSERT_LINE, lines)
```

| Oracle code | API response |
|---|---|
| ORA-00001 (unique key), ORA-02291 / 02292 (foreign key) | 409 `ConflictError` |
| ORA-01400, ORA-12899, date / number format errors, ORA-02290 (check constraint) | 400 `BadRequestError` |
| Lost connection, DB down, pool timeout | 503 `ServiceUnavailableError` |
| Anything else (bad SQL, missing table) | 500, logged with full traceback |

- **Failures:** the failing SQL text is logged. Bind values are not, since they can
  hold personal data.
- **Metering:** each statement writes one line, e.g. `db.fetch_all[orders.list] took
  0.012s`. Pass `name=` to label it.
- **Binds:** write `:name`; `db.py` passes them to the driver.
- **Commits:** single-statement writes commit immediately. Use `transaction()` when
  several writes must succeed or fail together. On any error, including your own code
  raising inside the `async with`, everything is rolled back and the connection is
  returned to the pool.

## Error handling and metering

Every function that does real work has this shape. There is one `try` from the
first line of the body to the last, never several small ones:

```python
from src.core.utils.metering import Meter

async def create_order(user: dict, payload: OrderIn) -> Order:
    m = Meter("orders.create_order")
    try:
        ...                        # the whole function body
        return order
    except Exception as exc:
        m.error(exc)               # logs the error, marks the call failed
        raise                      # or: raise ServiceUnavailableError(...) from exc
    finally:
        m.done()                   # writes the metering line
```

- **Metering:** `m.done()` writes `orders.create_order took 0.042s` to
  `<APP_CODE>_METERING.log`. A failed call gets ` [FAILED: <ErrorType>]` appended.
  The line carries the request id, so you can match it to the application log.
- **Traceback logged once:** an exception passing up through several functions is
  logged with its traceback only where it was raised. Each outer function adds a
  one-line `failed` entry.
- **Expected errors:** `AppError` and `HTTPException` (404, 403, 503...) are
  logged as a warning without a traceback.
- **Handled failures:** when a function recovers on purpose (cache miss, fallback
  value), use `m.warn(exc)` and return the fallback instead of raising.
- **Loops that retry:** put the per-attempt `try` in a small helper of its own
  (see `_attempt` in `embeddings.py`). That keeps every function to one `try`.
- **Exempt:** pure one-line helpers (`cache_key`, `scoped_name`, `actor`,
  properties), private helpers that only run inside a wrapped function's `try`,
  the liveness probe `/health`, and the logging machinery itself. Logging from
  inside the logger would recurse.

## Attendance API (Platform + Time Management)

The backend for the Qlink frontend (this repo's root), implementing `docs/PLATFORM_TIME_API.md`: auth, companies, sub companies, users,
devices and allocations, company modules, activity log, dashboards, departments, shifts, holidays, employees,
attendance settings, attendance (daily / monthly / day detail), manual entries, leave marks, requests, leave
balances, reports (xlsx / pdf / csv) and the device gateway. The Accounts package (`ACCOUNTS_API.md`) is not built
yet; the `accounts.*` module switches are accepted and stored.

- **Sign in:** `POST /api/v1/auth/login` returns a JWT; send it as `Authorization: Bearer`. Roles are `SUPER_ADMIN`,
  `SUPER_ADMIN_VIEWER` (read-only), `ADMIN` (company) and `HR` (sub company). Set `JWT_SECRET`, and
  `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` to create the first Super Admin at startup. See R09.
- **Attendance is derived, not stored per day.** `app/api/attendance/engine.py` (pure functions, unit-tested in
  `tests/test_attendance_engine.py`) computes a day from raw punches, manual entries and leave days, so a changed
  shift, setting or holiday applies to past days immediately (spec D6).
- **Devices** call `/api/v1/device-gateway/heartbeat|punches` with `X-Device-Serial` and `X-Device-Secret`
  (the secret is returned once by `POST /devices`). Uploads are idempotent per device + employee + time.
  A device is shown `OFFLINE` after 5 minutes without a heartbeat (computed by the `ATT_DEVICE_V` view).
- **Data access:** entity models in `src/db/models/` double as the response shape and read from `ATT_<NAME>_V`
  views; writes go to the `ATT_<NAME>` tables through `src/core/lib/query.py`. After adding a model field run
  `uv run python rules/build_columns.py` (it regenerates the `COL` constants).
- **Local run:** `docker compose --profile local up -d redis`, then `uv run python main.py`.

## Authentication

JWT bearer tokens, argon2id password hashes, tenant scope read from the user row on every request, logout revoked
through Redis, failed sign-ins rate-limited per email + IP (`LOGIN_MAX_ATTEMPTS` / `LOGIN_WINDOW_SECONDS`).
Details and the checkable parts are in `rules/09-authentication.md`.

## Secrets and environments

| What | Local dev | DEV / QA / PROD |
|---|---|---|
| Single secret | `ORACLE_PASSWORD=` | `<APP_CODE>_<VAULT_ENV>_ORACLE_PASSWORD` in OCI Vault, or as an env var |
| Rotating keys | `LLM_API_KEYS=k1,k2` | `<APP_CODE>_<VAULT_ENV>_LLM_API_KEY_1`, `_2`, ... (base name set by `LLM_API_KEY_SECRET_NAME`) |

Set `VAULT_ENV` (DEV/QA/PROD) and `OCI_CONFIG_PATH` to turn on the vault. A process
only ever reads its own environment's names, so DEV, QA and PROD values can share
one vault. To make another setting vault-backed, add it to `CONFIG.SECRET_FIELDS` in
`src/core/artifacts/constants/default.py`. The startup log prints where each secret came from and
the name of every secret read from OCI Vault, never a value.

The vault is reached in its own region, taken from `OCI_VAULT_ID`
(`ocid1.vault.oc1.<region>...`), even when the OCI config's region is different.

## Cognitive services (LLM, embeddings, document intelligence)

### LLM -- `BaseLLM` (LangChain)

`BaseLLM` is the super class for all LLM work. It creates the LangChain client and
makes every call, so neither is repeated anywhere else. You can use it directly or
subclass it:

```python
from pydantic import BaseModel
from src.core.lib.cognitive.llm import BaseLLM, tool

class LeaveAssistant(BaseLLM):
    system_prompt = "You help employees with leave questions."   # class-level defaults
    temperature = 0

    async def answer(self, question: str) -> str:
        return (await self.ainvoke(question)).content

llm = LeaveAssistant()
reply  = llm.invoke("Hi")                                  # sync  -> AIMessage
reply  = await llm.ainvoke("Hi")                           # async -> AIMessage
for chunk in llm.stream("Tell me more"): ...              # sync  -> AIMessageChunk
async for chunk in llm.astream("Tell me more"): ...       # async -> AIMessageChunk

class LeaveRequest(BaseModel):
    """A leave request extracted from free text."""
    start_date: str
    days: int

parsed = await llm.with_structured_output(LeaveRequest).ainvoke("5 days from 3 March")  # -> LeaveRequest

@tool
async def get_leave_balance(employee_id: int) -> dict:
    """Current leave balance for an employee."""
    ...

with_tools = llm.bind_tools([get_leave_balance])           # copy; original unchanged
reply  = await with_tools.ainvoke("How much leave do I have?")   # reply.tool_calls
final  = await with_tools.arun_tools("How much leave do I have?") # runs tools until the final answer

chain = prompt | llm.as_runnable() | StrOutputParser()     # plugs into any LCEL chain
cheap = llm.with_params(model="gpt-4o-mini", max_tokens=200)
```

- **Input:** a string, `(role, content)` tuples, message dicts or objects, or a
  `PromptValue`. `system_prompt` is added unless the input already contains a
  system message.
- **Copies, not changes:** `bind_tools`, `with_structured_output` and `with_params`
  each return a configured copy, so the original instance is safe to share.
- **Providers:** `LLM_PROVIDER` selects the integration: `core42` (default),
  `openai` (OpenAI or any OpenAI-compatible endpoint), `anthropic` or `azure_openai`.
  Core42 serves Claude as an Anthropic Messages body at `<LLM_BASE_URL>/chat/completions`
  with a Bearer key, so for a `claude-*` `LLM_MODEL`, `core42` is `ChatAnthropic` with the
  URL and header rewritten (`llm/core42.py`). For any other model on Core42 (e.g.
  `gpt-4.1`), `core42` builds `ChatOpenAI` against the same base URL. `openai` does
  **not** work for Claude on Core42. To add a
  provider, add one branch in `llm/factory.py`.
- **Key rotation:** there is one model per API key, chained with LangChain
  `with_fallbacks`. A rate-limit, auth, quota or connection error falls through to the
  next key, and that key stays first for later calls. A 400 (bad request) is not
  retried on other keys.
- **Structured output:** uses tool calling by default
  (`LLM_STRUCTURED_OUTPUT_METHOD=function_calling`), which works on every provider and
  gateway.
- **Sync vs async:** in FastAPI routes, use the `a*` methods. The sync ones block the
  thread.

### Embeddings and document intelligence

```python
vectors = await embedder.aembed_documents(chunks)          # LangChain Embeddings
vector  = await embedder.aembed_query("leave policy")
result  = await docintelligence.analyze(pdf_bytes)                # prebuilt-layout -> markdown
result  = await docintelligence.analyze(url=..., model_id="prebuilt-invoice")
```

- **Embeddings:** `EmbeddingClient` is a LangChain `Embeddings`, so you can pass it
  straight to any LangChain vector store. Set `EMBEDDING_PROVIDER` to `openai`
  (OpenAI-compatible, including Core42) or `azure_openai`. It uses the same key
  rotation as the LLM. If no embedding keys are set and the base URL matches
  `LLM_BASE_URL`, it reuses the LLM keys.
- **Document Intelligence:** the Azure AI Document Intelligence REST API (submit,
  then poll). It returns `content` (markdown by default), `tables`,
  `key_value_pairs`, `documents` and `raw`.
- Every client is optional. If it isn't configured, its dependency returns a 503.
- **Switching a service off:** an app that doesn't need embeddings or document
  intelligence sets `EMBEDDING_ENABLED=false` / `DOCINTELLIGENCE_ENABLED=false`. No client is
  built (even if keys are set or the LLM keys would be reused), startup and
  `/health/ready` skip it, and the `Embedder` / `DocIntelligence` dependency returns a 503
  saying it is disabled. Set it back to `true` to turn it on; no code change.

### Token usage

Every LLM and embedding call records the token counts **the provider reports**:
input, output, total, cache read / write and reasoning tokens, the model actually
served and which API key slot answered (`#1`, `#2`, never the key).

- **Log:** one line per call in `<APP_CODE>_USAGE.log`, with the request id and user.
- **Table:** one row per call in `APP_TOKEN_USAGE`, written in batches by a background
  task (every 5 s or 200 rows) when `TOKEN_USAGE_PERSIST=true` and Oracle is configured.
  Created by `src/db/oracle/ddl/01_app_token_usage.sql`. The write never slows or
  fails a request; queued rows are flushed on shutdown.
- **Per feature:** label calls and read their totals:

```python
from src.core.lib.cognitive import track_usage

with track_usage(operation="leave.summarise") as used:
    reply = await llm.ainvoke(text)
    vectors = await embedder.aembed_documents(chunks)
used.input_tokens, used.output_tokens, used.total_tokens, used.calls
```

Covers `invoke`, `stream`, `batch`, structured output and the tool loop (one row per
model call). Embeddings give one row per provider request (`EMBEDDING_BATCH_SIZE`
texts, `ITEM_COUNT`). Set `TOKEN_USAGE_ENABLED=false` to turn tracking off.

```sql
-- Tokens per day, feature and model
SELECT CREATION_DATE::date AS DAY, OPERATION, MODEL,
       SUM(INPUT_TOKENS) AS INPUT_TOKENS, SUM(OUTPUT_TOKENS) AS OUTPUT_TOKENS, COUNT(*) AS CALLS
FROM APP_TOKEN_USAGE
GROUP BY CREATION_DATE::date, OPERATION, MODEL
ORDER BY DAY DESC, INPUT_TOKENS DESC;
```

## Logs

The log directory is `LOG_DIR` (default `logs/`). It holds
`<APP_CODE>_APPLICATION.log`, `<APP_CODE>_METERING.log` and `<APP_CODE>_USAGE.log`
(token usage). Files rotate daily or at
100 MB, are zipped, and are kept for `LOG_RETENTION`. Every line has this shape:

```
2026-11-16 10:07:00.123 | INFO | cor-8b11... | user@company.com | src.app...:fn:42 - message
```

Every response carries an `X-Request-ID`, so `grep <id>` finds that request's log
lines. An inbound `X-Request-ID` from a gateway or the frontend is kept as the id.

## Docker

```bash
docker compose --profile local up --build -d    # uses .env, plus local Redis
docker compose --profile dev   up --build -d    # uses .env.dev
docker compose --profile qa    up --build -d    # uses .env.qa
docker compose --profile prod  up --build -d    # uses .env.prod
```

The database is Oracle, so Compose runs none. Unzip the Autonomous Database wallet into `oracle-wallet/`
(gitignored; mounted read-only into the container), set the `ORACLE_*` variables, and create the tables once
with `uv run python -m src.db.oracle.apply_ddl`.

The host paths for the OCI config and logs come from `OCI_CONFIG_DIR` and `LOG_HOST_DIR`. The image runs as a non-root user and has a
`/health` HEALTHCHECK.

**Watch out:** Compose expands `$` inside env files. A password containing `$` is
silently corrupted in the container. Keep such secrets in the vault, or write them
as `$$` in a Compose-only env file. See the comment in `docker-compose.yml`.
