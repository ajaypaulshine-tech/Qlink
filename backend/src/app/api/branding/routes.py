"""Logo of the signed-in tenant (Configuration > Company > Branding)."""

from fastapi import APIRouter, Depends, UploadFile

from src.app.api.branding import service
from src.app.api.branding.schemas import Branding
from src.core.artifacts.constants.default import BRANDING, ROLE
from src.core.utils.metering import Meter
from src.dependencies.auth import CurrentUser, require_roles

router = APIRouter(prefix=BRANDING.PREFIX, tags=[BRANDING.TAG])

_TENANT = Depends(require_roles(ROLE.ADMIN, ROLE.HR))
#: Accountants see their company's logo too but cannot change it.
_READERS = Depends(require_roles(ROLE.ADMIN, ROLE.HR, ROLE.ACCOUNTANT))


@router.get(BRANDING.PATH, dependencies=[_READERS])
async def get_branding(caller: CurrentUser) -> Branding:
    m = Meter(BRANDING.METER_GET)
    try:
        return await service.get_branding(caller)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.put(BRANDING.LOGO_PATH, dependencies=[_TENANT])
async def upload_logo(file: UploadFile, caller: CurrentUser) -> Branding:
    m = Meter(BRANDING.METER_UPLOAD)
    try:
        # Read one byte past the limit so an oversized file is refused without loading all of it.
        data = await file.read(BRANDING.MAX_BYTES + 1)
        return await service.upload_logo(caller, data)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(BRANDING.LOGO_PATH, dependencies=[_TENANT])
async def remove_logo(caller: CurrentUser) -> Branding:
    m = Meter(BRANDING.METER_REMOVE)
    try:
        return await service.remove_logo(caller)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
