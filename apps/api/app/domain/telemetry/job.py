"""Domain contract for durable telemetry-ingestion jobs."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

TelemetryJobStatus = Literal["pending", "processing", "completed", "failed"]


class TelemetryJobIdempotencyConflict(ValueError):
    """An idempotency key was reused for a different telemetry request."""


@dataclass(frozen=True)
class TelemetryIngestionJobSnapshot:
    """Queue state returned by the persistence adapter."""

    job_id: str
    buoy_id: str
    idempotency_key: str | None
    payload: dict
    status: TelemetryJobStatus
    attempts: int
    available_at: datetime
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    lease_expires_at: datetime | None
    last_error: str | None
    trace_context: dict[str, str] | None = None


@dataclass(frozen=True)
class TelemetryIngestionEnqueueResult:
    """Persisted job returned by enqueue and whether this call created it."""

    job: TelemetryIngestionJobSnapshot
    created: bool
