"""Application service for sensor-health evaluation."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from ...domain.sensors.sensor_health import (
    SensorHealthEvaluation,
    SensorHealthCheckSnapshot,
    SensorHealthSnapshot as DomainSensorHealthSnapshot,
    evaluate_sensor_health,
)
from ...domain.shared.device import SensorChannel
from ...domain.shared.reading_quality import MeasuredReading, latest_usable_reading
from ...domain.sensors.sensor_family import SensorFamily
from ...domain.sensors.sensor_health_analysis import calculate_sensor_health_deltas
from ...domain.sensors.sensor_health_rules import (
    SENSOR_DEGRADATION_THRESHOLDS,
    SensorHealthDeltaName,
)
from ...domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from ...domain.shared.telemetry_family import TelemetryInputFamily
from .sensor_health_ports import (
    SensorHealthCheckGateway,
    SensorHealthCheckWriter,
    SensorHealthMetrics,
    SensorHealthReader,
)
from .sensor_health_diagnostics import describe_degraded_sensors


SENSOR_HEALTH_READING_FAMILIES: tuple[
    tuple[TelemetryInputFamily, SensorFamily], ...
] = (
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
SensorHealthReadings = dict[
    SensorFamily, dict[SensorChannel, list[SensorTelemetrySnapshot]]
]


@dataclass(frozen=True)
class SensorHealthSnapshot:
    """Application result shared by the HTTP and maintenance adapters."""

    readings: SensorHealthReadings
    deltas: dict[SensorHealthDeltaName, float | None]
    evaluation: SensorHealthEvaluation
    health: DomainSensorHealthSnapshot
    last_valid_readings: SensorHealthReadings
    degradation_thresholds: Mapping[SensorHealthDeltaName, float]
    degradation_description: str


def assess_sensor_health(
    deltas: Mapping[SensorHealthDeltaName, float | None],
    sensor_readings: Mapping[SensorFamily, Mapping[SensorChannel, MeasuredReading | None]],
) -> SensorHealthEvaluation:
    """Evaluate a sensor snapshot through the sensor-health domain rules."""
    return evaluate_sensor_health(deltas, sensor_readings)


def evaluate_sensor_health_snapshot(
    reader: SensorHealthReader,
    buoy_id: str,
    max_age_seconds: float,
    now: datetime,
) -> SensorHealthSnapshot:
    """Collect, compare and map a buoy's redundant sensor readings."""
    readings, last_valid_readings = _collect_sensor_readings(
        reader, buoy_id, max_age_seconds, now
    )
    deltas = calculate_sensor_health_deltas(readings)
    latest_by_channel = {
        family: {
            channel: channel_readings[0] if channel_readings else None
            for channel, channel_readings in channels.items()
        }
        for family, channels in readings.items()
    }
    evaluation = assess_sensor_health(deltas, latest_by_channel)
    health = DomainSensorHealthSnapshot(
        buoy_id=buoy_id,
        status=evaluation.status,
        temperature_delta_celsius=deltas["temperature"],
        pressure_delta_kpa=deltas["pressure"],
        salinity_delta_psu=deltas["salinity"],
        imu_acceleration_delta_mps2=deltas["imu"],
        ambient_light_delta_lux=deltas["ambient_light"],
        wind_speed_delta_mps=deltas["wind_speed"],
        wind_direction_delta_degrees=deltas["wind_direction"],
        marine_current_speed_delta_mps=deltas["marine_current_speed"],
        marine_current_direction_delta_degrees=deltas["marine_current_direction"],
        turbidity_delta_ntu=deltas["turbidity"],
        dissolved_oxygen_delta_mg_l=deltas["dissolved_oxygen"],
        ph_delta=deltas["ph"],
        conductivity_delta_us_cm=deltas["conductivity"],
        chlorophyll_a_delta_ug_l=deltas["chlorophyll_a"],
        rainfall_delta_mm_h=deltas["rainfall"],
        humidity_delta_percent=deltas["humidity"],
        air_temperature_delta_celsius=deltas["air_temperature"],
        atmospheric_pressure_delta_kpa=deltas["atmospheric_pressure"],
        acoustic_altimeter_delta_meters=deltas["acoustic_altimeter"],
        underwater_acoustic_delta_db=deltas["underwater_acoustic"],
        degraded_sensors=evaluation.degraded_sensors,
        missing_sensors=evaluation.missing_sensors,
        decisions=evaluation.decisions,
        checked_at=now,
    )
    return SensorHealthSnapshot(
        readings,
        deltas,
        evaluation,
        health,
        last_valid_readings,
        SENSOR_DEGRADATION_THRESHOLDS,
        describe_degraded_sensors(
            health, last_valid_readings, SENSOR_DEGRADATION_THRESHOLDS
        ),
    )


def persist_sensor_health_check(
    writer: SensorHealthCheckWriter, health: DomainSensorHealthSnapshot
) -> SensorHealthCheckSnapshot:
    """Persist a completed sensor-health evaluation through its input port."""
    return writer.add_sensor_health_check(health)


def list_sensor_health_check_history(
    reader: SensorHealthReader, buoy_id: str, limit: int
) -> Sequence[SensorHealthCheckSnapshot] | None:
    """Load persisted sensor-health checks for an existing buoy."""
    if not reader.buoy_exists(buoy_id):
        return None
    return reader.list_sensor_health_checks(buoy_id, limit)


def evaluate_and_persist_sensor_health_check(
    gateway: SensorHealthCheckGateway,
    metrics: SensorHealthMetrics,
    buoy_id: str,
    max_age_seconds: float,
    now: datetime,
) -> SensorHealthCheckSnapshot | None:
    """Validate, evaluate, publish, and persist one buoy health check."""
    snapshot = evaluate_and_publish_sensor_health(
        gateway, metrics, buoy_id, max_age_seconds, now
    )
    if snapshot is None:
        return None
    return persist_sensor_health_check(gateway, snapshot.health)


def evaluate_and_publish_sensor_health(
    reader: SensorHealthReader,
    metrics: SensorHealthMetrics,
    buoy_id: str,
    max_age_seconds: float,
    now: datetime,
) -> SensorHealthSnapshot | None:
    """Validate a buoy, evaluate its channels, and publish health metrics."""
    if not reader.buoy_exists(buoy_id):
        return None

    snapshot = evaluate_sensor_health_snapshot(reader, buoy_id, max_age_seconds, now)
    metrics.record_evaluation(
        buoy_id,
        snapshot.readings,
        snapshot.evaluation.degraded_sensors,
        snapshot.evaluation.missing_sensors,
        snapshot.evaluation.decisions,
    )
    return snapshot


def collect_sensor_readings(
    reader: SensorHealthReader,
    buoy_id: str,
    max_age_seconds: float,
    now: datetime,
) -> SensorHealthReadings:
    """Load the latest usable A/B reading for every supported sensor family."""
    return _collect_sensor_readings(reader, buoy_id, max_age_seconds, now)[0]


def _collect_sensor_readings(
    reader: SensorHealthReader,
    buoy_id: str,
    max_age_seconds: float,
    now: datetime,
) -> tuple[SensorHealthReadings, SensorHealthReadings]:
    """Collect current usable readings and each channel's latest good sample."""
    readings: SensorHealthReadings = {}
    last_valid_readings: SensorHealthReadings = {}
    channels: tuple[SensorChannel, ...] = ("A", "B")
    for batch_family, sensor_family in SENSOR_HEALTH_READING_FAMILIES:
        list_readings = getattr(reader, f"list_{batch_family}")
        readings[sensor_family] = {}
        last_valid_readings[sensor_family] = {}
        for channel in channels:
            samples = list_readings(buoy_id, 50, channel)
            readings[sensor_family][channel] = latest_usable_reading(
                samples, max_age_seconds, now
            )
            good_samples = [sample for sample in samples if sample.quality == "good"]
            last_valid_readings[sensor_family][channel] = latest_usable_reading(
                good_samples, now=now
            )
    return readings, last_valid_readings
