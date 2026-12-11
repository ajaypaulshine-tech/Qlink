"""Application errors and the handlers that turn them into JSON responses.

Raise these from services/repositories instead of hand-building
`HTTPException`s in every route (messages come from
`src/core/artifacts/constants/default.py`):

    raise NotFoundError(ORDERS.MSG_NOT_FOUND)
    raise ServiceUnavailableError(ORDERS.MSG_STORE_UNAVAILABLE)

Every error body has the same shape and carries the request id, so a user can
quote it and it matches the server log:

    {"message": "...", "detail": "...", "code": "NOT_FOUND", "fields": {...}, "request_id": "cor-..."}

`message` is what the AttendanceIQ frontend shows (same text as `detail`); `fields` is
optional per-field detail. A subclass fixes its `code`; one raise may override it.
"""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from loguru import logger

from src.core.artifacts.constants.default import ERRORS, METERING, TEXT
from src.core.utils.log_context import get_request_id


class AppError(Exception):
    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = ERRORS.CODE_BAD_REQUEST

    def __init__(
        self, detail: str | None = None, *, code: str | None = None, fields: dict[str, str] | None = None
    ) -> None:
        if code is not None:
            self.code = code
        self.fields = fields
        self.detail = detail or self.code.replace(TEXT.UNDERSCORE, TEXT.SPACE).capitalize()
        super().__init__(self.detail)


class BadRequestError(AppError):
    """The caller sent data that cannot be stored (missing required value, too long...)."""


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = ERRORS.CODE_NOT_FOUND


class ForbiddenError(AppError):
    status_code = status.HTTP_403_FORBIDDEN
    code = ERRORS.CODE_FORBIDDEN


class ConflictError(AppError):
    status_code = status.HTTP_409_CONFLICT
    code = ERRORS.CODE_CONFLICT


class UnauthorizedError(AppError):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = ERRORS.CODE_UNAUTHORIZED


class TooManyRequestsError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = ERRORS.CODE_TOO_MANY_REQUESTS


class ReadOnlyAccountError(ForbiddenError):
    """A read-only account tried to change something."""

    code = ERRORS.CODE_READ_ONLY_ACCOUNT


class FeatureDisabledError(ForbiddenError):
    """The company's subscription does not include this module or feature."""

    code = ERRORS.CODE_FEATURE_DISABLED


class ServiceUnavailableError(AppError):
    """A dependency (PostgreSQL, Redis, an external API) is down -- not the caller's fault."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = ERRORS.CODE_SERVICE_UNAVAILABLE


class UpstreamError(AppError):
    """An external API answered, but with an error."""

    status_code = status.HTTP_502_BAD_GATEWAY
    code = ERRORS.CODE_UPSTREAM_ERROR


def _body(detail: str, code: str, fields: dict[str, str] | None = None) -> dict[str, object]:
    body: dict[str, object] = dict(message=detail, detail=detail, code=code, request_id=get_request_id())
    if fields:
        body[ERRORS.FIELD_FIELDS] = fields
    return body


def register_exception_handlers(app: FastAPI) -> None:
    # Imported here: core/utils/metering imports this module.
    from src.core.utils.metering import Meter

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        m = Meter(ERRORS.METER_APP_ERROR_HANDLER)
        try:
            return JSONResponse(status_code=exc.status_code, content=_body(exc.detail, exc.code, exc.fields))
        except Exception as handler_exc:
            m.error(handler_exc)
            raise
        finally:
            m.done()

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        """422 -> 400 with the contract's `message` and per-field `fields`."""
        m = Meter(ERRORS.METER_VALIDATION_HANDLER)
        try:
            fields: dict[str, str] = {}
            for error in exc.errors():
                path = ERRORS.FIELD_PATH_SEPARATOR.join(
                    str(part) for part in error[ERRORS.ERR_LOC] if part not in ERRORS.ERR_LOC_SKIP
                )
                fields.setdefault(path or ERRORS.FIELD_BODY, str(error[ERRORS.ERR_MSG]))
            first_field, first_message = next(iter(fields.items()))
            message = ERRORS.MSG_VALIDATION.format(field=first_field, message=first_message)
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST, content=_body(message, ERRORS.CODE_BAD_REQUEST, fields)
            )
        except Exception as handler_exc:
            m.error(handler_exc)
            raise
        finally:
            m.done()

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        m = Meter(ERRORS.METER_UNHANDLED_ERROR_HANDLER)
        try:
            # Usually already logged (with traceback) by the failing function's own try/except.
            if not getattr(exc, METERING.ALREADY_LOGGED_ATTR, False):
                logger.opt(exception=exc).error(
                    ERRORS.LOG_UNHANDLED.format(method=request.method, path=request.url.path, exc=exc)
                )
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content=_body(ERRORS.MSG_INTERNAL_ERROR, ERRORS.CODE_INTERNAL_ERROR),
            )
        except Exception as handler_exc:
            m.error(handler_exc)
            raise
        finally:
            m.done()
