"""Requests: regularization, missing punch and leave (spec 7.1).

Approving applies the request in the same transaction: a correction becomes a manual entry, leave becomes leave days.
"""

import datetime as dt

from src.app.api.attendance import service as attendance
from src.app.api.attendance.manual import clean_pairs
from src.app.api.attendance.schemas import ManualIn, ManualPair
from src.app.api.attendance_settings import service as attendance_settings
from src.app.api.common import activity, modules, tenancy
from src.app.api.requests import leave as leaves
from src.app.api.requests.schemas import CancelIn, RequestIn, RequestListParams, ReviewIn
from src.core.artifacts.constants.default import (
    ACTION,
    ATT,
    COL,
    IDS,
    LEAVES,
    MODULE_NAME,
    REQ,
    ROLE,
    TEXT,
)
from src.core.exceptions import BadRequestError, ConflictError, ForbiddenError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models._base import Page
from src.db.models.attendance import Employee, LeaveDay, ManualEntry, Request
from src.db.models.company import SubCompany
from src.dependencies.auth import Caller

_RESERVING = (REQ.PENDING, REQ.APPROVED)


def _target(request_type: str, employee: Employee, day: dt.date) -> str:
    return REQ.ACTIVITY_TARGET.format(
        type=REQ.TYPE_LABELS[request_type], name=employee.full_name, code=employee.employee_code, day=day.isoformat()
    )


async def _allowed_types(caller: Caller) -> list[str]:
    """Request types whose feature is on for the caller's company (spec 2.4)."""
    if caller.is_platform:
        return list(REQ.TYPES)
    config = await modules.load_config(caller.company_id or TEXT.EMPTY)
    return [t for t in REQ.TYPES if modules.is_on(config, REQ.FEATURE_OF[t])]


async def list_requests(caller: Caller, params: RequestListParams) -> Page[Request]:
    m = Meter(REQ.METER_LIST)
    try:
        allowed = await _allowed_types(caller)
        conds = [
            *tenancy.scope_conds(caller, sub_company_id=params.sub_company_id),
            query.in_(COL.TYPE, allowed),
            query.eq_if(COL.TYPE, params.type),
            query.eq_if(COL.STATUS, params.status),
            query.eq_if(COL.EMPLOYEE_ID, params.employee_id),
            query.lte_if(COL.DATE, params.date),
            query.gte_if(COL.LAST_DATE, params.date),
            query.search(REQ.SEARCH_COLUMNS, params.search),
        ]
        return await query.fetch_page(
            Request,
            conds,
            sort_by=params.sort_by,
            sort_dir=params.sort_dir,
            default_sort=REQ.SORT_NEWEST,
            default_desc=True,
            page=params.page,
            page_size=params.page_size,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_request(caller: Caller, request_id: str) -> Request:
    m = Meter(REQ.METER_GET)
    try:
        row = await tenancy.get_in_scope(Request, request_id, caller, REQ.LABEL)
        if row.type not in await _allowed_types(caller):
            raise tenancy.not_found(REQ.LABEL)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _validate_correction(employee: Employee, body: RequestIn, today: dt.date) -> list[dict[str, str]]:
    m = Meter(REQ.METER_VALIDATE_CORRECTION)
    try:
        if body.date > today:
            raise BadRequestError(REQ.MSG_FUTURE)
        if not body.punches:
            raise BadRequestError(REQ.MSG_NEED_PUNCH)
        pairs = clean_pairs(ManualIn(punches=body.punches, reason=body.reason))
        pending = await query.exists(
            Request,
            [
                query.eq(COL.EMPLOYEE_ID, employee.id),
                query.eq(COL.TYPE, body.type),
                query.eq(COL.DATE, body.date),
                query.eq(COL.STATUS, REQ.PENDING),
            ],
        )
        if pending:
            raise ConflictError(REQ.MSG_PENDING_EXISTS)
        if body.type == REQ.MISSING_PUNCH:
            records = await attendance.build_range([employee], body.date, body.date)
            if not records or records[0].status != ATT.INCOMPLETE:
                raise ConflictError(REQ.MSG_NO_MISSING_PUNCH)
        return pairs
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _validate_leave(employee: Employee, body: RequestIn, end: dt.date) -> list[dt.date]:
    """Working days the leave covers, after every leave rule has passed."""
    m = Meter(REQ.METER_VALIDATE_LEAVE)
    try:
        if body.leave_type not in LEAVES.TYPES:
            raise BadRequestError(REQ.MSG_LEAVE_TYPE)
        if end < body.date:
            raise BadRequestError(REQ.MSG_END_BEFORE_START)
        if (end - body.date).days + 1 > LEAVES.MAX_SPAN_DAYS:
            raise BadRequestError(REQ.MSG_TOO_LONG)
        holidays = await leaves.holidays_between(employee.sub_company_id, body.date, end)
        days = leaves.working_days(employee, body.date, end, holidays)
        if not days:
            raise BadRequestError(REQ.MSG_NO_WORKING_DAYS)
        overlap = await query.exists(
            Request,
            [
                query.eq(COL.EMPLOYEE_ID, employee.id),
                query.eq(COL.TYPE, REQ.LEAVE),
                query.in_(COL.STATUS, _RESERVING),
                query.lte(COL.DATE, end),
                query.gte(COL.LAST_DATE, body.date),
            ],
        )
        if overlap:
            raise ConflictError(REQ.MSG_OVERLAP)
        data = await attendance.load_inputs([employee], body.date, end)
        worked = [d for d in days if (employee.id, d) in data.punches or (employee.id, d) in data.manual]
        if worked:
            dates = REQ.DATES_SEPARATOR.join(d.isoformat() for d in worked)
            raise ConflictError(REQ.MSG_WORKED.format(dates=dates))
        if body.leave_type != LEAVES.UNPAID:
            await _check_balance(employee, body.leave_type, days)
        return days
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def used_and_pending(employee_id: str, leave_type: str, year: int) -> tuple[int, int]:
    """Days of this leave type already approved and still pending in a calendar year."""
    m = Meter(REQ.METER_CHARGED)
    try:
        first, last = dt.date(year, ATT.MONTH_MIN, 1), dt.date(year, ATT.MONTH_MAX, ATT.LAST_DAY_OF_YEAR)
        rows = await query.fetch_all(
            Request,
            [
                query.eq(COL.EMPLOYEE_ID, employee_id),
                query.eq(COL.TYPE, REQ.LEAVE),
                query.eq(COL.LEAVE_TYPE, leave_type),
                query.in_(COL.STATUS, _RESERVING),
                query.lte(COL.DATE, last),
                query.gte(COL.LAST_DATE, first),
            ],
        )
        used = pending = 0
        for row in rows:
            employee = await query.fetch_one(Employee, [query.eq(COL.ID, row.employee_id)])
            if employee is None:
                continue
            end = row.end_date or row.date
            days = leaves.working_days(
                employee, row.date, end, await leaves.holidays_between(employee.sub_company_id, row.date, end)
            )
            charged = leaves.charged_by_year(days).get(year, 0)
            if row.status == REQ.APPROVED:
                used += charged
            else:
                pending += charged
        return used, pending
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _check_balance(employee: Employee, leave_type: str, days: list[dt.date]) -> None:
    quota = (await attendance_settings.load(employee.company_id)).quota(leave_type)
    if quota is None:
        return
    for year, wanted in leaves.charged_by_year(days).items():
        used, pending = await used_and_pending(employee.id, leave_type, year)
        left = quota - used - pending
        if wanted > left:
            raise ConflictError(REQ.MSG_BALANCE.format(left=max(left, 0), leave_type=leave_type.lower(), year=year))


async def create_request(caller: Caller, body: RequestIn) -> Request:
    m = Meter(REQ.METER_CREATE)
    try:
        if body.type not in REQ.TYPES:
            raise BadRequestError(REQ.MSG_BAD_TYPE)
        await modules.assert_feature(caller, REQ.FEATURE_OF[body.type])
        if len(body.reason.strip()) < ATT.REASON_MIN_LENGTH:
            raise BadRequestError(REQ.MSG_REASON_SHORT)
        employee = await tenancy.get_in_scope(Employee, body.employee_id, caller, REQ.LABEL_EMPLOYEE)
        if body.date < employee.joining_date:
            raise BadRequestError(ATT.MSG_BEFORE_JOINING)
        sub = await query.fetch_one(SubCompany, [query.eq(COL.ID, employee.sub_company_id)])
        today = attendance.today_of(sub)
        pairs: list[dict[str, str]] | None = None
        days: list[dt.date] = []
        end = body.end_date or body.date
        if body.type in REQ.CORRECTIONS:
            pairs = await _validate_correction(employee, body, today)
        else:
            days = await _validate_leave(employee, body, end)
        auto = caller.role == ROLE.ADMIN
        request_id = new_id(IDS.REQUEST_PREFIX)
        values = dict(
            id=request_id,
            type=body.type,
            status=REQ.APPROVED if auto else REQ.PENDING,
            employee_id=employee.id,
            company_id=employee.company_id,
            sub_company_id=employee.sub_company_id,
            request_date=body.date,
            end_date=end if body.type == REQ.LEAVE else None,
            punches=pairs,
            leave_type=body.leave_type if body.type == REQ.LEAVE else None,
            leave_days=len(days) if body.type == REQ.LEAVE else None,
            reason=body.reason.strip(),
            requested_by=caller.name,
            requested_by_id=caller.user_id,
            requested_by_role=caller.role,
        )
        if auto:
            values.update(reviewed_by=caller.name, review_comment=REQ.COMMENT_AUTO, reviewed_at=dt.datetime.now(dt.UTC))
        async with db.transaction() as tx:
            await query.insert(Request, values, actor=caller.actor, tx=tx)
            if auto:
                await _apply(caller, employee, request_id, body.type, body.date, days, pairs, body, tx)
            await activity.record(
                caller,
                action=ACTION.APPROVED if auto else ACTION.CREATED,
                module=MODULE_NAME.REQUESTS,
                target=_target(body.type, employee, body.date),
                target_id=request_id,
                details=_details(body, days),
                company_id=employee.company_id,
                tx=tx,
            )
        return await get_request(caller, request_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _details(body: RequestIn, days: list[dt.date]) -> str:
    """Activity-log details. Pure, no I/O."""
    if body.type == REQ.LEAVE:
        return REQ.ACTIVITY_DETAILS_LEAVE.format(leave_type=body.leave_type, days=len(days))
    return body.reason.strip()


async def _apply(
    caller: Caller,
    employee: Employee,
    request_id: str,
    request_type: str,
    day: dt.date,
    days: list[dt.date],
    pairs: list[dict[str, str]] | None,
    body: RequestIn,
    tx: query.Runner,
) -> None:
    """Make an approved request real (same transaction as the approval)."""
    m = Meter(REQ.METER_APPLY)
    try:
        reviewer = caller.name
        if request_type == REQ.LEAVE:
            data = await attendance.load_inputs([employee], days[0], days[-1])
            for leave_day in days:
                if (employee.id, leave_day) in data.punches or (employee.id, leave_day) in data.manual:
                    continue  # worked that day: leave does not cover it
                await query.soft_delete(
                    LeaveDay,
                    [query.eq(COL.EMPLOYEE_ID, employee.id), query.eq(COL.LEAVE_DATE, leave_day)],
                    actor=caller.actor,
                    tx=tx,
                )
                await query.insert(
                    LeaveDay,
                    dict(
                        id=new_id(IDS.LEAVE_DAY_PREFIX),
                        employee_id=employee.id,
                        leave_date=leave_day,
                        leave_type=body.leave_type,
                        source=ATT.LEAVE_REQUEST,
                        request_id=request_id,
                        reason=body.reason.strip(),
                        marked_by=reviewer,
                    ),
                    actor=caller.actor,
                    tx=tx,
                )
            return
        reason = REQ.REASON_APPROVED.format(type=REQ.TYPE_LABELS[request_type], reason=body.reason.strip())
        existing = await query.fetch_one(
            ManualEntry, [query.eq(COL.EMPLOYEE_ID, employee.id), query.eq(COL.ENTRY_DATE, day)], tx=tx
        )
        if existing is None:
            await query.insert(
                ManualEntry,
                dict(
                    id=new_id(IDS.MANUAL_PREFIX),
                    employee_id=employee.id,
                    entry_date=day,
                    punches=pairs,
                    reason=reason,
                    source=request_type,
                    entered_by=reviewer,
                    request_id=request_id,
                ),
                actor=caller.actor,
                tx=tx,
            )
        else:
            await query.update(
                ManualEntry,
                {
                    COL.PUNCHES: pairs,
                    COL.REASON: reason,
                    COL.SOURCE: request_type,
                    COL.ENTERED_BY: reviewer,
                    COL.REQUEST_ID: request_id,
                },
                [query.eq(COL.ID, existing.id)],
                actor=caller.actor,
                tx=tx,
            )
        await query.soft_delete(
            LeaveDay,
            [
                query.eq(COL.EMPLOYEE_ID, employee.id),
                query.eq(COL.LEAVE_DATE, day),
                query.eq(COL.SOURCE, ATT.LEAVE_DIRECT),
            ],
            actor=caller.actor,
            tx=tx,
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _as_body(row: Request) -> RequestIn:
    """A stored request back in the shape `_apply` reads. Pure, no I/O."""
    pairs = [
        ManualPair(punch_in=p.get(ATT.KEY_PUNCH_IN, TEXT.EMPTY), punch_out=p.get(ATT.KEY_PUNCH_OUT, TEXT.EMPTY))
        for p in (row.punches or [])
    ]
    return RequestIn(
        type=row.type,
        employee_id=row.employee_id,
        date=row.date,
        end_date=row.end_date,
        punches=pairs or None,
        leave_type=row.leave_type,
        reason=row.reason,
    )


async def review_request(caller: Caller, request_id: str, body: ReviewIn) -> Request:
    m = Meter(REQ.METER_REVIEW)
    try:
        if caller.role != ROLE.ADMIN:
            raise ForbiddenError(REQ.MSG_ONLY_ADMIN_REVIEWS)
        row = await get_request(caller, request_id)
        await modules.assert_feature(caller, REQ.FEATURE_OF[row.type])
        if row.status != REQ.PENDING:
            raise ConflictError(REQ.MSG_ALREADY.format(status=row.status))
        comment = body.comment.strip()
        if body.decision == REQ.REJECTED and len(comment) < REQ.COMMENT_MIN_LENGTH:
            raise BadRequestError(REQ.MSG_COMMENT_REQUIRED)
        employee = await tenancy.get_in_scope(Employee, row.employee_id, caller, REQ.LABEL_EMPLOYEE)
        async with db.transaction() as tx:
            if body.decision == REQ.APPROVED:
                as_body = _as_body(row)
                days: list[dt.date] = []
                if row.type == REQ.LEAVE:
                    holidays = await leaves.holidays_between(
                        employee.sub_company_id, row.date, row.end_date or row.date
                    )
                    days = leaves.working_days(employee, row.date, row.end_date or row.date, holidays)
                await _apply(caller, employee, row.id, row.type, row.date, days, row.punches, as_body, tx)
            await query.update(
                Request,
                {
                    COL.STATUS: body.decision,
                    COL.REVIEWED_BY: caller.name,
                    COL.REVIEW_COMMENT: comment or None,
                    COL.REVIEWED_AT: dt.datetime.now(dt.UTC),
                },
                [query.eq(COL.ID, request_id)],
                actor=caller.actor,
                tx=tx,
            )
            await activity.record(
                caller,
                action=ACTION.APPROVED if body.decision == REQ.APPROVED else ACTION.REJECTED,
                module=MODULE_NAME.REQUESTS,
                target=_target(row.type, employee, row.date),
                target_id=request_id,
                details=comment or None,
                company_id=row.company_id,
                tx=tx,
            )
        return await get_request(caller, request_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_request(caller: Caller, request_id: str, body: CancelIn) -> Request:
    m = Meter(REQ.METER_CANCEL)
    try:
        row = await get_request(caller, request_id)
        await modules.assert_feature(caller, REQ.FEATURE_OF[row.type])
        revoking = caller.role == ROLE.ADMIN and row.status == REQ.APPROVED and row.type == REQ.LEAVE
        if row.status != REQ.PENDING and not revoking:
            raise ConflictError(REQ.MSG_ONLY_PENDING)
        if caller.role == ROLE.HR and row.requested_by_id != caller.user_id:
            raise ForbiddenError(REQ.MSG_OWN_ONLY)
        employee = await tenancy.get_in_scope(Employee, row.employee_id, caller, REQ.LABEL_EMPLOYEE)
        comment = REQ.COMMENT_REVOKED if revoking else (body.comment or None)
        async with db.transaction() as tx:
            if revoking:
                await query.soft_delete(LeaveDay, [query.eq(COL.REQUEST_ID, row.id)], actor=caller.actor, tx=tx)
            await query.update(
                Request,
                {
                    COL.STATUS: REQ.CANCELLED,
                    COL.REVIEW_COMMENT: comment,
                    COL.REVIEWED_BY: caller.name,
                    COL.REVIEWED_AT: dt.datetime.now(dt.UTC),
                }
                if revoking
                else {COL.STATUS: REQ.CANCELLED},
                [query.eq(COL.ID, request_id)],
                actor=caller.actor,
                tx=tx,
            )
            await activity.record(
                caller,
                action=ACTION.CANCELLED,
                module=MODULE_NAME.REQUESTS,
                target=_target(row.type, employee, row.date),
                target_id=request_id,
                details=comment,
                company_id=row.company_id,
                tx=tx,
            )
        return await get_request(caller, request_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
