# R10 — Every DB call goes through `db.py`

`src/core/lib/db.py` is the **only** code that talks to Oracle. It owns:

- the pool, connections and transactions
- execution of every statement
- metering of every query
- logging of failed SQL
- database errors (by ORA code) as API errors:

| Code | API error |
|---|---|
| ORA-00001 unique, ORA-02291 / 02292 foreign key | 409 |
| ORA-01400 not null, ORA-12899 too long, ORA-01722 bad format ... | 400 |
| lost connection, pool timeout, deadlock | 503 |

## SQL

`FETCH FIRST n ROWS ONLY`, not `LIMIT`; quote `"NUMBER"` / `"DATE"`; booleans `= 1`; `''` is `NULL`.

## Repository

```python
# src/db/repository/order_repository.py
from src.core.artifacts.constants.default import ORDERS
from src.core.lib import db
from src.db.models.order import Order


async def get_order(order_id: int) -> Order | None:
    return await db.fetch_one_as(Order, ORDERS.SQL_GET, dict(order_id=order_id), name=ORDERS.METER_GET)
```

Functions: `fetch_all`, `fetch_one`, `fetch_value`, `fetch_all_as`, `fetch_one_as`,
`execute`, `insert_returning_id`, `execute_many`. Several writes that must succeed
or fail together use one transaction (`execute_many` is already one):

```python
async with db.transaction() as tx:
    order_id = await tx.insert_returning_id(ORDERS.SQL_INSERT, binds, name=ORDERS.METER_CREATE)
    await tx.execute_many(ORDERS.SQL_INSERT_LINE, lines, name=ORDERS.METER_CREATE_LINES)
```

## Rules

- **Only `db.py` imports `oracledb`.** No other code opens connections, or calls `commit` / `rollback`.
- **SQL lives in `default.py`** in the table's constants class (R02), with upper-case keywords and named `SQL_*`.
- **No retry.** Connecting is bounded by `DB.CONNECT_TIMEOUT_SECONDS`; an unreachable DB fails at once with 503. None.
- **Bind variables only** (`:order_id`; `db.py` passes them to the driver). Never put a value into SQL with f-strings, `.format()` or `+`. Dynamic identifiers (sort column) are chosen from a fixed `Literal` / dict in code, never taken from user input.
- **Always pass `name=<TABLE>.METER_*`**, so the metering line says which query ran.
- **Repositories never catch DB errors.** `db.py` already logs them and turns them into 409 / 400 / 503.
- **Reads filter on `AUDIT.ACTIVE_FILTER`.** Deletes are soft (`AUDIT.SOFT_DELETE_SET`). Updates set `AUDIT.UPDATE_AUDIT_SET`. Inserts set `CREATED_BY` / `LAST_UPDATED_BY` from `actor(user)`.
- **Inserts that need the new id** end with `RETURNING <pk> INTO :generated_id` and run through `insert_returning_id`.
- **Rows come back** as dicts keyed by lower-case column name. Model fields are the snake_case column names, so `fetch_*_as(Model, ...)` validates directly.
- **Every table or column the SQL uses** must exist in a DDL script (R11).

**Checked by:** `rules/check_rules.py` (R10: `oracledb` imported outside `db.py`; R11: SQL that uses a table no DDL script creates).
