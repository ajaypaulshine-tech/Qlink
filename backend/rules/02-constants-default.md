# R02 — Constants in `default.py`

Code files contain **no hard-coded strings or numbers**. Everything lives in
`src/core/artifacts/constants/default.py` and is imported from there. This covers:

- messages and error texts
- log lines and metering labels
- SQL
- URLs, route paths, tags
- header, cookie and JSON field names
- limits, retries and timeouts
- setting defaults

## How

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

## Naming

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

## Allowed inline

- Docstrings and comments.
- `__all__` and `__slots__` entries, `TypeVar("T")` names, and `if __name__ == "__main__"`.
- `None`, `True`, `False`, `0`, `1`, `-1` (indexes and counters), and `...` in type hints.
- Dicts shaped like keywords, written as `dict(key=value)` rather than `{"key": value}`, for kwargs and JSON bodies.

**Checked by:** `rules/check_rules.py` (R02).
