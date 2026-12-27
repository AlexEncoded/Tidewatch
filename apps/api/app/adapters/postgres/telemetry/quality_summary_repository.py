"""SQLAlchemy adapter for fleet-wide sensor-quality summaries."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ....application.telemetry.quality_ports import QualitySummaryReader
from ....domain.shared.reading_quality import ReadingQuality
from ..sensors.entities import (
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


class QualitySummaryRepository(QualitySummaryReader):
    """Aggregate quality labels across every quality-bearing sensor family."""

    def __init__(self, db: Session, buoy_activity: BuoyActivityTracker) -> None:
        self.db = db
        self.buoy_activity = buoy_activity

    def buoy_exists(self, buoy_id: str) -> bool:
        return self.buoy_activity.buoy_exists(buoy_id)

    def quality_counts(self, buoy_id: str) -> dict[ReadingQuality, int]:
        counts: dict[ReadingQuality, int] = {"good": 0, "suspect": 0, "invalid": 0}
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
