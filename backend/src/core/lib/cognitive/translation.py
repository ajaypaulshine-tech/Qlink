"""Google Cloud Translation Basic (v2) client (REST, API key, no SDK dependency).

    names = await translator.translate(["4MP Dome Camera"], source="en", target="ar")

Only the v2 `translate` endpoint is called, so only the general NMT model is
billed per character. The key is sent in the `X-goog-api-key` header.
URLs and field names: `TRANSLATION` in `src/core/artifacts/constants/default.py`.
"""

import httpx

from src.core.artifacts.constants.default import TRANSLATION
from src.core.exceptions import UpstreamError
from src.core.utils.metering import Meter

T = TRANSLATION


class TranslationClient:
    def __init__(self, *, api_key: str) -> None:
        self._http = httpx.AsyncClient(timeout=T.HTTP_TIMEOUT_SECONDS, headers={T.HEADER_API_KEY: api_key.strip()})

    async def translate(self, texts: list[str], *, source: str, target: str) -> list[str]:
        """One translation per text, in order. Sends at most MAX_SEGMENTS texts per request."""
        m = Meter(T.METER_TRANSLATE)
        try:
            out: list[str] = []
            for start in range(0, len(texts), T.MAX_SEGMENTS):
                body = {
                    T.FIELD_Q: texts[start : start + T.MAX_SEGMENTS],
                    T.FIELD_SOURCE: source,
                    T.FIELD_TARGET: target,
                    T.FIELD_FORMAT: T.FORMAT_TEXT,
                }
                response = await self._http.post(T.URL, json=body)
                if response.status_code >= T.HTTP_ERROR_MIN:
                    raise UpstreamError(
                        T.ERR_UPSTREAM.format(status=response.status_code, message=response.text[: T.ERROR_TEXT_LIMIT])
                    )
                rows = response.json()[T.KEY_DATA][T.KEY_TRANSLATIONS]
                out.extend(row[T.KEY_TRANSLATED_TEXT] for row in rows)
            return out
        except httpx.HTTPError as exc:
            # httpx's message can quote the request headers, which hold the key: log and raise without it.
            err = UpstreamError(T.ERR_UNREACHABLE.format(error=type(exc).__name__))
            m.error(err)
            raise err from None
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()

    async def aclose(self) -> None:
        await self._http.aclose()
