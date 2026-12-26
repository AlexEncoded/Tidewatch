"""Composite persistence adapter for batch telemetry ingestion."""

from datetime import datetime

from ....application.shared.buoy_activity_ports import BuoyActivityTracker
from ....application.shared.sensor_telemetry_ports import SensorTelemetryStore
from ....application.telemetry.ports import (
    TelemetryBatteryStore,
    TelemetryLocationStore,
)
from ....domain.sensors.pressure import PressureTelemetrySnapshot
from ....domain.sensors.temperature import TemperatureTelemetrySnapshot
from ....domain.shared.battery import BatteryTelemetrySnapshot
from ....domain.shared.location import LocationTelemetrySnapshot
from ....domain.sensors.imu import ImuTelemetrySnapshot
from ....domain.sensors.underwater_acoustic import UnderwaterAcousticTelemetrySnapshot
from ....domain.sensors.acoustic_altimeter import AcousticAltimeterTelemetrySnapshot
from ....domain.sensors.atmospheric_pressure import AtmosphericPressureTelemetrySnapshot
from ....domain.sensors.air_temperature import AirTemperatureTelemetrySnapshot
from ....domain.sensors.humidity import HumidityTelemetrySnapshot
from ....domain.sensors.rainfall import RainfallTelemetrySnapshot
from ....domain.sensors.chlorophyll_a import ChlorophyllATelemetrySnapshot
from ....domain.sensors.conductivity import ConductivityTelemetrySnapshot
from ....domain.sensors.ph import PHTelemetrySnapshot
from ....domain.sensors.dissolved_oxygen import DissolvedOxygenTelemetrySnapshot
from ....domain.sensors.turbidity import TurbidityTelemetrySnapshot
from ....domain.sensors.salinity import SalinityTelemetrySnapshot
from ....domain.sensors.marine_current import MarineCurrentTelemetrySnapshot
from ....domain.sensors.wind import WindTelemetrySnapshot
from ....domain.sensors.ambient_light import AmbientLightTelemetrySnapshot

from ....domain.shared.device import DeviceSnapshot
from ....domain.shared.buoy import BuoySnapshot
from ....domain.shared.sensor_family import SensorFamily
from ....domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from ....domain.shared.device import SensorChannel

_SENSOR_SNAPSHOT_TYPES = {
    "temperature": TemperatureTelemetrySnapshot,
    "pressure": PressureTelemetrySnapshot,
    "salinity": SalinityTelemetrySnapshot,
    "imu": ImuTelemetrySnapshot,
    "ambient_light": AmbientLightTelemetrySnapshot,
    "wind": WindTelemetrySnapshot,
    "marine_current": MarineCurrentTelemetrySnapshot,
    "turbidity": TurbidityTelemetrySnapshot,
    "dissolved_oxygen": DissolvedOxygenTelemetrySnapshot,
    "ph": PHTelemetrySnapshot,
    "conductivity": ConductivityTelemetrySnapshot,
    "chlorophyll_a": ChlorophyllATelemetrySnapshot,
    "rainfall": RainfallTelemetrySnapshot,
    "humidity": HumidityTelemetrySnapshot,
    "air_temperature": AirTemperatureTelemetrySnapshot,
    "atmospheric_pressure": AtmosphericPressureTelemetrySnapshot,
    "acoustic_altimeter": AcousticAltimeterTelemetrySnapshot,
    "underwater_acoustic": UnderwaterAcousticTelemetrySnapshot,
}
class TelemetryIngestionRepository:
    """Adapt explicit telemetry stores to the batch-ingestion gateway."""

    def __init__(
        self,
        sensors: SensorTelemetryStore,
        battery: TelemetryBatteryStore,
        locations: TelemetryLocationStore,
        buoy_activity: BuoyActivityTracker,
    ) -> None:
        self.sensors = sensors
        self.battery = battery
        self.locations = locations
        self.buoy_activity = buoy_activity

    def buoy_exists(self, buoy_id: str) -> bool:
        return self.buoy_activity.buoy_exists(buoy_id)

    def add_location(
        self, reading: LocationTelemetrySnapshot
    ) -> LocationTelemetrySnapshot:
        return self.locations.add_location(reading)

    def list_locations(self, buoy_id: str, limit: int, since: datetime | None = None, until: datetime | None = None) -> list[LocationTelemetrySnapshot]:
        return self.locations.list_locations(buoy_id, limit, since, until)

    def get_device_snapshot(self, device_id: str) -> DeviceSnapshot | None:
        return self.battery.get_device_snapshot(device_id)

    def get_device_snapshot_for_buoy(
        self, buoy_id: str, device_id: str
    ) -> DeviceSnapshot | None:
        return self.battery.get_device_snapshot_for_buoy(buoy_id, device_id)

    def mark_device_seen_by_id(self, device_id: str, seen_at: datetime) -> DeviceSnapshot | None:
        return self.battery.mark_device_seen_by_id(device_id, seen_at)

    def mark_buoy_seen_by_id(self, buoy_id: str, seen_at: datetime) -> BuoySnapshot | None:
        return self.buoy_activity.mark_buoy_seen_by_id(buoy_id, seen_at)

    def add_battery(self, reading: BatteryTelemetrySnapshot) -> BatteryTelemetrySnapshot:
        return self.battery.add_battery(reading)

    def add_sensor_reading(
        self, family: SensorFamily, reading: SensorTelemetrySnapshot
    ) -> SensorTelemetrySnapshot:
        """Persist a validated sensor snapshot through its family repository."""
        expected_type = _SENSOR_SNAPSHOT_TYPES[family]
        if not isinstance(reading, expected_type):
            raise TypeError(
                f"{family} requires {expected_type.__name__}, "
                f"not {type(reading).__name__}"
            )
        return self.sensors.add_sensor_reading(family, reading)

    def list_batteries(self, buoy_id: str, limit: int, device_id: str | None = None, physical_device_id: str | None = None) -> list[BatteryTelemetrySnapshot]:
        return self.battery.list_batteries(buoy_id, limit, device_id, physical_device_id)

    def latest_battery(self, buoy_id: str, device_id: str | None = None, physical_device_id: str | None = None) -> BatteryTelemetrySnapshot | None:
        return self.battery.latest_battery(buoy_id, device_id, physical_device_id)

    def add_temperature(self, reading: TemperatureTelemetrySnapshot) -> TemperatureTelemetrySnapshot:
        return self.sensors.add_sensor_reading("temperature", reading)

    def list_temperatures(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[TemperatureTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("temperature", buoy_id, limit, sensor_channel)

    def add_pressure(self, reading: PressureTelemetrySnapshot) -> PressureTelemetrySnapshot:
        return self.sensors.add_sensor_reading("pressure", reading)

    def list_pressures(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[PressureTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("pressure", buoy_id, limit, sensor_channel)

    def add_salinity(self, reading: SalinityTelemetrySnapshot) -> SalinityTelemetrySnapshot:
        return self.sensors.add_sensor_reading("salinity", reading)

    def list_salinity(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[SalinityTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("salinity", buoy_id, limit, sensor_channel)

    def add_imu(self, reading: ImuTelemetrySnapshot) -> ImuTelemetrySnapshot:
        return self.sensors.add_sensor_reading("imu", reading)

    def list_imu(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[ImuTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("imu", buoy_id, limit, sensor_channel)

    def add_ambient_light(self, reading: AmbientLightTelemetrySnapshot) -> AmbientLightTelemetrySnapshot:
        return self.sensors.add_sensor_reading("ambient_light", reading)

    def list_ambient_light(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[AmbientLightTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("ambient_light", buoy_id, limit, sensor_channel)

    def add_wind(self, reading: WindTelemetrySnapshot) -> WindTelemetrySnapshot:
        return self.sensors.add_sensor_reading("wind", reading)

    def list_wind(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[WindTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("wind", buoy_id, limit, sensor_channel)

    def add_marine_current(self, reading: MarineCurrentTelemetrySnapshot) -> MarineCurrentTelemetrySnapshot:
        return self.sensors.add_sensor_reading("marine_current", reading)

    def list_marine_current(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[MarineCurrentTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("marine_current", buoy_id, limit, sensor_channel)

    def add_turbidity(self, reading: TurbidityTelemetrySnapshot) -> TurbidityTelemetrySnapshot:
        return self.sensors.add_sensor_reading("turbidity", reading)

    def list_turbidity(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[TurbidityTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("turbidity", buoy_id, limit, sensor_channel)

    def add_dissolved_oxygen(self, reading: DissolvedOxygenTelemetrySnapshot) -> DissolvedOxygenTelemetrySnapshot:
        return self.sensors.add_sensor_reading("dissolved_oxygen", reading)

    def list_dissolved_oxygen(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[DissolvedOxygenTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("dissolved_oxygen", buoy_id, limit, sensor_channel)

    def add_ph(self, reading: PHTelemetrySnapshot) -> PHTelemetrySnapshot:
        return self.sensors.add_sensor_reading("ph", reading)

    def list_ph(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[PHTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("ph", buoy_id, limit, sensor_channel)

    def add_conductivity(self, reading: ConductivityTelemetrySnapshot) -> ConductivityTelemetrySnapshot:
        return self.sensors.add_sensor_reading("conductivity", reading)

    def list_conductivity(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[ConductivityTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("conductivity", buoy_id, limit, sensor_channel)

    def add_chlorophyll_a(self, reading: ChlorophyllATelemetrySnapshot) -> ChlorophyllATelemetrySnapshot:
        return self.sensors.add_sensor_reading("chlorophyll_a", reading)

    def list_chlorophyll_a(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[ChlorophyllATelemetrySnapshot]:
        return self.sensors.list_sensor_readings("chlorophyll_a", buoy_id, limit, sensor_channel)

    def add_rainfall(self, reading: RainfallTelemetrySnapshot) -> RainfallTelemetrySnapshot:
        return self.sensors.add_sensor_reading("rainfall", reading)

    def list_rainfall(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[RainfallTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("rainfall", buoy_id, limit, sensor_channel)

    def add_humidity(self, reading: HumidityTelemetrySnapshot) -> HumidityTelemetrySnapshot:
        return self.sensors.add_sensor_reading("humidity", reading)

    def list_humidity(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[HumidityTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("humidity", buoy_id, limit, sensor_channel)

    def add_air_temperature(self, reading: AirTemperatureTelemetrySnapshot) -> AirTemperatureTelemetrySnapshot:
        return self.sensors.add_sensor_reading("air_temperature", reading)

    def list_air_temperature(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[AirTemperatureTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("air_temperature", buoy_id, limit, sensor_channel)

    def add_atmospheric_pressure(self, reading: AtmosphericPressureTelemetrySnapshot) -> AtmosphericPressureTelemetrySnapshot:
        return self.sensors.add_sensor_reading("atmospheric_pressure", reading)

    def list_atmospheric_pressure(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[AtmosphericPressureTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("atmospheric_pressure", buoy_id, limit, sensor_channel)

    def add_acoustic_altimeter(self, reading: AcousticAltimeterTelemetrySnapshot) -> AcousticAltimeterTelemetrySnapshot:
        return self.sensors.add_sensor_reading("acoustic_altimeter", reading)

    def list_acoustic_altimeter(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[AcousticAltimeterTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("acoustic_altimeter", buoy_id, limit, sensor_channel)

    def add_underwater_acoustic(self, reading: UnderwaterAcousticTelemetrySnapshot) -> UnderwaterAcousticTelemetrySnapshot:
        return self.sensors.add_sensor_reading("underwater_acoustic", reading)

    def list_underwater_acoustic(self, buoy_id: str, limit: int, sensor_channel: SensorChannel | None = "A") -> list[UnderwaterAcousticTelemetrySnapshot]:
        return self.sensors.list_sensor_readings("underwater_acoustic", buoy_id, limit, sensor_channel)
