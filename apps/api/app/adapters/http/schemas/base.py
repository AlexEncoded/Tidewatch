"""Shared HTTP schema behavior."""

from datetime import datetime, timezone

from pydantic import BaseModel, field_validator


class MeasuredAtSchema(BaseModel):
    """Interpret measurement timestamps without an offset as UTC."""

    @field_validator("measured_at", mode="after", check_fields=False)
    @classmethod
    def measured_at_defaults_to_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value
