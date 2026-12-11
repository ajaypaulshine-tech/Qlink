"""Acceptance checks 6, 7 and 8 of PLATFORM_TIME_API.md, plus the ordering rules of section 9.1."""

import datetime as dt

from src.app.api.attendance import engine
from src.app.api.attendance.engine import DayInputs, Rules, ShiftRules, Tap

DAY = dt.date(2026, 3, 2)
DAY_SHIFT = ShiftRules(9 * 60, 18 * 60, False, 10, None)
NIGHT_SHIFT = ShiftRules(22 * 60, 6 * 60, True, 0, None)
RULES = Rules(early_out_threshold=15, minimum_hours_enabled=False, overtime_threshold=30, overtime_enabled=True)


def at(day: dt.date, clock: str) -> dt.datetime:
    hours, minutes = clock.split(":")
    return dt.datetime.combine(day, dt.time(int(hours), int(minutes)))


def test_late_after_grace():
    taps = [Tap(at(DAY, "09:12"), "IN"), Tap(at(DAY, "18:00"), "OUT")]
    result = engine.compute_punches(taps, DAY_SHIFT, RULES, DAY)
    assert (result.status, result.late) == ("LATE", 2)


def test_overnight_overtime_on_start_date():
    taps = [Tap(at(DAY, "22:00"), "IN"), Tap(at(DAY + dt.timedelta(days=1), "06:45"), "OUT")]
    result = engine.compute_punches(taps, NIGHT_SHIFT, RULES, DAY)
    assert (result.status, result.overtime) == ("PRESENT", 45)
    assert engine.owner_date(at(DAY + dt.timedelta(days=1), "06:45"), NIGHT_SHIFT) == DAY


def test_overnight_punch_after_buffer_belongs_to_own_day():
    assert engine.owner_date(at(DAY, "10:30"), NIGHT_SHIFT) == DAY
    assert engine.owner_date(at(DAY, "22:00"), NIGHT_SHIFT) == DAY


def test_flexible_timing_shortfall():
    flexible = Rules(15, True, 30, True)
    shift = ShiftRules(9 * 60, 18 * 60, False, 10, 8)
    taps = [Tap(at(DAY, "11:00"), "IN"), Tap(at(DAY, "18:30"), "OUT")]
    result = engine.compute_punches(taps, shift, flexible, DAY)
    assert (result.status, result.early_out, result.late) == ("EARLY_OUT", 30, 0)


def test_missing_out_is_incomplete_and_keeps_late():
    result = engine.compute_punches([Tap(at(DAY, "09:30"), "IN")], DAY_SHIFT, RULES, DAY)
    assert (result.status, result.late, result.overtime, result.early_out) == ("INCOMPLETE", 20, 0, 0)


def test_no_in_is_incomplete():
    result = engine.compute_punches([Tap(at(DAY, "18:00"), "OUT")], DAY_SHIFT, RULES, DAY)
    assert result.status == "INCOMPLETE" and result.first_in is None


def test_working_and_break_minutes():
    taps = [
        Tap(at(DAY, "09:00"), "IN"),
        Tap(at(DAY, "13:00"), "OUT"),
        Tap(at(DAY, "14:00"), "IN"),
        Tap(at(DAY, "18:00"), "OUT"),
    ]
    result = engine.compute_punches(taps, DAY_SHIFT, RULES, DAY)
    assert (result.working, result.breaks, result.status) == (480, 60, "PRESENT")


def test_overtime_counts_whole_minutes_once_threshold_met():
    taps = [Tap(at(DAY, "09:00"), "IN"), Tap(at(DAY, "18:30"), "OUT")]
    assert engine.compute_punches(taps, DAY_SHIFT, RULES, DAY).overtime == 30
    taps = [Tap(at(DAY, "09:00"), "IN"), Tap(at(DAY, "18:29"), "OUT")]
    assert engine.compute_punches(taps, DAY_SHIFT, RULES, DAY).overtime == 0


def test_decision_order():
    empty = DayInputs([], None, False, False, False)
    assert engine.decide(DAY, empty, DAY_SHIFT, RULES)[0].status == "ABSENT"
    assert engine.decide(DAY, DayInputs([], None, False, False, True), DAY_SHIFT, RULES)[0].status == "HOLIDAY"
    assert engine.decide(DAY, DayInputs([], None, False, True, True), DAY_SHIFT, RULES)[0].status == "WEEKLY_OFF"
    assert engine.decide(DAY, DayInputs([], None, True, True, True), DAY_SHIFT, RULES)[0].status == "ON_LEAVE"
    taps = [Tap(at(DAY, "09:00"), "IN"), Tap(at(DAY, "18:00"), "OUT")]
    assert engine.decide(DAY, DayInputs(taps, None, True, True, True), DAY_SHIFT, RULES)[0].status == "ON_LEAVE"
    # Punches on a weekly off count as a working day (D5); a manual entry wins over leave.
    assert engine.decide(DAY, DayInputs(taps, None, False, True, True), DAY_SHIFT, RULES)[0].status == "PRESENT"
    manual = [dict(punchIn="09:00", punchOut="18:00")]
    metrics, is_manual = engine.decide(DAY, DayInputs([], manual, True, False, False), DAY_SHIFT, RULES)
    assert (metrics.status, is_manual) == ("PRESENT", True)


def test_manual_overnight_pair_out_is_next_day():
    taps = engine.manual_taps(DAY, [dict(punchIn="22:00", punchOut="06:00")])
    assert taps[1].time == at(DAY + dt.timedelta(days=1), "06:00")


def test_alternation_and_duplicate_taps():
    moments = [at(DAY, "09:00"), at(DAY, "09:00") + dt.timedelta(seconds=30), at(DAY, "13:00"), at(DAY, "14:00")]
    result = engine.dedupe_and_alternate(moments)
    assert [kind for _, kind in result] == ["IN", "OUT", "IN"]
