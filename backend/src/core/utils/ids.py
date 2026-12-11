"""Prefixed identifiers, so ids are recognisable at a glance in logs and tables.

Add a `new_<thing>_id()` here (and its prefix to `IDS` in
`src/core/artifacts/constants/default.py`) for each application-generated id
type rather than calling `uuid4()` inline.
"""

from uuid import uuid4

from src.core.artifacts.constants.default import IDS


def new_id(prefix: str) -> str:
    return IDS.FORMAT.format(prefix=prefix, hex=uuid4().hex)


def new_correlation_id() -> str:
    """Request id minted by the request-context middleware."""
    return new_id(IDS.CORRELATION_PREFIX)
