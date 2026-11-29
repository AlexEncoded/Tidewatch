"""HTTP routes for buoy device management."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..fleet_dependencies import (
    get_device_health_reader,
    get_device_listing_reader,
    get_device_registry,
    get_device_status_registry,
    get_fleet_metrics,
)
from ....application.fleet.device_registration import register_device_for_buoy
from ....application.fleet.device_listing import list_devices_for_buoy
from ....application.fleet.device_status import update_device_status_for_buoy
from ....domain.fleet.devices import (
    DeviceRegistrationCommand,
    DeviceStatusCommand,
)
from ....application.fleet.device_errors import (
    DeviceNotFound,
    DeviceRegistrationConflictError,
)
from ....application.fleet.device_health import get_device_health_for_buoy
from ....schemas.devices import Device, DeviceCreate, DeviceHealth, DeviceStatusUpdate
from ....application.fleet.device_ports import (
    DeviceHealthReader,
    DeviceListingReader,
    DeviceRegistry,
    DeviceStatusRegistry,
)
from ....application.fleet.ports import FleetMetrics


router = APIRouter()


@router.post(
    "/api/v1/buoys/{buoy_id}/devices",
    response_model=Device,
    status_code=status.HTTP_201_CREATED,
    tags=["devices"],
)
def register_device(
    buoy_id: str,
    payload: DeviceCreate,
    registry: DeviceRegistry = Depends(get_device_registry),
    metrics: FleetMetrics = Depends(get_fleet_metrics),
) -> Device:
    try:
        command = DeviceRegistrationCommand(
            device_id=payload.device_id,
            sensor_channel=payload.sensor_channel,
            firmware_version=payload.firmware_version,
        )
        result = register_device_for_buoy(registry, metrics, buoy_id, command)
        if result is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
        return Device.model_validate(result, from_attributes=True)
    except DeviceRegistrationConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from None


@router.get(
    "/api/v1/buoys/{buoy_id}/devices",
    response_model=list[Device],
    tags=["devices"],
)
def list_devices(
    buoy_id: str,
    reader: DeviceListingReader = Depends(get_device_listing_reader),
) -> list[Device]:
    snapshots = list_devices_for_buoy(reader, buoy_id)
    if snapshots is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return [Device.model_validate(snapshot, from_attributes=True) for snapshot in snapshots]


@router.get(
    "/api/v1/buoys/{buoy_id}/devices/health",
    response_model=list[DeviceHealth],
    tags=["devices"],
)
def device_health(
    buoy_id: str,
    max_age_minutes: float = Query(default=30, gt=0, le=10080),
    reader: DeviceHealthReader = Depends(get_device_health_reader),
) -> list[DeviceHealth]:
    snapshots = get_device_health_for_buoy(
        reader, buoy_id, datetime.now(timezone.utc), max_age_minutes * 60
    )
    if snapshots is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return [DeviceHealth.model_validate(snapshot, from_attributes=True) for snapshot in snapshots]


@router.patch(
    "/api/v1/buoys/{buoy_id}/devices/{device_id}/status",
    response_model=Device,
    tags=["devices"],
)
def update_device_status(
    buoy_id: str,
    device_id: str,
    payload: DeviceStatusUpdate,
    registry: DeviceStatusRegistry = Depends(get_device_status_registry),
) -> Device:
    try:
        result = update_device_status_for_buoy(
            registry,
            buoy_id,
            device_id,
            DeviceStatusCommand(status=payload.status),
        )
        if result is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
        return Device.model_validate(result, from_attributes=True)
    except DeviceNotFound as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
