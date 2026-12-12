"""Transport-independent orchestration for telemetry batch ingestion."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import cast

from .batch import TelemetryBatchCommand
from .ports import (
    TelemetryBatchUnitOfWork,
    TelemetryBatteryRecorder,
    TelemetryDeviceHeartbeatRecorder,
    TelemetryIngestionJobStore,
    TelemetryMetrics,
    TelemetryMovementMetricsRecorder,
    TelemetrySensorMetricsRecorder,
)
from .ports import TelemetryIngestionGateway
from .ingestion import (
    atomic_telemetry_batch,
    build_location_snapshot,
    build_battery_snapshot,
    empty_accepted_reading_counts,
)
from ..shared.sensor_snapshot_factory import SensorTelemetrySnapshotFactory
from ...domain.shared.device import SensorChannel
from ...domain.shared.reading_quality import ReadingQuality
from ...domain.shared.telemetry_family import (
    TELEMETRY_SENSOR_FAMILIES,
    TelemetryResultFamily,
)
from ...domain.telemetry.job import TelemetryJobIdempotencyConflict, TelemetryJobStatus
from ...domain.shared.device import DeviceOwnershipError


class TelemetryBuoyNotFound(LookupError):
    """Raised when a telemetry batch references an unknown buoy."""


class TelemetryDeviceNotFound(LookupError):
    """Raised when a batch references an unknown or foreign device."""


class TelemetryBatchInvalid(ValueError):
    """Raised when a telemetry batch violates a device or sensor rule."""


class TelemetryIdempotencyConflict(ValueError):
    """Raised when an idempotency key is reused with a different payload."""


@dataclass(frozen=True)
class TelemetryIngestOutcome:
    buoy_id: str
    accepted_readings: int
    accepted_by_family: dict[TelemetryResultFamily, int]


@dataclass(frozen=True)
class TelemetryQueuedOutcome:
    job_id: str
    status: TelemetryJobStatus
    status_url: str


def _latest_measurement_time(payload: TelemetryBatchCommand) -> datetime | None:
    timestamps = [
        reading.get("measured_at")
        for family in payload.readings.values()
        for reading in family
        if isinstance(reading.get("measured_at"), datetime)
    ]
    if payload.location is not None:
        location_time = payload.location.get("measured_at")
        if isinstance(location_time, datetime):
            timestamps.append(location_time)
    if payload.device_runtime is not None:
        runtime_time = payload.device_runtime.get("measured_at")
        if isinstance(runtime_time, datetime):
            timestamps.append(runtime_time)
    if payload.device_communications is not None:
        communications_time = payload.device_communications.get("measured_at")
        if isinstance(communications_time, datetime):
            timestamps.append(communications_time)
    if not timestamps:
        return None
    normalized = [
        value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
        for value in timestamps
    ]
    return max(normalized, key=lambda value: value.timestamp())


@atomic_telemetry_batch
def process_telemetry_batch(
    buoy_id: str,
    payload: TelemetryBatchCommand,
    *,
    gateway: TelemetryIngestionGateway,
    snapshot_factory: SensorTelemetrySnapshotFactory,
    unit_of_work: TelemetryBatchUnitOfWork,
    metrics: TelemetryMetrics,
    record_battery: TelemetryBatteryRecorder,
    record_heartbeat: TelemetryDeviceHeartbeatRecorder,
    record_sensor_metrics: TelemetrySensorMetricsRecorder,
    record_movement: TelemetryMovementMetricsRecorder,
    jobs: TelemetryIngestionJobStore | None = None,
    idempotency_key: str | None = None,
    queued_mode: bool = False,
    clock_observation_at: datetime | None = None,
    idempotency_fingerprint: str | None = None,
    trace_context: dict[str, str] | None = None,
) -> TelemetryIngestOutcome | TelemetryQueuedOutcome:
    if not gateway.buoy_exists(buoy_id):
        raise TelemetryBuoyNotFound("Buoy not found")
    if payload.device_id is not None:
        try:
            sensor_channels = (
                reading["sensor_channel"]
                for family_name, family in payload.readings.items()
                if family_name != "battery"
                for reading in family
            )
            sensor_channels = (
                *sensor_channels,
                *(reading["device_id"] for reading in payload.readings["battery"]),
            )
            device, seen_at = record_heartbeat(
                gateway,
                buoy_id,
                payload.device_id,
                seen_at=clock_observation_at,
                sensor_channels=sensor_channels,
            )
        except DeviceOwnershipError as exc:
            raise TelemetryDeviceNotFound(str(exc)) from None
        except ValueError as exc:
            raise TelemetryBatchInvalid(str(exc)) from None
        metrics.metric("device_last_seen_timestamp_seconds").labels(
            buoy_id=buoy_id,
            device_id=device.device_id,
            sensor_channel=device.sensor_channel,
        ).set(seen_at.timestamp())
        metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
            seen_at.timestamp()
        )
        if clock_observation_at is not None:
            latest_measurement = _latest_measurement_time(payload)
            if latest_measurement is not None:
                metrics.metric("device_clock_offset_seconds").labels(
                    buoy_id=buoy_id,
                    device_id=device.device_id,
                    sensor_channel=device.sensor_channel,
                ).set((latest_measurement - clock_observation_at).total_seconds())
        runtime_labels = {
            "buoy_id": buoy_id,
            "device_id": device.device_id,
            "sensor_channel": device.sensor_channel,
        }
        if payload.device_runtime is not None:
            metrics.metric("device_cpu_usage_percent").labels(
                **runtime_labels
            ).set(payload.device_runtime["cpu_usage_percent"])
            metrics.metric("device_memory_usage_percent").labels(
                **runtime_labels
            ).set(payload.device_runtime["memory_usage_percent"])
        if payload.device_communications is not None:
            communications = payload.device_communications
            if communications["packet_loss_percent"] is not None:
                metrics.metric("device_packet_loss_percent").labels(
                    **runtime_labels
                ).set(communications["packet_loss_percent"])
            if communications["round_trip_latency_ms"] is not None:
                metrics.metric("device_round_trip_latency_ms").labels(
                    **runtime_labels
                ).set(communications["round_trip_latency_ms"])
            if communications["signal_strength_dbm"] is not None:
                metrics.metric("device_signal_strength_dbm").labels(
                    **runtime_labels
                ).set(communications["signal_strength_dbm"])
            if communications["signal_to_noise_ratio_db"] is not None:
                metrics.metric("device_signal_to_noise_ratio_db").labels(
                    **runtime_labels
                ).set(communications["signal_to_noise_ratio_db"])
    else:
        seen_at = None

    if queued_mode and jobs is not None:
        if payload.device_id is None:
            seen_at = datetime.now(timezone.utc)
            gateway.mark_buoy_seen_by_id(buoy_id, seen_at)
            metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
                seen_at.timestamp()
            )
        try:
            enqueue_result = jobs.enqueue_with_result(
                buoy_id,
                payload.as_json_mapping(),
                now=clock_observation_at,
                idempotency_key=idempotency_key,
                idempotency_fingerprint=idempotency_fingerprint,
                trace_context=trace_context,
            )
        except TelemetryJobIdempotencyConflict as exc:
            raise TelemetryIdempotencyConflict(str(exc)) from exc
        if enqueue_result.created:
            for input_family, sensor_family in TELEMETRY_SENSOR_FAMILIES:
                for reading in payload.readings[input_family]:
                    values = {
                        name: value
                        for name, value in reading.items()
                        if isinstance(value, (int, float)) and not isinstance(value, bool)
                    }
                    record_sensor_metrics(
                        metrics,
                        buoy_id,
                        sensor_family,
                        cast(SensorChannel, reading.get("sensor_channel", "A")),
                        cast(ReadingQuality, reading.get("quality", "good")),
                        values,
                    )
        job = enqueue_result.job
        status_url = f"/api/v1/telemetry/jobs/{job.job_id}"
        return TelemetryQueuedOutcome(
            job_id=job.job_id, status=job.status, status_url=status_url
        )

    if payload.location is not None:
        location = build_location_snapshot(
            buoy_id, dict(payload.location), payload.device_id
        )
        gateway.add_location(location)
        if location.altitude_meters is not None:
            metrics.metric("current_gnss_altitude_meters").labels(
                buoy_id=buoy_id
            ).set(location.altitude_meters)
        if location.speed_mps is not None:
            metrics.metric("current_gnss_speed_mps").labels(
                buoy_id=buoy_id
            ).set(location.speed_mps)
        for axis in ("east", "north", "up"):
            velocity = getattr(location, f"velocity_{axis}_mps")
            if velocity is not None:
                metrics.metric(f"current_gnss_velocity_{axis}_mps").labels(
                    buoy_id=buoy_id
                ).set(velocity)
        if location.hdop is not None:
            metrics.metric("current_gnss_hdop").labels(
                buoy_id=buoy_id
            ).set(location.hdop)
        if location.satellites is not None:
            metrics.metric("current_gnss_satellites").labels(
                buoy_id=buoy_id
            ).set(location.satellites)
        record_movement(gateway, metrics, buoy_id)

    accepted = 0
    accepted_by_family = empty_accepted_reading_counts()
    for reading_payload in payload.readings["temperatures"]:
        reading = snapshot_factory.build(
            "temperature", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("temperature", reading)
        record_sensor_metrics(
            metrics, buoy_id, "temperature", reading.sensor_channel, reading.quality,
            {"temperature_celsius": reading.temperature_celsius},
        )
        accepted_by_family["temperature"] += 1
        accepted += 1

    for reading_payload in payload.readings["pressures"]:
        reading = snapshot_factory.build(
            "pressure", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("pressure", reading)
        record_sensor_metrics(
            metrics, buoy_id, "pressure", reading.sensor_channel, reading.quality,
            {"pressure_kpa": reading.pressure_kpa},
        )
        accepted_by_family["pressure"] += 1
        accepted += 1

    for reading_payload in payload.readings["salinity"]:
        reading = snapshot_factory.build(
            "salinity", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("salinity", reading)
        record_sensor_metrics(
            metrics, buoy_id, "salinity", reading.sensor_channel, reading.quality,
            {"salinity_psu": reading.salinity_psu},
        )
        accepted_by_family["salinity"] += 1
        accepted += 1

    for reading_payload in payload.readings["imu"]:
        reading = snapshot_factory.build(
            "imu", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("imu", reading)
        record_sensor_metrics(
            metrics, buoy_id, "imu", reading.sensor_channel, reading.quality,
            {
                "acceleration_x_mps2": reading.acceleration_x_mps2,
                "acceleration_y_mps2": reading.acceleration_y_mps2,
                "acceleration_z_mps2": reading.acceleration_z_mps2,
                "angular_velocity_x_dps": reading.angular_velocity_x_dps,
                "angular_velocity_y_dps": reading.angular_velocity_y_dps,
                "angular_velocity_z_dps": reading.angular_velocity_z_dps,
            },
        )
        accepted_by_family["imu"] += 1
        accepted += 1

    for reading_payload in payload.readings["ambient_light"]:
        reading = snapshot_factory.build(
            "ambient_light", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("ambient_light", reading)
        record_sensor_metrics(
            metrics, buoy_id, "ambient_light", reading.sensor_channel, reading.quality,
            {"illuminance_lux": reading.illuminance_lux},
        )
        accepted_by_family["ambient_light"] += 1
        accepted += 1

    for reading_payload in payload.readings["wind"]:
        reading = snapshot_factory.build(
            "wind", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("wind", reading)
        record_sensor_metrics(
            metrics, buoy_id, "wind", reading.sensor_channel, reading.quality,
            {
                "wind_speed_mps": reading.wind_speed_mps,
                "wind_direction_degrees": reading.wind_direction_degrees,
            },
        )
        accepted_by_family["wind"] += 1
        accepted += 1

    for reading_payload in payload.readings["marine_current"]:
        reading = snapshot_factory.build(
            "marine_current", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("marine_current", reading)
        record_sensor_metrics(
            metrics, buoy_id, "marine_current", reading.sensor_channel, reading.quality,
            {
                "current_speed_mps": reading.current_speed_mps,
                "current_direction_degrees": reading.current_direction_degrees,
            },
        )
        accepted_by_family["marine_current"] += 1
        accepted += 1

    for reading_payload in payload.readings["turbidity"]:
        reading = snapshot_factory.build(
            "turbidity", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("turbidity", reading)
        record_sensor_metrics(
            metrics, buoy_id, "turbidity", reading.sensor_channel, reading.quality,
            {"turbidity_ntu": reading.turbidity_ntu},
        )
        accepted_by_family["turbidity"] += 1
        accepted += 1

    for reading_payload in payload.readings["dissolved_oxygen"]:
        reading = snapshot_factory.build(
            "dissolved_oxygen", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("dissolved_oxygen", reading)
        record_sensor_metrics(
            metrics, buoy_id, "dissolved_oxygen", reading.sensor_channel,
            reading.quality, {"dissolved_oxygen_mg_l": reading.dissolved_oxygen_mg_l},
        )
        accepted_by_family["dissolved_oxygen"] += 1
        accepted += 1

    for reading_payload in payload.readings["ph"]:
        reading = snapshot_factory.build(
            "ph", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("ph", reading)
        record_sensor_metrics(
            metrics, buoy_id, "ph", reading.sensor_channel, reading.quality,
            {"ph": reading.ph},
        )
        accepted_by_family["ph"] += 1
        accepted += 1

    for reading_payload in payload.readings["conductivity"]:
        reading = snapshot_factory.build(
            "conductivity", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("conductivity", reading)
        record_sensor_metrics(
            metrics, buoy_id, "conductivity", reading.sensor_channel,
            reading.quality, {"conductivity_us_cm": reading.conductivity_us_cm},
        )
        accepted_by_family["conductivity"] += 1
        accepted += 1

    for reading_payload in payload.readings["chlorophyll_a"]:
        reading = snapshot_factory.build(
            "chlorophyll_a", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("chlorophyll_a", reading)
        record_sensor_metrics(
            metrics, buoy_id, "chlorophyll_a", reading.sensor_channel,
            reading.quality, {"chlorophyll_a_ug_l": reading.chlorophyll_a_ug_l},
        )
        accepted_by_family["chlorophyll_a"] += 1
        accepted += 1

    for reading_payload in payload.readings["rainfall"]:
        reading = snapshot_factory.build(
            "rainfall", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("rainfall", reading)
        record_sensor_metrics(
            metrics, buoy_id, "rainfall", reading.sensor_channel, reading.quality,
            {"rainfall_mm_h": reading.rainfall_mm_h},
        )
        accepted_by_family["rainfall"] += 1
        accepted += 1

    for reading_payload in payload.readings["humidity"]:
        reading = snapshot_factory.build(
            "humidity", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("humidity", reading)
        record_sensor_metrics(
            metrics, buoy_id, "humidity", reading.sensor_channel, reading.quality,
            {"humidity_percent": reading.humidity_percent},
        )
        accepted_by_family["humidity"] += 1
        accepted += 1

    for reading_payload in payload.readings["air_temperature"]:
        reading = snapshot_factory.build(
            "air_temperature", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("air_temperature", reading)
        record_sensor_metrics(
            metrics, buoy_id, "air_temperature", reading.sensor_channel, reading.quality,
            {"air_temperature_celsius": reading.air_temperature_celsius},
        )
        accepted_by_family["air_temperature"] += 1
        accepted += 1

    for reading_payload in payload.readings["atmospheric_pressure"]:
        reading = snapshot_factory.build(
            "atmospheric_pressure", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("atmospheric_pressure", reading)
        record_sensor_metrics(
            metrics, buoy_id, "atmospheric_pressure", reading.sensor_channel,
            reading.quality, {"atmospheric_pressure_kpa": reading.atmospheric_pressure_kpa},
        )
        accepted_by_family["atmospheric_pressure"] += 1
        accepted += 1

    for reading_payload in payload.readings["acoustic_altimeter"]:
        reading = snapshot_factory.build(
            "acoustic_altimeter", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("acoustic_altimeter", reading)
        record_sensor_metrics(
            metrics, buoy_id, "acoustic_altimeter", reading.sensor_channel,
            reading.quality, {"depth_meters": reading.depth_meters},
        )
        accepted_by_family["acoustic_altimeter"] += 1
        accepted += 1

    for reading_payload in payload.readings["underwater_acoustic"]:
        reading = snapshot_factory.build(
            "underwater_acoustic", buoy_id, reading_payload, payload.device_id
        )
        gateway.add_sensor_reading("underwater_acoustic", reading)
        record_sensor_metrics(
            metrics, buoy_id, "underwater_acoustic", reading.sensor_channel,
            reading.quality, {"echo_intensity_db": reading.echo_intensity_db},
        )
        accepted_by_family["underwater_acoustic"] += 1
        accepted += 1

    for battery_payload in payload.readings["battery"]:
        battery_data = dict(battery_payload)
        if battery_data["physical_device_id"] is None:
            battery_data["physical_device_id"] = payload.device_id
        battery = build_battery_snapshot(buoy_id, battery_data)
        battery_received_at = seen_at or datetime.now(timezone.utc)
        try:
            saved_battery = record_battery(
                gateway, battery, battery_received_at
            )
        except DeviceOwnershipError as exc:
            raise TelemetryDeviceNotFound(str(exc)) from None
        except ValueError as exc:
            raise TelemetryBatchInvalid(str(exc)) from None
        metrics.metric("battery_percent").labels(buoy_id=buoy_id).set(battery.battery_percent)
        metrics.metric("battery_device_percent").labels(
            buoy_id=buoy_id, device_id=battery.device_id
        ).set(battery.battery_percent)
        if saved_battery.physical_device_id is not None and payload.device_id is None:
            metrics.metric("device_last_seen_timestamp_seconds").labels(
                buoy_id=buoy_id,
                device_id=saved_battery.physical_device_id,
                sensor_channel=saved_battery.device_id,
            ).set(battery_received_at.timestamp())
        metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
            battery_received_at.timestamp()
        )
        accepted_by_family["battery"] += 1
        accepted += 1

    if payload.device_id is None and accepted:
        buoy_seen_at = clock_observation_at or datetime.now(timezone.utc)
        metrics.metric("buoy_last_seen_timestamp_seconds").labels(buoy_id=buoy_id).set(
            buoy_seen_at.timestamp()
        )

    return TelemetryIngestOutcome(
        buoy_id=buoy_id,
        accepted_readings=accepted,
        accepted_by_family=accepted_by_family,
    )
