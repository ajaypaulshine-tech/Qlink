# R06 — Logging

```python
from loguru import logger

logger.info(ORDERS.LOG_APPROVED.format(order_id=order_id))
```

## Rules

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
