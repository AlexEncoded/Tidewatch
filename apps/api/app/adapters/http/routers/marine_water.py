"""Temperature, pressure, and salinity telemetry endpoints."""

from collections.abc import Callable, Sequence
from typing import TypeVar, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import (
    get_pressure_telemetry_gateway,
    get_salinity_telemetry_gateway,
    get_temperature_telemetry_gateway,
)
from ..telemetry_dependencies import get_telemetry_metrics
from ....application.sensors.marine_water_ports import (
    PressureTelemetryGateway,
    SalinityTelemetryGateway,
    TemperatureTelemetryGateway,
)
from ....application.sensors.pressure_ingestion import ingest_pressure_reading
from ....application.sensors.salinity_ingestion import ingest_salinity_reading
from ....application.sensors.sensor_reading_queries import (
    SensorChannel,
    SensorReading,
    SensorReadingReader,
    list_sensor_readings as query_sensor_readings,
)
from ....application.sensors.sensor_snapshot_factory import (
    build_pressure_snapshot,
    build_salinity_snapshot,
    build_temperature_snapshot,
)
from ....application.sensors.temperature_ingestion import ingest_temperature_reading
from ....application.shared.metrics import TelemetryMetrics
from ..schemas.telemetry import (
    PressureReading,
    PressureReadingCreate,
    SalinityReading,
    SalinityReadingCreate,
    TemperatureReading,
    TemperatureReadingCreate,
)

router = APIRouter()
ReadingT = TypeVar("ReadingT", bound=SensorReading)


def _list_marine_water_readings(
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
    "/api/v1/buoys/{buoy_id}/temperatures",
    response_model=TemperatureReading,
    status_code=status.HTTP_201_CREATED,
    tags=["temperature"],
)
def record_temperature(
    buoy_id: str,
    payload: TemperatureReadingCreate,
    gateway: TemperatureTelemetryGateway = Depends(get_temperature_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> TemperatureReading:
    reading = build_temperature_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_temperature_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/temperatures",
    response_model=list[TemperatureReading],
    tags=["temperature"],
)
def list_temperatures(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: TemperatureTelemetryGateway = Depends(get_temperature_telemetry_gateway),
) -> list[TemperatureReading]:
    return _list_marine_water_readings(
        gateway, gateway.list_temperatures, buoy_id, limit, sensor_channel
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/pressures",
    response_model=PressureReading,
    status_code=status.HTTP_201_CREATED,
    tags=["pressure"],
)
def record_pressure(
    buoy_id: str,
    payload: PressureReadingCreate,
    gateway: PressureTelemetryGateway = Depends(get_pressure_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> PressureReading:
    reading = build_pressure_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_pressure_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/pressures",
    response_model=list[PressureReading],
    tags=["pressure"],
)
def list_pressures(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: PressureTelemetryGateway = Depends(get_pressure_telemetry_gateway),
) -> list[PressureReading]:
    return _list_marine_water_readings(
        gateway, gateway.list_pressures, buoy_id, limit, sensor_channel
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/salinity",
    response_model=SalinityReading,
    status_code=status.HTTP_201_CREATED,
    tags=["salinity"],
)
def record_salinity(
    buoy_id: str,
    payload: SalinityReadingCreate,
    gateway: SalinityTelemetryGateway = Depends(get_salinity_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> SalinityReading:
    reading = build_salinity_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_salinity_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/salinity",
    response_model=list[SalinityReading],
    tags=["salinity"],
)
def list_salinity(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: SalinityTelemetryGateway = Depends(get_salinity_telemetry_gateway),
) -> list[SalinityReading]:
    return _list_marine_water_readings(
        gateway, gateway.list_salinity, buoy_id, limit, sensor_channel
    )
