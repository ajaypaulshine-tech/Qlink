"""Files on local disk under `/uploads`. Logos used to be written here; they are now kept in the
database, and the old files are deleted when a logo changes.

await storage.delete_file(url)   # no error if it is already gone
"""

import asyncio
from pathlib import Path

from src.core.artifacts.constants.default import BRANDING, TEXT
from src.core.config import get_settings
from src.core.utils.metering import Meter


def upload_root() -> Path:
    """The folder uploads live in, created on demand. Trivial helper, no Meter needed."""
    root = Path(get_settings().upload_dir)
    (root / BRANDING.LOGO_DIR).mkdir(parents=True, exist_ok=True)
    return root


async def delete_file(url: str | None) -> None:
    """Removes a stored file by its URL path. A missing file or a foreign path is ignored."""
    m = Meter(BRANDING.METER_DELETE_FILE)
    try:
        prefix = BRANDING.URL_PREFIX + TEXT.SLASH
        if not url or not url.startswith(prefix):
            return
        root = upload_root().resolve()
        path = (root / url[len(prefix) :]).resolve()
        if root in path.parents:
            await asyncio.to_thread(path.unlink, True)
    except Exception as exc:
        m.warn(exc)
    finally:
        m.done()
