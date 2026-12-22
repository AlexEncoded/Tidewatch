"""HTTP request contracts for ingesting batches of buoy telemetry."""

from pydantic import BaseModel, Field, field_validator, model_validator

from ....domain.shared.device import DEVICE_ID_MAX_LENGTH, DEVICE_ID_MIN_LENGTH
from ....domain.shared.telemetry_family import (
    TELEMETRY_READING_FAMILIES,
    TELEMETRY_SENSOR_FAMILIES,
)
from .battery import BatteryReadingCreate
from .devices import DeviceCommunicationTelemetry, DeviceRuntimeTelemetry
from .fleet import BuoyLocationReadingCreate
from .telemetry import (
    AcousticAltimeterReadingCreate,
    AirTemperatureReadingCreate,
    AmbientLightReadingCreate,
    AtmosphericPressureReadingCreate,
    ChlorophyllAReadingCreate,
    ConductivityReadingCreate,
    DissolvedOxygenReadingCreate,
    HumidityReadingCreate,
    ImuReadingCreate,
    MarineCurrentReadingCreate,
    PHReadingCreate,
    PressureReadingCreate,
    RainfallReadingCreate,
    SalinityReadingCreate,
    TemperatureReadingCreate,
    TurbidityReadingCreate,
    UnderwaterAcousticReadingCreate,
    WindReadingCreate,
)


class TelemetryBatchCreate(BaseModel):
    device_id: str | None = Field(
        default=None,
        min_length=DEVICE_ID_MIN_LENGTH,
        max_length=DEVICE_ID_MAX_LENGTH,
    )
    temperatures: list[TemperatureReadingCreate] = Field(default_factory=list, max_length=100)
    pressures: list[PressureReadingCreate] = Field(default_factory=list, max_length=100)
    salinity: list[SalinityReadingCreate] = Field(default_factory=list, max_length=100)
    imu: list[ImuReadingCreate] = Field(default_factory=list, max_length=100)
    ambient_light: list[AmbientLightReadingCreate] = Field(default_factory=list, max_length=100)
    wind: list[WindReadingCreate] = Field(default_factory=list, max_length=100)
    marine_current: list[MarineCurrentReadingCreate] = Field(default_factory=list, max_length=100)
    turbidity: list[TurbidityReadingCreate] = Field(default_factory=list, max_length=100)
    dissolved_oxygen: list[DissolvedOxygenReadingCreate] = Field(default_factory=list, max_length=100)
    ph: list[PHReadingCreate] = Field(default_factory=list, max_length=100)
    conductivity: list[ConductivityReadingCreate] = Field(default_factory=list, max_length=100)
    chlorophyll_a: list[ChlorophyllAReadingCreate] = Field(default_factory=list, max_length=100)
    rainfall: list[RainfallReadingCreate] = Field(default_factory=list, max_length=100)
    humidity: list[HumidityReadingCreate] = Field(default_factory=list, max_length=100)
    air_temperature: list[AirTemperatureReadingCreate] = Field(default_factory=list, max_length=100)
    atmospheric_pressure: list[AtmosphericPressureReadingCreate] = Field(default_factory=list, max_length=100)
    acoustic_altimeter: list[AcousticAltimeterReadingCreate] = Field(default_factory=list, max_length=100)
    underwater_acoustic: list[UnderwaterAcousticReadingCreate] = Field(default_factory=list, max_length=100)
    battery: list[BatteryReadingCreate] = Field(default_factory=list, max_length=2)
    location: BuoyLocationReadingCreate | None = None
    device_runtime: DeviceRuntimeTelemetry | None = None
    device_communications: DeviceCommunicationTelemetry | None = None

    @field_validator("battery", mode="before")
    @classmethod
    def normalize_battery_payload(cls, value: object) -> object:
        if value is None:
            return []
        return [value] if isinstance(value, dict) else value

    @model_validator(mode="after")
    def must_contain_readings(self) -> "TelemetryBatchCreate":
        has_sensor_readings = any(
            getattr(self, family) for family in TELEMETRY_READING_FAMILIES
        )
        if not (
            has_sensor_readings
            or self.location
            or self.device_runtime
            or self.device_communications
        ):
            raise ValueError("Telemetry batch must contain at least one reading")
        if self.device_runtime is not None and self.device_id is None:
            raise ValueError("Device runtime telemetry requires a physical device_id")
        if self.device_communications is not None and self.device_id is None:
            raise ValueError("Device communication telemetry requires a physical device_id")
        battery_devices = [reading.device_id for reading in self.battery]
        if len(battery_devices) != len(set(battery_devices)):
            raise ValueError("Telemetry batch cannot contain duplicate battery devices")
        for input_family, family in TELEMETRY_SENSOR_FAMILIES:
            readings = getattr(self, input_family)
            channels = [reading.sensor_channel for reading in readings]
            if len(channels) != len(set(channels)):
                raise ValueError(f"Telemetry batch cannot contain duplicate {family} channels")
        return self
