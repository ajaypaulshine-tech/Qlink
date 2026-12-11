"""The six EBS-style audit columns every table carries (see core/utils/audit.py)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AuditFields(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    created_by: str
    creation_date: datetime
    last_updated_by: str
    last_update_date: datetime
    effective_start_date: datetime
    effective_end_date: datetime | None = None
