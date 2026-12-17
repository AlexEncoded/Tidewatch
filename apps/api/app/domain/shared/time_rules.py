"""Shared domain rules for timestamps and time thresholds."""

from datetime import datetime, timezone
from math import isfinite


def require_positive_finite_seconds(seconds: float, label: str) -> None:
    """Reject invalid seconds thresholds before evaluating freshness."""
    if not isfinite(seconds) or seconds <= 0:
        raise ValueError(f"{label} must be a positive finite number")


def assume_utc_if_naive(value: datetime) -> datetime:
    """Attach UTC to a timestamp only when it has no usable timezone."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value
