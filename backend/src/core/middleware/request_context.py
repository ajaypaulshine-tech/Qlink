"""Gives every request an id and puts it on every log line it produces.

A pure ASGI middleware rather than `BaseHTTPMiddleware` on purpose: the latter
runs the app in a separate task, which breaks `contextvars` propagation and
adds a hop. This one wraps the whole request INCLUDING streamed (SSE) bodies.

An inbound `X-Request-ID` (from a gateway or the frontend) is honoured if it
is short and safe; otherwise a fresh `cor-<uuid>` is minted. The id is echoed
back on the response so a user can quote it from the browser's network tab.
It also logs one access line per request with status and duration, and one
metering line `http <METHOD> <path>` (health probes excluded from both).
"""

import time
from typing import Any

from loguru import logger

from src.core.artifacts.constants.default import REQUEST_CONTEXT as RC
from src.core.artifacts.constants.default import TEXT
from src.core.utils.ids import new_correlation_id
from src.core.utils.log_context import set_request_id, set_user_email
from src.core.utils.metering import Meter

_ALLOWED = set(RC.ALLOWED_ID_CHARS)


def _clean_inbound(raw: bytes) -> str | None:
    """A safe request id from the inbound header (it lands in log files, so no
    newlines or separators), or None to mint a fresh one."""
    try:
        text = raw.decode(TEXT.ASCII, errors=RC.ID_DECODE_ERRORS).strip()
    except UnicodeDecodeError:
        return None
    if not text or len(text) > RC.MAX_INBOUND_ID_LEN or not set(text) <= _ALLOWED:
        return None
    return text


class RequestContextMiddleware:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope[RC.SCOPE_TYPE] != RC.SCOPE_TYPE_HTTP:
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        method = scope.get(RC.SCOPE_METHOD)
        path = scope.get(RC.SCOPE_PATH, TEXT.EMPTY)
        m = Meter(RC.METER_LABEL.format(method=method, path=path))
        status_code = RC.DEFAULT_STATUS
        try:
            inbound = dict(scope.get(RC.SCOPE_HEADERS) or {}).get(RC.REQUEST_ID_HEADER)
            request_id = (_clean_inbound(inbound) if inbound else None) or new_correlation_id()
            set_request_id(request_id)
            set_user_email(None)

            async def send_with_id(message: dict[str, Any]) -> None:
                nonlocal status_code
                if message[RC.MESSAGE_TYPE] == RC.MESSAGE_RESPONSE_START:
                    status_code = message[RC.MESSAGE_STATUS]
                    headers = list(message.get(RC.MESSAGE_HEADERS) or [])
                    headers.append((RC.REQUEST_ID_HEADER, request_id.encode(TEXT.ASCII)))
                    message = {**message, RC.MESSAGE_HEADERS: headers}
                await send(message)

            await self.app(scope, receive, send_with_id)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            if path not in RC.QUIET_PATHS:
                elapsed = time.perf_counter() - start
                logger.info(RC.ACCESS_LOG.format(method=method, path=path, status=status_code, elapsed=elapsed))
                m.done()
