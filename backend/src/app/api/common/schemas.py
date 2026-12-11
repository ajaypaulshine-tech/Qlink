"""Query-string models shared by list endpoints (camelCase on the wire, e.g. `pageSize`)."""

from pydantic import Field

from src.core.artifacts.constants.default import QUERY
from src.db.models._base import ApiModel


class ListParams(ApiModel):
    """`page`, `pageSize`, `search`, `status`, `sortBy`, `sortDir` -- the paging contract (spec 2.7)."""

    page: int = Field(default=QUERY.DEFAULT_PAGE, ge=1)
    page_size: int = Field(default=QUERY.DEFAULT_PAGE_SIZE, ge=1, le=QUERY.MAX_PAGE_SIZE)
    search: str | None = None
    status: str | None = None
    sort_by: str | None = None
    sort_dir: str | None = None
