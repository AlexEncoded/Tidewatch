"""Wind and marine current telemetry endpoints."""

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
from .sensor_reading_http import list_sensor_readings_or_404

router = APIRouter()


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
    return list_sensor_readings_or_404(
        gateway, gateway.list_wind, buoy_id, limit, sensor_channel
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
    return list_sensor_readings_or_404(
        gateway, gateway.list_marine_current, buoy_id, limit, sensor_channel
    )
