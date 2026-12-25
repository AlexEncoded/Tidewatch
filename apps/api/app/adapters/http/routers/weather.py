"""Rainfall and atmospheric telemetry endpoints."""

from collections.abc import Callable, Sequence
from typing import TypeVar, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import (
    get_air_temperature_telemetry_gateway,
    get_atmospheric_pressure_telemetry_gateway,
    get_humidity_telemetry_gateway,
    get_rainfall_telemetry_gateway,
)
from ..telemetry_dependencies import get_telemetry_metrics
from ....application.sensors.air_temperature_ingestion import (
    ingest_air_temperature_reading,
)
from ....application.sensors.atmospheric_pressure_ingestion import (
    ingest_atmospheric_pressure_reading,
)
from ....application.sensors.humidity_ingestion import ingest_humidity_reading
from ....application.sensors.rainfall_ingestion import ingest_rainfall_reading
from ....application.sensors.sensor_reading_queries import (
    SensorChannel,
    SensorReading,
    SensorReadingReader,
    list_sensor_readings as query_sensor_readings,
)
from ....application.sensors.sensor_snapshot_factory import (
    build_air_temperature_snapshot,
    build_atmospheric_pressure_snapshot,
    build_humidity_snapshot,
    build_rainfall_snapshot,
)
from ....application.sensors.weather_ports import (
    AirTemperatureTelemetryGateway,
    AtmosphericPressureTelemetryGateway,
    HumidityTelemetryGateway,
    RainfallTelemetryGateway,
)
from ....application.shared.metrics import TelemetryMetrics
from ..schemas.telemetry import (
    AirTemperatureReading,
    AirTemperatureReadingCreate,
    AtmosphericPressureReading,
    AtmosphericPressureReadingCreate,
    HumidityReading,
    HumidityReadingCreate,
    RainfallReading,
    RainfallReadingCreate,
)

router = APIRouter()
ReadingT = TypeVar("ReadingT", bound=SensorReading)


def _list_weather_readings(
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
    "/api/v1/buoys/{buoy_id}/rainfall",
    response_model=RainfallReading,
    status_code=status.HTTP_201_CREATED,
    tags=["rainfall"],
)
def record_rainfall(
    buoy_id: str,
    payload: RainfallReadingCreate,
    gateway: RainfallTelemetryGateway = Depends(get_rainfall_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> RainfallReading:
    reading = build_rainfall_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_rainfall_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/rainfall",
    response_model=list[RainfallReading],
    tags=["rainfall"],
)
def list_rainfall(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: RainfallTelemetryGateway = Depends(get_rainfall_telemetry_gateway),
) -> list[RainfallReading]:
    return _list_weather_readings(
        gateway, gateway.list_rainfall, buoy_id, limit, sensor_channel
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/humidity",
    response_model=HumidityReading,
    status_code=status.HTTP_201_CREATED,
    tags=["humidity"],
)
def record_humidity(
    buoy_id: str,
    payload: HumidityReadingCreate,
    gateway: HumidityTelemetryGateway = Depends(get_humidity_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> HumidityReading:
    reading = build_humidity_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_humidity_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/humidity",
    response_model=list[HumidityReading],
    tags=["humidity"],
)
def list_humidity(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: HumidityTelemetryGateway = Depends(get_humidity_telemetry_gateway),
) -> list[HumidityReading]:
    return _list_weather_readings(
        gateway, gateway.list_humidity, buoy_id, limit, sensor_channel
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/air-temperature",
    response_model=AirTemperatureReading,
    status_code=status.HTTP_201_CREATED,
    tags=["air-temperature"],
)
def record_air_temperature(
    buoy_id: str,
    payload: AirTemperatureReadingCreate,
    gateway: AirTemperatureTelemetryGateway = Depends(
        get_air_temperature_telemetry_gateway
    ),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> AirTemperatureReading:
    reading = build_air_temperature_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_air_temperature_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/air-temperature",
    response_model=list[AirTemperatureReading],
    tags=["air-temperature"],
)
def list_air_temperature(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: AirTemperatureTelemetryGateway = Depends(
        get_air_temperature_telemetry_gateway
    ),
) -> list[AirTemperatureReading]:
    return _list_weather_readings(
        gateway, gateway.list_air_temperature, buoy_id, limit, sensor_channel
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/atmospheric-pressure",
    response_model=AtmosphericPressureReading,
    status_code=status.HTTP_201_CREATED,
    tags=["atmospheric-pressure"],
)
def record_atmospheric_pressure(
    buoy_id: str,
    payload: AtmosphericPressureReadingCreate,
    gateway: AtmosphericPressureTelemetryGateway = Depends(
        get_atmospheric_pressure_telemetry_gateway
    ),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> AtmosphericPressureReading:
    reading = build_atmospheric_pressure_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_atmospheric_pressure_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/atmospheric-pressure",
    response_model=list[AtmosphericPressureReading],
    tags=["atmospheric-pressure"],
)
def list_atmospheric_pressure(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: AtmosphericPressureTelemetryGateway = Depends(
        get_atmospheric_pressure_telemetry_gateway
    ),
) -> list[AtmosphericPressureReading]:
    return _list_weather_readings(
        gateway, gateway.list_atmospheric_pressure, buoy_id, limit, sensor_channel
    )
