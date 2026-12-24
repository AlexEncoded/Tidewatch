from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.application.sensors.sensor_snapshot_factory import build_sensor_snapshot
from app.application.shared.battery_snapshot import build_battery_snapshot
from app.adapters.postgres.telemetry.telemetry_ingestion import TelemetryIngestionRepository
from app.application.telemetry.ingestion import (
    TELEMETRY_FAMILIES,
    build_location_snapshot,
    empty_accepted_reading_counts,
    with_device_provenance,
)
from app.application.telemetry.battery_ingestion import ingest_battery_readings
from app.application.telemetry.errors import TelemetryBatchInvalid
from app.application.sensors.sensor_snapshot_factory import (
    build_acoustic_altimeter_snapshot,
    build_air_temperature_snapshot,
    build_ambient_light_snapshot,
    build_atmospheric_pressure_snapshot,
    build_chlorophyll_a_snapshot,
    build_conductivity_snapshot,
    build_dissolved_oxygen_snapshot,
    build_humidity_snapshot,
    build_imu_snapshot,
    build_marine_current_snapshot,
    build_ph_snapshot,
    build_pressure_snapshot,
    build_rainfall_snapshot,
    build_salinity_snapshot,
    build_temperature_snapshot,
    build_turbidity_snapshot,
    build_underwater_acoustic_snapshot,
    build_wind_snapshot,
)


def test_batch_device_is_used_when_reading_has_no_owner() -> None:
    reading = {"device_id": None}
    assert with_device_provenance(reading, "unit-a") == {
        "device_id": "unit-a"
    }
    assert reading == {"device_id": None}


def test_explicit_reading_owner_is_preserved() -> None:
    assert with_device_provenance({"device_id": "unit-b"}, "unit-a") == {
        "device_id": "unit-b"
    }


def test_location_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    snapshot = build_location_snapshot(
        "buoy-1",
        {
            "latitude": 10.0,
            "longitude": 20.0,
            "altitude_meters": 3.5,
            "speed_mps": 0.4,
            "hdop": 0.8,
            "satellites": 12,
            "device_id": None,
            "measured_at": datetime(2026, 9, 24, tzinfo=timezone.utc),
        },
        "unit-a",
    )

    assert snapshot.buoy_id == "buoy-1"
    assert snapshot.altitude_meters == 3.5
    assert snapshot.device_id == "unit-a"
    assert snapshot.measured_at == datetime(2026, 9, 24, tzinfo=timezone.utc)


def test_temperature_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 24, tzinfo=timezone.utc)
    snapshot = build_temperature_snapshot(
        "buoy-1",
        {
            "temperature_celsius": 18.25,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "temp-2",
            "firmware_version": "1.2.3",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.buoy_id == "buoy-1"
    assert snapshot.temperature_celsius == 18.25
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_pressure_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 24, tzinfo=timezone.utc)
    snapshot = build_pressure_snapshot(
        "buoy-1",
        {
            "pressure_kpa": 101.4,
            "sensor_channel": "A",
            "device_id": None,
            "sensor_id": "pressure-a",
            "firmware_version": "2.0",
            "quality": "suspect",
            "measured_at": measured_at,
        },
        "unit-a",
    )

    assert snapshot.pressure_kpa == 101.4
    assert snapshot.sensor_id == "pressure-a"
    assert snapshot.device_id == "unit-a"
    assert snapshot.quality == "suspect"
    assert snapshot.measured_at == measured_at


def test_salinity_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 24, tzinfo=timezone.utc)
    snapshot = build_salinity_snapshot(
        "buoy-1",
        {
            "salinity_psu": 34.7,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "salinity-b",
            "firmware_version": "2.1",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.salinity_psu == 34.7
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_imu_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 24, tzinfo=timezone.utc)
    fields = {
        "acceleration_x_mps2": 0.1,
        "acceleration_y_mps2": -0.2,
        "acceleration_z_mps2": 9.81,
        "angular_velocity_x_dps": 1.0,
        "angular_velocity_y_dps": 2.0,
        "angular_velocity_z_dps": 3.0,
        "sensor_channel": "A",
        "device_id": None,
        "sensor_id": "imu-a",
        "firmware_version": "3.0",
        "quality": "good",
        "measured_at": measured_at,
    }

    snapshot = build_imu_snapshot("buoy-1", fields, "unit-a")

    assert snapshot.acceleration_z_mps2 == 9.81
    assert snapshot.angular_velocity_y_dps == 2.0
    assert snapshot.device_id == "unit-a"
    assert snapshot.measured_at == measured_at


def test_ambient_light_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 24, tzinfo=timezone.utc)
    snapshot = build_ambient_light_snapshot(
        "buoy-1",
        {
            "illuminance_lux": 1200.0,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "light-b",
            "firmware_version": "1.1",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.illuminance_lux == 1200.0
    assert snapshot.device_id == "unit-b"
    assert snapshot.sensor_channel == "B"
    assert snapshot.measured_at == measured_at


def test_wind_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_wind_snapshot(
        "buoy-1",
        {
            "wind_speed_mps": 8.2,
            "wind_direction_degrees": 276.0,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "wind-b",
            "firmware_version": "4.0",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.wind_speed_mps == 8.2
    assert snapshot.wind_direction_degrees == 276.0
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_marine_current_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_marine_current_snapshot(
        "buoy-1",
        {
            "current_speed_mps": 1.4,
            "current_direction_degrees": 187.0,
            "sensor_channel": "A",
            "device_id": None,
            "sensor_id": "current-a",
            "firmware_version": "2.4",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-a",
    )

    assert snapshot.current_speed_mps == 1.4
    assert snapshot.current_direction_degrees == 187.0
    assert snapshot.device_id == "unit-a"
    assert snapshot.measured_at == measured_at


def test_turbidity_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_turbidity_snapshot(
        "buoy-1",
        {
            "turbidity_ntu": 12.6,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "turbidity-b",
            "firmware_version": "1.8",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.turbidity_ntu == 12.6
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_dissolved_oxygen_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_dissolved_oxygen_snapshot(
        "buoy-1",
        {
            "dissolved_oxygen_mg_l": 8.4,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "oxygen-b",
            "firmware_version": "1.9",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.dissolved_oxygen_mg_l == 8.4
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_ph_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_ph_snapshot(
        "buoy-1",
        {
            "ph": 8.15,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "ph-b",
            "firmware_version": "2.1",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.ph == 8.15
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_conductivity_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_conductivity_snapshot(
        "buoy-1",
        {
            "conductivity_us_cm": 52300.0,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "conductivity-b",
            "firmware_version": "3.2",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.conductivity_us_cm == 52300.0
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_chlorophyll_a_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_chlorophyll_a_snapshot(
        "buoy-1",
        {
            "chlorophyll_a_ug_l": 4.7,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "chlorophyll-b",
            "firmware_version": "1.4",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.chlorophyll_a_ug_l == 4.7
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_rainfall_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_rainfall_snapshot(
        "buoy-1",
        {
            "rainfall_mm_h": 3.6,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "rain-b",
            "firmware_version": "1.2",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.rainfall_mm_h == 3.6
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_humidity_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_humidity_snapshot(
        "buoy-1",
        {
            "humidity_percent": 72.5,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "humidity-b",
            "firmware_version": "2.0",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.humidity_percent == 72.5
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_air_temperature_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 25, tzinfo=timezone.utc)
    snapshot = build_air_temperature_snapshot(
        "buoy-1",
        {
            "air_temperature_celsius": 19.3,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "air-temp-b",
            "firmware_version": "2.1",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.air_temperature_celsius == 19.3
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_atmospheric_pressure_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 26, tzinfo=timezone.utc)
    snapshot = build_atmospheric_pressure_snapshot(
        "buoy-1",
        {
            "atmospheric_pressure_kpa": 101.3,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "atm-pressure-b",
            "firmware_version": "2.2",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.atmospheric_pressure_kpa == 101.3
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_acoustic_altimeter_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 26, tzinfo=timezone.utc)
    snapshot = build_acoustic_altimeter_snapshot(
        "buoy-1",
        {
            "depth_meters": 14.2,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "altimeter-b",
            "firmware_version": "1.6",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.depth_meters == 14.2
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_underwater_acoustic_payload_maps_to_domain_snapshot_with_batch_provenance() -> None:
    measured_at = datetime(2026, 9, 26, tzinfo=timezone.utc)
    snapshot = build_underwater_acoustic_snapshot(
        "buoy-1",
        {
            "echo_intensity_db": -47.3,
            "sensor_channel": "B",
            "device_id": None,
            "sensor_id": "hydrophone-b",
            "firmware_version": "1.7",
            "quality": "good",
            "measured_at": measured_at,
        },
        "unit-b",
    )

    assert snapshot.echo_intensity_db == -47.3
    assert snapshot.sensor_channel == "B"
    assert snapshot.device_id == "unit-b"
    assert snapshot.measured_at == measured_at


def test_battery_payload_maps_to_domain_snapshot() -> None:
    measured_at = datetime(2026, 9, 26, tzinfo=timezone.utc)
    snapshot = build_battery_snapshot(
        "buoy-1",
        {
            "battery_percent": 87.5,
            "device_id": "B",
            "measured_at": measured_at,
        },
    )

    assert snapshot.battery_percent == 87.5
    assert snapshot.device_id == "B"
    assert snapshot.measured_at == measured_at


def test_battery_metrics_error_is_not_mapped_to_invalid_telemetry() -> None:
    class FailingMetrics:
        def metric(self, name):
            raise ValueError("metrics backend unavailable")

    with pytest.raises(ValueError, match="metrics backend unavailable") as error:
        ingest_battery_readings(
            "buoy-1",
            ({
                "battery_percent": 87.5,
                "device_id": "A",
                "physical_device_id": None,
                "measured_at": datetime(2026, 9, 26, tzinfo=timezone.utc),
            },),
            None,
            None,
            gateway=object(),
            metrics=FailingMetrics(),
            record_battery=lambda gateway, reading, received_at: reading,
        )

    assert type(error.value) is ValueError
    assert not isinstance(error.value, TelemetryBatchInvalid)


def test_accepted_reading_counts_cover_all_supported_families() -> None:
    counts = empty_accepted_reading_counts()

    assert tuple(counts) == TELEMETRY_FAMILIES
    assert all(value == 0 for value in counts.values())


def test_sensor_snapshot_factory_builds_each_supported_family() -> None:
    common = {
        "sensor_channel": "B",
        "quality": "good",
        "device_id": None,
        "sensor_id": "sensor-b",
        "firmware_version": "1.0",
        "measured_at": datetime(2026, 9, 26, tzinfo=timezone.utc),
    }
    family_samples = {
        "imu": {"acceleration_x_mps2": 0.1, "acceleration_y_mps2": 0.2,
                "acceleration_z_mps2": 9.8, "angular_velocity_x_dps": 0.0,
                "angular_velocity_y_dps": 0.0, "angular_velocity_z_dps": 0.0},
        "wind": {"wind_speed_mps": 1.0, "wind_direction_degrees": 90.0},
        "ambient_light": {"illuminance_lux": 100.0},
        "temperature": {"temperature_celsius": 18.0},
        "pressure": {"pressure_kpa": 101.0},
        "salinity": {"salinity_psu": 35.0},
        "marine_current": {"current_speed_mps": 0.5,
                           "current_direction_degrees": 180.0},
        "turbidity": {"turbidity_ntu": 1.0},
        "dissolved_oxygen": {"dissolved_oxygen_mg_l": 8.0},
        "ph": {"ph": 7.0},
        "conductivity": {"conductivity_us_cm": 50000.0},
        "chlorophyll_a": {"chlorophyll_a_ug_l": 1.0},
        "rainfall": {"rainfall_mm_h": 0.0},
        "humidity": {"humidity_percent": 50.0},
        "air_temperature": {"air_temperature_celsius": 18.0},
        "atmospheric_pressure": {"atmospheric_pressure_kpa": 101.0},
        "acoustic_altimeter": {"depth_meters": 10.0},
        "underwater_acoustic": {"echo_intensity_db": -40.0},
    }

    snapshots = {
        family: build_sensor_snapshot(
            family, "buoy-1", {**common, **values}, "unit-b"
        )
        for family, values in family_samples.items()
    }

    assert set(snapshots) == set(family_samples)
    assert all(snapshot.device_id == "unit-b" for snapshot in snapshots.values())
    assert all(snapshot.sensor_channel == "B" for snapshot in snapshots.values())
    assert type(snapshots["temperature"]).__name__ == "TemperatureTelemetrySnapshot"
    assert type(snapshots["underwater_acoustic"]).__name__ == (
        "UnderwaterAcousticTelemetrySnapshot"
    )


def test_sensor_snapshot_factory_rejects_unknown_family() -> None:
    with pytest.raises(ValueError, match="Unsupported sensor family"):
        build_sensor_snapshot("unknown", "buoy-1", {}, None)


def test_telemetry_gateway_dispatches_and_checks_snapshot_family() -> None:
    repository = TelemetryIngestionRepository.__new__(TelemetryIngestionRepository)
    temperature = build_temperature_snapshot(
        "buoy-1",
        {
            "temperature_celsius": 18.0,
            "sensor_channel": "A",
            "measured_at": datetime(2026, 9, 26, tzinfo=timezone.utc),
        },
        None,
    )
    repository.sensors = SimpleNamespace(
        temperature=SimpleNamespace(add_temperature=lambda reading: reading)
    )

    assert repository.add_sensor_reading("temperature", temperature) is temperature

    imu = build_imu_snapshot(
        "buoy-1",
        {
            "acceleration_x_mps2": 0.0,
            "acceleration_y_mps2": 0.0,
            "acceleration_z_mps2": 9.8,
            "angular_velocity_x_dps": 0.0,
            "angular_velocity_y_dps": 0.0,
            "angular_velocity_z_dps": 0.0,
            "sensor_channel": "A",
            "measured_at": datetime(2026, 9, 26, tzinfo=timezone.utc),
        },
        None,
    )
    with pytest.raises(TypeError, match="temperature requires"):
        repository.add_sensor_reading("temperature", imu)


def test_ingestion_router_delegates_device_provenance_to_application() -> None:
    router_source = (
        Path(__file__).parents[1]
        / "app"
        / "adapters"
        / "http"
        / "routers"
        / "ingestion.py"
    ).read_text(encoding="utf-8")

    assert 'reading_data["device_id"]' not in router_source
    assert 'location_data["device_id"]' not in router_source
    assert router_source.count("with_device_provenance(") == 0
    assert "BuoyLocationReading(" not in router_source
    assert "reading = TemperatureReading(" not in router_source
    assert "reading = PressureReading(" not in router_source
    assert "reading = SalinityReading(" not in router_source
    assert "reading = ImuReading(" not in router_source
    assert "reading = AmbientLightReading(" not in router_source
    assert "reading = WindReading(" not in router_source
    assert "reading = MarineCurrentReading(" not in router_source
    assert "reading = TurbidityReading(" not in router_source
    assert "reading = DissolvedOxygenReading(" not in router_source
    assert "reading = PHReading(" not in router_source
    assert "reading = ConductivityReading(" not in router_source
    assert "reading = ChlorophyllAReading(" not in router_source
    assert "reading = RainfallReading(" not in router_source
    assert "reading = HumidityReading(" not in router_source
    assert "reading = AirTemperatureReading(" not in router_source
    assert "reading = AtmosphericPressureReading(" not in router_source
    assert "reading = AcousticAltimeterReading(" not in router_source
    assert "reading = UnderwaterAcousticReading(" not in router_source
    assert "battery = BatteryReading(" not in router_source
