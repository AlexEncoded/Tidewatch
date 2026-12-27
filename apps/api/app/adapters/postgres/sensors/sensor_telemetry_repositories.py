"""Composition of focused PostgreSQL adapters for sensor telemetry."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ....application.shared.sensor_telemetry_ports import (
    SensorQualityCountsReader,
    SensorTelemetryStore,
)
from ....domain.shared.device import SensorChannel
from ....domain.shared.reading_quality import ReadingQuality
from ....domain.shared.sensor_family import SensorFamily
from ....domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from .temperature_repository import TemperatureRepository
from .pressure_repository import PressureRepository
from .salinity_repository import SalinityRepository
from .imu_repository import ImuRepository
from .ambient_light_repository import AmbientLightRepository
from .wind_repository import WindRepository
from .marine_current_repository import MarineCurrentRepository
from .turbidity_repository import TurbidityRepository
from .dissolved_oxygen_repository import DissolvedOxygenRepository
from .ph_repository import PHRepository
from .conductivity_repository import ConductivityRepository
from .chlorophyll_a_repository import ChlorophyllARepository
from .rainfall_repository import RainfallRepository
from .humidity_repository import HumidityRepository
from .air_temperature_repository import AirTemperatureRepository
from .atmospheric_pressure_repository import AtmosphericPressureRepository
from .acoustic_altimeter_repository import AcousticAltimeterRepository
from .underwater_acoustic_repository import UnderwaterAcousticRepository
from .entities import (
    AcousticAltimeterReadingEntity,
    AirTemperatureReadingEntity,
    AmbientLightReadingEntity,
    AtmosphericPressureReadingEntity,
    ChlorophyllAReadingEntity,
    ConductivityReadingEntity,
    DissolvedOxygenReadingEntity,
    HumidityReadingEntity,
    ImuReadingEntity,
    MarineCurrentReadingEntity,
    PHReadingEntity,
    PressureReadingEntity,
    RainfallReadingEntity,
    SalinityReadingEntity,
    TemperatureReadingEntity,
    TurbidityReadingEntity,
    UnderwaterAcousticReadingEntity,
    WindReadingEntity,
)


QUALITY_READING_ENTITIES = (
    TemperatureReadingEntity,
    PressureReadingEntity,
    SalinityReadingEntity,
    ImuReadingEntity,
    AmbientLightReadingEntity,
    WindReadingEntity,
    MarineCurrentReadingEntity,
    TurbidityReadingEntity,
    DissolvedOxygenReadingEntity,
    PHReadingEntity,
    ConductivityReadingEntity,
    ChlorophyllAReadingEntity,
    RainfallReadingEntity,
    HumidityReadingEntity,
    AirTemperatureReadingEntity,
    AtmosphericPressureReadingEntity,
    AcousticAltimeterReadingEntity,
    UnderwaterAcousticReadingEntity,
)


class SensorTelemetryRepositories(SensorTelemetryStore, SensorQualityCountsReader):
    """Provide the focused sensor adapters used by composite gateways."""

    def __init__(self, db: Session, buoy_activity: BuoyActivityTracker) -> None:
        self.db = db
        self.temperature = TemperatureRepository(db, buoy_activity)
        self.pressure = PressureRepository(db, buoy_activity)
        self.salinity = SalinityRepository(db, buoy_activity)
        self.imu = ImuRepository(db, buoy_activity)
        self.ambient_light = AmbientLightRepository(db, buoy_activity)
        self.wind = WindRepository(db, buoy_activity)
        self.marine_current = MarineCurrentRepository(db, buoy_activity)
        self.turbidity = TurbidityRepository(db, buoy_activity)
        self.dissolved_oxygen = DissolvedOxygenRepository(db, buoy_activity)
        self.ph = PHRepository(db, buoy_activity)
        self.conductivity = ConductivityRepository(db, buoy_activity)
        self.chlorophyll_a = ChlorophyllARepository(db, buoy_activity)
        self.rainfall = RainfallRepository(db, buoy_activity)
        self.humidity = HumidityRepository(db, buoy_activity)
        self.air_temperature = AirTemperatureRepository(db, buoy_activity)
        self.atmospheric_pressure = AtmosphericPressureRepository(db, buoy_activity)
        self.acoustic_altimeter = AcousticAltimeterRepository(db, buoy_activity)
        self.underwater_acoustic = UnderwaterAcousticRepository(db, buoy_activity)

    def add_sensor_reading(
        self, family: SensorFamily, reading: SensorTelemetrySnapshot
    ) -> SensorTelemetrySnapshot:
        repository = getattr(self, family)
        return getattr(repository, f"add_{family}")(reading)

    def list_sensor_readings(
        self,
        family: SensorFamily,
        buoy_id: str,
        limit: int,
        sensor_channel: SensorChannel | None = "A",
    ) -> list[SensorTelemetrySnapshot]:
        repository = getattr(self, family)
        return getattr(repository, f"list_{family}")(
            buoy_id, limit, sensor_channel
        )

    def quality_counts(self, buoy_id: str) -> dict[ReadingQuality, int]:
        counts: dict[ReadingQuality, int] = {
            "good": 0,
            "suspect": 0,
            "invalid": 0,
        }
        for entity in QUALITY_READING_ENTITIES:
            query = (
                select(entity.quality, func.count())
                .where(entity.buoy_id == buoy_id)
                .group_by(entity.quality)
            )
            for quality, count in self.db.execute(query):
                if quality in counts:
                    counts[quality] += count
        return counts
