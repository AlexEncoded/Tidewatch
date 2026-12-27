"""Adapter combining buoy identity with sensor-owned quality counts."""

from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ....application.shared.sensor_telemetry_ports import SensorQualityCountsReader
from ....application.telemetry.quality_ports import QualitySummaryReader
from ....domain.shared.reading_quality import ReadingQuality


class QualitySummaryRepository(QualitySummaryReader):
    """Aggregate quality labels across every quality-bearing sensor family."""

    def __init__(
        self,
        buoy_activity: BuoyActivityTracker,
        sensor_quality_reader: SensorQualityCountsReader,
    ) -> None:
        self.buoy_activity = buoy_activity
        self.sensor_quality_reader = sensor_quality_reader

    def buoy_exists(self, buoy_id: str) -> bool:
        return self.buoy_activity.buoy_exists(buoy_id)

    def quality_counts(self, buoy_id: str) -> dict[ReadingQuality, int]:
        return dict(self.sensor_quality_reader.quality_counts(buoy_id))
