"""Pure-logic checks: shift arithmetic, module gate, leave days, month ranges, hashing, query building."""

import datetime as dt

import pytest

from src.app.api.attendance.service import month_range
from src.app.api.common import modules
from src.app.api.requests import leave
from src.app.api.shifts.service import derive, minutes_of
from src.core.exceptions import BadRequestError
from src.core.lib import query
from src.core.lib.security import hash_device_secret, hash_password, verify_device_secret, verify_password
from src.db.models.attendance import Employee
from src.db.models.company import SubCompany


def test_shift_derived_fields():
    day = derive(dict(start_time="09:00", end_time="18:00", break_start_time="13:00", break_end_time="14:00"))
    assert day == dict(is_overnight=False, total_work_minutes=480)
    night = derive(dict(start_time="22:00", end_time="06:00", break_start_time=None, break_end_time=None))
    assert night == dict(is_overnight=True, total_work_minutes=480)


def test_shift_rejects_same_times_and_half_break():
    with pytest.raises(BadRequestError):
        derive(dict(start_time="09:00", end_time="09:00"))
    with pytest.raises(BadRequestError):
        derive(dict(start_time="09:00", end_time="18:00", break_start_time="13:00", break_end_time=None))
    assert minutes_of("01:30") == 90


def test_module_gate_defaults_and_features():
    config = modules.default_config()
    assert modules.is_on(config, "time") and modules.is_on(config, "time.leaves")
    assert not modules.is_on(config, "accounts") and not modules.is_on(config, "accounts.sales")
    config = modules.normalise({"time": {"enabled": True, "features": {"time.requests": False, "bogus": False}}})
    assert not modules.is_on(config, "time.requests") and modules.is_on(config, "time.leaves")
    assert "bogus" not in config["time"]["features"]
    config["time"]["enabled"] = False
    assert not modules.is_on(config, "time.leaves")


def _employee(weekly_off: list[str]) -> Employee:
    return Employee.model_construct(weekly_off=weekly_off)


def test_leave_counts_only_working_days():
    # Sat 2026-12-19 .. Tue 2026-12-22 with Saturday and Sunday off and Monday a holiday: only Tuesday counts.
    days = leave.working_days(
        _employee(["SATURDAY", "SUNDAY"]), dt.date(2026, 12, 19), dt.date(2026, 12, 22), {dt.date(2026, 12, 21)}
    )
    assert days == [dt.date(2026, 12, 22)]


def test_leave_across_new_year_is_charged_to_each_year():
    days = [dt.date(2026, 12, 30), dt.date(2026, 12, 31), dt.date(2027, 1, 1)]
    assert leave.charged_by_year(days) == {2026: 2, 2027: 1}


def test_month_range():
    assert month_range(2, 2028) == (dt.date(2028, 2, 1), dt.date(2028, 2, 29))
    assert month_range(12, 2026)[1] == dt.date(2026, 12, 31)
    with pytest.raises(BadRequestError):
        month_range(13, 2026)


def test_password_and_device_secret_hashing():
    hashed = hash_password("correct horse")
    assert hashed != "correct horse" and verify_password("correct horse", hashed)
    assert not verify_password("wrong", hashed)
    stored = hash_device_secret("s3cret")
    assert verify_device_secret("s3cret", stored) and not verify_device_secret("other", stored)
    assert not verify_device_secret("s3cret", None)


def test_entity_names():
    assert SubCompany.table_name() == "ATT_SUB_COMPANY" and SubCompany.source_name() == "ATT_SUB_COMPANY_V"
    assert Employee.source_name() == "ATT_EMPLOYEE_V"


def test_query_builder_rejects_unknown_columns_and_binds_values():
    binds: dict = {}
    where = query._where(
        set(SubCompany.model_fields), [query.eq("name", "x; DROP TABLE"), query.eq_if("code", None)], binds
    )
    assert "DROP" not in where and list(binds.values()) == ["x; DROP TABLE"]
    with pytest.raises(BadRequestError):
        query._where(set(SubCompany.model_fields), [query.eq("nope", 1)], {})
