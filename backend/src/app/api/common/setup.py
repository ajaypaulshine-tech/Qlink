"""Helpers shared by the setup features: which company a company-level call is about, and the sub company in scope."""

from src.app.api.common import tenancy
from src.core.artifacts.constants.default import COL, ROLE, SETUP, STATE
from src.core.exceptions import BadRequestError
from src.core.lib import query
from src.core.utils.metering import Meter
from src.db.models.company import Company, SubCompany
from src.dependencies.auth import Caller


async def company_for(caller: Caller, company_id: str | None) -> str:
    """The company a company-level call acts on: the caller's own, or (platform roles) the one passed in."""
    m = Meter(SETUP.METER_ASSERT_COMPANY)
    try:
        target = caller.company_id if caller.role in (ROLE.ADMIN, ROLE.HR) else company_id
        if not target:
            raise BadRequestError(SETUP.MSG_SELECT_COMPANY)
        if await query.fetch_one(Company, [query.eq(COL.ID, target)]) is None:
            raise tenancy.not_found(SETUP.LABEL_COMPANY)
        return target
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def sub_company_in_scope(caller: Caller, sub_company_id: str | None, *, active: bool = True) -> SubCompany:
    """The sub company a write acts on. HR: only their own. Admin: inside their company. Else 404."""
    m = Meter(SETUP.METER_ASSERT_COMPANY)
    try:
        if not sub_company_id:
            raise BadRequestError(SETUP.MSG_SELECT_SUB_COMPANY)
        conds = [query.eq(COL.ID, sub_company_id)]
        if caller.role == ROLE.ADMIN:
            conds.append(query.eq(COL.COMPANY_ID, caller.company_id))
        elif caller.role == ROLE.HR:
            conds.append(query.eq(COL.ID, caller.sub_company_id))
        row = await query.fetch_one(SubCompany, conds)
        if row is None:
            raise tenancy.not_found(SETUP.LABEL_SUB_COMPANY)
        if active and row.status != STATE.ACTIVE:
            raise BadRequestError(SETUP.MSG_SELECT_SUB_COMPANY)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
