"""The signed-in tenant's logo: an Admin manages their company's, HR their sub company's (R09: from the token)."""

from src.app.api.branding.schemas import Branding
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACTION, BRANDING, COL, MODULE_NAME, ROLE
from src.core.exceptions import BadRequestError, ForbiddenError
from src.core.lib import db, query, storage
from src.core.utils.metering import Meter
from src.db.models.company import Company, SubCompany
from src.dependencies.auth import Caller


def detect_extension(data: bytes) -> str:
    """The file extension for PNG or JPEG bytes; 400 for anything else."""
    # R07: technical - file format detection by magic number; the result only picks the stored file extension
    if data.startswith(BRANDING.PNG_SIGNATURE):
        return BRANDING.EXT_PNG
    if data.startswith(BRANDING.JPEG_SIGNATURE):
        return BRANDING.EXT_JPEG
    raise BadRequestError(BRANDING.MSG_TYPE)


async def _tenant_row(caller: Caller) -> Company | SubCompany:
    """The caller's company (Admin, Accountant) or sub company (HR)."""
    m = Meter(BRANDING.METER_ROW)
    try:
        if caller.role in ROLE.COMPANY_WIDE:
            row = await query.fetch_one(Company, [query.eq(COL.ID, caller.company_id)])
        elif caller.role == ROLE.HR:
            row = await query.fetch_one(SubCompany, [query.eq(COL.ID, caller.sub_company_id)])
        else:
            row = None
        if row is None:
            raise ForbiddenError(BRANDING.MSG_NO_TENANT)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_branding(caller: Caller) -> Branding:
    m = Meter(BRANDING.METER_GET)
    try:
        row = await _tenant_row(caller)
        return Branding(name=row.name, logo_url=row.logo_url)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _set_logo(caller: Caller, row: Company | SubCompany, url: str | None, detail: str) -> Branding:
    """Stores `url` on the tenant row and records the change in one transaction."""
    model = type(row)
    module = MODULE_NAME.COMPANIES if model is Company else MODULE_NAME.SUB_COMPANIES
    async with db.transaction() as tx:
        await query.update(model, {COL.LOGO_URL: url}, [query.eq(COL.ID, row.id)], actor=caller.actor, tx=tx)
        await activity.record(
            caller, action=ACTION.UPDATED, module=module, target=BRANDING.TARGET.format(name=row.name),
            target_id=row.id, details=detail, company_id=caller.company_id, tx=tx,
        )  # fmt: skip
    return Branding(name=row.name, logo_url=url)


async def upload_logo(caller: Caller, data: bytes) -> Branding:
    m = Meter(BRANDING.METER_UPLOAD)
    try:
        if not data:
            raise BadRequestError(BRANDING.MSG_EMPTY)
        if len(data) > BRANDING.MAX_BYTES:
            raise BadRequestError(BRANDING.MSG_TOO_BIG)
        extension = detect_extension(data)
        row = await _tenant_row(caller)
        url = await storage.save_logo(row.id, data, extension)
        saved = await _set_logo(caller, row, url, BRANDING.DETAIL_UPLOADED)
        await storage.delete_file(row.logo_url)
        return saved
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def remove_logo(caller: Caller) -> Branding:
    m = Meter(BRANDING.METER_REMOVE)
    try:
        row = await _tenant_row(caller)
        result = await _set_logo(caller, row, None, BRANDING.DETAIL_REMOVED)
        await storage.delete_file(row.logo_url)
        return result
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
