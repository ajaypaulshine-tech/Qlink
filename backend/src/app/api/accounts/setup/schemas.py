"""Bodies and responses of the Accounts masters (ACCOUNTS_API 6.1-6.3, 9.1, 9.4).
Money and quantities are `Decimal`: JSON strings with three places."""

import datetime as dt
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, Field, field_validator

from src.core.artifacts.constants.default import (
    ACC_FX,
    ACC_SETUP,
    ACCOUNTS,
    LIMITS,
    STATE,
    TEXT,
    AccountTypeName,
    ActiveStateName,
    ItemKindName,
    JobStateName,
    VehicleStateName,
)
from src.db.models._base import ApiModel
from src.db.models.accounts import AccAccount, AccCustomer, AccItem, AccJob, AccVehicle, AccVendor
from src.db.models.attendance import Employee
from src.db.models.company import Company


class BankDetails(ApiModel):
    bank_name: str = Field(max_length=LIMITS.NAME_MAX)
    account_number: str = Field(max_length=ACC_SETUP.REF_MAX)
    iban: str | None = Field(default=None, max_length=ACC_SETUP.REF_MAX)


class AccountIn(ApiModel):
    code: str = Field(min_length=1, max_length=ACC_SETUP.CODE_MAX)
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    type: AccountTypeName
    parent_id: str | None = None
    is_group: bool = False
    is_bank: bool = False
    bank_details: BankDetails | None = None
    status: ActiveStateName | None = None


class AccountOut(ApiModel):
    id: str
    code: str
    name: str
    type: str
    parent_id: str | None = None
    is_group: bool
    system_key: str | None = None
    is_bank: bool = False
    is_cash: bool = False
    is_trading: bool = False
    bank_details: BankDetails | None = None
    status: str

    @classmethod
    def of(cls, row: AccAccount) -> Self:
        details = (
            BankDetails(bank_name=row.bank_name, account_number=row.bank_account_number or TEXT.EMPTY, iban=row.iban)
            if row.is_bank and row.bank_name
            else None
        )
        return cls(
            id=row.id, code=row.code, name=row.name, type=row.type, parent_id=row.parent_id, is_group=row.is_group,
            system_key=row.system_key, is_bank=row.is_bank, is_cash=row.is_cash, is_trading=row.is_trading,
            bank_details=details, status=row.status,
        )  # fmt: skip


class PartyIn(ApiModel):
    code: str = Field(min_length=1, max_length=ACC_SETUP.CODE_MAX)
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    contact_person: str | None = Field(default=None, max_length=LIMITS.NAME_MAX)
    phone: str | None = Field(default=None, max_length=ACC_SETUP.REF_MAX)
    email: str | None = Field(default=None, max_length=LIMITS.NAME_MAX)
    address: str | None = Field(default=None, max_length=ACC_SETUP.ADDRESS_MAX)
    registration_no: str | None = Field(default=None, max_length=ACC_SETUP.REF_MAX)
    payment_terms_days: int = Field(default=0, ge=0, le=ACC_SETUP.TERMS_MAX)
    opening_balance: Decimal = Field(
        default=Decimal(0), max_digits=ACC_SETUP.MAX_DIGITS, decimal_places=ACC_SETUP.PLACES
    )
    status: ActiveStateName | None = None
    #: Default currency of the party's documents. Left out: unchanged (KWD for a new party).
    currency_code: str | None = Field(default=None, pattern=ACC_FX.CODE_PATTERN)


class PartyOut(ApiModel):
    id: str
    code: str
    name: str
    kind: str
    contact_person: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    registration_no: str | None = None
    payment_terms_days: int
    opening_balance: Decimal
    status: str
    currency_code: str = ACC_FX.BASE
    created_at: dt.datetime | None = None

    @classmethod
    def of(cls, row: AccCustomer | AccVendor, kind: str) -> Self:
        return cls(
            id=row.id, code=row.code, name=row.name, kind=kind, contact_person=row.contact_person, phone=row.phone,
            email=row.email, address=row.address, registration_no=row.registration_no,
            payment_terms_days=row.payment_terms_days, opening_balance=row.opening_balance, status=row.status,
            currency_code=row.currency_code, created_at=row.creation_date,
        )  # fmt: skip


class PartyWithBalance(ApiModel):
    party: PartyOut
    balance: Decimal


class ItemIn(ApiModel):
    code: str = Field(min_length=1, max_length=ACC_SETUP.CODE_MAX)
    name_en: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    name_ar: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    kind: ItemKindName
    uom: str = Field(default=ACC_SETUP.DEFAULT_UOM, max_length=ACC_SETUP.UOM_MAX)
    purchase_price: Decimal = Field(default=Decimal(0), ge=0, max_digits=ACC_SETUP.MAX_DIGITS)
    selling_price: Decimal = Field(default=Decimal(0), ge=0, max_digits=ACC_SETUP.MAX_DIGITS)
    opening_qty: Decimal | None = Field(default=None, ge=0, max_digits=ACC_SETUP.MAX_DIGITS)
    opening_rate: Decimal | None = Field(default=None, ge=0, max_digits=ACC_SETUP.MAX_DIGITS)
    status: ActiveStateName | None = None
    #: Reorder alert (stock items). Left out of a request = unchanged on update.
    reorder_level: Decimal | None = Field(default=None, ge=0, max_digits=ACC_SETUP.MAX_DIGITS)
    reorder_qty: Decimal | None = Field(default=None, gt=0, max_digits=ACC_SETUP.MAX_DIGITS)
    preferred_vendor_id: str | None = None

    @field_validator(ACC_SETUP.FIELD_NAME_AR)
    @classmethod
    def has_arabic(cls, value: str) -> str:
        # R07: technical - format check that the Arabic name uses Arabic script (spec 6.2); no business decision
        if not any(ACC_SETUP.ARABIC_FROM <= ch <= ACC_SETUP.ARABIC_TO for ch in value):
            raise ValueError(ACC_SETUP.MSG_ARABIC)
        return value


class TranslateIn(ApiModel):
    names: list[Annotated[str, Field(min_length=1, max_length=LIMITS.NAME_MAX)]] = Field(
        min_length=1, max_length=ACC_SETUP.TRANSLATE_MAX
    )


class TranslateOut(ApiModel):
    names: list[str]


class ArabicNames(BaseModel):
    """What the LLM returns for `TranslateIn`: one Arabic name per English name, in order."""

    names: list[str]


class ItemOut(ApiModel):
    id: str
    code: str
    name_en: str
    name_ar: str
    kind: str
    uom: str
    selling_price: Decimal
    purchase_price: Decimal | None = None
    opening_qty: Decimal
    opening_rate: Decimal | None = None
    stock_qty: Decimal
    avg_cost: Decimal | None = None
    reorder_level: Decimal | None = None
    reorder_qty: Decimal | None = None
    preferred_vendor_id: str | None = None
    status: str
    created_at: dt.datetime | None = None

    @classmethod
    def of(cls, row: AccItem, *, margin: bool) -> Self:
        return cls(
            id=row.id, code=row.code, name_en=row.name_en, name_ar=row.name_ar, kind=row.kind, uom=row.uom,
            selling_price=row.selling_price, purchase_price=row.purchase_price if margin else None,
            opening_qty=row.opening_qty, opening_rate=row.opening_rate if margin else None, stock_qty=row.stock_qty,
            avg_cost=row.avg_cost if margin else None, reorder_level=row.reorder_level, reorder_qty=row.reorder_qty,
            preferred_vendor_id=row.preferred_vendor_id, status=row.status, created_at=row.creation_date,
        )  # fmt: skip


class JobIn(ApiModel):
    code: str = Field(min_length=1, max_length=ACC_SETUP.CODE_MAX)
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    customer_id: str | None = None
    status: JobStateName = ACCOUNTS.OPEN


class JobOut(ApiModel):
    id: str
    code: str
    name: str
    customer_id: str | None = None
    status: str
    created_at: dt.datetime | None = None

    @classmethod
    def of(cls, row: AccJob) -> Self:
        return cls(
            id=row.id,
            code=row.code,
            name=row.name,
            customer_id=row.customer_id,
            status=row.status,
            created_at=row.creation_date,
        )


class VehicleIn(ApiModel):
    code: str = Field(min_length=1, max_length=ACC_SETUP.CODE_MAX)
    name: str = Field(min_length=1, max_length=LIMITS.NAME_MAX)
    employee_id: str | None = None
    status: VehicleStateName = STATE.ACTIVE


class VehicleOut(ApiModel):
    id: str
    code: str
    name: str
    employee_id: str | None = None
    status: str
    created_at: dt.datetime | None = None

    @classmethod
    def of(cls, row: AccVehicle) -> Self:
        return cls(
            id=row.id,
            code=row.code,
            name=row.name,
            employee_id=row.employee_id,
            status=row.status,
            created_at=row.creation_date,
        )


class EmployeeOut(ApiModel):
    """An employee as the expense pickers and reports show them."""

    id: str
    code: str
    name: str
    designation: str | None = None
    status: str

    @classmethod
    def of(cls, row: Employee) -> Self:
        return cls(
            id=row.id, code=row.employee_code, name=row.full_name, designation=row.designation, status=row.status
        )


class SeriesIn(ApiModel):
    prefix: str = Field(min_length=1, max_length=ACC_SETUP.PREFIX_MAX)
    next_number: int = Field(ge=1)
    padding: int = Field(ge=ACC_SETUP.PADDING_MIN, le=ACC_SETUP.PADDING_MAX)


class SeriesOut(ApiModel):
    doc_type: str
    label: str
    prefix: str
    next_number: int
    padding: int


class SettingsPatch(ApiModel):
    allow_negative_stock: bool | None = None
    ageing_buckets: list[int] | None = None
    lock_date: dt.date | None = None
    fiscal_year_start_month: int | None = Field(default=None, ge=1, le=ACC_SETUP.MONTHS)
    print_logo: str | None = Field(default=None, max_length=ACC_SETUP.LOGO_MAX, pattern=ACC_SETUP.LOGO_PATTERN)
    print_header: str | None = Field(default=None, max_length=ACC_SETUP.PRINT_HEADER_MAX)
    print_footer: str | None = Field(default=None, max_length=ACC_SETUP.PRINT_FOOTER_MAX)
    print_accent: str | None = Field(default=None, pattern=ACC_SETUP.ACCENT_PATTERN)
    print_bank_account_id: str | None = None


class SettingsOut(ApiModel):
    allow_negative_stock: bool
    ageing_buckets: list[int]
    lock_date: dt.date | None = None
    fiscal_year_start_month: int
    print_logo: str | None = None
    print_header: str | None = None
    print_footer: str | None = None
    print_accent: str | None = None
    print_bank_account_id: str | None = None


class PrintCompanyOut(ApiModel):
    """The company's name and contact details as printed on documents."""

    name: str
    registration_number: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None

    @classmethod
    def of(cls, row: Company) -> Self:
        return cls(
            name=row.name, registration_number=row.registration_number, email=row.email, phone=row.phone,
            address=row.address, city=row.city, state=row.state, country=row.country,
        )  # fmt: skip
