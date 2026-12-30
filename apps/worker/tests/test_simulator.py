import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import simulator


class FakeResponse:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        self.request = httpx.Request("POST", "http://api.test/telemetry")

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"status {self.status_code}",
                request=self.request,
                response=self,
            )


class FakeClient:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self.responses = responses
        self.calls = 0
        self.request_headers = []

    def post(self, *_args, **_kwargs) -> FakeResponse:
        self.request_headers.append(_kwargs.get("headers", {}))
        response = self.responses[self.calls]
        self.calls += 1
        return response


def test_send_telemetry_retries_server_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client = FakeClient([FakeResponse(503), FakeResponse(202)])
    monkeypatch.setattr(simulator, "TELEMETRY_RETRIES", 1)
    monkeypatch.setattr(simulator.time, "sleep", lambda _seconds: None)

    simulator.send_telemetry(client, "TW-TEST", {"temperatures": []})

    assert client.calls == 2
    assert client.request_headers[0]["Idempotency-Key"]
    assert (
        client.request_headers[0]["Idempotency-Key"]
        == client.request_headers[1]["Idempotency-Key"]
    )


def test_send_telemetry_does_not_backoff_after_final_server_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = FakeClient([FakeResponse(503) for _ in range(4)])
    delays = []
    monkeypatch.setattr(simulator, "TELEMETRY_RETRIES", 3)
    monkeypatch.setattr(simulator, "RETRY_BACKOFF_SECONDS", 30.0)
    monkeypatch.setattr(simulator.time, "sleep", delays.append)

    with pytest.raises(httpx.HTTPStatusError):
        simulator.send_telemetry(client, "TW-TEST", {"temperatures": []})

    assert client.calls == 4
    assert delays == [30.0, 60.0, 60.0]


def test_send_telemetry_does_not_retry_client_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client = FakeClient([FakeResponse(422), FakeResponse(202)])
    monkeypatch.setattr(simulator, "TELEMETRY_RETRIES", 1)

    with pytest.raises(httpx.HTTPStatusError):
        simulator.send_telemetry(client, "TW-TEST", {"temperatures": []})

    assert client.calls == 1


def test_simulator_payload_covers_every_sensor_family_with_redundant_channels(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_batch_fields = {
        "acoustic_altimeter",
        "air_temperature",
        "ambient_light",
        "atmospheric_pressure",
        "chlorophyll_a",
        "conductivity",
        "dissolved_oxygen",
        "humidity",
        "imu",
        "marine_current",
        "ph",
        "pressures",
        "rainfall",
        "salinity",
        "temperatures",
        "turbidity",
        "underwater_acoustic",
        "wind",
    }
    sent_payloads = []

    class StopAfterFirstPayload(Exception):
        pass

    monkeypatch.setattr(simulator, "wait_for_api", lambda _client: None)
    monkeypatch.setattr(simulator, "find_or_create_buoy", lambda _client: "TW-TEST")
    monkeypatch.setattr(
        simulator,
        "send_telemetry",
        lambda _client, _buoy_id, payload: sent_payloads.append(payload),
    )

    def stop_after_first_cycle(_seconds: float) -> None:
        raise StopAfterFirstPayload

    monkeypatch.setattr(simulator.time, "sleep", stop_after_first_cycle)

    with pytest.raises(StopAfterFirstPayload):
        simulator.run()

    assert len(sent_payloads) == 1
    payload = sent_payloads[0]
    assert set(payload) - {"battery", "location"} == expected_batch_fields
    for batch_field in expected_batch_fields:
        readings = payload[batch_field]
        assert {reading["sensor_channel"] for reading in readings} == {"A", "B"}
        assert all(reading["sensor_id"] for reading in readings)
        assert all(
            reading["firmware_version"] == simulator.SENSOR_FIRMWARE_VERSION
            for reading in readings
        )
        assert len({reading["measured_at"] for reading in readings}) == 1
    assert {reading["device_id"] for reading in payload["battery"]} == {"A", "B"}
    assert -90 <= payload["location"]["latitude"] <= 90
    assert -180 <= payload["location"]["longitude"] <= 180


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "-inf", "invalid"])
def test_simulation_interval_rejects_non_positive_or_non_finite_values(
    value: str,
) -> None:
    with pytest.raises(ValueError, match="INTERVAL_SECONDS"):
        simulator.parse_interval_seconds(value)


@pytest.mark.parametrize(("value", "expected"), [("0.1", 0.1), ("10", 10.0)])
def test_simulation_interval_accepts_positive_finite_values(
    value: str, expected: float
) -> None:
    assert simulator.parse_interval_seconds(value) == expected


@pytest.mark.parametrize("value", ["-1", "1.5", "invalid"])
def test_retry_count_rejects_negative_or_non_integer_values(value: str) -> None:
    with pytest.raises(ValueError, match="TELEMETRY_RETRIES"):
        simulator.parse_retry_count(value)


@pytest.mark.parametrize(("value", "expected"), [("0", 0), ("3", 3)])
def test_retry_count_accepts_non_negative_integers(value: str, expected: int) -> None:
    assert simulator.parse_retry_count(value) == expected


@pytest.mark.parametrize("value", ["-0.1", "nan", "inf", "-inf", "invalid"])
def test_retry_backoff_rejects_negative_or_non_finite_values(value: str) -> None:
    with pytest.raises(ValueError, match="RETRY_BACKOFF_SECONDS"):
        simulator.parse_retry_backoff_seconds(value)


@pytest.mark.parametrize(("value", "expected"), [("0", 0.0), ("0.5", 0.5)])
def test_retry_backoff_accepts_finite_non_negative_values(
    value: str, expected: float
) -> None:
    assert simulator.parse_retry_backoff_seconds(value) == expected


@pytest.mark.parametrize(
    ("backoff", "attempt", "expected"),
    [(1.0, 0, 1.0), (1.0, 3, 8.0), (0.0, 10000, 0.0), (100.0, 0, 60.0)],
)
def test_retry_delay_grows_exponentially_with_a_one_minute_cap(
    backoff: float, attempt: int, expected: float
) -> None:
    assert simulator.retry_delay_seconds(backoff, attempt) == expected


def test_retry_delay_caps_extreme_attempts_without_overflow() -> None:
    assert simulator.retry_delay_seconds(0.5, 10000) == 60.0


def test_retry_delay_rejects_negative_attempts() -> None:
    with pytest.raises(ValueError, match="attempt cannot be negative"):
        simulator.retry_delay_seconds(1.0, -1)


def test_battery_reading_discharges_one_device(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.03)

    assert simulator.battery_reading(100) == 99.97


def test_acoustic_altimeter_reading_stays_within_sensor_range(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.2)

    assert simulator.acoustic_altimeter_reading(19999.9) == 20000
    assert simulator.acoustic_altimeter_reading(12) == 12.2


def test_underwater_acoustic_reading_stays_within_sensor_range(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 1.5)

    assert simulator.underwater_acoustic_reading(99.9) == 100
    assert simulator.underwater_acoustic_reading(-42) == -40.5


def test_imu_reading_stays_within_calm_buoy_range(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        simulator.random,
        "uniform",
        lambda minimum, maximum: (minimum + maximum) / 2,
    )

    reading = simulator.imu_reading()

    assert set(reading) == {
        "acceleration_x_mps2",
        "acceleration_y_mps2",
        "acceleration_z_mps2",
        "angular_velocity_x_dps",
        "angular_velocity_y_dps",
        "angular_velocity_z_dps",
    }
    assert reading["acceleration_z_mps2"] == 9.8
    assert abs(reading["angular_velocity_z_dps"]) <= 2


def test_ambient_light_reading_stays_within_sensor_range(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 50)

    assert simulator.ambient_light_reading(1000) == 1050
    assert simulator.ambient_light_reading(149999.9) <= 150000


def test_wind_reading_wraps_direction_and_bounds_speed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.5)

    reading = simulator.wind_reading(99.9, 359.8)

    assert reading["wind_speed_mps"] == 100
    assert reading["wind_direction_degrees"] == 0.3


def test_marine_current_reading_stays_within_sensor_range(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.04)

    reading = simulator.marine_current_reading(19.99, 359.9)

    assert reading["current_speed_mps"] == 20
    assert reading["current_direction_degrees"] == 359.94


def test_turbidity_reading_stays_within_sensor_range(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.4)

    assert simulator.turbidity_reading(4999.9) == 5000
    assert simulator.turbidity_reading(1.0) == 1.4


def test_dissolved_oxygen_reading_stays_within_sensor_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.08)

    assert simulator.dissolved_oxygen_reading(19.99) == 20
    assert simulator.dissolved_oxygen_reading(7.5) == 7.58


def test_ph_reading_stays_within_sensor_range(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.02)

    assert simulator.ph_reading(13.99) == 14
    assert simulator.ph_reading(8.1) == 8.12


def test_conductivity_reading_stays_within_sensor_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 250)

    assert simulator.conductivity_reading(199999) == 200000
    assert simulator.conductivity_reading(51000) == 51250


def test_chlorophyll_a_reading_stays_within_sensor_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.2)

    assert simulator.chlorophyll_a_reading(999.9) == 1000
    assert simulator.chlorophyll_a_reading(4.2) == 4.4


def test_rainfall_reading_stays_within_sensor_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 2)

    assert simulator.rainfall_reading(499.9) == 500
    assert simulator.rainfall_reading(10) == 12


def test_humidity_reading_stays_within_sensor_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 1)

    assert simulator.humidity_reading(99.9) == 100
    assert simulator.humidity_reading(75) == 76


def test_air_temperature_reading_stays_within_sensor_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.3)

    assert simulator.air_temperature_reading(59.9) == 60
    assert simulator.air_temperature_reading(24) == 24.3


def test_atmospheric_pressure_reading_stays_within_sensor_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(simulator.random, "uniform", lambda _minimum, _maximum: 0.08)

    assert simulator.atmospheric_pressure_reading(119.99) == 120
    assert simulator.atmospheric_pressure_reading(101.3) == 101.38
