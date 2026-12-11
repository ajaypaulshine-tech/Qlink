"""Partial updates: which fields really changed, and a readable description for the activity log."""

from typing import Any

from src.core.artifacts.constants.default import CHANGES, TEXT
from src.db.models._base import Entity


def changed(row: Entity, changes: dict[str, Any]) -> dict[str, Any]:
    """Only the entries of `changes` whose value differs from the current row."""
    return {field: value for field, value in changes.items() if getattr(row, field, None) != value}


def describe(row: Entity, changes: dict[str, Any]) -> str:
    """`Name: Old -> New; City: A -> B` for the activity log."""
    parts = [
        CHANGES.TPL_FIELD.format(
            field=field.replace(TEXT.UNDERSCORE, TEXT.SPACE).capitalize(),
            old=_show(getattr(row, field, None)),
            new=_show(value),
        )
        for field, value in changes.items()
    ]
    return CHANGES.SEPARATOR.join(parts) or CHANGES.NO_CHANGES


def _show(value: Any) -> str:
    if value is None or value == TEXT.EMPTY:
        return CHANGES.EMPTY_VALUE
    if isinstance(value, list):
        return TEXT.COMMA_SPACE.join(str(item) for item in value)
    return str(value)
