"""Error logging + metering for the ONE standard function shape.

Every function that does real work wraps its whole body in a single
try / except / finally:

    from src.core.utils.metering import Meter

    async def create_order(...):
        m = Meter(ORDERS.METER_CREATE)          # label from src/core/artifacts/constants/default.py
        try:
            ...                                  # the whole body
        except Exception as exc:
            m.error(exc)                         # logs it (traceback once), marks the call failed
            raise
        finally:
            m.done()                             # one line in <APP_CODE>_METERING.log

    # `m.warn(exc)` instead of `m.error(exc)` when the failure is handled on
    # purpose (cache miss, fallback value) -- one warning line, no traceback.

Metering line:   orders.create_order took 0.042s
                 orders.create_order took 1.310s [FAILED: ServiceUnavailableError]

An exception travelling up through several wrapped functions is logged with
its traceback only by the innermost one; the outer ones add a one-line
"failed" entry, so the log shows the path without repeating the traceback.
`AppError` / `HTTPException` are expected control flow (404, 403, 503...):
they are logged as a warning without a traceback.
"""

import time

from loguru import logger
from starlette.exceptions import HTTPException

from src.core.artifacts.constants.default import METERING
from src.core.exceptions import AppError


def _mark_logged(exc: BaseException) -> None:
    try:
        setattr(exc, METERING.ALREADY_LOGGED_ATTR, True)
    except AttributeError:  # exception types with __slots__
        pass


class Meter:
    __slots__ = ("label", "_start", "_error")

    def __init__(self, label: str) -> None:
        self.label = label
        self._start = time.perf_counter()
        self._error: str | None = None

    def error(self, exc: BaseException) -> None:
        """Log an exception that is about to be re-raised (or turned into an HTTP error)."""
        self._error = type(exc).__name__
        log = logger.opt(depth=1)
        if isinstance(exc, AppError | HTTPException):
            log.warning(METERING.MSG_EXPECTED.format(label=self.label, error=self._error, exc=exc))
        elif not isinstance(exc, Exception):  # cancellation, generator close
            log.warning(METERING.MSG_INTERRUPTED.format(label=self.label, error=self._error))
        elif getattr(exc, METERING.ALREADY_LOGGED_ATTR, False):
            log.error(METERING.MSG_FAILED.format(label=self.label, error=self._error, exc=exc))
        else:
            logger.opt(depth=1, exception=exc).error(
                METERING.MSG_FAILED.format(label=self.label, error=self._error, exc=exc)
            )
            _mark_logged(exc)

    def warn(self, exc: BaseException) -> None:
        """Log a failure the function handles itself (degrades instead of raising)."""
        self._error = type(exc).__name__
        logger.opt(depth=1).warning(METERING.MSG_HANDLED.format(label=self.label, error=self._error, exc=exc))

    def done(self) -> None:
        """Write the metering line. Call it in `finally`."""
        elapsed = time.perf_counter() - self._start
        suffix = METERING.FAILED_SUFFIX.format(error=self._error) if self._error else METERING.NO_SUFFIX
        logger.opt(depth=1).bind(**{METERING.LOG_TYPE_KEY: METERING.LOG_TYPE}).info(
            METERING.LINE.format(label=self.label, elapsed=elapsed, suffix=suffix)
        )
