"""Files attached to invoices, bills and vouchers."""

import datetime as dt
from typing import Self

from src.db.models._base import ApiModel
from src.db.models.accounts import AccAttachment


class AttachmentOut(ApiModel):
    id: str
    file_name: str
    mime_type: str
    size_bytes: int
    created_by: str | None = None
    created_at: dt.datetime | None = None

    @classmethod
    def of(cls, row: AccAttachment) -> Self:
        return cls(
            id=row.id,
            file_name=row.file_name,
            mime_type=row.mime_type,
            size_bytes=row.size_bytes,
            created_by=row.created_by,
            created_at=row.created_at,
        )


class AttachmentFile(ApiModel):
    """One file's bytes, for the route to send."""

    file_name: str
    mime_type: str
    data: bytes
