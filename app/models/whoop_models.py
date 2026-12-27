
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)


RecordType = Literal["recovery", "cycles", "sleep", "workouts"]


class WhoopRecord(BaseModel):
    """Common fields shared by WHOOP records."""

    model_config = ConfigDict(extra="allow")

    user_id: StrictInt
    created_at: datetime
    updated_at: datetime
    score_state: str
    score: dict[str, Any] | None = None

    @field_validator("created_at", "updated_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must include a timezone.")

        return value.astimezone(timezone.utc)


class WhoopActivityRecord(WhoopRecord):
    """Common fields for records covering a time interval."""

    start: datetime
    end: datetime | None = None
    timezone_offset: str

    @field_validator("start", "end")
    @classmethod
    def normalize_activity_timestamp(
        cls, value: datetime | None
    ) -> datetime | None:
        if value is None:
            return None

        return cls.normalize_timestamp(value)

    @model_validator(mode="after")
    def validate_interval(self):
        if self.end is not None and self.end < self.start:
            raise ValueError("End cannot precede start.")

        return self


class RecoveryRecord(WhoopRecord):
    """Recovery record associated with a physiological cycle."""

    cycle_id: StrictInt
    sleep_id: StrictStr | StrictInt


class CycleRecord(WhoopActivityRecord):
    """WHOOP physiological cycle."""

    id: StrictInt


class SleepRecord(WhoopActivityRecord):
    """WHOOP sleep or nap activity."""

    id: StrictStr | StrictInt
    nap: bool


class WorkoutRecord(WhoopActivityRecord):
    """WHOOP workout activity."""

    id: StrictStr | StrictInt
    sport_id: StrictInt | None = None
    sport_name: str | None = None


RECORD_MODELS: dict[RecordType, type[WhoopRecord]] = {
    "recovery": RecoveryRecord,
    "cycles": CycleRecord,
    "sleep": SleepRecord,
    "workouts": WorkoutRecord,
}
