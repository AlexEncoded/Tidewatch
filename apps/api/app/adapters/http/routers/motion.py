"""IMU motion telemetry endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import get_imu_telemetry_gateway
from ..telemetry_dependencies import get_telemetry_metrics
from ....application.sensors.motion_ingestion import ingest_imu_reading
from ....application.sensors.motion_ports import ImuTelemetryGateway
from ....application.sensors.sensor_snapshot_factory import build_imu_snapshot
from ....application.shared.metrics import TelemetryMetrics
from ..schemas.telemetry import ImuReading, ImuReadingCreate
from .sensor_reading_http import list_sensor_readings_or_404

router = APIRouter()


@router.post(
    "/api/v1/buoys/{buoy_id}/imu",
    response_model=ImuReading,
    status_code=status.HTTP_201_CREATED,
    tags=["imu"],
)
def record_imu(
    buoy_id: str,
    payload: ImuReadingCreate,
    gateway: ImuTelemetryGateway = Depends(get_imu_telemetry_gateway),
    metrics: TelemetryMetrics = Depends(get_telemetry_metrics),
) -> ImuReading:
    reading = build_imu_snapshot(buoy_id, payload.model_dump(), None)
    saved_reading = ingest_imu_reading(gateway, metrics, reading)
    if saved_reading is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return saved_reading


@router.get(
    "/api/v1/buoys/{buoy_id}/imu",
    response_model=list[ImuReading],
    tags=["imu"],
)
def list_imu(
    buoy_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    sensor_channel: str = Query(default="A", pattern="^(A|B)$"),
    gateway: ImuTelemetryGateway = Depends(get_imu_telemetry_gateway),
) -> list[ImuReading]:
    return list_sensor_readings_or_404(
        gateway, gateway.list_imu, buoy_id, limit, sensor_channel
    )
