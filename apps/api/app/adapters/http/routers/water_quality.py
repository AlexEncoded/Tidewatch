"""Turbidity and dissolved oxygen telemetry endpoints."""

from collections.abc import Callable, Sequence
from typing import TypeVar, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import (
    get_dissolved_oxygen_telemetry_gateway,
    get_turbidity_telemetry_gateway,
)
from ..telemetry_dependencies import get_telemetry_metrics
from ....application.sensors.dissolved_oxygen_ingestion import (
    ingest_dissolved_oxygen_reading,
)
from ....application.sensors.sensor_reading_queries import (
    SensorChannel,
    SensorReading,
    SensorReadingReader,
    list_sensor_readings as query_sensor_readings,
)
from ....application.sensors.sensor_snapshot_factory import (
    build_dissolved_oxygen_snapshot,
    build_turbidity_snapshot,
)
from ....application.sensors.turbidity_ingestion import ingest_turbidity_reading
from ....application.sensors.water_quality_ports import (
    DissolvedOxygenTelemetryGateway,
    TurbidityTelemetryGateway,
)
from ....application.shared.metrics import TelemetryMetrics
from ..schemas.telemetry import (
    DissolvedOxygenReading,
    DissolvedOxygenReadingCreate,
    TurbidityReading,
    TurbidityReadingCreate,
)

router = APIRouter()
ReadingT = TypeVar("ReadingT", bound=SensorReading)


def _list_water_quality_readings(
    gateway: SensorReadingReader,
    list_readings: Callable[[str, int, SensorChannel | None], Sequence[ReadingT]],
    buoy_id: str,
    limit: int,
    sensor_channel: str,
) -> list[ReadingT]:
    readings = query_sensor_readings(
        gateway,
        list_readings,
        buoy_id,
        limit,
        cast(SensorChannel, sensor_channel),
    )
    if readings is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return list(readings)


@router.post(
    "/api/v1/buoys/{buoy_id}/turbidity",
    response_model=TurbidityReading,
    status_code=status.HTTP_201_CREATED,
    tags=["turbidity"],
)
def record_turbidity(
    buoy_id: str,
    payload: TurbidityReadingCreate,
    gateway: TurbidityTelemetryGateway = Depends(get_turbidity_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> TurbidityReading:
    reading = build_turbidity_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_turbidity_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/turbidity",
    response_model=list[TurbidityReading],
    tags=["turbidity"],
)
def list_turbidity(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: TurbidityTelemetryGateway = Depends(get_turbidity_telemetry_gateway),
) -> list[TurbidityReading]:
    return _list_water_quality_readings(
        gateway, gateway.list_turbidity, buoy_id, limit, sensor_channel
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/dissolved-oxygen",
    response_model=DissolvedOxygenReading,
    status_code=status.HTTP_201_CREATED,
    tags=["dissolved-oxygen"],
)
def record_dissolved_oxygen(
    buoy_id: str,
    payload: DissolvedOxygenReadingCreate,
    gateway: DissolvedOxygenTelemetryGateway = Depends(
        get_dissolved_oxygen_telemetry_gateway
    ),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> DissolvedOxygenReading:
    reading = build_dissolved_oxygen_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_dissolved_oxygen_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/dissolved-oxygen",
    response_model=list[DissolvedOxygenReading],
    tags=["dissolved-oxygen"],
)
def list_dissolved_oxygen(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: DissolvedOxygenTelemetryGateway = Depends(
        get_dissolved_oxygen_telemetry_gateway
    ),
) -> list[DissolvedOxygenReading]:
    return _list_water_quality_readings(
        gateway, gateway.list_dissolved_oxygen, buoy_id, limit, sensor_channel
    )
