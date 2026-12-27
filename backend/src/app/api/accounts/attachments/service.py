"""Files attached to sales invoices, purchase bills and vouchers (a fuel receipt, the supplier's invoice).

Each request checks the document belongs to the caller's company and that the caller has its area:
Sales for invoices, Purchases for bills, Banking (or Accounting, for journal vouchers) for vouchers.
"""

import base64
from pathlib import PurePath

from src.app.api.accounts.access import Books
from src.app.api.accounts.attachments import schemas as s
from src.app.api.common import activity, modules
from src.core.artifacts.constants.default import (
    ACC_ATTACH,
    ACC_BANKING,
    ACTION,
    COL,
    IDS,
    MODULE_NAME,
    MODULES,
    TEXT,
)
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.core.lib import db, query
from src.core.utils.ids import new_id
from src.core.utils.metering import Meter
from src.db.models.accounts import AccAttachment, AccAttachmentFile, AccPurchaseBill, AccSalesInvoice, AccVoucher

_PARENTS: dict[str, tuple[type[query.Entity], str]] = {
    ACC_ATTACH.KIND_INVOICE: (AccSalesInvoice, MODULES.ACCOUNTS_SALES),
    ACC_ATTACH.KIND_BILL: (AccPurchaseBill, MODULES.ACCOUNTS_PURCHASES),
    ACC_ATTACH.KIND_VOUCHER: (AccVoucher, MODULES.ACCOUNTS_BANKING),
}


def detect_mime(data: bytes) -> str:
    """The media type of PDF, PNG, JPEG or WebP bytes; 400 for anything else."""
    m = Meter(ACC_ATTACH.METER_DETECT)
    try:
        # R07: technical - file format detection by magic number; the result only labels the stored file
        if data.startswith(ACC_ATTACH.PDF_SIGNATURE):
            return ACC_ATTACH.MIME_PDF
        if data.startswith(ACC_ATTACH.PNG_SIGNATURE):
            return ACC_ATTACH.MIME_PNG
        if data.startswith(ACC_ATTACH.JPEG_SIGNATURE):
            return ACC_ATTACH.MIME_JPEG
        if data.startswith(ACC_ATTACH.RIFF_SIGNATURE) and data[ACC_ATTACH.WEBP_MARK_AT] == ACC_ATTACH.WEBP_MARK:
            return ACC_ATTACH.MIME_WEBP
        raise BadRequestError(ACC_ATTACH.MSG_TYPE)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _clean_name(name: str | None) -> str:
    """The file's own name without any folder part, cut to the column size. Trivial helper, no Meter needed."""
    base = PurePath((name or TEXT.EMPTY).replace(TEXT.BACKSLASH, TEXT.SLASH)).name.strip()
    return (base or ACC_ATTACH.NAME_FALLBACK)[: ACC_ATTACH.NAME_MAX]


async def _parent(tx: query.Runner, books: Books, kind: str, doc_id: str) -> str:
    """The document's label and number for the activity log, after the company and area checks (404 / 403)."""
    m = Meter(ACC_ATTACH.METER_PARENT)
    try:
        model, feature = _PARENTS[kind]
        conds = [query.eq(COL.COMPANY_ID, books.company_id), query.eq(COL.ID, doc_id)]
        row = await query.fetch_one(model, conds, tx=tx)
        if row is None:
            raise NotFoundError(ACC_ATTACH.MSG_DOC_NOT_FOUND.format(label=ACC_ATTACH.LABELS[kind]))
        if isinstance(row, AccVoucher) and row.kind == ACC_BANKING.KIND_JOURNAL:
            feature = MODULES.ACCOUNTS_ACCOUNTING
        await modules.assert_feature(books.caller, feature)
        number = getattr(row, COL.NUMBER) or ACC_ATTACH.LABEL_DRAFT
        return ACC_ATTACH.TARGET.format(label=ACC_ATTACH.LABELS[kind], number=number)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


def _of_doc(books: Books, kind: str, doc_id: str, *conds: query.Cond) -> list[query.Cond | None]:
    return [
        query.eq(COL.COMPANY_ID, books.company_id),
        query.eq(COL.DOC_TYPE, ACC_ATTACH.DOC_TYPES[kind]),
        query.eq(COL.DOC_ID, doc_id),
        *conds,
    ]


async def _log(books: Books, target: str, details: str, tx: query.Runner) -> None:
    await activity.record(
        books.caller, action=ACTION.UPDATED, module=MODULE_NAME.ACCOUNTS, target=target, details=details,
        company_id=books.company_id, tx=tx,
    )  # fmt: skip


async def list_files(books: Books, kind: str, doc_id: str) -> list[s.AttachmentOut]:
    m = Meter(ACC_ATTACH.METER_LIST)
    try:
        await _parent(None, books, kind, doc_id)
        rows = await query.fetch_all(AccAttachment, _of_doc(books, kind, doc_id), order_by=[(COL.CREATED_AT, False)])
        return [s.AttachmentOut.of(r) for r in rows]
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def add_file(books: Books, kind: str, doc_id: str, name: str | None, data: bytes) -> s.AttachmentOut:
    """Stores one file with the document. PDF or image, at most 300 KB, at most 10 per document."""
    m = Meter(ACC_ATTACH.METER_ADD)
    try:
        if not data:
            raise BadRequestError(ACC_ATTACH.MSG_EMPTY)
        if len(data) > ACC_ATTACH.MAX_BYTES:
            raise BadRequestError(ACC_ATTACH.MSG_TOO_BIG)
        mime = detect_mime(data)
        file_name = _clean_name(name)
        async with db.transaction() as tx:
            target = await _parent(tx, books, kind, doc_id)
            if len(await query.fetch_all(AccAttachment, _of_doc(books, kind, doc_id), tx=tx)) >= ACC_ATTACH.MAX_FILES:
                raise ConflictError(ACC_ATTACH.MSG_TOO_MANY)
            attachment_id = new_id(IDS.ACC_ATTACHMENT_PREFIX)
            row = {
                COL.ID: attachment_id,
                COL.COMPANY_ID: books.company_id,
                COL.DOC_TYPE: ACC_ATTACH.DOC_TYPES[kind],
                COL.DOC_ID: doc_id,
                COL.FILE_NAME: file_name,
                COL.MIME_TYPE: mime,
                COL.SIZE_BYTES: len(data),
                COL.CONTENT: base64.b64encode(data).decode(),
            }
            await query.insert(AccAttachmentFile, row, actor=books.actor, tx=tx)
            await _log(books, target, ACC_ATTACH.DETAIL_ADDED.format(name=file_name), tx)
            saved = await query.fetch_one(AccAttachment, [query.eq(COL.ID, attachment_id)], tx=tx)
            return s.AttachmentOut.of(saved)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def read_file(books: Books, kind: str, doc_id: str, attachment_id: str) -> s.AttachmentFile:
    m = Meter(ACC_ATTACH.METER_READ)
    try:
        await _parent(None, books, kind, doc_id)
        row = await query.fetch_one(AccAttachmentFile, _of_doc(books, kind, doc_id, query.eq(COL.ID, attachment_id)))
        if row is None or row.content is None:
            raise NotFoundError(ACC_ATTACH.MSG_NOT_FOUND)
        return s.AttachmentFile(file_name=row.file_name, mime_type=row.mime_type, data=base64.b64decode(row.content))
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


async def remove_file(books: Books, kind: str, doc_id: str, attachment_id: str) -> None:
    """Removes the file. The row stays (soft delete) for the audit trail; its content is cleared to free space."""
    m = Meter(ACC_ATTACH.METER_REMOVE)
    try:
        async with db.transaction() as tx:
            target = await _parent(tx, books, kind, doc_id)
            conds = _of_doc(books, kind, doc_id, query.eq(COL.ID, attachment_id))
            row = await query.fetch_one(AccAttachment, conds, tx=tx)
            if row is None:
                raise NotFoundError(ACC_ATTACH.MSG_NOT_FOUND)
            where = [query.eq(COL.ID, attachment_id)]
            await query.update(AccAttachmentFile, {COL.CONTENT: None}, where, actor=books.actor, tx=tx)
            await query.soft_delete(AccAttachmentFile, where, actor=books.actor, tx=tx)
            await _log(books, target, ACC_ATTACH.DETAIL_REMOVED.format(name=row.file_name), tx)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
