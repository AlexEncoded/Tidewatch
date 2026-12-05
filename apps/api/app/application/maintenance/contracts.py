"""Structural views of sensor results consumed by maintenance."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from ...domain.shared.device import SensorChannel
from ...domain.shared.reading_quality import MeasuredReading


class MaintenanceBatteryReading(Protocol):
    """Battery values needed to report low charge."""

    battery_percent: float | None


class MaintenanceTemperatureReading(MeasuredReading, Protocol):
    """Temperature fields needed by maintenance alert and quality rules."""

    temperature_celsius: float


class MaintenanceBatteryHealth(Protocol):
    """Battery-health values needed by issues and observability."""

    status: str
    device_a_percent: float | None
    device_b_percent: float | None
    delta_percent: float | None
    degraded_devices: Sequence[SensorChannel]


class MaintenanceSensorHealth(Protocol):
    """Sensor-health fields used to describe maintenance issues."""

    status: str
    degraded_sensors: Sequence[str] | None
    missing_sensors: Sequence[str] | None
    decisions: Mapping[str, str] | None
    temperature_delta_celsius: float | None
    pressure_delta_kpa: float | None
    salinity_delta_psu: float | None
    imu_acceleration_delta_mps2: float | None
    ambient_light_delta_lux: float | None
    wind_speed_delta_mps: float | None
    wind_direction_delta_degrees: float | None
    marine_current_speed_delta_mps: float | None
    marine_current_direction_delta_degrees: float | None
    turbidity_delta_ntu: float | None
    dissolved_oxygen_delta_mg_l: float | None
    ph_delta: float | None
    conductivity_delta_us_cm: float | None
    chlorophyll_a_delta_ug_l: float | None
    rainfall_delta_mm_h: float | None
    humidity_delta_percent: float | None
    air_temperature_delta_celsius: float | None
    atmospheric_pressure_delta_kpa: float | None
    acoustic_altimeter_delta_meters: float | None
    underwater_acoustic_delta_db: float | None
