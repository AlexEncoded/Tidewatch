"""Specialized sensor telemetry endpoints."""

from collections.abc import Callable
from datetime import datetime, timezone
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import (
    get_acoustic_altimeter_telemetry_gateway,
    get_underwater_acoustic_telemetry_gateway,
    get_sensor_health_reader,
    get_sensor_health_check_gateway,
    get_sensor_health_metrics,
)
from ..telemetry_dependencies import get_telemetry_metrics
from ....application.sensors.acoustic_altimeter_ingestion import ingest_acoustic_altimeter_reading
from ....application.sensors.underwater_acoustic_ingestion import ingest_underwater_acoustic_reading
from ....application.sensors.acoustic_sensor_ports import (
    AcousticAltimeterTelemetryGateway,
    UnderwaterAcousticTelemetryGateway,
)
from ....application.sensors.sensor_health_ports import (
    SensorHealthCheckGateway,
    SensorHealthMetrics,
    SensorHealthReader,
)
from ....application.shared.metrics import TelemetryMetrics
from ....application.sensors.sensor_reading_queries import (
    SensorChannel,
    SensorReadingReader,
    SensorReading,
    list_sensor_readings as query_sensor_readings,
)
from ....application.sensors.sensor_health import (
    evaluate_and_persist_sensor_health_check,
    evaluate_and_publish_sensor_health,
    list_sensor_health_check_history,
)
from ....application.sensors.sensor_snapshot_factory import (
    build_acoustic_altimeter_snapshot,
    build_underwater_acoustic_snapshot,
)
from ..schemas.sensors import SensorHealth, SensorHealthCheck
from ..schemas.telemetry import (
    AcousticAltimeterReading,
    AcousticAltimeterReadingCreate,
    UnderwaterAcousticReading,
    UnderwaterAcousticReadingCreate,
)
router = APIRouter()
ReadingT = TypeVar("ReadingT", bound=SensorReading)


def _list_sensor_readings(
    gateway: SensorReadingReader,
    list_readings: Callable[[str, int, SensorChannel | None], list[ReadingT]],
    buoy_id: str,
    limit: int,
    sensor_channel: SensorChannel,
) -> list[ReadingT]:
    readings = query_sensor_readings(
        gateway, list_readings, buoy_id, limit, sensor_channel
    )
    if readings is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found"
        )
    return list(readings)


@router.get("/api/v1/buoys/{buoy_id}/sensor-health/history", response_model=list[SensorHealthCheck], tags=["sensors"])
def sensor_health_history(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    reader: SensorHealthReader = Depends(get_sensor_health_reader),
) -> list[SensorHealthCheck]:
    checks = list_sensor_health_check_history(reader, buoy_id, limit)
    if checks is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return [
        SensorHealthCheck.model_validate(check, from_attributes=True)
        for check in checks
    ]


@router.post("/api/v1/buoys/{buoy_id}/acoustic-altimeter", response_model=AcousticAltimeterReading, status_code=status.HTTP_201_CREATED, tags=["acoustic-altimeter"])
def record_acoustic_altimeter(
    buoy_id: str,
    payload: AcousticAltimeterReadingCreate,
    gateway: AcousticAltimeterTelemetryGateway = Depends(get_acoustic_altimeter_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> AcousticAltimeterReading:
    reading = build_acoustic_altimeter_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_acoustic_altimeter_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get("/api/v1/buoys/{buoy_id}/acoustic-altimeter", response_model=list[AcousticAltimeterReading], tags=["acoustic-altimeter"])
def list_acoustic_altimeter(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: AcousticAltimeterTelemetryGateway = Depends(get_acoustic_altimeter_telemetry_gateway),
) -> list[AcousticAltimeterReading]:
    return _list_sensor_readings(
        gateway, gateway.list_acoustic_altimeter, buoy_id, limit, sensor_channel
    )


@router.post("/api/v1/buoys/{buoy_id}/underwater-acoustic", response_model=UnderwaterAcousticReading, status_code=status.HTTP_201_CREATED, tags=["underwater-acoustic"])
def record_underwater_acoustic(
    buoy_id: str,
    payload: UnderwaterAcousticReadingCreate,
    gateway: UnderwaterAcousticTelemetryGateway = Depends(get_underwater_acoustic_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> UnderwaterAcousticReading:
    reading = build_underwater_acoustic_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_underwater_acoustic_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get("/api/v1/buoys/{buoy_id}/underwater-acoustic", response_model=list[UnderwaterAcousticReading], tags=["underwater-acoustic"])
def list_underwater_acoustic(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: UnderwaterAcousticTelemetryGateway = Depends(get_underwater_acoustic_telemetry_gateway),
) -> list[UnderwaterAcousticReading]:
    return _list_sensor_readings(
        gateway, gateway.list_underwater_acoustic, buoy_id, limit, sensor_channel
    )
@router.get(
    "/api/v1/buoys/{buoy_id}/sensor-health",
    response_model=SensorHealth,
    tags=["sensors"],
)
def sensor_health(
    buoy_id: str,
    max_age_minutes: float = Query(default=30, gt=0, le=10080),
    reader: SensorHealthReader = Depends(get_sensor_health_reader),
    metrics: SensorHealthMetrics = Depends(get_sensor_health_metrics),
) -> SensorHealth:
    snapshot = evaluate_and_publish_sensor_health(
        reader,
        metrics,
        buoy_id,
        max_age_minutes * 60,
        datetime.now(timezone.utc),
    )
    if snapshot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return SensorHealth.model_validate(snapshot.health, from_attributes=True)


@router.post(
    "/api/v1/buoys/{buoy_id}/sensor-health/check",
    response_model=SensorHealthCheck,
    status_code=status.HTTP_201_CREATED,
    tags=["sensors"],
)
def record_sensor_health_check(
    buoy_id: str,
    max_age_minutes: float = Query(default=30, gt=0, le=10080),
    gateway: SensorHealthCheckGateway = Depends(get_sensor_health_check_gateway),
    metrics: SensorHealthMetrics = Depends(get_sensor_health_metrics),
) -> SensorHealthCheck:
    stored = evaluate_and_persist_sensor_health_check(
        gateway,
        metrics,
        buoy_id,
        max_age_minutes * 60,
        datetime.now(timezone.utc),
    )
    if stored is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return SensorHealthCheck.model_validate(stored, from_attributes=True)
