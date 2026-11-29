from datetime import datetime, timedelta, timezone
import importlib.util
import math
from pathlib import Path
import sys

import pytest

from app.domain.analytics.wave import estimate_fused_wave_period
from app.domain.analytics.wave_direction_experiment import (
    WaveDirectionSample,
    estimate_mean_direction_at_peak_frequency,
)
from app.adapters.http.schemas.ingestion import TelemetryBatchCreate


SIMULATOR_PATH = (
    Path(__file__).resolve().parents[3] / "scripts" / "telemetry_simulator.py"
)
SPEC = importlib.util.spec_from_file_location("tidewatch_telemetry_simulator", SIMULATOR_PATH)
SIMULATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SIMULATOR)


def test_simulator_builds_synchronized_per_device_payloads() -> None:
    devices = {
        "A": {"device_id": "physical-unit-a", "sensor_channel": "A"},
        "B": {"device_id": "physical-unit-b", "sensor_channel": "B"},
    }

    payloads = SIMULATOR.build_payloads(devices)

    assert set(payloads) == {"A", "B"}
    assert payloads["A"]["device_id"] == "physical-unit-a"
    assert payloads["B"]["device_id"] == "physical-unit-b"
    for channel, payload in payloads.items():
        batch = TelemetryBatchCreate.model_validate(payload)
        assert batch.device_id == devices[channel]["device_id"]
        assert batch.location is not None
        assert batch.location.device_id == devices[channel]["device_id"]
        assert batch.location.measured_at == batch.temperatures[0].measured_at
        assert -90 <= batch.location.latitude <= 90
        assert -180 <= batch.location.longitude <= 180
        assert batch.location.satellites >= 4
        assert payload["temperatures"][0]["sensor_channel"] == channel
        assert payload["air_temperature"][0]["sensor_channel"] == channel
        assert -60 <= payload["air_temperature"][0]["air_temperature_celsius"] <= 60
        assert payload["pressures"][0]["sensor_channel"] == channel
        assert payload["atmospheric_pressure"][0]["sensor_channel"] == channel
        assert 80 <= payload["atmospheric_pressure"][0]["atmospheric_pressure_kpa"] <= 120
        assert payload["acoustic_altimeter"][0]["sensor_channel"] == channel
        assert 0 <= payload["acoustic_altimeter"][0]["depth_meters"] <= 20_000
        assert payload["underwater_acoustic"][0]["sensor_channel"] == channel
        assert -200 <= payload["underwater_acoustic"][0]["echo_intensity_db"] <= 100
        assert payload["salinity"][0]["sensor_channel"] == channel
        assert payload["ambient_light"][0]["sensor_channel"] == channel
        assert 0 <= payload["ambient_light"][0]["illuminance_lux"] <= 150_000
        assert payload["wind"][0]["sensor_channel"] == channel
        assert 0 <= payload["wind"][0]["wind_speed_mps"] <= 100
        assert 0 <= payload["wind"][0]["wind_direction_degrees"] < 360
        assert payload["marine_current"][0]["sensor_channel"] == channel
        assert 0 <= payload["marine_current"][0]["current_speed_mps"] <= 20
        assert 0 <= payload["marine_current"][0]["current_direction_degrees"] < 360
        assert payload["turbidity"][0]["sensor_channel"] == channel
        assert 0 <= payload["turbidity"][0]["turbidity_ntu"] <= 5000
        assert payload["dissolved_oxygen"][0]["sensor_channel"] == channel
        assert 0 <= payload["dissolved_oxygen"][0]["dissolved_oxygen_mg_l"] <= 20
        assert payload["ph"][0]["sensor_channel"] == channel
        assert 0 <= payload["ph"][0]["ph"] <= 14
        assert payload["conductivity"][0]["sensor_channel"] == channel
        assert 0 <= payload["conductivity"][0]["conductivity_us_cm"] <= 200_000
        assert payload["chlorophyll_a"][0]["sensor_channel"] == channel
        assert 0 <= payload["chlorophyll_a"][0]["chlorophyll_a_ug_l"] <= 1000
        assert payload["rainfall"][0]["sensor_channel"] == channel
        assert 0 <= payload["rainfall"][0]["rainfall_mm_h"] <= 500
        assert payload["humidity"][0]["sensor_channel"] == channel
        assert 0 <= payload["humidity"][0]["humidity_percent"] <= 100
        assert payload["imu"][0]["sensor_channel"] == channel
        assert payload["imu"][0]["measured_at"] == payload["temperatures"][0]["measured_at"]
        assert payload["battery"][0]["device_id"] == channel
        assert payload["battery"][0]["physical_device_id"] == devices[channel]["device_id"]
        assert payload["device_runtime"]["cpu_usage_percent"] <= 100
        assert -200 <= payload["imu"][0]["acceleration_z_mps2"] <= 200
        assert -150 <= payload["device_communications"]["signal_strength_dbm"] <= 0
        assert payload["device_communications"]["signal_to_noise_ratio_db"] >= -30

    timestamp_a = datetime.fromisoformat(
        payloads["A"]["temperatures"][0]["measured_at"]
    )
    timestamp_b = datetime.fromisoformat(
        payloads["B"]["temperatures"][0]["measured_at"]
    )
    assert timestamp_b - timestamp_a == timedelta(
        seconds=SIMULATOR.SIMULATED_DEVICE_B_CLOCK_OFFSET_SECONDS
    )


def test_simulator_clock_offset_is_configurable_and_keeps_batch_synchronized() -> None:
    devices = {
        "A": {"device_id": "physical-unit-a", "sensor_channel": "A"},
        "B": {"device_id": "physical-unit-b", "sensor_channel": "B"},
    }
    origin = datetime(2026, 1, 1, tzinfo=timezone.utc)

    payloads = SIMULATOR.build_payloads(
        devices, origin, device_b_clock_offset_seconds=125
    )

    time_a = datetime.fromisoformat(payloads["A"]["location"]["measured_at"])
    time_b = datetime.fromisoformat(payloads["B"]["location"]["measured_at"])
    assert time_b - time_a == timedelta(seconds=125)
    for payload in payloads.values():
        measured_at = payload["location"]["measured_at"]
        assert payload["imu"][0]["measured_at"] == measured_at
        assert payload["device_runtime"]["measured_at"] == measured_at
        assert payload["device_communications"]["measured_at"] == measured_at


def test_simulator_noise_does_not_create_negative_wind_or_current(monkeypatch) -> None:
    devices = {
        "A": {"device_id": "physical-unit-a", "sensor_channel": "A"},
        "B": {"device_id": "physical-unit-b", "sensor_channel": "B"},
    }
    monkeypatch.setattr(SIMULATOR.random, "uniform", lambda lower, upper: lower)

    payloads = SIMULATOR.build_payloads(devices)

    for payload in payloads.values():
        TelemetryBatchCreate.model_validate(payload)
        assert payload["wind"][0]["wind_speed_mps"] >= 0
        assert payload["marine_current"][0]["current_speed_mps"] >= 0
        assert payload["turbidity"][0]["turbidity_ntu"] >= 0


def test_simulator_direction_rounding_stays_below_360_degrees(monkeypatch) -> None:
    devices = {"A": {"device_id": "physical-unit-a", "sensor_channel": "A"}}

    def near_full_circle(lower, upper):
        return 359.99 if (lower, upper) == (0.0, 360.0) else 0.0

    monkeypatch.setattr(SIMULATOR.random, "uniform", near_full_circle)

    payload = SIMULATOR.build_payloads(devices)["A"]

    assert payload["wind"][0]["wind_direction_degrees"] == 0.0
    assert payload["marine_current"][0]["current_direction_degrees"] == 0.0


def test_simulator_populates_and_synchronizes_every_batch_field() -> None:
    devices = {
        "A": {"device_id": "physical-unit-a", "sensor_channel": "A"},
        "B": {"device_id": "physical-unit-b", "sensor_channel": "B"},
    }
    payloads = SIMULATOR.build_payloads(devices)
    expected_fields = set(TelemetryBatchCreate.model_fields)

    for channel, payload in payloads.items():
        assert set(payload) == expected_fields
        measured_at = payload["location"]["measured_at"]
        for field, value in payload.items():
            if isinstance(value, list):
                assert value
                for reading in value:
                    assert reading["measured_at"] == measured_at
                    if "sensor_channel" in reading:
                        assert reading["sensor_channel"] == channel
                    elif field == "battery":
                        assert reading["device_id"] == channel
            elif isinstance(value, dict):
                assert value["measured_at"] == measured_at


def test_simulator_wave_altitude_and_imu_share_a_reproducible_period() -> None:
    devices = {"A": {"device_id": "physical-unit-a", "sensor_channel": "A"}}
    origin = datetime.fromtimestamp(0, timezone.utc)
    offsets = (0.0, 7.5, 15.0, 22.5, 30.0)

    payloads = [
        SIMULATOR.build_payloads(devices, origin + timedelta(seconds=offset))["A"]
        for offset in offsets
    ]
    altitudes = [payload["location"]["altitude_meters"] for payload in payloads]
    vertical_accelerations = [
        payload["imu"][0]["acceleration_z_mps2"] for payload in payloads
    ]

    assert altitudes == [2.0, 2.2, 2.0, 1.8, 2.0]
    assert vertical_accelerations[1] < 9.81 < vertical_accelerations[3]
    assert vertical_accelerations[0] == vertical_accelerations[2] == 9.81
    assert round(vertical_accelerations[1] + vertical_accelerations[3], 4) == 19.62


def test_simulator_directional_wave_adds_coherent_horizontal_gnss_motion() -> None:
    devices = {"A": {"device_id": "physical-unit-a", "sensor_channel": "A"}}
    origin = datetime.fromtimestamp(0, timezone.utc)

    north_payload = SIMULATOR.build_payloads(
        devices,
        origin,
        device_b_clock_offset_seconds=0,
        wave_direction_degrees=0,
    )["A"]
    east_payload = SIMULATOR.build_payloads(
        devices,
        origin,
        device_b_clock_offset_seconds=0,
        wave_direction_degrees=90,
    )["A"]
    quarter_period_payload = SIMULATOR.build_payloads(
        devices,
        origin + timedelta(seconds=SIMULATOR.SIMULATED_WAVE_PERIOD_SECONDS / 4),
        device_b_clock_offset_seconds=0,
        wave_direction_degrees=0,
    )["A"]

    assert north_payload["location"]["latitude"] < SIMULATOR.SIMULATED_LATITUDE
    assert north_payload["location"]["longitude"] == SIMULATOR.SIMULATED_LONGITUDE
    assert east_payload["location"]["latitude"] == SIMULATOR.SIMULATED_LATITUDE
    assert east_payload["location"]["longitude"] < SIMULATOR.SIMULATED_LONGITUDE
    assert north_payload["location"]["altitude_meters"] == 2.0
    assert north_payload["location"]["velocity_east_mps"] == 0.0
    assert north_payload["location"]["velocity_north_mps"] == 0.0
    assert north_payload["location"]["velocity_up_mps"] == pytest.approx(
        SIMULATOR.SIMULATED_WAVE_HORIZONTAL_AMPLITUDE_METERS
        * 2
        * math.pi
        / SIMULATOR.SIMULATED_WAVE_PERIOD_SECONDS,
        abs=1e-6,
    )
    assert quarter_period_payload["location"]["latitude"] == SIMULATOR.SIMULATED_LATITUDE
    assert quarter_period_payload["location"]["altitude_meters"] == 2.2
    assert quarter_period_payload["location"]["velocity_north_mps"] > 0
    assert quarter_period_payload["location"]["velocity_up_mps"] == pytest.approx(0)
    assert (
        north_payload["location"]["measured_at"]
        == north_payload["imu"][0]["measured_at"]
    )
    TelemetryBatchCreate.model_validate(north_payload)


def test_simulator_directional_wave_requires_dense_sampling() -> None:
    SIMULATOR._validate_wave_direction(45, interval_seconds=3.0)

    with pytest.raises(ValueError, match="finite and greater than zero"):
        SIMULATOR._validate_wave_direction(None, interval_seconds=float("nan"))
    with pytest.raises(ValueError, match="at most 3 seconds"):
        SIMULATOR._validate_wave_direction(45, interval_seconds=3.01)
    with pytest.raises(ValueError, match=r"\[0, 360\)"):
        SIMULATOR.build_payloads(
            {"A": {"device_id": "physical-unit-a", "sensor_channel": "A"}},
            wave_direction_degrees=360,
        )


def test_dense_directional_wave_series_keeps_its_horizontal_axis() -> None:
    devices = {"A": {"device_id": "physical-unit-a", "sensor_channel": "A"}}
    origin = datetime.fromtimestamp(0, timezone.utc)
    expected_axis_degrees = 120
    positions = []

    for offset in range(int(SIMULATOR.SIMULATED_WAVE_PERIOD_SECONDS)):
        payload = SIMULATOR.build_payloads(
            devices,
            origin + timedelta(seconds=offset),
            device_b_clock_offset_seconds=0,
            wave_direction_degrees=expected_axis_degrees,
        )["A"]
        location = payload["location"]
        north_meters = (
            math.radians(location["latitude"] - SIMULATOR.SIMULATED_LATITUDE)
            * SIMULATOR.EARTH_RADIUS_METERS
        )
        east_meters = (
            math.radians(location["longitude"] - SIMULATOR.SIMULATED_LONGITUDE)
            * SIMULATOR.EARTH_RADIUS_METERS
            * math.cos(math.radians(SIMULATOR.SIMULATED_LATITUDE))
        )
        displacement = math.hypot(north_meters, east_meters)
        if displacement >= 0.15:
            positions.append((north_meters, east_meters))
        assert location["measured_at"] == payload["imu"][0]["measured_at"]

    assert len(positions) >= 10
    for north_meters, east_meters in positions:
        axis_degrees = math.degrees(math.atan2(east_meters, north_meters)) % 180
        angular_error = abs(axis_degrees - expected_axis_degrees)
        assert min(angular_error, 180 - angular_error) <= 20


def test_directional_simulator_bearing_matches_offline_estimator() -> None:
    devices = {"A": {"device_id": "physical-unit-a", "sensor_channel": "A"}}
    origin = datetime.fromtimestamp(0, timezone.utc)
    expected_bearing = 120
    samples = []

    for offset in range(512):
        measured_at = origin + timedelta(seconds=offset)
        location = SIMULATOR.build_payloads(
            devices,
            measured_at,
            device_b_clock_offset_seconds=0,
            wave_direction_degrees=expected_bearing,
        )["A"]["location"]
        samples.append(
            WaveDirectionSample(
                measured_at=measured_at,
                elevation_m=location["altitude_meters"],
                velocity_east_mps=location["velocity_east_mps"],
                velocity_north_mps=location["velocity_north_mps"],
            )
        )

    estimate = estimate_mean_direction_at_peak_frequency(
        samples,
        minimum_frequency_hz=0.02,
        maximum_frequency_hz=0.2,
        segment_length=128,
    )

    assert estimate.mean_direction_towards_degrees == pytest.approx(
        expected_bearing, abs=1
    )


def test_directional_simulator_velocities_match_position_derivatives() -> None:
    devices = {"A": {"device_id": "physical-unit-a", "sensor_channel": "A"}}
    origin = datetime.fromtimestamp(0, timezone.utc)
    samples = [
        SIMULATOR.build_payloads(
            devices,
            origin + timedelta(seconds=offset),
            device_b_clock_offset_seconds=0,
            wave_direction_degrees=120,
        )["A"]["location"]
        for offset in range(31)
    ]

    def horizontal_meters(location: dict, axis: str) -> float:
        if axis == "north":
            return (
                math.radians(location["latitude"] - SIMULATOR.SIMULATED_LATITUDE)
                * SIMULATOR.EARTH_RADIUS_METERS
            )
        return (
            math.radians(location["longitude"] - SIMULATOR.SIMULATED_LONGITUDE)
            * SIMULATOR.EARTH_RADIUS_METERS
            * math.cos(math.radians(SIMULATOR.SIMULATED_LATITUDE))
        )

    for previous, current in zip(samples, samples[1:]):
        for axis in ("east", "north"):
            displacement = horizontal_meters(current, axis) - horizontal_meters(
                previous, axis
            )
            expected_velocity = (
                previous[f"velocity_{axis}_mps"] + current[f"velocity_{axis}_mps"]
            ) / 2
            assert displacement == pytest.approx(expected_velocity, abs=0.001)

        vertical_displacement = (
            current["altitude_meters"] - previous["altitude_meters"]
        )
        expected_vertical_velocity = (
            previous["velocity_up_mps"] + current["velocity_up_mps"]
        ) / 2
        assert vertical_displacement == pytest.approx(
            expected_vertical_velocity, abs=0.001
        )


def test_simulated_gnss_and_imu_fuse_to_the_configured_wave_period() -> None:
    devices = {"A": {"device_id": "physical-unit-a", "sensor_channel": "A"}}
    origin = datetime.fromtimestamp(0, timezone.utc)
    gnss_samples = []
    imu_samples = []

    for offset in range(0, 151, 10):
        measured_at = origin + timedelta(seconds=offset)
        payload = SIMULATOR.build_payloads(devices, measured_at)["A"]
        gnss_samples.append((measured_at, payload["location"]["altitude_meters"]))
        imu_samples.append((measured_at, payload["imu"][0]["acceleration_z_mps2"]))

    estimate = estimate_fused_wave_period(gnss_samples, imu_samples)

    assert estimate.estimated_period_seconds == SIMULATOR.SIMULATED_WAVE_PERIOD_SECONDS
    assert estimate.confidence == "experimental"


def test_simulator_registers_missing_redundant_devices(monkeypatch) -> None:
    calls = []

    def fake_request_json(url, method, payload=None):
        calls.append((method, payload))
        if method == "GET":
            return []
        return {
            "device_id": payload["device_id"],
            "sensor_channel": payload["sensor_channel"],
        }

    monkeypatch.setattr(SIMULATOR, "request_json", fake_request_json)
    devices = SIMULATOR.ensure_simulator_devices("http://api", "buoy-1")

    assert devices["A"]["device_id"] == "sim-buoy-1-A"
    assert devices["B"]["device_id"] == "sim-buoy-1-B"
    assert [method for method, _ in calls] == ["GET", "POST", "POST"]


def test_simulator_creates_buoy_at_simulated_gnss_origin(monkeypatch) -> None:
    requests = []

    def fake_request_json(url, method, payload=None):
        requests.append((url, method, payload))
        return {"id": "buoy-1"}

    monkeypatch.setattr(SIMULATOR, "request_json", fake_request_json)

    buoy_id = SIMULATOR.create_buoy("http://api", "Test Buoy")

    assert buoy_id == "buoy-1"
    assert requests[0][2] == {
        "name": "Test Buoy",
        "latitude": SIMULATOR.SIMULATED_LATITUDE,
        "longitude": SIMULATOR.SIMULATED_LONGITUDE,
    }


def test_simulator_keeps_the_other_unit_reporting_during_outage(
    monkeypatch, capsys
) -> None:
    devices = {
        "A": {"device_id": "physical-unit-a", "sensor_channel": "A"},
        "B": {"device_id": "physical-unit-b", "sensor_channel": "B"},
    }
    requests = []
    monkeypatch.setattr(
        sys,
        "argv",
        ["telemetry_simulator.py", "--buoy-id", "buoy-1", "--once", "--offline-device", "B"],
    )
    monkeypatch.setattr(SIMULATOR, "ensure_simulator_devices", lambda *_: devices)

    def fake_request_json(url, method, payload=None):
        requests.append((url, method, payload))
        return {"accepted_readings": 1}

    monkeypatch.setattr(SIMULATOR, "request_json", fake_request_json)

    SIMULATOR.main()

    telemetry_requests = [request for request in requests if request[1] == "POST"]
    assert len(telemetry_requests) == 1
    assert telemetry_requests[0][2]["device_id"] == "physical-unit-a"
    assert "Device B: simulated offline" in capsys.readouterr().out


def test_simulator_reuses_devices_already_registered(monkeypatch) -> None:
    registered = [
        {"device_id": "existing-a", "sensor_channel": "A"},
        {"device_id": "existing-b", "sensor_channel": "B"},
    ]
    calls = []

    def fake_request_json(url, method, payload=None):
        calls.append(method)
        return registered

    monkeypatch.setattr(SIMULATOR, "request_json", fake_request_json)
    devices = SIMULATOR.ensure_simulator_devices("http://api", "buoy-1")

    assert devices == {"A": registered[0], "B": registered[1]}
    assert calls == ["GET"]
