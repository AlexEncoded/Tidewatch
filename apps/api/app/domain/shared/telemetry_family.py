"""Shared keys for telemetry batch inputs and analysis results."""

from typing import Literal, get_args

from .sensor_family import SensorFamily


TelemetryInputFamily = Literal[
    "temperatures",
    "pressures",
    "salinity",
    "imu",
    "ambient_light",
    "wind",
    "marine_current",
    "turbidity",
    "dissolved_oxygen",
    "ph",
    "conductivity",
    "chlorophyll_a",
    "rainfall",
    "humidity",
    "air_temperature",
    "atmospheric_pressure",
    "acoustic_altimeter",
    "underwater_acoustic",
    "battery",
]
TelemetryResultFamily = Literal[
    "temperature",
    "pressure",
    "salinity",
    "imu",
    "ambient_light",
    "wind",
    "marine_current",
    "turbidity",
    "dissolved_oxygen",
    "ph",
    "conductivity",
    "chlorophyll_a",
    "rainfall",
    "humidity",
    "air_temperature",
    "atmospheric_pressure",
    "acoustic_altimeter",
    "underwater_acoustic",
    "battery",
]
TELEMETRY_READING_FAMILIES: tuple[TelemetryInputFamily, ...] = get_args(
    TelemetryInputFamily
)
TELEMETRY_RESULT_FAMILIES: tuple[TelemetryResultFamily, ...] = get_args(
    TelemetryResultFamily
)
TELEMETRY_SENSOR_FAMILIES: tuple[tuple[TelemetryInputFamily, SensorFamily], ...] = (
    ("temperatures", "temperature"),
    ("pressures", "pressure"),
    ("salinity", "salinity"),
    ("imu", "imu"),
    ("ambient_light", "ambient_light"),
    ("wind", "wind"),
    ("marine_current", "marine_current"),
    ("turbidity", "turbidity"),
    ("dissolved_oxygen", "dissolved_oxygen"),
    ("ph", "ph"),
    ("conductivity", "conductivity"),
    ("chlorophyll_a", "chlorophyll_a"),
    ("rainfall", "rainfall"),
    ("humidity", "humidity"),
    ("air_temperature", "air_temperature"),
    ("atmospheric_pressure", "atmospheric_pressure"),
    ("acoustic_altimeter", "acoustic_altimeter"),
    ("underwater_acoustic", "underwater_acoustic"),
)
