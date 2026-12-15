"""Tenant scope, uniqueness and 404 rules shared by every feature service.

The scope always comes from the caller (the token's user row). Filters sent in the query
(`companyId`, `subCompanyId`) are ANDed on top, so they can only narrow the result.
An id outside the caller's scope is "not found", never "forbidden" (spec 2.3).
"""

from src.core.artifacts.constants.default import COL, ERRORS, ROLE, TENANCY
from src.core.exceptions import ConflictError, NotFoundError
from src.core.lib import query
from src.core.lib.query import Cond
from src.core.utils.metering import Meter
from src.db.models._base import Entity
from src.dependencies.auth import Caller


def scope_conds(
    caller: Caller,
    *,
    company_column: str = COL.COMPANY_ID,
    sub_company_column: str | None = COL.SUB_COMPANY_ID,
    company_id: str | None = None,
    sub_company_id: str | None = None,
) -> list[Cond | None]:
    """The caller's tenant filter plus optional narrowing.

    Platform roles: no restriction. ADMIN, ACCOUNTANT: their company. HR: their sub company (and company).
    Pass `sub_company_column=None` for company-level data (departments, settings).
    """
    conds: list[Cond | None] = []
    if caller.role in ROLE.COMPANY_WIDE:
        conds.append(query.eq(company_column, caller.company_id))
    elif caller.role == ROLE.HR:
        conds.append(query.eq(company_column, caller.company_id))
        if sub_company_column:
            conds.append(query.eq(sub_company_column, caller.sub_company_id))
    conds.append(query.eq_if(company_column, company_id))
    if sub_company_column:
        conds.append(query.eq_if(sub_company_column, sub_company_id))
    return conds


async def get_in_scope(
    model: type[Entity], entity_id: str, caller: Caller, label: str, *, conds: list[Cond | None] | None = None
):
    """The row with this id inside the caller's scope, else 404."""
    row = await query.fetch_one(
        model, [query.eq(COL.ID, entity_id), *(conds if conds is not None else scope_conds(caller))]
    )
    if row is None:
        raise NotFoundError(TENANCY.MSG_NOT_FOUND.format(label=label))
    return row


def not_found(label: str) -> NotFoundError:
    return NotFoundError(TENANCY.MSG_NOT_FOUND.format(label=label))


async def assert_unique(
    model: type[Entity],
    column: str,
    value: str,
    label: str,
    *,
    exclude_id: str | None = None,
    extra: list[Cond | None] | None = None,
    message: str | None = None,
) -> None:
    """409 DUPLICATE when another active row has the same value (case-insensitive, trimmed)."""
    m = Meter(TENANCY.METER_ASSERT_UNIQUE)
    try:
        conds: list[Cond | None] = [query.eq_ci(column, value.strip()), *(extra or [])]
        if exclude_id:
            conds.append(query.ne(COL.ID, exclude_id))
        if await query.exists(model, conds):
            raise ConflictError(
                message or TENANCY.MSG_DUPLICATE.format(label=label, value=value.strip()), code=ERRORS.CODE_DUPLICATE
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
