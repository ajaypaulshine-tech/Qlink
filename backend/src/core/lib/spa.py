"""Serves the built React app. Any address that is not a file gets index.html, so its router can handle it."""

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
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            # R07: technical - keep unknown API and asset addresses as 404 instead of serving the page
            wanted = scope[SPA.SCOPE_PATH].lstrip(SPA.SLASH)
            if exc.status_code != SPA.NOT_FOUND or wanted.startswith((self._api, SPA.ASSETS)):
                m.warn(exc)
                raise
            return await super().get_response(SPA.INDEX, scope)
        except Exception as exc:
            m.error(exc)
            raise
        finally:
            m.done()
