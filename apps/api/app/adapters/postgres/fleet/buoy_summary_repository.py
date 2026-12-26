"""SQLAlchemy adapter composing buoy identity and latest sensor readings."""

from sqlalchemy.orm import Session

from ....application.fleet.ports import BuoySummaryReadings, BuoySummarySnapshot
from .buoy_registry_repository import BuoyRegistryRepository
from .device_repository import DeviceRepository
from ..sensors.temperature_repository import TemperatureRepository
from ..sensors.pressure_repository import PressureRepository
from ..sensors.salinity_repository import SalinityRepository
from ..sensors.imu_repository import ImuRepository
from ..sensors.ambient_light_repository import AmbientLightRepository
from ..sensors.wind_repository import WindRepository
from ..sensors.marine_current_repository import MarineCurrentRepository
from ..sensors.turbidity_repository import TurbidityRepository
from ..sensors.dissolved_oxygen_repository import DissolvedOxygenRepository
from ..sensors.ph_repository import PHRepository
from ..sensors.conductivity_repository import ConductivityRepository
from ..sensors.chlorophyll_a_repository import ChlorophyllARepository
from ..sensors.rainfall_repository import RainfallRepository
from ..sensors.humidity_repository import HumidityRepository
from ..sensors.air_temperature_repository import AirTemperatureRepository
from ..sensors.atmospheric_pressure_repository import AtmosphericPressureRepository
from ..sensors.acoustic_altimeter_repository import AcousticAltimeterRepository
from ..sensors.underwater_acoustic_repository import UnderwaterAcousticRepository
from ..sensors.battery_repository import BatteryRepository


class BuoySummaryRepository:
    """Build fleet overview snapshots from fleet and telemetry adapters."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.registry = BuoyRegistryRepository(db)
        self.temperature = TemperatureRepository(db, self.registry)
        self.pressure = PressureRepository(db, self.registry)
        self.salinity = SalinityRepository(db, self.registry)
        self.imu = ImuRepository(db, self.registry)
        self.ambient_light = AmbientLightRepository(db, self.registry)
        self.wind = WindRepository(db, self.registry)
        self.marine_current = MarineCurrentRepository(db, self.registry)
        self.turbidity = TurbidityRepository(db, self.registry)
        self.dissolved_oxygen = DissolvedOxygenRepository(db, self.registry)
        self.ph = PHRepository(db, self.registry)
        self.conductivity = ConductivityRepository(db, self.registry)
        self.chlorophyll_a = ChlorophyllARepository(db, self.registry)
        self.rainfall = RainfallRepository(db, self.registry)
        self.humidity = HumidityRepository(db, self.registry)
        self.air_temperature = AirTemperatureRepository(db, self.registry)
        self.atmospheric_pressure = AtmosphericPressureRepository(db, self.registry)
        self.acoustic_altimeter = AcousticAltimeterRepository(db, self.registry)
        self.underwater_acoustic = UnderwaterAcousticRepository(db, self.registry)
        self.battery = BatteryRepository(db, self.registry, DeviceRepository(db))

    def list_buoy_summaries(self) -> list[BuoySummarySnapshot]:
        summaries = []
        telemetry_readers = {
            "temperature": self.temperature.latest_temperature,
            "pressure": self.pressure.latest_pressure,
            "salinity": self.salinity.latest_salinity,
            "imu": self.imu.latest_imu,
            "ambient_light": self.ambient_light.latest_ambient_light,
            "wind": self.wind.latest_wind,
            "marine_current": self.marine_current.latest_marine_current,
            "turbidity": self.turbidity.latest_turbidity,
            "dissolved_oxygen": self.dissolved_oxygen.latest_dissolved_oxygen,
            "ph": self.ph.latest_ph,
            "conductivity": self.conductivity.latest_conductivity,
            "chlorophyll_a": self.chlorophyll_a.latest_chlorophyll_a,
            "rainfall": self.rainfall.latest_rainfall,
            "humidity": self.humidity.latest_humidity,
            "air_temperature": self.air_temperature.latest_air_temperature,
            "atmospheric_pressure": self.atmospheric_pressure.latest_atmospheric_pressure,
            "acoustic_altimeter": self.acoustic_altimeter.latest_acoustic_altimeter,
            "underwater_acoustic": self.underwater_acoustic.latest_underwater_acoustic,
        }
        buoys = self.registry.list_buoy_snapshots()
        for buoy in buoys:
            latest_readings: BuoySummaryReadings = {}
            for family, get_latest in telemetry_readers.items():
                channel_a = get_latest(buoy.buoy_id, "A")
                latest_readings[family] = {
                    "latest": channel_a,
                    "A": channel_a,
                    "B": get_latest(buoy.buoy_id, "B"),
                }

            battery_a = self.battery.latest_battery(buoy.buoy_id, "A")
            latest_readings["battery"] = {
                "latest": battery_a,
                "A": battery_a,
                "B": self.battery.latest_battery(buoy.buoy_id, "B"),
            }
            summaries.append(
                BuoySummarySnapshot(
                    buoy=buoy, latest_readings=latest_readings
                )
            )
        return summaries
