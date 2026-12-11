"""Base of every table / view model: camelCase JSON, snake_case columns.

A model class is both the API response shape and the row shape of its view, so
`SubCompany` reads `ATT_SUB_COMPANY_V` (names and counts joined in, soft-deleted
rows hidden) and writes `ATT_SUB_COMPANY`. The names come from the class name; see
`src/core/artifacts/constants/default.py` (QUERY). Models whose table has no view
set `has_view = False`.
"""

import re
from typing import ClassVar, Generic, TypeVar

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from src.core.artifacts.constants.default import QUERY

T = TypeVar("T")


class ApiModel(BaseModel):
    """camelCase on the wire, snake_case in Python; accepts either when parsing."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class Entity(ApiModel):
    has_view: ClassVar[bool] = True
    #: Table name when it is not derived from the class name (e.g. PunchRow is the ATT_PUNCH table).
    table: ClassVar[str | None] = None

    @classmethod
    def table_name(cls) -> str:
        if cls.table:
            return cls.table
        # R07: technical - class name to table name (SubCompany -> ATT_SUB_COMPANY)
        return QUERY.TABLE_PREFIX + re.sub(QUERY.CAMEL_BOUNDARY, QUERY.NAME_SEPARATOR, cls.__name__).upper()

    @classmethod
    def source_name(cls) -> str:
        """What reads select from: the view, or the table when it has none."""
        return cls.table_name() + QUERY.VIEW_SUFFIX if cls.has_view else cls.table_name()


class Page(ApiModel, Generic[T]):
    """Paginated list: `{ data, total, page, pageSize, totalPages }`."""

    data: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int
