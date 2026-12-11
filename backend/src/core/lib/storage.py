"""Uploaded files on local disk (logos). Files get a random name and are served read-only under `/uploads`.

url = await storage.save_logo(owner_id, data, ext)   # "/uploads/logos/cmp-1-ab12.png"
await storage.delete_file(url)                       # no error if it is already gone
"""

import asyncio
from pathlib import Path
from uuid import uuid4

from src.core.artifacts.constants.default import BRANDING, TEXT
from src.core.config import get_settings
from src.core.utils.metering import Meter


def upload_root() -> Path:
    """The folder uploads live in, created on demand. Trivial helper, no Meter needed."""
    root = Path(get_settings().upload_dir)
    (root / BRANDING.LOGO_DIR).mkdir(parents=True, exist_ok=True)
    return root


async def save_logo(owner_id: str, data: bytes, ext: str) -> str:
    """Writes the logo and returns its public URL path."""
    m = Meter(BRANDING.METER_STORE)
    try:
        token = uuid4().hex[: BRANDING.TOKEN_LENGTH]
        name = BRANDING.NAME_FORMAT.format(owner=owner_id, token=token, ext=ext)
        await asyncio.to_thread((upload_root() / BRANDING.LOGO_DIR / name).write_bytes, data)
        return BRANDING.URL_FORMAT.format(prefix=BRANDING.URL_PREFIX, dir=BRANDING.LOGO_DIR, name=name)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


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
