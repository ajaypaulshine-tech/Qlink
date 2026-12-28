"""Every feature router, mounted under API_PREFIX (/api/v1) by `main.py`.

To add a feature: create `src/app/api/<feature>/` (routes.py, schemas.py,
service.py), then include its router here.
"""

from fastapi import APIRouter

from src.app.api.accounts.attachments.routes import router as accounts_attachments_router
from src.app.api.accounts.banking.routes import router as accounts_banking_router
from src.app.api.accounts.credits.routes import router as accounts_credits_router
from src.app.api.accounts.fx.routes import router as accounts_fx_router
from src.app.api.accounts.inventory.routes import router as accounts_inventory_router
from src.app.api.accounts.ledger.routes import router as accounts_ledger_router
from src.app.api.accounts.migration.routes import router as accounts_migration_router
from src.app.api.accounts.payroll.routes import router as accounts_payroll_router
from src.app.api.accounts.purchases.routes import router as accounts_purchases_router
from src.app.api.accounts.reminders.routes import router as accounts_reminders_router
from src.app.api.accounts.renumber.routes import router as accounts_renumber_router
from src.app.api.accounts.reorder.routes import router as accounts_reorder_router
from src.app.api.accounts.reports.routes import router as accounts_reports_router
from src.app.api.accounts.sales.routes import router as accounts_sales_router
from src.app.api.accounts.setup.routes import router as accounts_setup_router
from src.app.api.activity_logs.routes import router as activity_router
from src.app.api.attendance.routes import router as attendance_router
from src.app.api.attendance_settings.routes import router as attendance_settings_router
from src.app.api.auth.routes import router as auth_router
from src.app.api.branding.routes import router as branding_router
from src.app.api.companies.routes import platform_router as platform_router
from src.app.api.companies.routes import router as companies_router
from src.app.api.dashboard.routes import router as dashboard_router
from src.app.api.departments.routes import router as departments_router
from src.app.api.device_gateway.routes import router as gateway_router
from src.app.api.devices.routes import router as devices_router
from src.app.api.employees.routes import router as employees_router
from src.app.api.holidays.routes import router as holidays_router
from src.app.api.leave_balances.routes import router as balances_router
from src.app.api.reports.routes import router as reports_router
from src.app.api.requests.routes import router as requests_router
from src.app.api.shifts.routes import router as shifts_router
from src.app.api.sub_companies.routes import company_router as company_sub_router
from src.app.api.sub_companies.routes import router as sub_companies_router
from src.app.api.users.routes import router as users_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(companies_router)
api_router.include_router(platform_router)
api_router.include_router(sub_companies_router)
api_router.include_router(company_sub_router)
api_router.include_router(users_router)
api_router.include_router(activity_router)
api_router.include_router(departments_router)
api_router.include_router(shifts_router)
api_router.include_router(holidays_router)
api_router.include_router(attendance_settings_router)
api_router.include_router(employees_router)
api_router.include_router(attendance_router)
api_router.include_router(requests_router)
api_router.include_router(balances_router)
api_router.include_router(devices_router)
api_router.include_router(gateway_router)
api_router.include_router(dashboard_router)
api_router.include_router(reports_router)
api_router.include_router(accounts_setup_router)
api_router.include_router(accounts_attachments_router)
api_router.include_router(accounts_banking_router)
api_router.include_router(accounts_credits_router)
api_router.include_router(accounts_inventory_router)
api_router.include_router(accounts_purchases_router)
api_router.include_router(accounts_sales_router)
api_router.include_router(accounts_ledger_router)
api_router.include_router(accounts_migration_router)
api_router.include_router(accounts_payroll_router)
api_router.include_router(accounts_reminders_router)
api_router.include_router(accounts_reorder_router)
api_router.include_router(accounts_fx_router)
api_router.include_router(accounts_reports_router)
api_router.include_router(accounts_renumber_router)
api_router.include_router(branding_router)
