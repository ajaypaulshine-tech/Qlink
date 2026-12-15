"""Body of /attendance-settings (also the response)."""

from pydantic import Field

from src.core.artifacts.constants.default import LEAVES, SETTINGS
from src.db.models._base import ApiModel


class SettingsBody(ApiModel):
    late_grace_period_minutes: int = Field(default=SETTINGS.DEFAULT_LATE_GRACE, ge=0, le=SETTINGS.MAX_MINUTES)
    early_out_threshold_minutes: int = Field(default=SETTINGS.DEFAULT_EARLY_OUT, ge=0, le=SETTINGS.MAX_MINUTES)
    minimum_working_hours_enabled: bool = SETTINGS.DEFAULT_MINIMUM_HOURS_ENABLED
    overtime_threshold_minutes: int = Field(default=SETTINGS.DEFAULT_OVERTIME_THRESHOLD, ge=0, le=SETTINGS.MAX_MINUTES)
    overtime_enabled: bool = SETTINGS.DEFAULT_OVERTIME_ENABLED
    auto_absent: bool = SETTINGS.DEFAULT_AUTO_ABSENT
    casual_leave_days: int = Field(default=SETTINGS.DEFAULT_CASUAL_LEAVE_DAYS, ge=0, le=SETTINGS.MAX_LEAVE_DAYS)
    sick_leave_days: int = Field(default=SETTINGS.DEFAULT_SICK_LEAVE_DAYS, ge=0, le=SETTINGS.MAX_LEAVE_DAYS)
    earned_leave_days: int = Field(default=SETTINGS.DEFAULT_EARNED_LEAVE_DAYS, ge=0, le=SETTINGS.MAX_LEAVE_DAYS)

    def quota(self, leave_type: str) -> int | None:
        """Yearly allowance for a leave type; None when the type has no limit (unpaid)."""
        field = LEAVES.QUOTA_FIELDS.get(leave_type)
        return None if field is None else getattr(self, field)
