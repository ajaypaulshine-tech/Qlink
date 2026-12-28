"""Accounts masters (ACCOUNTS_API 6.1-6.3, 9.1, 9.4). Mirrors the frontend mock's `setup.service.ts`."""

import json
from dataclasses import dataclass
from decimal import Decimal

from src.app.api.accounts import engine
from src.app.api.accounts.access import Books
from src.app.api.accounts.fx import service as fx_service
from src.app.api.accounts.setup import schemas as s
from src.app.api.common import activity, tenancy
from src.core.artifacts.constants.default import (
    ACC_FX,
    ACC_SETUP,
    ACCOUNTS,
    ACTION,
    COL,
    COMPANIES,
    IDS,
    MODULE_NAME,
    STATE,
)
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError, UpstreamError
from src.core.lib import db, query
from src.core.lib.cognitive import TranslationClient, get_llm, track_usage
from src.core.lib.money import ZERO, line_amount, to_decimal
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import (
    AccAccount,
    AccCustomer,
    AccItem,
    AccJob,
    AccJournalLine,
    AccNumberSeries,
    AccSettings,
    AccStockMovement,
    AccVehicle,
    AccVendor,
)
from src.db.models.attendance import Employee
from src.db.models.company import Company


async def _log(books: Books, action: str, target: str, tx: query.Runner, details: str | None = None) -> None:
    await activity.record(
        books.caller, action=action, module=MODULE_NAME.ACCOUNTS, target=target, details=details,
        company_id=books.company_id, tx=tx,
    )  # fmt: skip


def _company(books: Books, *conds: query.Cond | None) -> list[query.Cond | None]:
    return [query.eq(COL.COMPANY_ID, books.company_id), *conds]


async def _assert_unique_code(
    model: type[query.Entity], books: Books, code: str, label: str, tx: query.Runner, except_id: str | None = None
) -> str:
    """The trimmed code, or 409 DUPLICATE_CODE when another record of the company already uses it."""
    m = Meter(ACC_SETUP.METER_UNIQUE)
    try:
        clean = code.strip()
        if not clean:
            raise BadRequestError(ACC_SETUP.MSG_CODE_REQUIRED.format(label=label))
        clash = await query.fetch_one(model, _company(books, query.eq_ci(COL.CODE, clean)), tx=tx)
        if clash is not None and clash.id != except_id:
            raise ConflictError(
                ACC_SETUP.MSG_CODE_USED.format(label=label, code=clean), code=ACCOUNTS.CODE_DUPLICATE_CODE
            )
        return clean
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Chart of accounts ────────────────────────────────────────────────────────


async def list_chart(books: Books) -> list[s.AccountOut]:
    m = Meter(ACC_SETUP.METER_CHART_LIST)
    try:
        rows = await query.fetch_all(AccAccount, _company(books), order_by=[(COL.CODE, False)])
        return [s.AccountOut.of(r) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def chart_balances(books: Books, as_of: str | None) -> dict[str, Decimal]:
    """Balance (debit minus credit) of every account that has postings."""
    m = Meter(ACC_SETUP.METER_CHART_BALANCES)
    try:
        rows = await db.fetch_all(
            ACC_SETUP.SQL_BALANCES, dict(company_id=books.company_id, as_of=as_of), name=ACC_SETUP.METER_BALANCES_SQL
        )
        return {r[COL.ACCOUNT_ID]: to_decimal(r[COL.BALANCE]) for r in rows}
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def _validate_parent(books: Books, body: s.AccountIn, tx: query.Runner, self_id: str | None = None) -> None:
    m = Meter(ACC_SETUP.METER_PARENT)
    try:
        if not body.parent_id:
            return
        parent = await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, body.parent_id)), tx=tx)
        if parent is None:
            raise BadRequestError(ACC_SETUP.MSG_PARENT_NOT_FOUND)
        if not parent.is_group:
            raise BadRequestError(ACC_SETUP.MSG_PARENT_NOT_GROUP.format(name=parent.name))
        if parent.type != body.type:
            raise BadRequestError(ACC_SETUP.MSG_PARENT_TYPE.format(type=body.type.lower()))
        walker: AccAccount | None = parent
        while walker is not None:
            if walker.id == self_id:
                raise BadRequestError(ACC_SETUP.MSG_PARENT_CYCLE)
            walker = (
                await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, walker.parent_id)), tx=tx)
                if walker.parent_id
                else None
            )
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _bank_values(body: s.AccountIn) -> dict[str, object]:
    details = body.bank_details if body.is_bank else None
    return {
        COL.IS_BANK: body.is_bank,
        COL.BANK_NAME: details.bank_name if details else None,
        COL.BANK_ACCOUNT_NUMBER: details.account_number if details else None,
        COL.IBAN: details.iban if details else None,
    }


async def _get_account(books: Books, account_id: str, tx: query.Runner) -> AccAccount:
    account = await query.fetch_one(AccAccount, _company(books, query.eq(COL.ID, account_id)), tx=tx)
    if account is None:
        raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=ACC_SETUP.LABEL_ACCOUNT))
    return account


async def create_account(books: Books, body: s.AccountIn) -> s.AccountOut:
    m = Meter(ACC_SETUP.METER_CHART_CREATE)
    try:
        async with db.transaction() as tx:
            code = await _assert_unique_code(AccAccount, books, body.code, ACC_SETUP.LABEL_ACCOUNT, tx)
            if not body.name.strip():
                raise BadRequestError(ACC_SETUP.MSG_NAME_REQUIRED.format(label=ACC_SETUP.LABEL_ACCOUNT))
            await _validate_parent(books, body, tx)
            account_id = new_id(IDS.ACC_ACCOUNT_PREFIX)
            await query.insert(
                AccAccount,
                {
                    COL.ID: account_id, COL.COMPANY_ID: books.company_id, COL.CODE: code, COL.NAME: body.name.strip(),
                    COL.TYPE: body.type, COL.PARENT_ID: body.parent_id, COL.IS_GROUP: body.is_group,
                    COL.STATUS: STATE.ACTIVE, **_bank_values(body),
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await _log(books, ACTION.CREATED, ACC_SETUP.TARGET_ACCOUNT.format(code=code, name=body.name.strip()), tx)
            return s.AccountOut.of(await _get_account(books, account_id, tx))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_account(books: Books, account_id: str, body: s.AccountIn) -> s.AccountOut:
    m = Meter(ACC_SETUP.METER_CHART_UPDATE)
    try:
        async with db.transaction() as tx:
            account = await _get_account(books, account_id, tx)
            code = await _assert_unique_code(AccAccount, books, body.code, ACC_SETUP.LABEL_ACCOUNT, tx, account_id)
            await _validate_parent(books, body, tx, account_id)
            if account.system_key and body.type != account.type:
                raise BadRequestError(ACC_SETUP.MSG_SYSTEM_TYPE)
            if body.is_group != account.is_group:
                used = await query.exists(AccJournalLine, _company(books, query.eq(COL.ACCOUNT_ID, account_id)), tx=tx)
                has_children = await query.exists(
                    AccAccount, _company(books, query.eq(COL.PARENT_ID, account_id)), tx=tx
                )
                if used or has_children:
                    raise ConflictError(ACC_SETUP.MSG_GROUP_SWITCH)
            if body.status == STATE.INACTIVE and account.system_key:
                raise ConflictError(ACC_SETUP.MSG_SYSTEM_INACTIVE)
            await query.update(
                AccAccount,
                {
                    COL.CODE: code, COL.NAME: body.name.strip(), COL.TYPE: body.type, COL.PARENT_ID: body.parent_id,
                    COL.IS_GROUP: body.is_group, COL.STATUS: body.status or account.status, **_bank_values(body),
                },
                [query.eq(COL.ID, account_id)],
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await _log(books, ACTION.UPDATED, ACC_SETUP.TARGET_ACCOUNT.format(code=code, name=body.name.strip()), tx)
            return s.AccountOut.of(await _get_account(books, account_id, tx))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def delete_account(books: Books, account_id: str) -> None:
    m = Meter(ACC_SETUP.METER_CHART_DELETE)
    try:
        async with db.transaction() as tx:
            account = await _get_account(books, account_id, tx)
            if account.system_key:
                raise ConflictError(ACC_SETUP.MSG_SYSTEM_DELETE)
            if await query.exists(AccAccount, _company(books, query.eq(COL.PARENT_ID, account_id)), tx=tx):
                raise ConflictError(ACC_SETUP.MSG_HAS_CHILDREN)
            if await query.exists(AccJournalLine, _company(books, query.eq(COL.ACCOUNT_ID, account_id)), tx=tx):
                raise ConflictError(ACC_SETUP.MSG_HAS_POSTINGS)
            await query.soft_delete(AccAccount, [query.eq(COL.ID, account_id)], actor=books.actor, tx=tx)
            await _log(books, ACTION.DELETED, ACC_SETUP.TARGET_ACCOUNT.format(code=account.code, name=account.name), tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Customers and vendors ────────────────────────────────────────────────────


@dataclass(frozen=True)
class PartyKind:
    """What differs between customers and vendors."""

    model: type[AccCustomer] | type[AccVendor]
    label: str
    control_key: str
    id_prefix: str
    balances_sql: str


def _party_config(kind: str) -> PartyKind:
    """The customer or vendor settings. Pure lookup."""
    if kind == ACC_SETUP.KIND_CUSTOMER:
        return PartyKind(
            AccCustomer, ACC_SETUP.LABEL_CUSTOMER, ACCOUNTS.SYS_RECEIVABLES, IDS.ACC_CUSTOMER_PREFIX,
            ACC_SETUP.SQL_PARTY_BALANCES_CUSTOMER,
        )  # fmt: skip
    return PartyKind(
        AccVendor,
        ACC_SETUP.LABEL_VENDOR,
        ACCOUNTS.SYS_PAYABLES,
        IDS.ACC_VENDOR_PREFIX,
        ACC_SETUP.SQL_PARTY_BALANCES_VENDOR,
    )


async def party_balances(books: Books, kind: str) -> dict[str, Decimal]:
    """What each party owes us (customer) or we owe them (vendor): positive when owed."""
    m = Meter(ACC_SETUP.METER_PARTY_LIST)
    try:
        cfg = _party_config(kind)
        control = (await engine.system_accounts(books))[cfg.control_key]
        rows = await db.fetch_all(
            cfg.balances_sql,
            dict(company_id=books.company_id, account_id=control.id),
            name=ACC_SETUP.METER_BALANCES_SQL,
        )
        sign = 1 if kind == ACC_SETUP.KIND_CUSTOMER else -1
        return {r[COL.PARTY_ID]: to_decimal(r[COL.BALANCE]) * sign + ZERO for r in rows}
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_parties(books: Books, kind: str, search: str | None, status: str | None) -> list[s.PartyWithBalance]:
    m = Meter(ACC_SETUP.METER_PARTY_LIST)
    try:
        rows = await query.fetch_all(
            _party_config(kind).model,
            _company(books, query.eq_if(COL.STATUS, status), query.search([COL.CODE, COL.NAME], search)),
            order_by=[(COL.CODE, False)],
        )
        balances = await party_balances(books, kind)
        return [s.PartyWithBalance(party=s.PartyOut.of(r, kind), balance=balances.get(r.id, ZERO)) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_party_row(books: Books, kind: str, party_id: str, tx: query.Runner = None) -> AccCustomer | AccVendor:
    """The party row, or 404 (also used by Sales and Purchases to validate a document's party)."""
    cfg = _party_config(kind)
    model, label = cfg.model, cfg.label
    row = await query.fetch_one(model, _company(books, query.eq(COL.ID, party_id)), tx=tx)
    if row is None:
        raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=label))
    return row


async def get_party(books: Books, kind: str, party_id: str) -> s.PartyWithBalance:
    m = Meter(ACC_SETUP.METER_PARTY_GET)
    try:
        row = await get_party_row(books, kind, party_id)
        balance = (await party_balances(books, kind)).get(party_id, ZERO)
        return s.PartyWithBalance(party=s.PartyOut.of(row, kind), balance=balance)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def sync_opening(
    tx: query.Runner, books: Books, kind: str, party: AccCustomer | AccVendor, previous: Decimal
) -> None:
    """The opening balance is a posting against Opening Balance Equity; a change posts only the difference."""
    m = Meter(ACC_SETUP.METER_PARTY_OPENING)
    try:
        diff = party.opening_balance - previous
        if diff == 0:
            return
        accounts = await engine.system_accounts(books, tx=tx)
        control = accounts[_party_config(kind).control_key]
        equity = accounts[ACCOUNTS.SYS_OPENING_EQUITY]
        amount = abs(diff)
        customer = kind == ACC_SETUP.KIND_CUSTOMER
        debit_party = (diff > 0) if customer else (diff < 0)
        party_line = engine.EntryLine(
            account_id=control.id, debit=amount if debit_party else ZERO, credit=ZERO if debit_party else amount,
            customer_id=party.id if customer else None, vendor_id=None if customer else party.id,
        )  # fmt: skip
        other = engine.EntryLine(account_id=equity.id, debit=party_line.credit, credit=party_line.debit)
        await engine.post(
            tx, books, date=await engine.cutover_date(books, tx=tx), doc_type=ACCOUNTS.OPENING,
            source_id=ACC_SETUP.SOURCE_OPENING.format(id=party.id),
            number=await engine.next_number(tx, books, ACCOUNTS.OPENING),
            narration=ACC_SETUP.NARRATION_OPENING_PARTY.format(name=party.name), lines=[party_line, other],
        )  # fmt: skip
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _party_values(body: s.PartyIn, code: str) -> dict[str, object]:
    """Column values of a party body. Pure mapping."""
    currency = (
        {COL.CURRENCY_CODE: body.currency_code or ACC_FX.BASE} if COL.CURRENCY_CODE in body.model_fields_set else {}
    )
    return {
        COL.CODE: code, COL.NAME: body.name.strip(), COL.CONTACT_PERSON: body.contact_person, COL.PHONE: body.phone,
        COL.EMAIL: body.email, COL.ADDRESS: body.address, COL.REGISTRATION_NO: body.registration_no,
        COL.PAYMENT_TERMS_DAYS: body.payment_terms_days, COL.OPENING_BALANCE: body.opening_balance,
        **currency,
    }  # fmt: skip


async def create_party(books: Books, kind: str, body: s.PartyIn) -> s.PartyOut:
    m = Meter(ACC_SETUP.METER_PARTY_CREATE)
    try:
        cfg = _party_config(kind)
        model, label, prefix = cfg.model, cfg.label, cfg.id_prefix
        async with db.transaction() as tx:
            code = await _assert_unique_code(model, books, body.code, label, tx)
            if not body.name.strip():
                raise BadRequestError(ACC_SETUP.MSG_NAME_REQUIRED.format(label=label))
            if not fx_service.is_base(body.currency_code):
                await fx_service.currency(books, body.currency_code, tx)
            party_id = new_id(prefix)
            await query.insert(
                model,
                {
                    COL.ID: party_id,
                    COL.COMPANY_ID: books.company_id,
                    COL.STATUS: STATE.ACTIVE,
                    **_party_values(body, code),
                },
                actor=books.actor,
                tx=tx,
            )
            party = await get_party_row(books, kind, party_id, tx)
            await sync_opening(tx, books, kind, party, ZERO)
            await _log(
                books, ACTION.CREATED, ACC_SETUP.TARGET_PARTY.format(label=label, code=code, name=party.name), tx
            )
            return s.PartyOut.of(party, kind)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_party(books: Books, kind: str, party_id: str, body: s.PartyIn) -> s.PartyOut:
    m = Meter(ACC_SETUP.METER_PARTY_UPDATE)
    try:
        cfg = _party_config(kind)
        model, label = cfg.model, cfg.label
        async with db.transaction() as tx:
            before = await get_party_row(books, kind, party_id, tx)
            code = await _assert_unique_code(model, books, body.code, label, tx, party_id)
            if not fx_service.is_base(body.currency_code):
                await fx_service.currency(books, body.currency_code, tx)
            values = {**_party_values(body, code), COL.STATUS: body.status or before.status}
            await query.update(model, values, [query.eq(COL.ID, party_id)], actor=books.actor, tx=tx)
            party = await get_party_row(books, kind, party_id, tx)
            await sync_opening(tx, books, kind, party, before.opening_balance)
            await _log(
                books, ACTION.UPDATED, ACC_SETUP.TARGET_PARTY.format(label=label, code=code, name=party.name), tx
            )
            return s.PartyOut.of(party, kind)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Items ────────────────────────────────────────────────────────────────────


async def list_items(books: Books, search: str | None, kind: str | None, status: str | None) -> list[s.ItemOut]:
    m = Meter(ACC_SETUP.METER_ITEM_LIST)
    try:
        rows = await query.fetch_all(
            AccItem,
            _company(
                books, query.eq_if(COL.KIND, kind), query.eq_if(COL.STATUS, status),
                query.search([COL.CODE, COL.NAME_EN, COL.NAME_AR], search),
            ),
            order_by=[(COL.CODE, False)],
        )  # fmt: skip
        margin = books.can(ACCOUNTS.PERM_VIEW_MARGIN)
        return [s.ItemOut.of(r, margin=margin) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def get_item(books: Books, item_id: str, tx: query.Runner = None) -> AccItem:
    """The item row, or 404 (shared by every document that carries items)."""
    item = await query.fetch_one(AccItem, _company(books, query.eq(COL.ID, item_id)), tx=tx)
    if item is None:
        raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=ACC_SETUP.LABEL_ITEM))
    return item


async def _reorder_values(books: Books, body: s.ItemIn, tx: query.Runner) -> dict:
    """The reorder fields the request sent (an older client or an import sends none: they stay as they are). Service
    items take no reorder alert; the preferred vendor must be the company's."""
    m = Meter(ACC_SETUP.METER_ITEM_REORDER)
    try:
        sent = body.model_fields_set & {COL.REORDER_LEVEL, COL.REORDER_QTY, COL.PREFERRED_VENDOR_ID}
        stock = body.kind == ACCOUNTS.KIND_STOCK
        values = {key: getattr(body, key) if stock else None for key in sent}
        vendor_id = values.get(COL.PREFERRED_VENDOR_ID) or None
        if COL.PREFERRED_VENDOR_ID in values:
            values[COL.PREFERRED_VENDOR_ID] = vendor_id
        if vendor_id and not await query.exists(AccVendor, _company(books, query.eq(COL.ID, vendor_id)), tx=tx):
            raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=ACC_SETUP.LABEL_VENDOR))
        return values
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def create_item(books: Books, body: s.ItemIn) -> s.ItemOut:
    m = Meter(ACC_SETUP.METER_ITEM_CREATE)
    try:
        async with db.transaction() as tx:
            code = await _assert_unique_code(AccItem, books, body.code, ACC_SETUP.LABEL_ITEM, tx)
            stock = body.kind == ACCOUNTS.KIND_STOCK
            opening_qty = (body.opening_qty or ZERO) if stock else ZERO
            opening_rate = body.opening_rate if body.opening_rate is not None else body.purchase_price
            item_id = new_id(IDS.ACC_ITEM_PREFIX)
            await query.insert(
                AccItem,
                {
                    COL.ID: item_id, COL.COMPANY_ID: books.company_id, COL.CODE: code,
                    COL.NAME_EN: body.name_en.strip(), COL.NAME_AR: body.name_ar.strip(), COL.KIND: body.kind,
                    COL.UOM: body.uom.strip() or ACC_SETUP.DEFAULT_UOM, COL.PURCHASE_PRICE: body.purchase_price,
                    COL.SELLING_PRICE: body.selling_price, COL.OPENING_QTY: opening_qty, COL.OPENING_RATE: opening_rate,
                    COL.STATUS: STATE.ACTIVE, **await _reorder_values(books, body, tx),
                },
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            if opening_qty > 0:
                date = await engine.cutover_date(books, tx=tx)
                number = await engine.next_number(tx, books, ACCOUNTS.OPENING)
                item = await engine.lock_item(tx, books, item_id)
                meta = engine.MovementMeta(
                    date=date, doc_type=ACCOUNTS.OPENING, source_id=ACC_SETUP.SOURCE_OPENING.format(id=item_id),
                    number=number, party_name=ACC_SETUP.PARTY_NAME_OPENING_STOCK,
                )  # fmt: skip
                await engine.stock_in(tx, books, item, opening_qty, opening_rate, meta)
                accounts = await engine.system_accounts(books, tx=tx)
                value = line_amount(opening_qty, opening_rate)
                await engine.post(
                    tx, books, date=date, doc_type=ACCOUNTS.OPENING, source_id=meta.source_id, number=number,
                    narration=ACC_SETUP.NARRATION_OPENING_STOCK.format(code=code),
                    lines=[
                        engine.EntryLine(account_id=accounts[ACCOUNTS.SYS_INVENTORY].id, debit=value),
                        engine.EntryLine(account_id=accounts[ACCOUNTS.SYS_OPENING_EQUITY].id, credit=value),
                    ],
                )  # fmt: skip
            await _log(books, ACTION.CREATED, ACC_SETUP.TARGET_ITEM.format(code=code, name=body.name_en.strip()), tx)
            return s.ItemOut.of(await get_item(books, item_id, tx), margin=books.can(ACCOUNTS.PERM_VIEW_MARGIN))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_item(books: Books, item_id: str, body: s.ItemIn) -> s.ItemOut:
    m = Meter(ACC_SETUP.METER_ITEM_UPDATE)
    try:
        async with db.transaction() as tx:
            item = await get_item(books, item_id, tx)
            code = await _assert_unique_code(AccItem, books, body.code, ACC_SETUP.LABEL_ITEM, tx, item_id)
            if body.kind != item.kind and await query.exists(AccStockMovement, [query.eq(COL.ITEM_ID, item_id)], tx=tx):
                raise ConflictError(ACC_SETUP.MSG_KIND_CHANGE)
            await query.update(
                AccItem,
                {
                    COL.CODE: code, COL.NAME_EN: body.name_en.strip(), COL.NAME_AR: body.name_ar.strip(),
                    COL.KIND: body.kind, COL.UOM: body.uom.strip() or item.uom, COL.PURCHASE_PRICE: body.purchase_price,
                    COL.SELLING_PRICE: body.selling_price, COL.STATUS: body.status or item.status,
                    **await _reorder_values(books, body, tx),
                },
                [query.eq(COL.ID, item_id)],
                actor=books.actor,
                tx=tx,
            )  # fmt: skip
            await _log(books, ACTION.UPDATED, ACC_SETUP.TARGET_ITEM.format(code=code, name=body.name_en.strip()), tx)
            return s.ItemOut.of(await get_item(books, item_id, tx), margin=books.can(ACCOUNTS.PERM_VIEW_MARGIN))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _is_arabic(text: str) -> bool:
    """Pure check, runs inside the caller's try."""
    # R07: technical - checks the LLM answer is in Arabic script before it is offered; the user still reviews it
    return any(ACC_SETUP.ARABIC_FROM <= ch <= ACC_SETUP.ARABIC_TO for ch in text)


async def _translate_with_llm(english: list[str]) -> list[str]:
    """Fallback when no translation key is set. get_llm raises 503 when the LLM is not configured either."""
    m = Meter(ACC_SETUP.METER_ITEM_TRANSLATE_LLM)
    try:
        translator = get_llm().with_params(temperature=0, system_prompt=ACC_SETUP.TRANSLATE_PROMPT)
        with track_usage(operation=ACC_SETUP.METER_ITEM_TRANSLATE):
            answer = await translator.with_structured_output(s.ArabicNames).ainvoke(json.dumps(english))
        return answer.names
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def translate_item_names(body: s.TranslateIn, translator: TranslationClient | None) -> s.TranslateOut:
    """Suggested Arabic names for English item names: Google Translate when its key is set, else the LLM.
    Nothing is saved: the form shows the suggestion and the user can change it before saving the item."""
    m = Meter(ACC_SETUP.METER_ITEM_TRANSLATE)
    try:
        english = [name.strip() for name in body.names]
        if translator is not None:
            answer = await translator.translate(english, source=ACC_SETUP.LANG_EN, target=ACC_SETUP.LANG_AR)
        else:
            answer = await _translate_with_llm(english)
        names = [name.strip() for name in answer]
        if len(names) != len(english) or not all(_is_arabic(name) for name in names):
            raise UpstreamError(ACC_SETUP.MSG_TRANSLATE_INCOMPLETE)
        return s.TranslateOut(names=names)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Jobs ─────────────────────────────────────────────────────────────────────


async def list_jobs(books: Books) -> list[s.JobOut]:
    m = Meter(ACC_SETUP.METER_JOB_LIST)
    try:
        rows = await query.fetch_all(AccJob, _company(books), order_by=[(COL.CODE, True)])
        return [s.JobOut.of(r) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def save_job(books: Books, body: s.JobIn, job_id: str | None) -> s.JobOut:
    m = Meter(ACC_SETUP.METER_JOB_SAVE)
    try:
        async with db.transaction() as tx:
            code = await _assert_unique_code(AccJob, books, body.code, ACC_SETUP.LABEL_JOB, tx, job_id)
            if not body.name.strip():
                raise BadRequestError(ACC_SETUP.MSG_NAME_REQUIRED.format(label=ACC_SETUP.LABEL_JOB))
            if body.customer_id:
                await get_party_row(books, ACC_SETUP.KIND_CUSTOMER, body.customer_id, tx)
            values = {
                COL.CODE: code,
                COL.NAME: body.name.strip(),
                COL.CUSTOMER_ID: body.customer_id,
                COL.STATUS: body.status,
            }
            if job_id:
                if not await query.exists(AccJob, _company(books, query.eq(COL.ID, job_id)), tx=tx):
                    raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=ACC_SETUP.LABEL_JOB))
                await query.update(AccJob, values, [query.eq(COL.ID, job_id)], actor=books.actor, tx=tx)
                action = ACTION.UPDATED
            else:
                job_id = new_id(IDS.ACC_JOB_PREFIX)
                new_row = {COL.ID: job_id, COL.COMPANY_ID: books.company_id, **values}
                await query.insert(AccJob, new_row, actor=books.actor, tx=tx)
                action = ACTION.CREATED
            await _log(books, action, ACC_SETUP.TARGET_JOB.format(code=code), tx)
            return s.JobOut.of(await query.fetch_one(AccJob, [query.eq(COL.ID, job_id)], tx=tx))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Vehicles and employees (expense tags) ───────────────────────────────────


async def list_vehicles(books: Books) -> list[s.VehicleOut]:
    m = Meter(ACC_SETUP.METER_VEHICLE_LIST)
    try:
        rows = await query.fetch_all(AccVehicle, _company(books), order_by=[(COL.CODE, False)])
        return [s.VehicleOut.of(r) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def save_vehicle(books: Books, body: s.VehicleIn, vehicle_id: str | None) -> s.VehicleOut:
    """A vehicle (plate number, make and model, usual driver). Inactive vehicles take no new expenses."""
    m = Meter(ACC_SETUP.METER_VEHICLE_SAVE)
    try:
        async with db.transaction() as tx:
            code = await _assert_unique_code(AccVehicle, books, body.code, ACC_SETUP.LABEL_VEHICLE, tx, vehicle_id)
            if not body.name.strip():
                raise BadRequestError(ACC_SETUP.MSG_NAME_REQUIRED.format(label=ACC_SETUP.LABEL_VEHICLE))
            employee_id = body.employee_id or None
            if employee_id and not await query.exists(Employee, _company(books, query.eq(COL.ID, employee_id)), tx=tx):
                raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=ACC_SETUP.LABEL_EMPLOYEE))
            values = {
                COL.CODE: code,
                COL.NAME: body.name.strip(),
                COL.EMPLOYEE_ID: employee_id,
                COL.STATUS: body.status,
            }
            if vehicle_id:
                if not await query.exists(AccVehicle, _company(books, query.eq(COL.ID, vehicle_id)), tx=tx):
                    raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=ACC_SETUP.LABEL_VEHICLE))
                await query.update(AccVehicle, values, [query.eq(COL.ID, vehicle_id)], actor=books.actor, tx=tx)
                action = ACTION.UPDATED
            else:
                vehicle_id = new_id(IDS.ACC_VEHICLE_PREFIX)
                new_row = {COL.ID: vehicle_id, COL.COMPANY_ID: books.company_id, **values}
                await query.insert(AccVehicle, new_row, actor=books.actor, tx=tx)
                action = ACTION.CREATED
            await _log(books, action, ACC_SETUP.TARGET_VEHICLE.format(code=code), tx)
            return s.VehicleOut.of(await query.fetch_one(AccVehicle, [query.eq(COL.ID, vehicle_id)], tx=tx))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def list_employees(books: Books) -> list[s.EmployeeOut]:
    """Every employee of the books' company, active or not, so old expenses still show who they were for."""
    m = Meter(ACC_SETUP.METER_EMPLOYEE_LIST)
    try:
        rows = await query.fetch_all(Employee, _company(books), order_by=[(COL.EMPLOYEE_CODE, False)])
        return [s.EmployeeOut.of(r) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


# ── Number series and settings ───────────────────────────────────────────────


def _series_out(row: AccNumberSeries) -> s.SeriesOut:
    """Response shape of a series row. Pure mapping."""
    return s.SeriesOut(
        doc_type=row.doc_type, label=row.label, prefix=row.prefix, next_number=row.next_number, padding=row.padding
    )


async def list_series(books: Books) -> list[s.SeriesOut]:
    m = Meter(ACC_SETUP.METER_SERIES_LIST)
    try:
        rows = await query.fetch_all(
            AccNumberSeries, _company(books), order_by=[(COL.CREATION_DATE, False), (COL.ID, False)]
        )
        return [_series_out(r) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_series(books: Books, doc_type: str, body: s.SeriesIn) -> s.SeriesOut:
    m = Meter(ACC_SETUP.METER_SERIES_UPDATE)
    try:
        async with db.transaction() as tx:
            # Lock the row so a document being numbered right now cannot race the change.
            locked = await tx.fetch_one(
                ACCOUNTS.SQL_LOCK_SERIES,
                dict(company_id=books.company_id, doc_type=doc_type),
                name=ACC_SETUP.METER_SERIES_UPDATE,
            )
            if locked is None:
                raise NotFoundError(ACC_SETUP.MSG_NOT_FOUND.format(label=ACC_SETUP.LABEL_SERIES))
            series = await query.fetch_one(AccNumberSeries, [query.eq(COL.ID, locked[COL.ID])], tx=tx)
            prefix = body.prefix.strip()
            same_prefix = _company(books, query.eq_ci(COL.PREFIX, prefix), query.ne(COL.DOC_TYPE, doc_type))
            if await query.exists(AccNumberSeries, same_prefix, tx=tx):
                raise ConflictError(ACC_SETUP.MSG_PREFIX_USED.format(prefix=prefix))
            if body.next_number < series.next_number and prefix == series.prefix:
                raise ConflictError(ACC_SETUP.MSG_SERIES_BACKWARDS.format(value=series.next_number))
            values = {COL.PREFIX: prefix, COL.NEXT_NUMBER: body.next_number, COL.PADDING: body.padding}
            await query.update(AccNumberSeries, values, [query.eq(COL.ID, series.id)], actor=books.actor, tx=tx)
            detail = ACC_SETUP.DETAIL_SERIES.format(prefix=prefix, next=body.next_number)
            await _log(books, ACTION.UPDATED, ACC_SETUP.TARGET_SERIES.format(label=series.label), tx, detail)
            return _series_after(series, prefix, body)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _series_after(series: AccNumberSeries, prefix: str, body: s.SeriesIn) -> s.SeriesOut:
    """The series as it now stands. Pure mapping."""
    return s.SeriesOut(
        doc_type=series.doc_type, label=series.label, prefix=prefix, next_number=body.next_number, padding=body.padding
    )


def _settings_out(row: AccSettings) -> s.SettingsOut:
    """Response shape of the settings row. Pure mapping."""
    return s.SettingsOut(
        allow_negative_stock=row.allow_negative_stock, ageing_buckets=row.ageing_buckets, lock_date=row.lock_date,
        fiscal_year_start_month=row.fiscal_year_start_month, print_logo=row.print_logo,
        print_header=row.print_header, print_footer=row.print_footer, print_accent=row.print_accent,
        print_bank_account_id=row.print_bank_account_id,
    )  # fmt: skip


async def get_settings(books: Books) -> s.SettingsOut:
    m = Meter(ACC_SETUP.METER_SETTINGS_GET)
    try:
        return _settings_out(await engine.get_settings(books))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def print_company(books: Books) -> s.PrintCompanyOut:
    """The caller's own company, for document headers. Always the books' company, never one named in the request."""
    m = Meter(ACC_SETUP.METER_COMPANY_GET)
    try:
        row = await query.fetch_one(Company, [query.eq(COL.ID, books.company_id)])
        if row is None:
            raise tenancy.not_found(COMPANIES.LABEL)
        return s.PrintCompanyOut.of(row)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def update_settings(books: Books, patch: s.SettingsPatch) -> s.SettingsOut:
    """PATCH: only the fields the caller sent change; `null` clears the lock date or a print branding field."""
    m = Meter(ACC_SETUP.METER_SETTINGS_UPDATE)
    try:
        values = {
            k: getattr(patch, k)
            for k in patch.model_fields_set
            if getattr(patch, k) is not None or k in ACC_SETUP.CLEARABLE
        }
        buckets = patch.ageing_buckets
        if buckets is not None and (
            not buckets or any(d <= 0 or (i and d <= buckets[i - 1]) for i, d in enumerate(buckets))
        ):
            raise BadRequestError(ACC_SETUP.MSG_BUCKETS)
        async with db.transaction() as tx:
            bank_id = values.get(COL.PRINT_BANK_ACCOUNT_ID)
            if bank_id and not (await _get_account(books, bank_id, tx)).is_bank:
                raise BadRequestError(ACC_SETUP.MSG_PRINT_BANK_NOT_BANK)
            if values:
                await query.update(
                    AccSettings, values, [query.eq(COL.COMPANY_ID, books.company_id)], actor=books.actor, tx=tx
                )
            await _log(books, ACTION.UPDATED, ACC_SETUP.TARGET_SETTINGS, tx)
            return _settings_out(await engine.get_settings(books, tx=tx))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
