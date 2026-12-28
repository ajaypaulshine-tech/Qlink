"""Payment reminders: customers with posted invoices due within the reminder window or overdue, and the reminders
given to them (a WhatsApp message opened from the screen, a printed letter, or a call). Nothing is sent by the
server; the list only remembers who was reminded so a customer comes back after the repeat interval."""

import datetime as dt

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.reminders import schemas as s
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACC_REMINDERS, ACCOUNTS, ACTION, COL, IDS, MODULE_NAME, TEXT
from src.core.exceptions import BadRequestError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import round3, total
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccCustomer, AccReminder, AccSalesInvoice, AccSettings


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


def _settings_out(row: AccSettings) -> s.SettingsOut:
    return s.SettingsOut(
        days_before=row.reminder_days_before, repeat_days=row.reminder_repeat_days,
        message=row.reminder_message or ACC_REMINDERS.DEFAULT_MESSAGE, default_message=ACC_REMINDERS.DEFAULT_MESSAGE,
    )  # fmt: skip


async def get_settings(books: Books) -> s.SettingsOut:
    m = Meter(ACC_REMINDERS.METER_SETTINGS_GET)
    try:
        return _settings_out(await engine.get_settings(books))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def save_settings(books: Books, body: s.SettingsIn) -> s.SettingsOut:
    m = Meter(ACC_REMINDERS.METER_SETTINGS_SAVE)
    try:
        message = (body.message or TEXT.EMPTY).strip()
        custom = None if message in (TEXT.EMPTY, ACC_REMINDERS.DEFAULT_MESSAGE.strip()) else message
        async with db.transaction() as tx:
            await query.update(
                AccSettings,
                dict(
                    reminder_days_before=body.days_before, reminder_repeat_days=body.repeat_days,
                    reminder_message=custom,
                ),
                _company(books),
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await activity.record(
                books.caller, action=ACTION.UPDATED, module=MODULE_NAME.ACCOUNTS, target=ACC_REMINDERS.TARGET_SETTINGS,
                company_id=books.company_id, tx=tx,
            )  # fmt: skip
            return _settings_out(await engine.get_settings(books, tx=tx))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _open_invoices(
    books: Books, until: dt.date, customer_id: str | None = None, tx: query.Runner = None
) -> list[AccSalesInvoice]:
    """Posted tax invoices (not proformas) due on or before `until` with something still unpaid."""
    m = Meter(ACC_REMINDERS.METER_OPEN_INVOICES)
    try:
        rows = await query.fetch_all(
            AccSalesInvoice,
            _company(
                books, query.eq(COL.STATUS, ACCOUNTS.POSTED), query.eq(COL.IS_PROFORMA, False),
                query.lte(COL.DUE_DATE, until), query.eq_if(COL.CUSTOMER_ID, customer_id),
            ),
            order_by=[(COL.DUE_DATE, False)],
            tx=tx,
        )  # fmt: skip
        return [r for r in rows if r.total - r.paid > 0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def build_list(
    invoices: list[AccSalesInvoice],
    customers: dict[str, AccCustomer],
    reminders: list[AccReminder],
    as_of: dt.date,
    repeat_days: int,
) -> list[s.DueCustomer]:
    """Groups the open invoices by customer; customers never reminded, or reminded `repeat_days` or more ago, are
    due now. Most overdue first, due-now customers before the rest. Pure, no I/O."""
    by_customer: dict[str, list[AccSalesInvoice]] = {}
    for invoice in invoices:
        by_customer.setdefault(invoice.customer_id, []).append(invoice)
    latest: dict[str, AccReminder] = {}
    counts: dict[str, int] = {}
    for reminder in sorted(reminders, key=lambda r: (r.sent_on, r.creation_date or dt.datetime.min), reverse=True):
        latest.setdefault(reminder.customer_id, reminder)
        counts[reminder.customer_id] = counts.get(reminder.customer_id, 0) + 1
    result: list[s.DueCustomer] = []
    for customer_id, rows in by_customer.items():
        customer = customers.get(customer_id)
        if customer is None:
            continue
        due = [
            s.DueInvoice(
                id=r.id, number=r.number or TEXT.EMPTY, doc_date=r.doc_date, due_date=r.due_date,
                balance=round3(r.total - r.paid), days_overdue=(as_of - r.due_date).days,
            )
            for r in rows
        ]  # fmt: skip
        last = latest.get(customer_id)
        result.append(
            s.DueCustomer(
                customer_id=customer_id, code=customer.code, name=customer.name,
                contact_person=customer.contact_person, phone=customer.phone,
                total_due=total([x.balance for x in due]),
                overdue_amount=total([x.balance for x in due if x.days_overdue > 0]),
                max_days_overdue=max(x.days_overdue for x in due), invoices=due,
                last_reminded_on=last.sent_on if last else None, last_channel=last.channel if last else None,
                reminder_count=counts.get(customer_id, 0),
                due_now=last is None or (as_of - last.sent_on).days >= repeat_days,
            )
        )  # fmt: skip
    result.sort(key=lambda c: (not c.due_now, -c.max_days_overdue, c.name))
    return result


async def due_list(books: Books, as_of: dt.date | None) -> s.ReminderList:
    """Who to remind on `as_of` (default today)."""
    m = Meter(ACC_REMINDERS.METER_LIST)
    try:
        day = as_of or dt.date.today()
        settings = await engine.get_settings(books)
        invoices = await _open_invoices(books, day + dt.timedelta(days=settings.reminder_days_before))
        ids = sorted({x.customer_id for x in invoices})
        if not ids:
            return s.ReminderList(as_of=day, customers=[])
        customers = {c.id: c for c in await query.fetch_all(AccCustomer, _company(books, query.in_(COL.ID, ids)))}
        reminders = await query.fetch_all(AccReminder, _company(books, query.in_(COL.CUSTOMER_ID, ids)))
        return s.ReminderList(
            as_of=day, customers=build_list(invoices, customers, reminders, day, settings.reminder_repeat_days)
        )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def record(books: Books, body: s.ReminderIn) -> s.DueCustomer:
    """Remembers that a customer was reminded today, with what was due, and returns their updated row."""
    m = Meter(ACC_REMINDERS.METER_RECORD)
    try:
        today = dt.date.today()
        async with db.transaction() as tx:
            customer = await query.fetch_one(AccCustomer, _company(books, query.eq(COL.ID, body.customer_id)), tx=tx)
            if customer is None:
                raise NotFoundError(ACC_REMINDERS.MSG_CUSTOMER_NOT_FOUND)
            settings = await engine.get_settings(books, tx=tx)
            until = today + dt.timedelta(days=settings.reminder_days_before)
            invoices = await _open_invoices(books, until, customer.id, tx)
            if not invoices:
                raise BadRequestError(ACC_REMINDERS.MSG_NOTHING_DUE.format(name=customer.name))
            amount = total([x.total - x.paid for x in invoices])
            await query.insert(
                AccReminder,
                dict(
                    id=new_id(IDS.ACC_REMINDER_PREFIX), company_id=books.company_id, customer_id=customer.id,
                    sent_on=today, channel=body.channel, amount_due=amount, invoice_count=len(invoices),
                    note=(body.note or TEXT.EMPTY).strip() or None,
                ),
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await activity.record(
                books.caller, action=ACTION.CREATED, module=MODULE_NAME.ACCOUNTS,
                target=ACC_REMINDERS.TARGET_REMINDER.format(code=customer.code),
                details=ACC_REMINDERS.DETAILS_SENT.format(channel=body.channel, amount=amount, count=len(invoices)),
                company_id=books.company_id, tx=tx,
            )  # fmt: skip
            reminders = await query.fetch_all(
                AccReminder, _company(books, query.eq(COL.CUSTOMER_ID, customer.id)), tx=tx
            )
        return build_list(invoices, {customer.id: customer}, reminders, today, settings.reminder_repeat_days)[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
