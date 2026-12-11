"""Per-request identity that every log line carries: request id and user email.

Held in `contextvars` so plain `logger.info(...)` calls anywhere pick them up
with nothing passed around. `asyncio.create_task` copies the context, so
background work spawned mid-request keeps the request's id; concurrent
requests never see each other's values.

The request id is set by `core/middleware/request_context` on the first byte;
the email is set (`set_user_email`) by whatever authenticates the caller, if anything does.
Records logged outside a request show `LOG_CONTEXT.UNSET` (a dash).
"""

from contextvars import ContextVar

from src.core.artifacts.constants.default import LOG_CONTEXT

_request_id: ContextVar[str] = ContextVar(LOG_CONTEXT.VAR_REQUEST_ID, default=LOG_CONTEXT.UNSET)
_user_email: ContextVar[str] = ContextVar(LOG_CONTEXT.VAR_USER_EMAIL, default=LOG_CONTEXT.UNSET)


def set_request_id(request_id: str) -> None:
    _request_id.set(request_id)


def set_user_email(email: str | None) -> None:
    _user_email.set(email or LOG_CONTEXT.UNSET)


def get_request_id() -> str:
    return _request_id.get()


def get_user_email() -> str:
    return _user_email.get()
