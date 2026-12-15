"""Leave balances per employee and calendar year (spec 7.2). Quotas come from the company's attendance settings (D8)."""

import datetime as dt

from src.app.api.attendance_settings import service as attendance_settings
from src.app.api.attendance_settings.schemas import SettingsBody
from src.app.api.common import modules, tenancy
from src.app.api.leave_balances.schemas import Balance, EmployeeBalance
from src.app.api.requests import leave as leaves
from src.core.artifacts.constants.default import ATT, COL, LEAVES, MODULES, REQ, STATE
from src.core.lib import query
from src.core.utils.metering import Meter
from src.db.models.attendance import Employee, Request
from src.dependencies.auth import Caller


async def list_balances(
    caller: Caller, year: int, sub_company_id: str | None, search: str | None
) -> list[EmployeeBalance]:
    m = Meter(REQ.METER_BALANCES)
    try:
        await modules.assert_feature(caller, MODULES.TIME_LEAVES)
        employees = await query.fetch_all(
            Employee,
            [
                *tenancy.scope_conds(caller, sub_company_id=sub_company_id),
                query.eq(COL.STATUS, STATE.ACTIVE),
                query.search((COL.FULL_NAME, COL.EMPLOYEE_CODE), search),
            ],
            order_by=[(COL.EMPLOYEE_CODE, False)],
        )
        first, last = dt.date(year, ATT.MONTH_MIN, 1), dt.date(year, ATT.MONTH_MAX, ATT.LAST_DAY_OF_YEAR)
        requests = await query.fetch_all(
            Request,
            [
                query.in_(COL.EMPLOYEE_ID, [e.id for e in employees]),
                query.eq(COL.TYPE, REQ.LEAVE),
                query.in_(COL.STATUS, (REQ.PENDING, REQ.APPROVED)),
                query.lte(COL.DATE, last),
                query.gte(COL.LAST_DATE, first),
            ],
        )
        by_employee: dict[str, list[Request]] = {}
        for row in requests:
            by_employee.setdefault(row.employee_id, []).append(row)
        holiday_cache: dict[str, set[dt.date]] = {}
        settings_cache: dict[str, SettingsBody] = {}
        result: list[EmployeeBalance] = []
        for employee in employees:
            if employee.company_id not in settings_cache:
                settings_cache[employee.company_id] = await attendance_settings.load(employee.company_id)
            policy = settings_cache[employee.company_id]
            balances = {t: Balance(total=policy.quota(t)) for t in LEAVES.TYPES}
            for row in by_employee.get(employee.id, []):
                end = row.end_date or row.date
                if employee.sub_company_id not in holiday_cache:
                    holiday_cache[employee.sub_company_id] = await leaves.holidays_between(
                        employee.sub_company_id,
                        first - dt.timedelta(days=LEAVES.MAX_SPAN_DAYS),
                        last + dt.timedelta(days=LEAVES.MAX_SPAN_DAYS),
                    )
                days = leaves.working_days(employee, row.date, end, holiday_cache[employee.sub_company_id])
                charged = leaves.charged_by_year(days).get(year, 0)
                if row.leave_type in balances:
                    if row.status == REQ.APPROVED:
                        balances[row.leave_type].used += charged
                    else:
                        balances[row.leave_type].pending += charged
            result.append(
                EmployeeBalance(
                    employee_id=employee.id,
                    employee_code=employee.employee_code,
                    employee_name=employee.full_name,
                    department=employee.department,
                    sub_company_id=employee.sub_company_id,
                    sub_company_name=employee.sub_company_name,
                    year=year,
                    balances=balances,
                )
            )
        return result
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
