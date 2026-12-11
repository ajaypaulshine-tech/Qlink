"""The attendance engine (spec section 9): pure functions, no database, no I/O.

Raw punches + manual entries + leave days go in; a computed day comes out. Nothing here is stored.
Every function is a pure calculation that runs inside a caller's `try` (R05 exemption), so none has a Meter:
the engine is called once per employee per day and a metering line each would drown the log.

    metrics = compute_punches(punches, shift, rules, day)          # section 9.2
    day = decide(day, employee, shift, rules, ...)                 # section 9.1, in order
"""

import datetime as dt
from dataclasses import dataclass, field

from src.core.artifacts.constants.default import ATT, TEXT


@dataclass(frozen=True)
class ShiftRules:
    """The part of a shift the engine reads."""

    start_minute: int
    end_minute: int
    is_overnight: bool
    grace_minutes: int
    minimum_working_hours: int | None


@dataclass(frozen=True)
class Rules:
    """Company attendance settings the engine reads."""

    early_out_threshold: int
    minimum_hours_enabled: bool
    overtime_threshold: int
    overtime_enabled: bool


@dataclass(frozen=True)
class Tap:
    """One punch with its direction already decided."""

    time: dt.datetime
    type: str
    id: str = TEXT.EMPTY
    device_id: str = TEXT.EMPTY
    device_name: str = TEXT.EMPTY


@dataclass
class Metrics:
    """Result of section 9.2."""

    status: str = ATT.ABSENT
    first_in: dt.datetime | None = None
    last_out: dt.datetime | None = None
    working: int = 0
    breaks: int = 0
    late: int = 0
    early_out: int = 0
    overtime: int = 0
    taps: list[Tap] = field(default_factory=list)


def to_minute(clock: str) -> int:
    """`HH:MM` -> minutes since midnight."""
    hours, minutes = clock.split(ATT.CLOCK_SEPARATOR)
    return int(hours) * ATT.MINUTES_PER_HOUR + int(minutes)


def minutes_between(start: dt.datetime, end: dt.datetime) -> int:
    """Whole minutes from `start` to `end` (negative when `end` is earlier)."""
    return int((end - start).total_seconds() // ATT.SECONDS_PER_MINUTE)


def shift_start(day: dt.date, shift: ShiftRules) -> dt.datetime:
    return dt.datetime.combine(day, dt.time.min) + dt.timedelta(minutes=shift.start_minute)


def shift_end(day: dt.date, shift: ShiftRules) -> dt.datetime:
    """End of the shift that starts on `day` (the next calendar day for an overnight shift)."""
    end = dt.datetime.combine(day, dt.time.min) + dt.timedelta(minutes=shift.end_minute)
    return end + dt.timedelta(days=1) if shift.is_overnight else end


def owner_date(moment: dt.datetime, shift: ShiftRules) -> dt.date:
    """Attendance date a punch belongs to (spec 8.4, D11).

    Overnight shift: a punch after midnight, up to shift end + 4 h, belongs to the previous date.
    """
    if shift.is_overnight:
        minute_of_day = moment.hour * ATT.MINUTES_PER_HOUR + moment.minute
        if minute_of_day <= shift.end_minute + ATT.OVERNIGHT_BUFFER_MINUTES and minute_of_day < shift.start_minute:
            return moment.date() - dt.timedelta(days=1)
    return moment.date()


def dedupe_and_alternate(moments: list[dt.datetime]) -> list[tuple[dt.datetime, str]]:
    """Time-ordered punches with duplicate taps removed (< 1 minute apart count once) and IN/OUT alternating."""
    kept: list[dt.datetime] = []
    for moment in sorted(moments):
        if kept and moment - kept[-1] < dt.timedelta(minutes=ATT.DUPLICATE_TAP_MINUTES):
            continue
        kept.append(moment)
    return [(moment, ATT.IN if index % ATT.ALTERNATE_EVERY == 0 else ATT.OUT) for index, moment in enumerate(kept)]


def compute_punches(taps: list[Tap], shift: ShiftRules, rules: Rules, day: dt.date) -> Metrics:
    """Section 9.2: working / break / late / early-out / overtime minutes and the status from a day's punches."""
    ordered = sorted(taps, key=lambda tap: tap.time)
    result = Metrics(taps=ordered)
    ins = [tap for tap in ordered if tap.type == ATT.IN]
    outs = [tap for tap in ordered if tap.type == ATT.OUT]
    if not ins:
        result.status = ATT.INCOMPLETE
        result.last_out = outs[-1].time if outs else None
        return result

    result.first_in = ins[0].time
    result.last_out = outs[-1].time if outs else None
    # Late: first IN against shift start, less the shift's own grace.
    late = minutes_between(shift_start(day, shift), result.first_in) - shift.grace_minutes
    result.late = max(0, late)

    # Working = every IN followed directly by an OUT. Break = gap between one pair's OUT and the next pair's IN.
    pairs: list[tuple[dt.datetime, dt.datetime]] = []
    open_in: dt.datetime | None = None
    for tap in ordered:
        if tap.type == ATT.IN:
            open_in = open_in or tap.time
        elif open_in is not None:
            pairs.append((open_in, tap.time))
            open_in = None
    result.working = sum(max(0, minutes_between(start, end)) for start, end in pairs)
    result.breaks = sum(max(0, minutes_between(pairs[i][1], pairs[i + 1][0])) for i in range(len(pairs) - 1))

    if ordered[-1].type == ATT.IN:
        # No closing OUT: missing punch. First IN, working and late are kept; early-out and overtime are 0.
        result.status = ATT.INCOMPLETE
        return result

    end = shift_end(day, shift)
    flexible = rules.minimum_hours_enabled and (shift.minimum_working_hours or 0) > 0
    last_out = ordered[-1].time
    result.early_out = max(0, minutes_between(last_out, end) - rules.early_out_threshold)
    beyond = minutes_between(end, last_out)
    result.overtime = beyond if rules.overtime_enabled and beyond > 0 and beyond >= rules.overtime_threshold else 0

    if flexible:
        # Timings against the shift are ignored; only the shortfall against the minimum matters.
        result.late = 0
        result.early_out = max(0, (shift.minimum_working_hours or 0) * ATT.MINUTES_PER_HOUR - result.working)
        result.status = ATT.EARLY_OUT if result.early_out > 0 else ATT.PRESENT
    elif result.late > 0:
        result.status = ATT.LATE
    elif result.early_out > 0:
        result.status = ATT.EARLY_OUT
    else:
        result.status = ATT.PRESENT
    return result


def manual_taps(day: dt.date, pairs: list[dict[str, str]]) -> list[Tap]:
    """Manual `{punchIn, punchOut}` pairs as taps. An OUT at or before its IN is the next day (overnight)."""
    taps: list[Tap] = []
    for pair in pairs:
        moment_in = _combine(day, pair.get(ATT.KEY_PUNCH_IN))
        moment_out = _combine(day, pair.get(ATT.KEY_PUNCH_OUT))
        if moment_in and moment_out and moment_out <= moment_in:
            moment_out += dt.timedelta(days=1)
        if moment_in:
            taps.append(Tap(moment_in, ATT.IN, device_id=ATT.MANUAL_DEVICE_ID, device_name=ATT.MANUAL_DEVICE_NAME))
        if moment_out:
            taps.append(Tap(moment_out, ATT.OUT, device_id=ATT.MANUAL_DEVICE_ID, device_name=ATT.MANUAL_DEVICE_NAME))
    return taps


def _combine(day: dt.date, clock: str | None) -> dt.datetime | None:
    if not clock:
        return None
    return dt.datetime.combine(day, dt.time.min) + dt.timedelta(minutes=to_minute(clock))


@dataclass(frozen=True)
class DayInputs:
    """Everything known about one employee on one date."""

    device_taps: list[Tap]
    manual: list[dict[str, str]] | None
    leave: bool
    weekly_off: bool
    holiday: bool


def decide(day: dt.date, inputs: DayInputs, shift: ShiftRules, rules: Rules) -> tuple[Metrics, bool]:
    """Section 9.1, in order. Returns (metrics, is_manual).

    1 manual entry (+ device punches) 2 approved leave 3 device punches 4 weekly off 5 holiday 6 absent.
    """
    if inputs.manual is not None:
        taps = inputs.device_taps + manual_taps(day, inputs.manual)
        return compute_punches(taps, shift, rules, day), True
    if inputs.leave:
        return Metrics(status=ATT.ON_LEAVE), False
    if inputs.device_taps:
        return compute_punches(inputs.device_taps, shift, rules, day), False
    if inputs.weekly_off:
        return Metrics(status=ATT.WEEKLY_OFF), False
    if inputs.holiday:
        return Metrics(status=ATT.HOLIDAY), False
    return Metrics(status=ATT.ABSENT), False
