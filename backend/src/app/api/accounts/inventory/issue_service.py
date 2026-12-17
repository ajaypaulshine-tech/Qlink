"""Material issues: material charged to a job without being billed (clamps, screws, cable ties and other
accessories that are part of a quoted lump sum). The job costing report carries them as a cost of the job.

A line is either a stock item, which leaves the store at its average cost, or a custom item typed on the issue
(name, unit, quantity, cost) that is not held in stock. Custom lines are charged from `cost_account_id`, by default
Direct Job Expenses itself, so a cost already booked there untagged moves onto the job instead of being counted twice.

    Dr Direct Job Expenses (job), one line per item / Cr Inventory (stock lines) + Cr cost account (custom lines)
"""

import datetime as dt
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.inventory import schemas as s
from src.app.api.common import activity
from src.core.artifacts.constants.default import ACC_INVENTORY, ACCOUNTS, ACTION, COL, IDS, MODULE_NAME, TEXT
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.lib.money import ZERO, line_amount, round3
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAccount, AccMaterialIssue, AccMaterialIssueLine


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


async def _get_row(tx: query.Runner, books: Books, issue_id: str) -> AccMaterialIssue:
    """The issue, or 404 (also for another company's)."""
    row = await query.fetch_one(AccMaterialIssue, _company(books, query.eq(COL.ID, issue_id)), tx=tx)
    if row is None:
        raise NotFoundError(ACC_INVENTORY.MSG_ISSUE_NOT_FOUND)
    return row


async def _views(tx: query.Runner, books: Books, rows: list[AccMaterialIssue]) -> list[s.IssueOut]:
    m = Meter(ACC_INVENTORY.METER_ISSUE_VIEWS)
    try:
        lines = await query.fetch_all(
            AccMaterialIssueLine,
            _company(books, query.in_(COL.MATERIAL_ISSUE_ID, [r.id for r in rows])),
            order_by=[(COL.LINE_NO, False)],
            tx=tx,
        )
        by_issue: dict[str, list[s.IssueLineOut]] = {}
        for x in lines:
            by_issue.setdefault(x.material_issue_id, []).append(
                s.IssueLineOut(
                    id=x.id,
                    item_id=x.item_id,
                    item_code=x.item_code,
                    name_en=x.name_en,
                    name_ar=x.name_ar,
                    uom=x.uom,
                    qty=x.qty,
                    unit_cost=x.unit_cost,
                    value=x.value,
                    custom=x.item_id is None,
                )  # fmt: skip
            )
        return [
            s.IssueOut(
                id=r.id,
                number=r.number,
                date=r.doc_date,
                job_id=r.job_id,
                issued_to=r.issued_to,
                notes=r.notes,
                cost_account_id=r.cost_account_id,
                lines=by_issue.get(r.id, []),
                total=r.total,
                status=r.status,
                created_at=r.creation_date,
                created_by=r.created_by,
                cancelled_at=r.cancelled_at,
                cancel_reason=r.cancel_reason,
            )  # fmt: skip
            for r in rows
        ]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_issues(books: Books, job_id: str | None) -> list[s.IssueOut]:
    m = Meter(ACC_INVENTORY.METER_ISSUE_LIST)
    try:
        rows = await query.fetch_all(AccMaterialIssue, _company(books, query.eq_if(COL.JOB_ID, job_id)))
        rows.sort(key=lambda r: (r.doc_date, r.number), reverse=True)
        return await _views(None, books, rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_issue(books: Books, issue_id: str) -> s.IssueOut:
    m = Meter(ACC_INVENTORY.METER_ISSUE_GET)
    try:
        return (await _views(None, books, [await _get_row(None, books, issue_id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _custom_cost(n: int, line: s.IssueLineIn) -> tuple[str, str, Decimal, Decimal]:
    """Name, unit, unit cost and value of a custom line. The value wins when both are given. Pure validation."""
    name = (line.description or TEXT.EMPTY).strip()
    if not name:
        raise BadRequestError(ACC_INVENTORY.MSG_CUSTOM_NAME.format(n=n))
    if line.value is not None:
        value = round3(line.value)
        unit_cost = round3(value / line.qty)
    elif line.unit_cost is not None:
        unit_cost = round3(line.unit_cost)
        value = line_amount(line.qty, unit_cost)
    else:
        raise BadRequestError(ACC_INVENTORY.MSG_CUSTOM_COST.format(n=n))
    uom = (line.uom or TEXT.EMPTY).strip() or ACC_INVENTORY.DEFAULT_UOM
    return name, uom, unit_cost, value


async def _cost_account(tx: query.Runner, books: Books, account_id: str | None) -> AccAccount:
    """The account custom lines are charged from: the one chosen, or Direct Job Expenses."""
    m = Meter(ACC_INVENTORY.METER_ISSUE_COST_ACCOUNT)
    try:
        if not account_id:
            return (await engine.system_accounts(books, tx=tx))[ACCOUNTS.SYS_PURCHASES_EXPENSE]
        account = await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, account_id)), tx=tx)
        if account is None:
            raise BadRequestError(ACC_INVENTORY.MSG_COST_ACCOUNT)
        return account
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_issue(books: Books, body: s.IssueIn) -> s.IssueOut:
    m = Meter(ACC_INVENTORY.METER_ISSUE_CREATE)
    try:
        async with db.transaction() as tx:
            await engine.assert_open_period(tx, books, body.date)
            if not body.job_id:
                raise BadRequestError(ACC_INVENTORY.MSG_ISSUE_JOB)
            job = await engine.open_job(tx, books, body.job_id)
            if not body.lines:
                raise BadRequestError(ACC_INVENTORY.MSG_ISSUE_EMPTY)
            stock_ids = [x.item_id for x in body.lines if x.item_id]
            if len(set(stock_ids)) != len(stock_ids):
                raise BadRequestError(ACC_INVENTORY.MSG_DUPLICATE)
            has_custom = len(stock_ids) < len(body.lines)
            cost_account = await _cost_account(tx, books, body.cost_account_id) if has_custom else None
            issue_id = new_id(IDS.ACC_MATERIAL_ISSUE_PREFIX)
            number = await engine.next_number(tx, books, ACCOUNTS.MATERIAL_ISSUE)
            meta = engine.MovementMeta(
                date=body.date, doc_type=ACCOUNTS.MATERIAL_ISSUE, source_id=issue_id, number=number,
                party_name=job.code,
            )  # fmt: skip
            locked = {x: await engine.lock_item(tx, books, x) for x in sorted(set(stock_ids))}
            await query.insert(
                AccMaterialIssue,
                dict(
                    id=issue_id, company_id=books.company_id, number=number, doc_date=body.date, job_id=job.id,
                    issued_to=(body.issued_to or TEXT.EMPTY).strip() or None,
                    notes=(body.notes or TEXT.EMPTY).strip() or None, total=ZERO, status=ACCOUNTS.POSTED,
                    cost_account_id=cost_account.id if cost_account else None,
                ),
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            accounts = await engine.system_accounts(books, tx=tx)
            entry: list[engine.EntryLine] = []
            stock_total = custom_total = ZERO
            for position, line in enumerate(body.lines, start=1):
                if line.item_id:
                    item = locked[line.item_id]
                    if item.kind != ACCOUNTS.KIND_STOCK:
                        raise BadRequestError(ACC_INVENTORY.MSG_SERVICE.format(code=item.code))
                    _, unit_cost = await engine.stock_out(tx, books, item, line.qty, meta)
                    value = line_amount(line.qty, unit_cost)
                    stock_total += value
                    row = dict(
                        item_id=item.id, item_code=item.code, name_en=item.name_en, name_ar=item.name_ar, uom=item.uom
                    )
                    memo = ACC_INVENTORY.ISSUE_MEMO.format(
                        code=item.code, name=item.name_en, qty=format(line.qty.normalize(), ACCOUNTS.FMT_PLAIN)
                    )
                else:
                    name, uom, unit_cost, value = _custom_cost(position, line)
                    custom_total += value
                    row = dict(name_en=name, uom=uom)
                    memo = ACC_INVENTORY.ISSUE_MEMO_CUSTOM.format(
                        name=name, qty=format(line.qty.normalize(), ACCOUNTS.FMT_PLAIN)
                    )
                await query.insert(
                    AccMaterialIssueLine,
                    dict(
                        id=new_id(IDS.ACC_LINE_PREFIX), company_id=books.company_id, material_issue_id=issue_id,
                        line_no=position, qty=line.qty, unit_cost=unit_cost, value=value, **row,
                    ),
                    actor=books.actor,
                    tx=tx,
                )  # fmt: skip
                if value:
                    entry.append(
                        engine.EntryLine(
                            account_id=accounts[ACCOUNTS.SYS_PURCHASES_EXPENSE].id, debit=value, job_id=job.id,
                            memo=memo[: ACC_INVENTORY.MEMO_MAX],
                        )
                    )  # fmt: skip
            if stock_total:
                entry.append(engine.EntryLine(account_id=accounts[ACCOUNTS.SYS_INVENTORY].id, credit=stock_total))
            if custom_total and cost_account:
                entry.append(engine.EntryLine(account_id=cost_account.id, credit=custom_total))
            total = stock_total + custom_total
            if total:
                await engine.post(
                    tx, books, date=body.date, doc_type=ACCOUNTS.MATERIAL_ISSUE, source_id=issue_id, number=number,
                    narration=ACC_INVENTORY.ISSUE_NARRATION.format(job=job.code), lines=entry,
                )  # fmt: skip
            await query.update(
                AccMaterialIssue, dict(total=total), [query.eq(COL.ID, issue_id)], actor=books.actor, tx=tx
            )
            await activity.record(
                books.caller, action=ACTION.CREATED, module=MODULE_NAME.ACCOUNTS,
                target=ACC_INVENTORY.ISSUE_TARGET.format(number=number),
                details=ACC_INVENTORY.ISSUE_DETAILS.format(job=job.code, total=total),
                company_id=books.company_id, tx=tx,
            )  # fmt: skip
            return (await _views(tx, books, [await _get_row(tx, books, issue_id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def cancel_issue(books: Books, issue_id: str, body: s.CancelIn) -> s.IssueOut:
    """The material comes back to the store at the cost it left at, and the entry is reversed."""
    m = Meter(ACC_INVENTORY.METER_ISSUE_CANCEL)
    try:
        async with db.transaction() as tx:
            row = await _get_row(tx, books, issue_id)
            if row.status != ACCOUNTS.POSTED:
                raise ConflictError(ACC_INVENTORY.MSG_ONLY_POSTED)
            reason = body.reason.strip()
            if len(reason) < ACCOUNTS.CANCEL_REASON_MIN:
                raise BadRequestError(ACC_INVENTORY.MSG_CANCEL_REASON)
            today = dt.date.today()
            await engine.assert_open_period(tx, books, today)
            meta = engine.MovementMeta(
                date=today, doc_type=ACCOUNTS.MATERIAL_ISSUE, source_id=row.id,
                number=ACC_INVENTORY.CANCELLED_SUFFIX.format(number=row.number), party_name=row.number,
            )  # fmt: skip
            lines = await query.fetch_all(
                AccMaterialIssueLine,
                _company(books, query.eq(COL.MATERIAL_ISSUE_ID, row.id)),
                order_by=[(COL.LINE_NO, False)],
                tx=tx,
            )
            # Only stock lines go back to the store; custom lines are undone by the reversed entry alone.
            stock = [x for x in lines if x.item_id]
            locked = {x: await engine.lock_item(tx, books, x) for x in sorted({y.item_id for y in stock if y.item_id})}
            for line in stock:
                if line.item_id:
                    await engine.stock_in(tx, books, locked[line.item_id], line.qty, line.unit_cost, meta)
            await engine.reverse_entries(tx, books, row.id, row.number)
            await query.update(
                AccMaterialIssue,
                dict(status=ACCOUNTS.CANCELLED, cancelled_at=dt.datetime.now(dt.UTC), cancel_reason=reason),
                [query.eq(COL.ID, row.id)],
                actor=books.actor,
                tx=tx,
            )
            await activity.record(
                books.caller, action=ACTION.CANCELLED, module=MODULE_NAME.ACCOUNTS,
                target=ACC_INVENTORY.ISSUE_TARGET.format(number=row.number), details=reason,
                company_id=books.company_id, tx=tx,
            )  # fmt: skip
            return (await _views(tx, books, [await _get_row(tx, books, row.id)]))[0]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
