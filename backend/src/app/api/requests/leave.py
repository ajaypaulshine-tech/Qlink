"""Leave arithmetic: which days of a range count, and which calendar year they are charged to (spec 7.1, 7.2)."""

import datetime as dt

from src.core.artifacts.constants.default import COL, REQ, STATE, WEEKDAY
from src.core.lib import query
from src.core.utils.metering import Meter
from src.db.models.attendance import Employee, Holiday


def working_days(employee: Employee, start: dt.date, end: dt.date, holidays: set[dt.date]) -> list[dt.date]:
    """Days in [start, end] that are not the employee's weekly off and not an active holiday. Pure, no I/O."""
    days: list[dt.date] = []
    day = start
    while day <= end:
        if WEEKDAY.ORDERED[day.weekday()] not in employee.weekly_off and day not in holidays:
            days.append(day)
        day += dt.timedelta(days=1)
    return days


async def holidays_between(sub_company_id: str, start: dt.date, end: dt.date) -> set[dt.date]:
    """Active holiday dates of a sub company in the range."""
    m = Meter(REQ.METER_WORKING_DAYS)
    try:
        rows = await query.fetch_all(
            Holiday,
            [
                query.eq(COL.SUB_COMPANY_ID, sub_company_id),
                query.eq(COL.STATUS, STATE.ACTIVE),
                query.gte(COL.DATE, start),
                query.lte(COL.DATE, end),
            ],
        )
        return {row.date for row in rows}
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def charged_by_year(days: list[dt.date]) -> dict[int, int]:
    """Leave across New Year is charged to each calendar year separately. Pure, no I/O."""
    result: dict[int, int] = {}
    for day in days:
        result[day.year] = result.get(day.year, 0) + 1
    return result
