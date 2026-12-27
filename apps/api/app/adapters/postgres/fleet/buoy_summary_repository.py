"""Read adapter composing buoy snapshots and latest telemetry readings."""

from collections.abc import Mapping

from ....application.fleet.ports import (
    BuoySummaryBatteryReader,
    BuoySummaryBuoyReader,
    BuoySummaryReadings,
    BuoySummarySnapshot,
    BuoySummaryTelemetryReader,
)
from ....domain.shared.device import SensorChannel


class BuoySummaryRepository:
    """Build fleet overview snapshots from fleet and telemetry adapters."""

    def __init__(
        self,
        registry: BuoySummaryBuoyReader,
        telemetry_readers: Mapping[str, BuoySummaryTelemetryReader],
        battery_reader: BuoySummaryBatteryReader,
    ) -> None:
        self.registry = registry
        self.telemetry_readers = telemetry_readers
        self.battery_reader = battery_reader

    def list_buoy_summaries(self) -> list[BuoySummarySnapshot]:
        summaries = []
        buoys = self.registry.list_buoy_snapshots()
        for buoy in buoys:
            latest_readings: BuoySummaryReadings = {}
            for family, get_latest in self.telemetry_readers.items():
                channel_a = get_latest(buoy.buoy_id, "A")
                latest_readings[family] = {
                    "latest": channel_a,
                    "A": channel_a,
                    "B": get_latest(buoy.buoy_id, "B"),
                }

            battery_a = self.battery_reader(buoy.buoy_id, "A")
            latest_readings["battery"] = {
                "latest": battery_a,
                "A": battery_a,
                "B": self.battery_reader(buoy.buoy_id, "B"),
            }
            summaries.append(
                BuoySummarySnapshot(
                    buoy=buoy, latest_readings=latest_readings
                )
            )
        return summaries
