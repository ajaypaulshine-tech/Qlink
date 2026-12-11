# R12 — Queries are built from Pydantic models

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
