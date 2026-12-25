"""Turbidity and dissolved oxygen telemetry endpoints."""

from collections.abc import Callable, Sequence
from typing import TypeVar, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import (
    get_chlorophyll_a_telemetry_gateway,
    get_conductivity_telemetry_gateway,
    get_dissolved_oxygen_telemetry_gateway,
    get_ph_telemetry_gateway,
    get_turbidity_telemetry_gateway,
)
from ..telemetry_dependencies import get_telemetry_metrics
from ....application.sensors.dissolved_oxygen_ingestion import (
    ingest_dissolved_oxygen_reading,
)
from ....application.sensors.chlorophyll_a_ingestion import (
    ingest_chlorophyll_a_reading,
)
from ....application.sensors.conductivity_ingestion import ingest_conductivity_reading
from ....application.sensors.ph_ingestion import ingest_ph_reading
from ....application.sensors.sensor_reading_queries import (
    SensorChannel,
    SensorReading,
    SensorReadingReader,
    list_sensor_readings as query_sensor_readings,
)
from ....application.sensors.sensor_snapshot_factory import (
    build_dissolved_oxygen_snapshot,
    build_chlorophyll_a_snapshot,
    build_conductivity_snapshot,
    build_ph_snapshot,
    build_turbidity_snapshot,
)
from ....application.sensors.turbidity_ingestion import ingest_turbidity_reading
from ....application.sensors.water_quality_ports import (
    ChlorophyllATelemetryGateway,
    ConductivityTelemetryGateway,
    DissolvedOxygenTelemetryGateway,
    PHTelemetryGateway,
    TurbidityTelemetryGateway,
)
from ....application.shared.metrics import TelemetryMetrics
from ..schemas.telemetry import (
    ChlorophyllAReading,
    ChlorophyllAReadingCreate,
    ConductivityReading,
    ConductivityReadingCreate,
    DissolvedOxygenReading,
    DissolvedOxygenReadingCreate,
    TurbidityReading,
    TurbidityReadingCreate,
    PHReading,
    PHReadingCreate,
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


@router.post(
    "/api/v1/buoys/{buoy_id}/ph",
    response_model=PHReading,
    status_code=status.HTTP_201_CREATED,
    tags=["ph"],
)
def record_ph(
    buoy_id: str,
    payload: PHReadingCreate,
    gateway: PHTelemetryGateway = Depends(get_ph_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> PHReading:
    reading = build_ph_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_ph_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/ph",
    response_model=list[PHReading],
    tags=["ph"],
)
def list_ph(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: PHTelemetryGateway = Depends(get_ph_telemetry_gateway),
) -> list[PHReading]:
    return _list_water_quality_readings(
        gateway, gateway.list_ph, buoy_id, limit, sensor_channel
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/conductivity",
    response_model=ConductivityReading,
    status_code=status.HTTP_201_CREATED,
    tags=["conductivity"],
)
def record_conductivity(
    buoy_id: str,
    payload: ConductivityReadingCreate,
    gateway: ConductivityTelemetryGateway = Depends(get_conductivity_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> ConductivityReading:
    reading = build_conductivity_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_conductivity_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/conductivity",
    response_model=list[ConductivityReading],
    tags=["conductivity"],
)
def list_conductivity(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: ConductivityTelemetryGateway = Depends(get_conductivity_telemetry_gateway),
) -> list[ConductivityReading]:
    return _list_water_quality_readings(
        gateway, gateway.list_conductivity, buoy_id, limit, sensor_channel
    )


@router.post(
    "/api/v1/buoys/{buoy_id}/chlorophyll-a",
    response_model=ChlorophyllAReading,
    status_code=status.HTTP_201_CREATED,
    tags=["chlorophyll-a"],
)
def record_chlorophyll_a(
    buoy_id: str,
    payload: ChlorophyllAReadingCreate,
    gateway: ChlorophyllATelemetryGateway = Depends(
        get_chlorophyll_a_telemetry_gateway
    ),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> ChlorophyllAReading:
    reading = build_chlorophyll_a_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_chlorophyll_a_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/chlorophyll-a",
    response_model=list[ChlorophyllAReading],
    tags=["chlorophyll-a"],
)
def list_chlorophyll_a(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: ChlorophyllATelemetryGateway = Depends(
        get_chlorophyll_a_telemetry_gateway
    ),
) -> list[ChlorophyllAReading]:
    return _list_water_quality_readings(
        gateway, gateway.list_chlorophyll_a, buoy_id, limit, sensor_channel
    )
