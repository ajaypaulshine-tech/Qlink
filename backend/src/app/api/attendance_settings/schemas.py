"""Body of /attendance-settings (also the response)."""

from pydantic import Field

from src.core.artifacts.constants.default import SETTINGS
from src.db.models._base import ApiModel


class SettingsBody(ApiModel):
    late_grace_period_minutes: int = Field(default=SETTINGS.DEFAULT_LATE_GRACE, ge=0, le=SETTINGS.MAX_MINUTES)
    early_out_threshold_minutes: int = Field(default=SETTINGS.DEFAULT_EARLY_OUT, ge=0, le=SETTINGS.MAX_MINUTES)
    minimum_working_hours_enabled: bool = SETTINGS.DEFAULT_MINIMUM_HOURS_ENABLED
    overtime_threshold_minutes: int = Field(default=SETTINGS.DEFAULT_OVERTIME_THRESHOLD, ge=0, le=SETTINGS.MAX_MINUTES)
    overtime_enabled: bool = SETTINGS.DEFAULT_OVERTIME_ENABLED
    auto_absent: bool = SETTINGS.DEFAULT_AUTO_ABSENT
