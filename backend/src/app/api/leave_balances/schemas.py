"""Response of /leave-balances."""

from src.db.models._base import ApiModel


class Balance(ApiModel):
    total: int | None = None
    used: int = 0
    pending: int = 0


class EmployeeBalance(ApiModel):
    employee_id: str
    employee_code: str
    employee_name: str
    department: str
    sub_company_id: str
    sub_company_name: str
    year: int
    balances: dict[str, Balance]
