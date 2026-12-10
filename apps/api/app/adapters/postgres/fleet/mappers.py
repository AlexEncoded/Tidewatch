"""Map fleet persistence entities to domain snapshots."""

from ....domain.shared.buoy import BuoySnapshot
from ....domain.shared.device import DeviceSnapshot
from .entities import BuoyEntity, DeviceEntity


def device_snapshot(entity: DeviceEntity) -> DeviceSnapshot:
    """Map a registered physical-device entity to its domain snapshot."""
    return DeviceSnapshot(
        buoy_id=entity.buoy_id,
        device_id=entity.device_id,
        sensor_channel=entity.sensor_channel,
        registered_at=entity.registered_at,
        firmware_version=entity.firmware_version,
        status=entity.status,
        last_seen_at=entity.last_seen_at,
    )


def buoy_snapshot(entity: BuoyEntity) -> BuoySnapshot:
    """Map a buoy persistence entity to its domain snapshot."""
    return BuoySnapshot(
        buoy_id=entity.id,
        name=entity.name,
        latitude=entity.latitude,
        longitude=entity.longitude,
        status=entity.status,
        last_seen_at=entity.last_seen_at,
        created_at=entity.created_at,
    )


def buoy_snapshot(entity: BuoyEntity) -> BuoySnapshot:
    """Map a buoy persistence entity to its domain snapshot."""
    return BuoySnapshot(
        buoy_id=entity.id,
        name=entity.name,
        latitude=entity.latitude,
        longitude=entity.longitude,
        status=entity.status,
        last_seen_at=entity.last_seen_at,
        created_at=entity.created_at,
    )
