"""Serves the built React app. Any address that is not a file gets index.html, so its router can handle it.

`assets/*` (hashed names) are cached for a year; everything else, index.html above all, is re-checked on
every load, so a deploy is picked up at once instead of an old page asking for chunks that no longer exist.
"""

from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from src.core.artifacts.constants.default import SPA
from src.core.utils.metering import Meter


class SpaFiles(StaticFiles):
    def __init__(self, directory: str, api_prefix: str) -> None:
        super().__init__(directory=directory, html=True)
        self._api = api_prefix.strip(SPA.SLASH) + SPA.SLASH

    async def get_response(self, path: str, scope: Scope) -> Response:
        m = Meter(SPA.METER_SERVE)
        wanted = scope[SPA.SCOPE_PATH].lstrip(SPA.SLASH)
        try:
            return _with_cache(await super().get_response(path, scope), wanted)
        except HTTPException as exc:
            # R07: technical - keep unknown API and asset addresses as 404 instead of serving the page
            if exc.status_code != SPA.NOT_FOUND or wanted.startswith((self._api, SPA.ASSETS)):
                m.warn(exc)
                raise
            return _with_cache(await super().get_response(SPA.INDEX, scope), wanted)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()


def _with_cache(response: Response, wanted: str) -> Response:
    """Sets Cache-Control. Pure, runs inside get_response's try."""
    # R07: technical - hashed build assets get the long cache, everything else is re-checked
    immutable = wanted.startswith(SPA.ASSETS)
    response.headers[SPA.HEADER_CACHE_CONTROL] = SPA.CACHE_ASSETS if immutable else SPA.CACHE_PAGE
    return response
