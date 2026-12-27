"""Company logo: stored in the database as a data URL; HR falls back to the company's logo."""

import base64
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from src.app.api.branding import service
from src.core.exceptions import BadRequestError, ForbiddenError
from src.db.models.company import CompanyLogo, SubCompanyLogo

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff" + b"\x00" * 32
COMPANY_LOGO = "data:image/png;base64,Q09NUEFOWQ=="

ADMIN = SimpleNamespace(role="ADMIN", company_id="cmp-1", sub_company_id=None, actor="admin@x")
HR = SimpleNamespace(role="HR", company_id="cmp-1", sub_company_id="sub-1", actor="hr@x")


@pytest.fixture
def store(monkeypatch):
    """Rows by id, with the writes, the activity entries and the deleted files recorded."""
    rows = {
        "cmp-1": CompanyLogo(id="cmp-1", name="KITHUS.Co", logo=COMPANY_LOGO, logo_url="/uploads/logos/old.png"),
        "sub-1": SubCompanyLogo(id="sub-1", company_id="cmp-1", name="Kithus.in"),
    }
    seen = SimpleNamespace(rows=rows, updates=[], activity=[], deleted=[])

    async def fetch_one(model, conds, tx=None):
        row = rows.get(conds[0].value)
        return row if isinstance(row, model) else None

    async def update(model, values, conds, actor, tx=None):
        seen.updates.append((model, values))
        rows[conds[0].value] = rows[conds[0].value].model_copy(update=values)
        return 1

    async def record(caller, **kw):
        seen.activity.append(kw)

    async def delete_file(url):
        seen.deleted.append(url)

    @asynccontextmanager
    async def transaction():
        yield None

    monkeypatch.setattr(service.query, "fetch_one", fetch_one)
    monkeypatch.setattr(service.query, "update", update)
    monkeypatch.setattr(service.activity, "record", record)
    monkeypatch.setattr(service.storage, "delete_file", delete_file)
    monkeypatch.setattr(service.db, "transaction", transaction)
    return seen


async def test_admin_upload_is_stored_as_a_data_url(store):
    out = await service.upload_logo(ADMIN, PNG)
    expected = "data:image/png;base64," + base64.b64encode(PNG).decode()
    assert out.logo_url == expected and out.company_logo_url == expected
    model, values = store.updates[0]
    assert model is CompanyLogo and values == {"logo": expected, "logo_url": None}
    assert store.deleted == ["/uploads/logos/old.png"]  # the old file on disk goes
    assert len(store.activity) == 1


async def test_jpeg_gets_its_own_media_type(store):
    out = await service.upload_logo(ADMIN, JPEG)
    assert out.logo_url.startswith("data:image/jpeg;base64,")


@pytest.mark.parametrize("data", [b"", b"GIF89a" + b"\x00" * 10, PNG + b"\x00" * (5 * 1024 * 1024)])
async def test_empty_wrong_type_or_too_big_is_refused(store, data):
    with pytest.raises(BadRequestError):
        await service.upload_logo(ADMIN, data)
    assert store.updates == []


async def test_hr_without_own_logo_gets_the_company_logo(store):
    out = await service.get_branding(HR)
    assert out.name == "Kithus.in"
    assert out.logo_url is None
    assert out.company_logo_url == COMPANY_LOGO


async def test_hr_upload_changes_only_the_sub_company(store):
    out = await service.upload_logo(HR, PNG)
    assert store.updates[0][0] is SubCompanyLogo
    assert out.logo_url.startswith("data:image/png") and out.company_logo_url == COMPANY_LOGO
    assert store.rows["cmp-1"].logo == COMPANY_LOGO


async def test_remove_clears_the_logo(store):
    out = await service.remove_logo(ADMIN)
    assert out.logo_url is None and out.company_logo_url is None
    assert store.updates[0][1] == {"logo": None, "logo_url": None}


async def test_platform_user_has_no_logo(store):
    with pytest.raises(ForbiddenError):
        await service.get_branding(SimpleNamespace(role="SUPER_ADMIN", company_id=None, sub_company_id=None))
