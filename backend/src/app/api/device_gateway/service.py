"""Device gateway (spec 8): authenticate a device, record heartbeats, ingest punches idempotently.

IN / OUT: a device flag that is reliable is stored as sent; otherwise punches alternate IN, OUT within the attendance
day (D10). Taps within a minute of an existing one count once. Punches from an unallocated device or one allocated to
an inactive sub company are stored but not applied to attendance (8.1).
"""

import datetime as dt
from zoneinfo import ZoneInfo

from src.app.api.attendance import engine
from src.app.api.attendance.service import shift_rules
from src.app.api.device_gateway.schemas import Heartbeat, HeartbeatIn, PunchBatch, PunchBatchResult
from src.core.artifacts.constants.default import ATT, COL, GATEWAY, IDS, STATE
from src.core.exceptions import UnauthorizedError
from src.core.lib import db, query
from src.core.lib.security import verify_device_secret
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.attendance import Employee, Shift
from src.db.models.company import SubCompany
from src.db.models.device import PunchRow


async def authenticate(serial: str | None, secret: str | None) -> dict:
    """The device row for a serial number + secret, else 401 (the same answer for unknown and wrong)."""
    m = Meter(GATEWAY.METER_AUTH)
    try:
        if not serial or not secret:
            raise UnauthorizedError(GATEWAY.MSG_BAD_DEVICE)
        row = await db.fetch_one(GATEWAY.SQL_GET_SECRET, dict(serial=serial), name=GATEWAY.METER_AUTH)
        if row is None or not verify_device_secret(secret, row[COL.SECRET_HASH]):
            raise UnauthorizedError(GATEWAY.MSG_BAD_DEVICE)
        return row
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def heartbeat(device: dict, body: HeartbeatIn) -> Heartbeat:
    m = Meter(GATEWAY.METER_HEARTBEAT)
    try:
        await db.execute(
            GATEWAY.SQL_HEARTBEAT,
            dict(id=device[COL.ID], ip=body.ip_address, firmware=body.firmware_version, actor=GATEWAY.ACTOR),
            name=GATEWAY.METER_HEARTBEAT,
        )
        return Heartbeat(status=GATEWAY.STATUS_OK, server_time=dt.datetime.now(dt.UTC))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _store(device: dict, employee: Employee | None, applied: bool, item) -> str | None:
    """Insert one punch. Returns its id, or None when it already existed (idempotent resend)."""
    m = Meter(GATEWAY.METER_STORE)
    try:
        binds = dict(
            id=new_id(IDS.PUNCH_PREFIX),
            device_id=device[COL.ID],
            company_id=device[COL.COMPANY_ID],
            sub_company_id=device[COL.SUB_COMPANY_ID],
            employee_code=item.employee_code.strip(),
            employee_id=employee.id if employee else None,
            punch_time=item.punch_time.replace(tzinfo=None),
            punch_type=item.direction,
            verify_mode=item.verify_mode,
            applied=applied,
            direction_fixed=item.direction is not None,
            actor=GATEWAY.ACTOR,
        )
        stored = await db.insert_unless_duplicate(GATEWAY.SQL_INSERT_PUNCH, binds, name=GATEWAY.METER_STORE)
        return binds[COL.ID] if stored else None
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _near_duplicate(device: dict, code: str, moment: dt.datetime, applied: bool) -> bool:
    """True when the same employee already has a punch of the same kind within a minute of `moment` (counts once).

    Employee codes repeat across companies (devices number users 1, 2, 3...), so only punches from the device's own
    sub company count; an unallocated device only matches its own punches."""
    window = dt.timedelta(minutes=ATT.DUPLICATE_TAP_MINUTES)
    sub_company_id = device[COL.SUB_COMPANY_ID]
    return await query.exists(
        PunchRow,
        [
            query.eq(COL.SUB_COMPANY_ID, sub_company_id) if sub_company_id else query.eq(COL.DEVICE_ID, device[COL.ID]),
            query.eq(COL.EMPLOYEE_CODE, code),
            query.eq(COL.APPLIED, applied),
            query.gte(COL.PUNCH_TIME, moment - window),
            query.lte(COL.PUNCH_TIME, moment + window),
        ],
    )


async def _reassign(employee: Employee, moments: list[dt.datetime]) -> None:
    """Re-alternate IN / OUT over the attendance days the new punches touch (only punches without a device flag)."""
    m = Meter(GATEWAY.METER_REASSIGN)
    try:
        shift = await query.fetch_one(Shift, [query.eq(COL.ID, employee.shift_id)])
        if shift is None:
            return
        rules = shift_rules(shift)
        lower = min(moments) - dt.timedelta(hours=GATEWAY.DIRECTION_LOOKBACK_HOURS)
        upper = max(moments) + dt.timedelta(hours=GATEWAY.DIRECTION_LOOKAHEAD_HOURS)
        rows = await query.fetch_all(
            PunchRow,
            [
                query.eq(COL.EMPLOYEE_ID, employee.id),
                query.eq(COL.APPLIED, True),
                query.gte(COL.PUNCH_TIME, lower),
                query.lt(COL.PUNCH_TIME, upper),
            ],
            order_by=[(COL.PUNCH_TIME, False)],
        )
        by_day: dict[dt.date, list[PunchRow]] = {}
        for row in rows:
            if not row.direction_fixed:
                by_day.setdefault(engine.owner_date(row.punch_time, rules), []).append(row)
        for day_rows in by_day.values():
            for index, row in enumerate(day_rows):
                wanted = ATT.IN if index % ATT.ALTERNATE_EVERY == 0 else ATT.OUT
                if row.punch_type != wanted:
                    await query.update(
                        PunchRow, {COL.PUNCH_TYPE: wanted}, [query.eq(COL.ID, row.id)], actor=GATEWAY.ACTOR
                    )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def ingest(device: dict, batch: PunchBatch) -> PunchBatchResult:
    m = Meter(GATEWAY.METER_PUNCHES)
    try:
        result = PunchBatchResult(stored=0, duplicates=0, unmatched=0, not_applied=0)
        sub = None
        if device[COL.SUB_COMPANY_ID]:
            sub = await query.fetch_one(SubCompany, [query.eq(COL.ID, device[COL.SUB_COMPANY_ID])])
        applied = sub is not None and sub.status == STATE.ACTIVE
        touched: dict[str, tuple[Employee, list[dt.datetime]]] = {}
        newest: dt.datetime | None = None
        for item in batch.punches:
            code = item.employee_code.strip()
            moment = item.punch_time.replace(tzinfo=None)
            employee = None
            if sub is not None:
                employee = await query.fetch_one(
                    Employee, [query.eq(COL.SUB_COMPANY_ID, sub.id), query.eq_ci(COL.EMPLOYEE_CODE, code)]
                )
            if await _near_duplicate(device, code, moment, applied):
                result.duplicates += 1
                continue
            stored = await _store(device, employee, applied, item)
            if stored is None:
                result.duplicates += 1
                continue
            result.stored += 1
            newest = max(newest, moment) if newest else moment
            if not applied:
                result.not_applied += 1
            elif employee is None:
                result.unmatched += 1
            else:
                touched.setdefault(employee.id, (employee, []))[1].append(moment)
        for employee, moments in touched.values():
            await _reassign(employee, moments)
        if newest is not None:
            zone = ZoneInfo(sub.timezone) if sub else dt.UTC
            await db.execute(
                GATEWAY.SQL_TOUCH_LAST_PUNCH,
                dict(id=device[COL.ID], moment=newest.replace(tzinfo=zone)),
                name=GATEWAY.METER_PUNCHES,
            )
        return result
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
