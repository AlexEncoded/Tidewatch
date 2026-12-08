"""Sensor-owned descriptions used to explain degraded readings."""

from collections.abc import Mapping, Sequence
from datetime import timezone

from ...domain.shared.device import SensorChannel
from ...domain.shared.sensor_family import SensorFamily
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from ...domain.sensors.sensor_health import SensorHealthSnapshot as DomainSensorHealthSnapshot

LastValidSensorReadings = Mapping[
    SensorFamily, Mapping[SensorChannel, Sequence[SensorTelemetrySnapshot]]
]

_SENSOR_DELTA_DETAILS = {
    "temperature": ("temperature_delta_celsius", "°C", "temperature"),
    "pressure": ("pressure_delta_kpa", "kPa", "pressure"),
    "salinity": ("salinity_delta_psu", "PSU", "salinity"),
    "imu": ("imu_acceleration_delta_mps2", "m/s²", "imu"),
    "ambient_light": ("ambient_light_delta_lux", "lux", "ambient_light"),
    "wind_speed": ("wind_speed_delta_mps", "m/s", "wind"),
    "wind_direction": ("wind_direction_delta_degrees", "°", "wind"),
    "marine_current_speed": (
        "marine_current_speed_delta_mps",
        "m/s",
        "marine_current",
    ),
    "marine_current_direction": (
        "marine_current_direction_delta_degrees",
        "°",
        "marine_current",
    ),
    "turbidity": ("turbidity_delta_ntu", "NTU", "turbidity"),
    "dissolved_oxygen": (
        "dissolved_oxygen_delta_mg_l",
        "mg/L",
        "dissolved_oxygen",
    ),
    "ph": ("ph_delta", "pH", "ph"),
    "conductivity": ("conductivity_delta_us_cm", "µS/cm", "conductivity"),
    "chlorophyll_a": ("chlorophyll_a_delta_ug_l", "µg/L", "chlorophyll_a"),
    "rainfall": ("rainfall_delta_mm_h", "mm/h", "rainfall"),
    "humidity": ("humidity_delta_percent", "percentage points", "humidity"),
    "air_temperature": (
        "air_temperature_delta_celsius",
        "°C",
        "air_temperature",
    ),
    "atmospheric_pressure": (
        "atmospheric_pressure_delta_kpa",
        "kPa",
        "atmospheric_pressure",
    ),
    "acoustic_altimeter": (
        "acoustic_altimeter_delta_meters",
        "m",
        "acoustic_altimeter",
    ),
    "underwater_acoustic": (
        "underwater_acoustic_delta_db",
        "dB",
        "underwater_acoustic",
    ),
}

_SENSOR_READING_DETAILS = {
    "temperature": ("temperature", "temperature_celsius", "°C"),
    "pressure": ("pressure", "pressure_kpa", "kPa"),
    "salinity": ("salinity", "salinity_psu", "PSU"),
    "imu": (
        "imu",
        ("acceleration_x_mps2", "acceleration_y_mps2", "acceleration_z_mps2"),
        "m/s²",
    ),
    "ambient_light": ("ambient_light", "illuminance_lux", "lux"),
    "wind_speed": ("wind", "wind_speed_mps", "m/s"),
    "wind_direction": ("wind", "wind_direction_degrees", "°"),
    "marine_current_speed": ("marine_current", "current_speed_mps", "m/s"),
    "marine_current_direction": (
        "marine_current",
        "current_direction_degrees",
        "°",
    ),
    "turbidity": ("turbidity", "turbidity_ntu", "NTU"),
    "dissolved_oxygen": ("dissolved_oxygen", "dissolved_oxygen_mg_l", "mg/L"),
    "ph": ("ph", "ph", "pH"),
    "conductivity": ("conductivity", "conductivity_us_cm", "µS/cm"),
    "chlorophyll_a": ("chlorophyll_a", "chlorophyll_a_ug_l", "µg/L"),
    "rainfall": ("rainfall", "rainfall_mm_h", "mm/h"),
    "humidity": ("humidity", "humidity_percent", "%"),
    "air_temperature": ("air_temperature", "air_temperature_celsius", "°C"),
    "atmospheric_pressure": (
        "atmospheric_pressure",
        "atmospheric_pressure_kpa",
        "kPa",
    ),
    "acoustic_altimeter": ("acoustic_altimeter", "depth_meters", "m"),
    "underwater_acoustic": ("underwater_acoustic", "echo_intensity_db", "dB"),
}


def describe_degraded_sensors(
    health: DomainSensorHealthSnapshot,
    last_valid_readings: (
        LastValidSensorReadings | None
    ) = None,
    degradation_thresholds: Mapping[str, float] | None = None,
) -> str:
    degraded = health.degraded_sensors or []
    descriptions = []
    for sensor in degraded:
        details = _SENSOR_DELTA_DETAILS.get(sensor)
        if details is None:
            if sensor == "wind" and any(
                name in degraded for name in ("wind_speed", "wind_direction")
            ):
                continue
            if sensor == "marine_current" and any(
                name in degraded
                for name in ("marine_current_speed", "marine_current_direction")
            ):
                continue
            descriptions.append(sensor)
            continue

        attribute, unit, family = details
        delta = getattr(health, attribute)
        threshold = (degradation_thresholds or {}).get(sensor)
        decision = (health.decisions or {}).get(family)
        description = sensor
        has_comparison = delta is not None and threshold is not None
        if has_comparison:
            description += (
                f" (A/B delta {delta:g} {unit} > tolerance "
                f"{threshold:g} {unit}"
            )
            if decision == "fallback_a":
                description += "; selected A"
            elif decision == "fallback_b":
                description += "; selected B"
            elif decision == "invalid":
                description += "; no channel selected"
        reading_details = _SENSOR_READING_DETAILS.get(sensor)
        if reading_details is not None and last_valid_readings is not None:
            reading_family, value_attribute, reading_unit = reading_details
            channel_values = []
            for channel, samples in last_valid_readings.get(reading_family, {}).items():
                sample = samples[0] if samples else None
                if isinstance(value_attribute, tuple):
                    components = [getattr(sample, name, None) for name in value_attribute]
                    value = (
                        "(" + ", ".join(
                            f"{component:g}" for component in components
                        ) + ")"
                        if all(component is not None for component in components)
                        else None
                    )
                else:
                    value = getattr(sample, value_attribute, None)
                measured_at = getattr(sample, "measured_at", None)
                if value is None or measured_at is None:
                    continue
                if measured_at.tzinfo is None:
                    measured_at = measured_at.replace(tzinfo=timezone.utc)
                channel_values.append(
                    f"{channel}={value} {reading_unit} at {measured_at.isoformat()}"
                )
            if channel_values:
                description += f"; last good: {', '.join(channel_values)}"
        if has_comparison:
            description += ")"
        descriptions.append(description)
    return ", ".join(descriptions)
