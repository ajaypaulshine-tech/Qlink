"""`with Logger(user) as log:` -- binds a user identity onto log lines.

For code with no HTTP request behind it (a background job handed a user
context), where the request middleware has not set the email. Error logging
and metering are done by the function's own try/except (`core/utils/metering`);
this only logs an exception that nothing has logged yet.
"""

from types import TracebackType
from typing import Any

from loguru import logger as _logger

from src.core.artifacts.constants.default import LOG_CONTEXT, LOGGER, METERING, USER_CONTEXT


class Logger:
    def __init__(self, user_context: dict[str, Any] | None = None) -> None:
        context = user_context or {}
        self.log = _logger.bind(
            user_id=context.get(USER_CONTEXT.USER_ID, LOG_CONTEXT.UNSET),
            user_email=context.get(USER_CONTEXT.EMAIL, LOG_CONTEXT.UNSET),
        )

    def __enter__(self) -> Any:
        return self.log

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool:
        from fastapi import HTTPException

        from src.core.exceptions import AppError

        if (
            exc is not None
            and not isinstance(exc, HTTPException | AppError)
            and not getattr(exc, METERING.ALREADY_LOGGED_ATTR, False)
        ):
            self.log.opt(exception=(exc_type, exc, tb)).error(LOGGER.MSG_UNHANDLED.format(exc=exc))
            setattr(exc, METERING.ALREADY_LOGGED_ATTR, True)
        return False
