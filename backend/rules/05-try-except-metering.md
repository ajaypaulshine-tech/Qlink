# R05 — try / except / metering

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

## Rules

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

## Exempt

- Trivial helpers with no I/O that run only inside a caller's `try`, such as pure formatting and property getters. Say so in a comment when it isn't obvious.
- `/health` liveness, which returns a constant.
- Repository functions: they are one-line calls into `db.py`, and `db.py`'s `_run()` meters every statement. Pass `name=<TABLE>.METER_*` so the metering line names the query.

**Checked by:** `rules/check_rules.py` (R05: every route has a `try/finally` calling `Meter.done()`). Reviewers check the rest.
