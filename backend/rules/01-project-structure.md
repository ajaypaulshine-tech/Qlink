# R01 — Project structure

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

## Layers

`routes.py` → `service.py` → `repository` → `core/lib/db.py`

- A layer calls only the layer below it. A route never calls a repository or `db` directly. A repository never calls a service.
- **Routes** contain no business logic. They call one service function and return its result.
- **Services** hold the rules. They raise `NotFoundError`, `ForbiddenError`, `ConflictError` and the other `AppError` subclasses from `src/core/exceptions.py`. Never build an `HTTPException` in a service.
- **Repositories** hold no rules. Each one is a set of thin `async` functions over one table.

## Adding a feature (in this order)

1. Write the DDL script `src/db/postgres/ddl/NN_<prefix>_<table>.sql` and register it (R11).
2. Add `src/db/models/<table>.py`, with `class Order(AuditFields)`.
3. Add a constants class to `default.py` holding the SQL, messages and meter labels (R02).
4. Write `src/db/repository/<table>_repository.py` (R10).
5. Write `src/app/api/<feature>/schemas.py`, `service.py` and `routes.py` (R05).
6. Include the router in `src/app/api/router.py`.
7. Add tests in `tests/test_<feature>.py`.

## General

- Python 3.12 and `async` throughout. Use the `a*` methods of libraries (`ainvoke`, `aembed_documents`) inside routes.
- Type-hint every function signature. Return Pydantic models or `dict(...)`, not tuples.
- Manage dependencies with `uv add <pkg>` only. Never use `pip install`, and never edit `uv.lock` by hand.
- Only `core/lib/redis.py` imports `redis`. Redis is a cache and never the source of truth.
- Never commit `.env`, `oci-config/` or `*.pem`. `.gitignore` already covers them; don't weaken it.
