"""Legacy migration (ACCOUNTS_API 12): check rows without writing, then import them all in one transaction."""

from typing import Annotated

from fastapi import APIRouter, Depends

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.migration import schemas as s
from src.app.api.accounts.migration import service
from src.core.artifacts.constants.default import ACC_MIGRATION, ACCOUNTS, MODULES, ImportKindName
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_MIGRATION.TAG])

ImportBooks = Annotated[Books, Depends(feature_books(MODULES.ACCOUNTS_ACCOUNTING, setup=True))]


@router.post(ACC_MIGRATION.CHECK_PATH)
async def check_import(kind: ImportKindName, body: s.ImportIn, books: ImportBooks) -> s.ImportCheckOut:
    m = Meter(ACC_MIGRATION.METER_ROUTE_CHECK)
    try:
        return await service.check(books, kind, body.rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_MIGRATION.IMPORT_PATH)
async def run_import(kind: ImportKindName, body: s.ImportIn, books: ImportBooks) -> s.ImportResultOut:
    m = Meter(ACC_MIGRATION.METER_ROUTE_IMPORT)
    try:
        return await service.run_import(books, kind, body.rows)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
