"""Core42 serves Claude through the Anthropic Messages API, with two differences:

- the endpoint is `<LLM_BASE_URL>/chat/completions` (e.g. https://api.core42.ai/v1/chat/completions),
  not `/v1/messages`;
- the key goes in `Authorization: Bearer <key>`, not `x-api-key`.

The request body is plain Anthropic, so `Core42ChatAnthropic` IS LangChain's
`ChatAnthropic` (tools, structured output, streaming, usage all unchanged).
It only swaps the HTTP clients for ones whose request hook rewrites the URL
and auth header. `LLM_PROVIDER=core42` selects it (see `factory.py`). URLs and
header names: `CORE42` in `src/core/artifacts/constants/default.py`.
"""

from functools import cached_property
from typing import Any
from urllib.parse import urlsplit

import anthropic

# The anthropic SDK (2.x) is built on `httpx2`; its client must be an httpx2 client.
import httpx2 as httpx
from langchain_anthropic import ChatAnthropic
from pydantic import Field

from src.core.artifacts.constants.default import CORE42, TEXT


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return CORE42.ORIGIN.format(scheme=parts.scheme, netloc=parts.netloc)


class Core42ChatAnthropic(ChatAnthropic):
    #: Full URL the Messages request is POSTed to.
    messages_url: str = Field(default=CORE42.DEFAULT_MESSAGES_URL)

    def _rewrite(self, request: httpx.Request) -> None:
        if request.url.path.endswith(CORE42.MESSAGES_PATH_SUFFIX):
            request.url = httpx.URL(self.messages_url).copy_merge_params(request.url.params)
        key = request.headers.pop(CORE42.HEADER_API_KEY, None)
        if key:
            request.headers[CORE42.HEADER_AUTHORIZATION] = CORE42.BEARER.format(key=key)

    async def _arewrite(self, request: httpx.Request) -> None:
        self._rewrite(request)

    def _http_kwargs(self) -> dict[str, Any]:
        params = self._client_params
        return dict(
            base_url=params[CORE42.PARAM_BASE_URL],
            timeout=params.get(CORE42.PARAM_TIMEOUT) or anthropic.DEFAULT_TIMEOUT,
            follow_redirects=True,
        )

    @cached_property
    def _client(self) -> anthropic.Client:
        http = httpx.Client(event_hooks=dict(request=[self._rewrite]), **self._http_kwargs())
        return anthropic.Client(**self._client_params, http_client=http)

    @cached_property
    def _async_client(self) -> anthropic.AsyncClient:
        http = httpx.AsyncClient(event_hooks=dict(request=[self._arewrite]), **self._http_kwargs())
        return anthropic.AsyncClient(**self._client_params, http_client=http)


def core42_kwargs(base_url: str | None) -> dict[str, Any]:
    """ChatAnthropic `base_url` (origin only -- the SDK adds /v1/messages, which the
    hook replaces) and the real Core42 messages URL."""
    base = (base_url or CORE42.DEFAULT_BASE_URL).rstrip(TEXT.SLASH)
    return dict(base_url=_origin(base), messages_url=base + CORE42.CHAT_PATH)
