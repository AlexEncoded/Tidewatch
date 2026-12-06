"""Application service for registering physical buoy devices."""

from ...domain.fleet.devices import (
    DeviceRegistrationCommand,
    DeviceRegistrationConflict,
    DeviceSnapshot,
    validate_device_registration,
)
from ...domain.shared.device import SensorChannel
from .device_errors import DeviceRegistrationConflictError
from .device_ports import DeviceRegistry
from .ports import FleetMetrics


def register_device(
    registry: DeviceRegistry, buoy_id: str, device: DeviceRegistrationCommand
) -> DeviceSnapshot:
    """Register a device after enforcing domain uniqueness rules."""
    registered_device = registry.get_device_snapshot(device.device_id)
    try:
        validate_device_registration(
            device.device_id,
            device.sensor_channel,
            registry.list_device_snapshots(buoy_id),
            existing_registered_device=registered_device,
        )
        return registry.create_device_snapshot(buoy_id, device)
    except DeviceRegistrationConflict as exc:
        raise DeviceRegistrationConflictError(str(exc)) from exc


def register_device_for_buoy(
    registry: DeviceRegistry,
    metrics: FleetMetrics,
    buoy_id: str,
    device_id: str,
    sensor_channel: SensorChannel,
    firmware_version: str | None = None,
) -> DeviceSnapshot | None:
    """Validate buoy existence, register its device, and publish its heartbeat."""
    if not registry.buoy_exists(buoy_id):
        return None

    device = DeviceRegistrationCommand(
        device_id=device_id,
        sensor_channel=sensor_channel,
        firmware_version=firmware_version,
    )
    result = register_device(registry, buoy_id, device)
    metrics.record_device_heartbeat(
        buoy_id, result.device_id, result.sensor_channel, result.last_seen_at
    )
    return result
