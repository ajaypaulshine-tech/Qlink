"""The signed-in tenant's logo: an Admin manages their company's, HR their sub company's (R09: from the token).

The logo is stored in the database as a data URL, so a server restart cannot lose it.
"""

import base64

from src.app.api.branding.schemas import Branding
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACTION, BRANDING, COL, MODULE_NAME, ROLE
from src.core.exceptions import BadRequestError, ForbiddenError
from src.core.lib import db, query, storage
from src.core.utils.metering import Meter
from src.db.models.company import CompanyLogo, SubCompanyLogo
from src.dependencies.auth import Caller


def detect_mime(data: bytes) -> str:
    """The media type of PNG or JPEG bytes; 400 for anything else."""
    # R07: technical - file format detection by magic number; the result only labels the stored data URL
    if data.startswith(BRANDING.PNG_SIGNATURE):
        return BRANDING.MIME_PNG
    if data.startswith(BRANDING.JPEG_SIGNATURE):
        return BRANDING.MIME_JPEG
    raise BadRequestError(BRANDING.MSG_TYPE)


async def _tenant_row(caller: Caller) -> CompanyLogo | SubCompanyLogo:
    """The caller's company (Admin, Accountant) or sub company (HR)."""
    m = Meter(BRANDING.METER_ROW)
    try:
        if caller.role in ROLE.COMPANY_WIDE:
            row = await query.fetch_one(CompanyLogo, [query.eq(COL.ID, caller.company_id)])
        elif caller.role == ROLE.HR:
            row = await query.fetch_one(SubCompanyLogo, [query.eq(COL.ID, caller.sub_company_id)])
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


async def _company_logo(row: CompanyLogo | SubCompanyLogo) -> str | None:
    """The company's logo: the row's own for a company, its parent's for a sub company."""
    m = Meter(BRANDING.METER_COMPANY_LOGO)
    try:
        if isinstance(row, CompanyLogo):
            return row.logo
        company = await query.fetch_one(CompanyLogo, [query.eq(COL.ID, row.company_id)])
        return company.logo if company else None
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_branding(caller: Caller) -> Branding:
    m = Meter(BRANDING.METER_GET)
    try:
        row = await _tenant_row(caller)
        return Branding(name=row.name, logo_url=row.logo, company_logo_url=await _company_logo(row))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _set_logo(caller: Caller, row: CompanyLogo | SubCompanyLogo, logo: str | None, detail: str) -> Branding:
    """Stores `logo` on the tenant row and records the change in one transaction."""
    model = type(row)
    module = MODULE_NAME.COMPANIES if model is CompanyLogo else MODULE_NAME.SUB_COMPANIES
    async with db.transaction() as tx:
        # LOGO_URL is cleared: it pointed to a file on the server's disk, which a restart deletes.
        values = {COL.LOGO: logo, COL.LOGO_URL: None}
        await query.update(model, values, [query.eq(COL.ID, row.id)], actor=caller.actor, tx=tx)
        await activity.record(
            caller, action=ACTION.UPDATED, module=module, target=BRANDING.TARGET.format(name=row.name),
            target_id=row.id, details=detail, company_id=caller.company_id, tx=tx,
        )  # fmt: skip
    await storage.delete_file(row.logo_url)
    saved = row.model_copy(update={COL.LOGO: logo})
    return Branding(name=row.name, logo_url=logo, company_logo_url=await _company_logo(saved))


async def upload_logo(caller: Caller, data: bytes) -> Branding:
    m = Meter(BRANDING.METER_UPLOAD)
    try:
        if not data:
            raise BadRequestError(BRANDING.MSG_EMPTY)
        if len(data) > BRANDING.MAX_BYTES:
            raise BadRequestError(BRANDING.MSG_TOO_BIG)
        logo = BRANDING.DATA_URL_FORMAT.format(mime=detect_mime(data), data=base64.b64encode(data).decode())
        return await _set_logo(caller, await _tenant_row(caller), logo, BRANDING.DETAIL_UPLOADED)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def remove_logo(caller: Caller) -> Branding:
    m = Meter(BRANDING.METER_REMOVE)
    try:
        return await _set_logo(caller, await _tenant_row(caller), None, BRANDING.DETAIL_REMOVED)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
