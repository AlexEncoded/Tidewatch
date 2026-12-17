"""HTTP contracts for core sensor telemetry and ingestion responses."""

from datetime import datetime, timezone
from ....domain.shared.device import (
    DEVICE_FIRMWARE_MAX_LENGTH,
    DEVICE_ID_MAX_LENGTH,
    DEVICE_ID_MIN_LENGTH,
    SENSOR_ID_MAX_LENGTH,
    SensorChannel,
)
from ....domain.shared.reading_quality import ReadingQuality
from ....domain.sensors.dissolved_oxygen import (
    DISSOLVED_OXYGEN_MAX_MG_L,
    DISSOLVED_OXYGEN_MIN_MG_L,
)
from ....domain.sensors.ph import PH_MAX, PH_MIN
from ....domain.sensors.rainfall import RAINFALL_MAX_MM_H, RAINFALL_MIN_MM_H
from ....domain.sensors.salinity import SALINITY_MAX_PSU, SALINITY_MIN_PSU
from ....domain.sensors.humidity import HUMIDITY_MAX_PERCENT, HUMIDITY_MIN_PERCENT
from ....domain.shared.temperature import (
    SEA_TEMPERATURE_MAX_CELSIUS,
    SEA_TEMPERATURE_MIN_CELSIUS,
)
from ....domain.sensors.turbidity import TURBIDITY_MAX_NTU, TURBIDITY_MIN_NTU
from ....domain.sensors.pressure import WATER_PRESSURE_MAX_KPA, WATER_PRESSURE_MIN_KPA
from ....domain.sensors.acoustic_altimeter import (
    ACOUSTIC_ALTIMETER_MAX_DEPTH_METERS,
    ACOUSTIC_ALTIMETER_MIN_DEPTH_METERS,
)
from ....domain.sensors.ambient_light import AMBIENT_LIGHT_MAX_LUX, AMBIENT_LIGHT_MIN_LUX
from ....domain.sensors.wind import WIND_SPEED_MAX_MPS, WIND_SPEED_MIN_MPS
from ....domain.shared.directions import DIRECTION_MAX_DEGREES, DIRECTION_MIN_DEGREES
from ....domain.sensors.marine_current import (
    MARINE_CURRENT_SPEED_MAX_MPS,
    MARINE_CURRENT_SPEED_MIN_MPS,
)
from ....domain.sensors.imu import (
    IMU_ACCELERATION_MAX_MPS2,
    IMU_ACCELERATION_MIN_MPS2,
    IMU_ANGULAR_VELOCITY_MAX_DPS,
    IMU_ANGULAR_VELOCITY_MIN_DPS,
)
from ....domain.sensors.underwater_acoustic import (
    UNDERWATER_ACOUSTIC_MAX_ECHO_INTENSITY_DB,
    UNDERWATER_ACOUSTIC_MIN_ECHO_INTENSITY_DB,
)
from ....domain.sensors.air_temperature import (
    AIR_TEMPERATURE_MAX_CELSIUS,
    AIR_TEMPERATURE_MIN_CELSIUS,
)
from ....domain.sensors.atmospheric_pressure import (
    ATMOSPHERIC_PRESSURE_MAX_KPA,
    ATMOSPHERIC_PRESSURE_MIN_KPA,
)
from ....domain.sensors.chlorophyll_a import (
    CHLOROPHYLL_A_MAX_UG_L,
    CHLOROPHYLL_A_MIN_UG_L,
)
from ....domain.sensors.conductivity import (
    CONDUCTIVITY_MAX_US_CM,
    CONDUCTIVITY_MIN_US_CM,
)

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from ....domain.shared.telemetry_family import TelemetryResultFamily


class SensorReadingCreateBase(BaseModel):
    @field_validator("measured_at", mode="after", check_fields=False)
    @classmethod
    def measured_at_defaults_to_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    @field_validator(
        "device_id",
        "sensor_id",
        "firmware_version",
        mode="before",
        check_fields=False,
    )
    @classmethod
    def normalize_optional_metadata(cls, value: object, info: ValidationInfo) -> object:
        if value is None or not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            labels = {
                "device_id": "Device ID",
                "sensor_id": "Sensor ID",
                "firmware_version": "Firmware version",
            }
            raise ValueError(f"{labels[info.field_name]} must not be blank")
        return value


class TemperatureReadingCreate(SensorReadingCreateBase):
    temperature_celsius: float = Field(
        ge=SEA_TEMPERATURE_MIN_CELSIUS,
        le=SEA_TEMPERATURE_MAX_CELSIUS,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TemperatureReading(TemperatureReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class PressureReadingCreate(SensorReadingCreateBase):
    pressure_kpa: float = Field(ge=WATER_PRESSURE_MIN_KPA, le=WATER_PRESSURE_MAX_KPA)
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PressureReading(PressureReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class SalinityReadingCreate(SensorReadingCreateBase):
    salinity_psu: float = Field(ge=SALINITY_MIN_PSU, le=SALINITY_MAX_PSU)
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SalinityReading(SalinityReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class ImuReadingCreate(SensorReadingCreateBase):
    acceleration_x_mps2: float = Field(ge=IMU_ACCELERATION_MIN_MPS2, le=IMU_ACCELERATION_MAX_MPS2)
    acceleration_y_mps2: float = Field(ge=IMU_ACCELERATION_MIN_MPS2, le=IMU_ACCELERATION_MAX_MPS2)
    acceleration_z_mps2: float = Field(ge=IMU_ACCELERATION_MIN_MPS2, le=IMU_ACCELERATION_MAX_MPS2)
    angular_velocity_x_dps: float = Field(
        ge=IMU_ANGULAR_VELOCITY_MIN_DPS,
        le=IMU_ANGULAR_VELOCITY_MAX_DPS,
    )
    angular_velocity_y_dps: float = Field(
        ge=IMU_ANGULAR_VELOCITY_MIN_DPS,
        le=IMU_ANGULAR_VELOCITY_MAX_DPS,
    )
    angular_velocity_z_dps: float = Field(
        ge=IMU_ANGULAR_VELOCITY_MIN_DPS,
        le=IMU_ANGULAR_VELOCITY_MAX_DPS,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ImuReading(ImuReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class AmbientLightReadingCreate(SensorReadingCreateBase):
    illuminance_lux: float = Field(
        ge=AMBIENT_LIGHT_MIN_LUX,
        le=AMBIENT_LIGHT_MAX_LUX,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AmbientLightReading(AmbientLightReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class WindReadingCreate(SensorReadingCreateBase):
    wind_speed_mps: float = Field(
        ge=WIND_SPEED_MIN_MPS,
        le=WIND_SPEED_MAX_MPS,
    )
    wind_direction_degrees: float = Field(
        ge=DIRECTION_MIN_DEGREES,
        lt=DIRECTION_MAX_DEGREES,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class WindReading(WindReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class MarineCurrentReadingCreate(SensorReadingCreateBase):
    current_speed_mps: float = Field(
        ge=MARINE_CURRENT_SPEED_MIN_MPS,
        le=MARINE_CURRENT_SPEED_MAX_MPS,
    )
    current_direction_degrees: float = Field(
        ge=DIRECTION_MIN_DEGREES,
        lt=DIRECTION_MAX_DEGREES,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class MarineCurrentReading(MarineCurrentReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class TurbidityReadingCreate(SensorReadingCreateBase):
    turbidity_ntu: float = Field(ge=TURBIDITY_MIN_NTU, le=TURBIDITY_MAX_NTU)
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TurbidityReading(TurbidityReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class DissolvedOxygenReadingCreate(SensorReadingCreateBase):
    dissolved_oxygen_mg_l: float = Field(
        ge=DISSOLVED_OXYGEN_MIN_MG_L,
        le=DISSOLVED_OXYGEN_MAX_MG_L,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DissolvedOxygenReading(DissolvedOxygenReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class PHReadingCreate(SensorReadingCreateBase):
    ph: float = Field(ge=PH_MIN, le=PH_MAX)
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PHReading(PHReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class ConductivityReadingCreate(SensorReadingCreateBase):
    conductivity_us_cm: float = Field(
        ge=CONDUCTIVITY_MIN_US_CM,
        le=CONDUCTIVITY_MAX_US_CM,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConductivityReading(ConductivityReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class ChlorophyllAReadingCreate(SensorReadingCreateBase):
    chlorophyll_a_ug_l: float = Field(
        ge=CHLOROPHYLL_A_MIN_UG_L,
        le=CHLOROPHYLL_A_MAX_UG_L,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ChlorophyllAReading(ChlorophyllAReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class RainfallReadingCreate(SensorReadingCreateBase):
    rainfall_mm_h: float = Field(
        ge=RAINFALL_MIN_MM_H,
        le=RAINFALL_MAX_MM_H,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RainfallReading(RainfallReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class HumidityReadingCreate(SensorReadingCreateBase):
    humidity_percent: float = Field(
        ge=HUMIDITY_MIN_PERCENT,
        le=HUMIDITY_MAX_PERCENT,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HumidityReading(HumidityReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class AirTemperatureReadingCreate(SensorReadingCreateBase):
    air_temperature_celsius: float = Field(
        ge=AIR_TEMPERATURE_MIN_CELSIUS,
        le=AIR_TEMPERATURE_MAX_CELSIUS,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AirTemperatureReading(AirTemperatureReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class AtmosphericPressureReadingCreate(SensorReadingCreateBase):
    atmospheric_pressure_kpa: float = Field(
        ge=ATMOSPHERIC_PRESSURE_MIN_KPA,
        le=ATMOSPHERIC_PRESSURE_MAX_KPA,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AtmosphericPressureReading(AtmosphericPressureReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class AcousticAltimeterReadingCreate(SensorReadingCreateBase):
    depth_meters: float = Field(
        ge=ACOUSTIC_ALTIMETER_MIN_DEPTH_METERS,
        le=ACOUSTIC_ALTIMETER_MAX_DEPTH_METERS,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AcousticAltimeterReading(AcousticAltimeterReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class UnderwaterAcousticReadingCreate(SensorReadingCreateBase):
    echo_intensity_db: float = Field(
        ge=UNDERWATER_ACOUSTIC_MIN_ECHO_INTENSITY_DB,
        le=UNDERWATER_ACOUSTIC_MAX_ECHO_INTENSITY_DB,
    )
    sensor_channel: SensorChannel = "A"
    device_id: str | None = Field(default=None, min_length=DEVICE_ID_MIN_LENGTH, max_length=DEVICE_ID_MAX_LENGTH)
    sensor_id: str | None = Field(default=None, max_length=SENSOR_ID_MAX_LENGTH)
    firmware_version: str | None = Field(default=None, max_length=DEVICE_FIRMWARE_MAX_LENGTH)
    quality: ReadingQuality = "good"
    measured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class UnderwaterAcousticReading(UnderwaterAcousticReadingCreate):
    buoy_id: str

    model_config = {"from_attributes": True}


class TelemetryIngestResponse(BaseModel):
    buoy_id: str
    accepted_readings: int
    accepted_by_family: dict[TelemetryResultFamily, int]
