"""Specialized sensor telemetry endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..sensor_dependencies import (
    get_sensor_health_reader,
    get_sensor_health_check_gateway,
    get_sensor_health_metrics,
)
from ....application.sensors.sensor_health_ports import (
    SensorHealthCheckGateway,
    SensorHealthMetrics,
    SensorHealthReader,
)
from ....application.sensors.sensor_health import (
    evaluate_and_persist_sensor_health_check,
    evaluate_and_publish_sensor_health,
    list_sensor_health_check_history,
)
from ..schemas.sensors import SensorHealth, SensorHealthCheck
router = APIRouter()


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
