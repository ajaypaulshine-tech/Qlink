"""Files attached to invoices, bills and vouchers. The service checks the area (Sales, Purchases, Banking)."""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Response, UploadFile, status

from src.app.api.accounts.access import Books, feature_books
from src.app.api.accounts.attachments import schemas as s
from src.app.api.accounts.attachments import service
from src.core.artifacts.constants.default import ACC_ATTACH, ACCOUNTS, AttachKindName
from src.core.utils.metering import Meter

router = APIRouter(prefix=ACCOUNTS.PREFIX, tags=[ACC_ATTACH.TAG])

AnyBooks = Annotated[Books, Depends(feature_books())]  # the area depends on the document


@router.get(ACC_ATTACH.LIST_PATH)
async def list_attachments(kind: AttachKindName, doc_id: str, books: AnyBooks) -> list[s.AttachmentOut]:
    m = Meter(ACC_ATTACH.METER_LIST)
    try:
        return await service.list_files(books, kind, doc_id)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.post(ACC_ATTACH.LIST_PATH, status_code=status.HTTP_201_CREATED)
async def add_attachment(kind: AttachKindName, doc_id: str, file: UploadFile, books: AnyBooks) -> s.AttachmentOut:
    m = Meter(ACC_ATTACH.METER_ADD)
    try:
        # Read one byte past the limit so an oversized file is refused without loading all of it.
        data = await file.read(ACC_ATTACH.MAX_BYTES + 1)
        return await service.add_file(books, kind, doc_id, file.filename, data)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.get(ACC_ATTACH.ITEM_PATH)
async def get_attachment(kind: AttachKindName, doc_id: str, attachment_id: str, books: AnyBooks) -> Response:
    m = Meter(ACC_ATTACH.METER_READ)
    try:
        f = await service.read_file(books, kind, doc_id, attachment_id)
        headers = {
            ACC_ATTACH.HEADER_DISPOSITION: ACC_ATTACH.DISPOSITION.format(name=quote(f.file_name)),
            ACC_ATTACH.HEADER_CACHE: ACC_ATTACH.CACHE_PRIVATE,
        }
        return Response(content=f.data, media_type=f.mime_type, headers=headers)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()


@router.delete(ACC_ATTACH.ITEM_PATH, status_code=status.HTTP_204_NO_CONTENT)
async def remove_attachment(kind: AttachKindName, doc_id: str, attachment_id: str, books: AnyBooks) -> Response:
    m = Meter(ACC_ATTACH.METER_REMOVE)
    try:
        await service.remove_file(books, kind, doc_id, attachment_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except Exception as exc:
        m.error(exc)
        raise
    finally:
        m.done()
