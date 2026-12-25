"""Ambient light telemetry endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import get_ambient_light_telemetry_gateway
from ..telemetry_dependencies import get_telemetry_metrics
from ....application.sensors.ambient_light_ingestion import ingest_ambient_light_reading
from ....application.sensors.ambient_light_ports import AmbientLightTelemetryGateway
from ....application.sensors.sensor_reading_queries import (
    list_sensor_readings as query_sensor_readings,
)
from ....application.sensors.sensor_snapshot_factory import build_ambient_light_snapshot
from ....application.shared.metrics import TelemetryMetrics
from ..schemas.telemetry import AmbientLightReading, AmbientLightReadingCreate

router = APIRouter()


@router.post(
    "/api/v1/buoys/{buoy_id}/ambient-light",
    response_model=AmbientLightReading,
    status_code=status.HTTP_201_CREATED,
    tags=["ambient-light"],
)
def record_ambient_light(
    buoy_id: str,
    payload: AmbientLightReadingCreate,
    gateway: AmbientLightTelemetryGateway = Depends(
        get_ambient_light_telemetry_gateway
    ),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> AmbientLightReading:
    reading = build_ambient_light_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_ambient_light_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/ambient-light",
    response_model=list[AmbientLightReading],
    tags=["ambient-light"],
)
def list_ambient_light(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: AmbientLightTelemetryGateway = Depends(
        get_ambient_light_telemetry_gateway
    ),
) -> list[AmbientLightReading]:
    readings = query_sensor_readings(
        gateway,
        gateway.list_ambient_light,
        buoy_id,
        limit,
        sensor_channel,
    )
    if readings is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return list(readings)
