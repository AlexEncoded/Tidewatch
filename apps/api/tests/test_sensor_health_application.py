from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.application.sensors.sensor_health import (
    assess_sensor_health,
    collect_sensor_readings,
    evaluate_and_persist_sensor_health_check,
    evaluate_and_publish_sensor_health,
    evaluate_sensor_health_snapshot,
    list_sensor_health_check_history,
    persist_sensor_health_check,
)
from app.domain.sensors.sensor_health_rules import SENSOR_DEGRADATION_THRESHOLDS
from app.domain.sensors.temperature import TemperatureTelemetrySnapshot
from app.domain.sensors.sensor_health import SensorHealthSnapshot, SensorHealthCheckSnapshot


def test_sensor_health_history_query_checks_buoy_before_reading() -> None:
    events = []

    class Reader:
        def buoy_exists(self, buoy_id):
            events.append(("exists", buoy_id))
            return True

        def list_sensor_health_checks(self, buoy_id, limit):
            events.append(("list", buoy_id, limit))
            return []

    assert list_sensor_health_check_history(Reader(), "buoy-1", 20) == []
    assert events == [("exists", "buoy-1"), ("list", "buoy-1", 20)]


def test_sensor_health_history_query_skips_unknown_buoy() -> None:
    class Reader:
        def buoy_exists(self, buoy_id):
            return False

        def list_sensor_health_checks(self, buoy_id, limit):
            raise AssertionError("unknown buoy must not load health history")

    assert list_sensor_health_check_history(Reader(), "missing", 20) is None


def test_sensor_health_application_service_delegates_snapshot_evaluation() -> None:
    evaluation = assess_sensor_health(
        {"temperature": 0.2},
        {
            "temperature": {
                "A": SimpleNamespace(quality="good"),
                "B": SimpleNamespace(quality="good"),
            }
        },
    )

    assert evaluation.status == "consistent"
    assert evaluation.decisions["temperature"] == "average"


def test_sensor_health_application_service_persists_through_writer_port() -> None:
    health = SensorHealthSnapshot(
        buoy_id="buoy-1",
        status="consistent",
        checked_at=datetime.now(timezone.utc),
    )
    stored = SensorHealthCheckSnapshot(id=7, **health.__dict__)

    class Writer:
        def add_sensor_health_check(self, value: SensorHealthSnapshot) -> SensorHealthCheckSnapshot:
            assert value is health
            return stored

    assert persist_sensor_health_check(Writer(), health) is stored


def test_sensor_health_application_service_collects_redundant_channels() -> None:
    class Reader:
        def __getattr__(self, name):
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel: []
            raise AttributeError(name)

    readings = collect_sensor_readings(
        Reader(), "buoy-1", 1800, datetime.now(timezone.utc)
    )

    assert len(readings) == 18
    assert set(readings["temperature"]) == {"A", "B"}
    assert readings["underwater_acoustic"]["A"] == []


def test_sensor_health_application_service_maps_a_complete_snapshot() -> None:
    class Reader:
        def __getattr__(self, name):
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel: []
            raise AttributeError(name)

    snapshot = evaluate_sensor_health_snapshot(
        Reader(), "buoy-1", 1800, datetime.now(timezone.utc)
    )

    assert snapshot.health.buoy_id == "buoy-1"
    assert snapshot.health.status == "insufficient_data"
    assert len(snapshot.latest_readings) == 18
    assert all(not readings for readings in snapshot.latest_readings.values())


def test_sensor_health_snapshot_retains_raw_latest_reading_for_quality_checks() -> None:
    from app.domain.sensors.ph import PHTelemetrySnapshot
    from app.domain.shared.telemetry_family import TELEMETRY_SENSOR_FAMILIES

    now = datetime.now(timezone.utc)
    previous_good = PHTelemetrySnapshot(
        buoy_id="buoy-1",
        ph=7.1,
        measured_at=now - timedelta(minutes=1),
        sensor_channel="A",
        quality="good",
    )
    latest_invalid = PHTelemetrySnapshot(
        buoy_id="buoy-1",
        ph=7.2,
        measured_at=now,
        sensor_channel="A",
        quality="invalid",
    )
    calls = []

    class Reader:
        def __getattr__(self, name):
            if not name.startswith("list_"):
                raise AttributeError(name)

            def list_readings(buoy_id, limit, channel):
                calls.append((name, channel))
                if name == "list_ph" and channel == "A":
                    return [previous_good, latest_invalid]
                return []

            return list_readings

    snapshot = evaluate_sensor_health_snapshot(Reader(), "buoy-1", 1800, now)

    assert set(snapshot.latest_readings) == {
        sensor_family for _, sensor_family in TELEMETRY_SENSOR_FAMILIES
    }
    assert snapshot.latest_readings["ph"] == [latest_invalid]
    assert snapshot.readings["ph"]["A"] == [previous_good]
    assert len(calls) == 2 * len(TELEMETRY_SENSOR_FAMILIES)
    assert snapshot.readings["temperature"]["A"] == []


def test_sensor_health_snapshot_preserves_latest_good_reading_beyond_age_window() -> None:
    now = datetime(2026, 11, 12, tzinfo=timezone.utc)
    last_good = TemperatureTelemetrySnapshot(
        buoy_id="buoy-1",
        temperature_celsius=18.5,
        measured_at=now - timedelta(hours=2),
        sensor_channel="A",
    )
    suspect = TemperatureTelemetrySnapshot(
        buoy_id="buoy-1",
        temperature_celsius=20.0,
        measured_at=now,
        sensor_channel="A",
        quality="suspect",
    )

    class Reader:
        def __getattr__(self, name):
            if name == "list_temperatures":
                return lambda buoy_id, limit, channel: (
                    [suspect, last_good] if channel == "A" else []
                )
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel: []
            raise AttributeError(name)

    snapshot = evaluate_sensor_health_snapshot(Reader(), "buoy-1", 60, now)

    assert snapshot.readings["temperature"]["A"] == [suspect]
    assert snapshot.last_valid_readings["temperature"]["A"] == [last_good]


def test_sensor_health_snapshot_prepares_degradation_description() -> None:
    now = datetime(2026, 11, 12, tzinfo=timezone.utc)
    temperature_a = TemperatureTelemetrySnapshot(
        buoy_id="buoy-1",
        temperature_celsius=18.0,
        measured_at=now,
        sensor_channel="A",
    )
    temperature_b = TemperatureTelemetrySnapshot(
        buoy_id="buoy-1",
        temperature_celsius=19.0,
        measured_at=now,
        sensor_channel="B",
    )

    class Reader:
        def __getattr__(self, name):
            if name == "list_temperatures":
                return lambda buoy_id, limit, channel: {
                    "A": [temperature_a],
                    "B": [temperature_b],
                }[channel]
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel: []
            raise AttributeError(name)

    snapshot = evaluate_sensor_health_snapshot(Reader(), "buoy-1", 60, now)

    assert snapshot.health.decisions["temperature"] == "invalid"
    assert (
        "temperature (A/B delta 1 °C > tolerance 0.5 °C"
        in snapshot.degradation_description
    )
    assert "no channel selected" in snapshot.degradation_description
    assert (
        "last good: A=18.0 °C at 2026-11-12T00:00:00+00:00"
        in snapshot.degradation_description
    )
    assert (
        "B=19.0 °C at 2026-11-12T00:00:00+00:00"
        in snapshot.degradation_description
    )


def test_sensor_health_check_orchestrates_buoy_validation_evaluation_metrics_and_write() -> None:
    now = datetime(2026, 11, 12, tzinfo=timezone.utc)
    events = []

    class Gateway:
        def buoy_exists(self, buoy_id):
            events.append(("buoy_exists", buoy_id))
            return True

        def __getattr__(self, name):
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel: []
            if name == "add_sensor_health_check":
                def add(health):
                    events.append(("add_sensor_health_check", health))
                    return SimpleNamespace(id=23, **health.__dict__)

                return add
            raise AttributeError(name)

    class Metrics:
        def record_evaluation(self, *args):
            events.append(("record_evaluation", *args))

    stored = evaluate_and_persist_sensor_health_check(
        Gateway(), Metrics(), "buoy-1", 1800, now
    )

    assert stored.id == 23
    assert stored.buoy_id == "buoy-1"
    assert stored.checked_at == now
    assert [event[0] for event in events].count("record_evaluation") == 1
    assert [event[0] for event in events].count("add_sensor_health_check") == 1
    assert events.index(next(event for event in events if event[0] == "record_evaluation")) < events.index(
        next(event for event in events if event[0] == "add_sensor_health_check")
    )


def test_sensor_health_check_stops_when_buoy_is_unknown() -> None:
    class Gateway:
        def buoy_exists(self, buoy_id):
            return False

        def __getattr__(self, name):
            raise AssertionError(f"unexpected gateway call: {name}")

    class Metrics:
        def record_evaluation(self, *args):
            raise AssertionError("unknown buoy must not publish evaluation metrics")

    assert (
        evaluate_and_persist_sensor_health_check(
            Gateway(), Metrics(), "missing", 1800, datetime.now(timezone.utc)
        )
        is None
    )


def test_sensor_health_read_use_case_validates_buoy_and_publishes_metrics() -> None:
    now = datetime(2026, 11, 12, tzinfo=timezone.utc)

    class Reader:
        def buoy_exists(self, buoy_id):
            assert buoy_id == "buoy-1"
            return True

        def __getattr__(self, name):
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel: []
            raise AttributeError(name)

    class Metrics:
        def __init__(self):
            self.values = []

        def record_evaluation(self, *args):
            self.values.append(args)

    metrics = Metrics()
    snapshot = evaluate_and_publish_sensor_health(
        Reader(), metrics, "buoy-1", 1800, now
    )

    assert snapshot is not None
    assert snapshot.health.buoy_id == "buoy-1"
    assert snapshot.health.checked_at == now
    assert len(metrics.values) == 1


def test_sensor_health_degradation_margins_are_immutable() -> None:
    with pytest.raises(TypeError):
        SENSOR_DEGRADATION_THRESHOLDS["temperature"] = 1.0
