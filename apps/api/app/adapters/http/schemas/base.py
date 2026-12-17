"""Shared HTTP schema behavior."""

from datetime import datetime

from pydantic import BaseModel, field_validator

from ....domain.shared.time_rules import assume_utc_if_naive


class MeasuredAtSchema(BaseModel):
    """Interpret measurement timestamps without an offset as UTC."""

    @field_validator("measured_at", mode="after", check_fields=False)
    @classmethod
    def measured_at_defaults_to_utc(cls, value: datetime) -> datetime:
        return assume_utc_if_naive(value)
