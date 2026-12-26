"""SQLAlchemy adapter for atmospheric-pressure telemetry persistence and queries."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ....domain.sensors.atmospheric_pressure import AtmosphericPressureTelemetrySnapshot
from ....domain.shared.device import SensorChannel
from .entities import AtmosphericPressureReadingEntity


class AtmosphericPressureRepository:
    """Persist atmospheric-pressure readings and refresh buoy activity."""

    def __init__(self, db: Session, buoy_activity: BuoyActivityTracker) -> None:
        self.db = db
        self.buoy_activity = buoy_activity

    def buoy_exists(self, buoy_id: str) -> bool:
        return self.buoy_activity.buoy_exists(buoy_id)

    def add_atmospheric_pressure(
        self, reading: AtmosphericPressureTelemetrySnapshot
    ) -> AtmosphericPressureTelemetrySnapshot:
        entity = AtmosphericPressureReadingEntity(
            buoy_id=reading.buoy_id,
            atmospheric_pressure_kpa=reading.atmospheric_pressure_kpa,
            sensor_channel=reading.sensor_channel,
            device_id=reading.device_id,
            sensor_id=reading.sensor_id,
            firmware_version=reading.firmware_version,
            quality=reading.quality,
            measured_at=reading.measured_at,
        )
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        self.buoy_activity.mark_buoy_seen_by_id(reading.buoy_id, reading.measured_at)
        return AtmosphericPressureTelemetrySnapshot(
            buoy_id=entity.buoy_id,
            atmospheric_pressure_kpa=entity.atmospheric_pressure_kpa,
            measured_at=entity.measured_at,
            sensor_channel=entity.sensor_channel,
            device_id=entity.device_id,
            sensor_id=entity.sensor_id,
            firmware_version=entity.firmware_version,
            quality=entity.quality,
        )

    def list_atmospheric_pressure(
        self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A"
    ) -> list[AtmosphericPressureTelemetrySnapshot]:
        query = (
            select(AtmosphericPressureReadingEntity)
            .where(AtmosphericPressureReadingEntity.buoy_id == buoy_id)
            .order_by(AtmosphericPressureReadingEntity.measured_at.desc())
            .limit(limit)
        )
        if sensor_channel is not None:
            query = query.where(
                AtmosphericPressureReadingEntity.sensor_channel == sensor_channel
            )
        return [
            AtmosphericPressureTelemetrySnapshot(
                buoy_id=entity.buoy_id,
                atmospheric_pressure_kpa=entity.atmospheric_pressure_kpa,
                measured_at=entity.measured_at,
                sensor_channel=entity.sensor_channel,
                device_id=entity.device_id,
                sensor_id=entity.sensor_id,
                firmware_version=entity.firmware_version,
                quality=entity.quality,
            )
            for entity in self.db.scalars(query).all()
        ]

    def latest_atmospheric_pressure(
        self, buoy_id: str, sensor_channel: SensorChannel = "A"
    ) -> AtmosphericPressureTelemetrySnapshot | None:
        readings = self.list_atmospheric_pressure(buoy_id, 1, sensor_channel)
        return readings[0] if readings else None
