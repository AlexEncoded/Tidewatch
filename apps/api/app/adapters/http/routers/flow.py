"""Wind and marine current telemetry endpoints."""

from collections.abc import Callable, Sequence
from typing import TypeVar, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import (
    get_marine_current_telemetry_gateway,
    get_wind_telemetry_gateway,
)
from ..telemetry_dependencies import get_telemetry_metrics
from ....application.sensors.flow_ports import (
    MarineCurrentTelemetryGateway,
    WindTelemetryGateway,
)
from ....application.sensors.marine_current_ingestion import (
    ingest_marine_current_reading,
)
from ....application.sensors.sensor_reading_queries import (
    SensorChannel,
    SensorReading,
    SensorReadingReader,
    list_sensor_readings as query_sensor_readings,
)
from ....application.sensors.sensor_snapshot_factory import (
    build_marine_current_snapshot,
    build_wind_snapshot,
)
from ....application.sensors.wind_ingestion import ingest_wind_reading
from ....application.shared.metrics import TelemetryMetrics
from ..schemas.telemetry import (
    MarineCurrentReading,
    MarineCurrentReadingCreate,
    WindReading,
    WindReadingCreate,
)

router = APIRouter()
ReadingT = TypeVar("ReadingT", bound=SensorReading)


def _list_flow_readings(
    gateway: SensorReadingReader,
    list_readings: Callable[[str, int, SensorChannel | None], Sequence[ReadingT]],
    buoy_id: str,
    limit: int,
    sensor_channel: SensorChannel,
) -> list[ReadingT]:
    readings = query_sensor_readings(
        gateway, list_readings, buoy_id, limit, sensor_channel
    )
    if readings is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return list(readings)


@router.post(
    "/api/v1/buoys/{buoy_id}/wind",
    response_model=WindReading,
    status_code=status.HTTP_201_CREATED,
    tags=["wind"],
)
def record_wind(
    buoy_id: str,
    payload: WindReadingCreate,
    gateway: WindTelemetryGateway = Depends(get_wind_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> WindReading:
    reading = build_wind_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_wind_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/wind",
    response_model=list[WindReading],
    tags=["wind"],
)
def list_wind(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: WindTelemetryGateway = Depends(get_wind_telemetry_gateway),
) -> list[WindReading]:
    return _list_flow_readings(
        gateway, gateway.list_wind, buoy_id, limit, cast(SensorChannel, sensor_channel)
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/marine-current",
    response_model=MarineCurrentReading,
    status_code=status.HTTP_201_CREATED,
    tags=["marine-current"],
)
def record_marine_current(
    buoy_id: str,
    payload: MarineCurrentReadingCreate,
    gateway: MarineCurrentTelemetryGateway = Depends(
        get_marine_current_telemetry_gateway
    ),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> MarineCurrentReading:
    reading = build_marine_current_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_marine_current_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/marine-current",
    response_model=list[MarineCurrentReading],
    tags=["marine-current"],
)
def list_marine_current(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: MarineCurrentTelemetryGateway = Depends(
        get_marine_current_telemetry_gateway
    ),
) -> list[MarineCurrentReading]:
    return _list_flow_readings(
        gateway,
        gateway.list_marine_current,
        buoy_id,
        limit,
        cast(SensorChannel, sensor_channel),
    )
