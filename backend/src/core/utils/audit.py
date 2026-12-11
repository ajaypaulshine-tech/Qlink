"""EBS-style audit columns shared by every table.

    CREATED_BY, CREATION_DATE, LAST_UPDATED_BY, LAST_UPDATE_DATE,
    EFFECTIVE_START_DATE, EFFECTIVE_END_DATE

The *_DATE columns default to now() in the DDL, so INSERTs only supply
the actor columns. `EFFECTIVE_END_DATE IS NULL` means active; a delete is an
UPDATE that sets it (soft delete), never a SQL DELETE.

The SQL fragments (`AUDIT.ACTIVE_FILTER`, `AUDIT.UPDATE_AUDIT_SET`,
`AUDIT.SOFT_DELETE_SET`) live in `src/core/artifacts/constants/default.py`.
"""

from typing import Any

from src.core.artifacts.constants.default import AUDIT, USER_CONTEXT


def actor(user_context: dict[str, Any] | None) -> str:
    """CREATED_BY / LAST_UPDATED_BY for a request: the user's email, else user_id,
    else SYSTEM for work with no user behind it."""
    if not user_context:
        return AUDIT.SYSTEM_ACTOR
    value = user_context.get(USER_CONTEXT.EMAIL) or user_context.get(USER_CONTEXT.USER_ID)
    return str(value) if value is not None else AUDIT.SYSTEM_ACTOR
