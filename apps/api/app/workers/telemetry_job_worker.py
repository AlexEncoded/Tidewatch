"""Durable queue consumer for telemetry batches."""

import logging
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from datetime import datetime, timezone

from ..application.fleet.device_heartbeat import record_device_heartbeat
from ..application.fleet.movement_metrics import record_buoy_movement_metrics
from ..application.sensors.battery_ingestion import record_battery_reading
from ..application.sensors.sensor_reading_metrics import record_sensor_reading_metrics
from ..application.telemetry.batch import TelemetryBatchCommand
from ..application.telemetry.batch_ingestion import process_telemetry_batch
from ..application.telemetry.ports import (
    TelemetryBatchUnitOfWork,
    TelemetryIngestionGateway,
    TelemetryIngestionWorkerStore,
)
from ..application.shared.metrics import TelemetryMetrics
from ..application.shared.job_retry import retry_delay_seconds
from ..application.shared.sensor_snapshot_factory import SensorTelemetrySnapshotFactory

logger = logging.getLogger(__name__)


def process_next_telemetry_job(
    jobs: TelemetryIngestionWorkerStore,
    *,
    gateway: TelemetryIngestionGateway,
    unit_of_work: TelemetryBatchUnitOfWork,
    metrics: TelemetryMetrics,
    snapshot_factory: SensorTelemetrySnapshotFactory,
    lease_seconds: int,
    max_attempts: int,
    job_tracer: Callable[
        [str, str, int, dict[str, str] | None], AbstractContextManager[None]
    ] | None = None,
    now: datetime | None = None,
) -> bool:
    """Process one queued batch; its sensor writes and completion commit together."""
    claimed_at = now or datetime.now(timezone.utc)
    job = jobs.claim_next(claimed_at, lease_seconds, max_attempts)
    if job is None:
        return False

    try:
        def process_batch() -> None:
            command = TelemetryBatchCommand.from_json_mapping(job.payload)
            process_telemetry_batch(
                job.buoy_id,
                command,
                gateway=gateway,
                snapshot_factory=snapshot_factory,
                unit_of_work=unit_of_work,
                metrics=metrics,
                record_battery=record_battery_reading,
                record_heartbeat=record_device_heartbeat,
                record_sensor_metrics=record_sensor_reading_metrics,
                record_movement=record_buoy_movement_metrics,
                jobs=None,
                clock_observation_at=(
                    job.created_at.replace(tzinfo=timezone.utc)
                    if job.created_at.tzinfo is None
                    else job.created_at
                ),
            )
            completed = jobs.complete(
                job.job_id, job.attempts, datetime.now(timezone.utc)
            )
            if completed is None:
                raise RuntimeError("Telemetry job lease expired before completion")

        span = (
            job_tracer(
                "telemetry_ingestion",
                str(job.job_id),
                job.attempts,
                getattr(job, "trace_context", None),
            )
            if job_tracer is not None
            else nullcontext()
        )
        with span:
            unit_of_work.run_atomically(process_batch)
    except Exception as exc:
        failed = jobs.fail(
            job.job_id,
            job.attempts,
            str(exc),
            datetime.now(timezone.utc),
            max_attempts,
            retry_delay_seconds=retry_delay_seconds(job.attempts),
        )
        if failed is None:
            logger.warning("Telemetry job %s lost its lease while failing", job.job_id)
        else:
            logger.exception(
                "Telemetry job %s failed on attempt %s (state=%s)",
                job.job_id,
                job.attempts,
                failed.status,
            )
    return True
