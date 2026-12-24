"""Loguru setup: console + application log file + metering log file.

Every line carries the current request id and user email (see
`core/utils/log_context`), so `grep cor-<id>` gives one request's whole story
and `grep user@company.com` gives one person's activity.

Records bound with `type="meter"` (see `core/utils/metering`) go to their own
`<APP_CODE>_METERING.log`, records bound with `type="usage"` (token usage, see
`core/lib/cognitive/usage`) to `<APP_CODE>_USAGE.log`; everything else goes to
`<APP_CODE>_APPLICATION.log`.
Both rotate daily OR at 100 MB (whichever first), are zipped on rotation and
deleted after `LOG_RETENTION`. Formats, file names and sizes: `LOGGING` in
`src/core/artifacts/constants/default.py`.
"""

import inspect
import logging
import sys
from datetime import date
from pathlib import Path
from typing import Any

from loguru import logger

from src.core.artifacts.constants.default import LOG_CONTEXT, LOGGING, METERING, USAGE
from src.core.config import get_settings
from src.core.utils.log_context import get_request_id, get_user_email
from src.core.utils.metering import Meter

_configured = False


def _patch_identity(record: dict) -> None:
    """Stamp request id + user email on every record.

    `setdefault` so an explicit `logger.bind(...)` still wins, and so records
    logged outside a request (startup, shutdown) get `-` instead of a KeyError.
    """
    extra = record[LOGGING.RECORD_EXTRA]
    extra.setdefault(LOG_CONTEXT.VAR_REQUEST_ID, get_request_id() or LOG_CONTEXT.UNSET)
    extra.setdefault(LOG_CONTEXT.VAR_USER_EMAIL, get_user_email() or LOG_CONTEXT.UNSET)


def _is_meter_record(record: dict) -> bool:
    return record[LOGGING.RECORD_EXTRA].get(METERING.LOG_TYPE_KEY) == METERING.LOG_TYPE


def _is_usage_record(record: dict) -> bool:
    return record[LOGGING.RECORD_EXTRA].get(METERING.LOG_TYPE_KEY) == USAGE.LOG_TYPE


def _is_application_record(record: dict) -> bool:
    return not _is_meter_record(record) and not _is_usage_record(record)


def _daily_or_oversized_rotator(max_bytes: int):
    """Rotate on the first record of a new day OR when the file would exceed
    `max_bytes`. Loguru's built-in `rotation` accepts only one criterion."""
    current_day: date | None = None

    def rotator(message: Any, file: Any) -> bool:
        nonlocal current_day
        record_day = message.record[LOGGING.RECORD_TIME].date()
        if current_day is None:
            current_day = record_day
        if record_day != current_day or file.tell() + len(message) > max_bytes:
            current_day = record_day
            return True
        return False

    return rotator


class _InterceptHandler(logging.Handler):
    """Route stdlib `logging` (uvicorn, httpx, oci...) into loguru, so every
    line lands in the same files with the same request id."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        # Walk out of the stdlib logging frames so the line shows the real caller.
        frame, depth = inspect.currentframe(), 0
        while frame and (depth == 0 or frame.f_code.co_filename == logging.__file__):
            frame, depth = frame.f_back, depth + 1
        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


def setup_logging() -> None:
    """Configure sinks. Idempotent -- safe to call from lifespan and tests.

    The patcher, filters, rotator and intercept handler below run for EVERY log
    record, so they deliberately have no try/except/metering of their own
    (logging from inside the logger would recurse)."""
    global _configured
    if _configured:
        return

    m = Meter(LOGGING.METER_SETUP)
    try:
        settings = get_settings()
        log_dir = Path(settings.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        prefix = settings.app_code.upper()

        logger.remove()
        logger.configure(patcher=_patch_identity)
        # diagnose=False on every sink: it prints variable values inside tracebacks, passwords included (R06).
        logger.add(sys.stderr, level=settings.log_level, format=LOGGING.CONSOLE_FORMAT, diagnose=False)

        common: dict[str, Any] = dict(
            format=LOGGING.FILE_FORMAT,
            retention=settings.log_retention,
            compression=LOGGING.COMPRESSION,
            enqueue=True,
            diagnose=False,
        )
        logger.add(
            log_dir / LOGGING.APPLICATION_LOG.format(prefix=prefix),
            level=settings.log_level,
            rotation=_daily_or_oversized_rotator(LOGGING.MAX_LOG_SIZE_BYTES),
            filter=_is_application_record,
            **common,
        )
        logger.add(
            log_dir / LOGGING.METERING_LOG.format(prefix=prefix),
            level=LOGGING.METERING_LEVEL,
            rotation=_daily_or_oversized_rotator(LOGGING.MAX_LOG_SIZE_BYTES),
            filter=_is_meter_record,
            **common,
        )
        logger.add(
            log_dir / LOGGING.USAGE_LOG.format(prefix=prefix),
            level=LOGGING.METERING_LEVEL,
            rotation=_daily_or_oversized_rotator(LOGGING.MAX_LOG_SIZE_BYTES),
            filter=_is_usage_record,
            **common,
        )

        logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)
        for name in LOGGING.UVICORN_LOGGERS:
            std_logger = logging.getLogger(name)
            std_logger.handlers = [_InterceptHandler()]
            std_logger.propagate = False
        # RequestContextMiddleware already logs one access line per request (with its id).
        logging.getLogger(LOGGING.UVICORN_ACCESS_LOGGER).disabled = True
        # Third-party chatter that would otherwise flood INFO.
        for name in LOGGING.QUIET_LOGGERS:
            logging.getLogger(name).setLevel(logging.WARNING)

        _configured = True
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
