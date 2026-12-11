"""SQL calls for APP_TOKEN_USAGE (R10). Rows are written by core/lib/cognitive/usage.py."""

from collections.abc import Sequence
from typing import Any

from src.core.artifacts.constants.default import TOKEN_USAGE
from src.core.lib import db


async def insert_many(rows: Sequence[dict[str, Any]]) -> int:
    """Insert usage rows (binds: TOKEN_USAGE.SQL_INSERT) in one round trip and one commit."""
    return await db.execute_many(TOKEN_USAGE.SQL_INSERT, rows, name=TOKEN_USAGE.METER_INSERT_MANY)
