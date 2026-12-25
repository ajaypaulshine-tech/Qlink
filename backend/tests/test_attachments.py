"""Files on invoices, bills and vouchers: type by content, size and count limits, area and company checks."""

import base64
import datetime as dt
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from src.app.api.accounts.attachments import service
from src.core.exceptions import BadRequestError, ConflictError, NotFoundError
from src.db.models.accounts import AccAttachment, AccAttachmentFile, AccPurchaseBill, AccSalesInvoice, AccVoucher

PDF = b"%PDF-1.7\n" + b"x" * 50
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 50
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"x" * 50
TODAY = dt.date(2026, 12, 25)


def _books(company="cmp-1"):
    return SimpleNamespace(company_id=company, actor="acc@x", caller=SimpleNamespace(company_id=company))


@pytest.fixture
def db(monkeypatch):
    """Documents and attachment rows in memory; the features checked are recorded."""
    docs = [
        AccSalesInvoice(
            id="inv-1", company_id="cmp-1", number="INV-7", customer_id="c", doc_date=TODAY, due_date=TODAY
        ),
        AccPurchaseBill(id="bil-1", company_id="cmp-1", number=None, vendor_id="v", doc_date=TODAY, due_date=TODAY),
        AccVoucher(id="vch-1", company_id="cmp-1", number="PV-3", kind="MONEY_OUT", doc_date=TODAY, narration="Fuel"),
        AccVoucher(id="vch-2", company_id="cmp-1", number="JV-1", kind="JOURNAL", doc_date=TODAY, narration="Adj"),
    ]
    files: list[dict] = []
    seen = SimpleNamespace(files=files, features=[], logged=[])

    def match(row, conds):
        return all(getattr(row, c.column, None) == c.value for c in conds if c)

    def rows_of(model):
        if model in (AccAttachment, AccAttachmentFile):
            live = [f for f in files if not f.get("deleted")]
            return [model(**{k: v for k, v in f.items() if k in model.model_fields}) for f in live]
        return [d for d in docs if isinstance(d, model)]

    async def fetch_one(model, conds, tx=None):
        return next((r for r in rows_of(model) if match(r, conds)), None)

    async def fetch_all(model, conds=(), order_by=(), tx=None):
        return [r for r in rows_of(model) if match(r, conds)]

    async def insert(model, row, actor, tx=None):
        files.append({**row, "created_by": actor})

    async def update(model, values, conds, actor, tx=None):
        for f in files:
            if f["id"] == conds[0].value:
                f.update(values)

    async def soft_delete(model, conds, actor, tx=None):
        for f in files:
            if f["id"] == conds[0].value:
                f["deleted"] = True

    async def assert_feature(caller, feature):
        seen.features.append(feature)

    async def record(caller, **kw):
        seen.logged.append(kw)

    @asynccontextmanager
    async def transaction():
        yield None

    for name, fn in dict(fetch_one=fetch_one, fetch_all=fetch_all, insert=insert, update=update,
                         soft_delete=soft_delete).items():  # fmt: skip
        monkeypatch.setattr(service.query, name, fn)
    monkeypatch.setattr(service.modules, "assert_feature", assert_feature)
    monkeypatch.setattr(service.activity, "record", record)
    monkeypatch.setattr(service.db, "transaction", transaction)
    return seen


async def test_attach_list_open_and_remove(db):
    out = await service.add_file(_books(), "invoices", "inv-1", "C:\\scans\\Fuel receipt.pdf", PDF)
    assert (out.file_name, out.mime_type, out.size_bytes) == ("Fuel receipt.pdf", "application/pdf", len(PDF))
    assert db.files[0]["doc_type"] == "SALES_INVOICE"
    assert base64.b64decode(db.files[0]["content"]) == PDF
    assert db.logged[0]["target"] == "Invoice INV-7"

    listed = await service.list_files(_books(), "invoices", "inv-1")
    assert [f.id for f in listed] == [out.id]
    opened = await service.read_file(_books(), "invoices", "inv-1", out.id)
    assert opened.data == PDF and opened.mime_type == "application/pdf"

    await service.remove_file(_books(), "invoices", "inv-1", out.id)
    assert db.files[0]["content"] is None and db.files[0]["deleted"]
    assert await service.list_files(_books(), "invoices", "inv-1") == []


JPEG = b"\xff\xd8\xff" + b"x" * 9


@pytest.mark.parametrize("data, mime", [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")])
async def test_images_are_accepted(db, data, mime):
    assert (await service.add_file(_books(), "bills", "bil-1", "photo", data)).mime_type == mime


@pytest.mark.parametrize("data", [b"", b"GIF89a" + b"x" * 20, b"PK\x03\x04 a zip file", PDF + b"x" * (5 * 1024 * 1024)])
async def test_empty_unknown_or_oversized_files_are_refused(db, data):
    with pytest.raises(BadRequestError):
        await service.add_file(_books(), "bills", "bil-1", "f", data)
    assert db.files == []


async def test_at_most_ten_files_per_document(db):
    for i in range(10):
        await service.add_file(_books(), "vouchers", "vch-1", f"r{i}.pdf", PDF)
    with pytest.raises(ConflictError):
        await service.add_file(_books(), "vouchers", "vch-1", "r10.pdf", PDF)


async def test_each_document_needs_its_own_area(db):
    await service.list_files(_books(), "invoices", "inv-1")
    await service.list_files(_books(), "bills", "bil-1")
    await service.list_files(_books(), "vouchers", "vch-1")
    await service.list_files(_books(), "vouchers", "vch-2")
    assert db.features == ["accounts.sales", "accounts.purchases", "accounts.banking", "accounts.accounting"]


async def test_draft_bill_is_logged_as_draft(db):
    await service.add_file(_books(), "bills", "bil-1", "quote.pdf", PDF)
    assert db.logged[0]["target"] == "Bill draft"


async def test_other_companies_documents_and_files_are_not_found(db):
    with pytest.raises(NotFoundError):
        await service.add_file(_books("cmp-2"), "invoices", "inv-1", "x.pdf", PDF)
    out = await service.add_file(_books(), "invoices", "inv-1", "x.pdf", PDF)
    with pytest.raises(NotFoundError):
        await service.read_file(_books(), "bills", "bil-1", out.id)  # right id, wrong document
    with pytest.raises(NotFoundError):
        await service.read_file(_books("cmp-2"), "invoices", "inv-1", out.id)
