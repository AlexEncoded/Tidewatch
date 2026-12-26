"""SQLAlchemy adapter for battery telemetry and device ownership queries."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ....application.sensors.battery_ports import BatteryDeviceGateway
from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ....domain.shared.device import DeviceSnapshot
from ....domain.shared.battery import BatteryTelemetrySnapshot
from .entities import BatteryReadingEntity


class BatteryRepository:
    """Persist battery readings while delegating device operations."""

    def __init__(
        self,
        db: Session,
        buoy_activity: BuoyActivityTracker,
        devices: BatteryDeviceGateway,
    ) -> None:
        self.db = db
        self.devices = devices
        self.buoy_activity = buoy_activity

    def buoy_exists(self, buoy_id: str) -> bool:
        return self.devices.buoy_exists(buoy_id)

    def get_device_snapshot(self, device_id: str) -> DeviceSnapshot | None:
        return self.devices.get_device_snapshot(device_id)

    def get_device_snapshot_for_buoy(
        self, buoy_id: str, device_id: str
    ) -> DeviceSnapshot | None:
        return self.devices.get_device_snapshot_for_buoy(buoy_id, device_id)

    def mark_device_seen_by_id(
        self, device_id: str, seen_at: datetime
    ) -> DeviceSnapshot | None:
        return self.devices.mark_device_seen_by_id(device_id, seen_at)

    def add_battery(
        self, reading: BatteryTelemetrySnapshot
    ) -> BatteryTelemetrySnapshot:
        entity = BatteryReadingEntity(
            buoy_id=reading.buoy_id,
            device_id=reading.device_id,
            physical_device_id=reading.physical_device_id,
            battery_percent=reading.battery_percent,
            measured_at=reading.measured_at,
        )
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        self.buoy_activity.mark_buoy_seen_by_id(reading.buoy_id, reading.measured_at)
        return BatteryTelemetrySnapshot(
            buoy_id=entity.buoy_id,
            battery_percent=entity.battery_percent,
            device_id=entity.device_id,
            measured_at=entity.measured_at,
            physical_device_id=entity.physical_device_id,
        )

    def latest_battery(
        self,
        buoy_id: str,
        device_id: str | None = None,
        physical_device_id: str | None = None,
    ) -> BatteryTelemetrySnapshot | None:
        query = (
            select(BatteryReadingEntity)
            .where(BatteryReadingEntity.buoy_id == buoy_id)
            .order_by(BatteryReadingEntity.measured_at.desc())
            .limit(1)
        )
        if device_id is not None:
            query = query.where(BatteryReadingEntity.device_id == device_id)
        if physical_device_id is not None:
            query = query.where(
                BatteryReadingEntity.physical_device_id == physical_device_id
            )
        entity = self.db.scalars(query).first()
        if entity is None:
            return None
        return BatteryTelemetrySnapshot(
            buoy_id=entity.buoy_id,
            battery_percent=entity.battery_percent,
            device_id=entity.device_id,
            measured_at=entity.measured_at,
            physical_device_id=entity.physical_device_id,
        )

    def list_batteries(
        self,
        buoy_id: str,
        limit: int,
        device_id: str | None = None,
        physical_device_id: str | None = None,
    ) -> list[BatteryTelemetrySnapshot]:
        query = (
            select(BatteryReadingEntity)
            .where(BatteryReadingEntity.buoy_id == buoy_id)
            .order_by(BatteryReadingEntity.measured_at.desc())
            .limit(limit)
        )
        if device_id is not None:
            query = query.where(BatteryReadingEntity.device_id == device_id)
        if physical_device_id is not None:
            query = query.where(
                BatteryReadingEntity.physical_device_id == physical_device_id
            )
        return [
            BatteryTelemetrySnapshot(
                buoy_id=entity.buoy_id,
                battery_percent=entity.battery_percent,
                device_id=entity.device_id,
                measured_at=entity.measured_at,
                physical_device_id=entity.physical_device_id,
            )
            for entity in self.db.scalars(query).all()
        ]
