"""Pure-logic checks: shift arithmetic, module gate, leave days, month ranges, hashing, query building."""

import datetime as dt
from decimal import Decimal

import pytest
from pydantic import ValidationError

from src.app.api.accounts.inventory import issue_service
from src.app.api.accounts.inventory.schemas import IssueLineIn
from src.app.api.accounts.sales import common as sales
from src.app.api.accounts.setup.schemas import SettingsPatch
from src.app.api.attendance.service import month_range
from src.app.api.attendance_settings.schemas import SettingsBody
from src.app.api.common import modules
from src.app.api.companies.schemas import CompanyProfilePatch
from src.app.api.requests import leave
from src.app.api.shifts.service import derive, minutes_of
from src.core.artifacts.constants.default import ACCOUNTS
from src.core.exceptions import BadRequestError
from src.core.lib import query
from src.core.lib.security import hash_device_secret, hash_password, verify_device_secret, verify_password
from src.db.models.attendance import Employee
from src.db.models.company import SubCompany
from src.dependencies.auth import _accountant_may_call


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


def test_leave_quotas_come_from_company_settings():
    defaults = SettingsBody()
    assert (defaults.quota("CASUAL"), defaults.quota("SICK"), defaults.quota("EARNED")) == (12, 10, 15)
    assert defaults.quota("UNPAID") is None
    custom = SettingsBody.model_validate(dict(casualLeaveDays=8, sickLeaveDays=0, earnedLeaveDays=21))
    assert (custom.quota("CASUAL"), custom.quota("SICK"), custom.quota("EARNED")) == (8, 0, 21)
    with pytest.raises(ValueError):
        SettingsBody.model_validate(dict(casualLeaveDays=-1))
    with pytest.raises(ValueError):
        SettingsBody.model_validate(dict(earnedLeaveDays=400))


def _request(method: str, path: str):
    from starlette.requests import Request

    return Request(dict(type="http", method=method, path=path, headers=[], query_string=b""))


def test_accountant_reaches_only_accounts():
    assert _accountant_may_call(_request("GET", "/api/v1/accounts/invoices"))
    assert _accountant_may_call(_request("POST", "/api/v1/accounts/invoices"))
    assert _accountant_may_call(_request("GET", "/api/v1/auth/me"))
    assert _accountant_may_call(_request("PATCH", "/api/v1/auth/profile"))
    assert _accountant_may_call(_request("GET", "/api/v1/platform/companies/cmp-1/modules"))
    assert _accountant_may_call(_request("GET", "/api/v1/branding"))
    assert not _accountant_may_call(_request("PUT", "/api/v1/platform/companies/cmp-1/modules"))
    assert not _accountant_may_call(_request("PUT", "/api/v1/branding/logo"))
    for path in (
        "/api/v1/employees",
        "/api/v1/attendance/daily",
        "/api/v1/users",
        "/api/v1/dashboard/admin",
        "/api/v1/companies",
    ):
        assert not _accountant_may_call(_request("GET", path))


def test_converted_or_cancelled_purchase_orders_are_locked():
    from src.app.api.accounts.purchases.order_service import _open
    from src.core.exceptions import ConflictError
    from src.db.models.accounts import AccPurchaseOrder

    def order(status: str) -> AccPurchaseOrder:
        return AccPurchaseOrder(
            id="pur-1", company_id="cmp-1", number="PO-00001", vendor_id="ven-1",
            doc_date=dt.date(2026, 12, 15), expected_date=dt.date(2026, 12, 22), status=status,
        )  # fmt: skip

    _open(order("DRAFT"))
    _open(order("SENT"))
    for closed in ("CONVERTED", "CANCELLED"):
        with pytest.raises(ConflictError):
            _open(order(closed))


def test_discount_comes_off_the_lines_total_and_cannot_exceed_it():
    line = sales.LineData(
        item_id="i", item_code="C", name_en="Cable", name_ar="", uom="M", kind="STOCK",
        qty=Decimal("10"), rate=Decimal("2.500"), amount=Decimal("25.000"), est_unit_cost=Decimal(0),
    )  # fmt: skip
    assert sales.net_of([line, line], Decimal("0.500")) == Decimal("49.500")
    assert sales.net_of([line], Decimal(0)) == Decimal("25.000")
    with pytest.raises(BadRequestError):
        sales.net_of([line], Decimal("25.001"))


def test_print_branding_takes_an_image_data_url_and_a_hex_colour_only():
    ok = SettingsPatch(print_logo="data:image/png;base64,iVBORw0KGgo=", print_accent="#1f3a5f")
    assert ok.print_accent == "#1f3a5f"
    assert SettingsPatch(print_logo=None).model_fields_set == {"print_logo"}
    for bad in (dict(print_logo="https://example.com/logo.png"), dict(print_logo="data:text/html;base64,PGI+"),
                dict(print_accent="navy"), dict(print_accent="#12345")):  # fmt: skip
        with pytest.raises(ValidationError):
            SettingsPatch(**bad)


def test_admin_company_profile_cannot_carry_name_code_or_status():
    body = CompanyProfilePatch(address="Block 4", name="Renamed", code="X", status="INACTIVE")
    assert body.model_dump(exclude_unset=True) == dict(address="Block 4")


def test_custom_issue_line_costs_from_unit_cost_or_typed_total():
    by_rate = IssueLineIn(description=" Cable ties ", qty=Decimal("4"), unit_cost=Decimal("0.250"))
    assert issue_service._custom_cost(1, by_rate) == ("Cable ties", "pcs", Decimal("0.250"), Decimal("1.000"))
    by_total = IssueLineIn(
        description="Misc screws", uom="lot", qty=Decimal("3"), unit_cost=Decimal("9"), value=Decimal("5")
    )
    assert issue_service._custom_cost(1, by_total) == ("Misc screws", "lot", Decimal("1.667"), Decimal("5.000"))
    for bad in (
        IssueLineIn(description=" ", qty=Decimal(1), value=Decimal(1)),
        IssueLineIn(description="X", qty=Decimal(1)),
    ):
        with pytest.raises(BadRequestError):
            issue_service._custom_cost(2, bad)


def test_sales_and_service_income_count_as_trading_revenue():
    """The P&L revenue, gross profit and the dashboard's sales include everything an invoice sells."""
    flags = {key: flag for _, _, _, _, key, flag in ACCOUNTS.CHART if key}
    revenue = (ACCOUNTS.SYS_SALES, ACCOUNTS.SYS_SALES_RETURNS, ACCOUNTS.SYS_SALES_DISCOUNT, ACCOUNTS.SYS_SERVICE_INCOME)
    for key in revenue:
        assert "T" in flags[key]
