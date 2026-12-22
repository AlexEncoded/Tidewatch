from datetime import datetime, timezone
from types import SimpleNamespace

from app.application.maintenance.evaluation import (
    evaluate_maintenance_buoy,
    evaluate_maintenance_fleet,
    evaluate_maintenance_issues,
)
from app.application.sensors.sensor_health import evaluate_sensor_health_snapshot
from app.application.sensors.battery_health import build_battery_health_snapshot
from app.application.fleet.movement_analysis import analyze_movement_for_buoy
from app.application.fleet.device_health import summarize_device_health_for_buoy
from app.domain.fleet.buoy import BuoySnapshot
from app.domain.sensors.battery import BatteryTelemetrySnapshot
from app.domain.sensors.sensor_health import SensorHealthSnapshot


def test_maintenance_evaluation_coordinates_application_services() -> None:
    class Reader:
        def latest_battery(self, buoy_id: str, device_id: str):
            return None

        def list_locations(self, buoy_id: str, limit: int):
            return []

        def list_device_snapshots(self, buoy_id: str):
            return []

        def __getattr__(self, name):
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel=None: []
            raise AttributeError(name)

    now = datetime.now(timezone.utc)
    buoy = BuoySnapshot(
        buoy_id="buoy-1",
        name="North buoy",
        latitude=None,
        longitude=None,
        status="active",
        last_seen_at=now,
        created_at=now,
    )

    result = evaluate_maintenance_buoy(
        Reader(),
        buoy,
        now,
        30,
        1,
        evaluate_sensor_health_snapshot,
        build_battery_health_snapshot,
        analyze_movement_for_buoy,
        summarize_device_health_for_buoy,
    )

    assert result.issues == []
    assert result.battery_health.status == "insufficient_data"
    assert result.average_speed_mps is None


def test_maintenance_uses_sensor_owned_degradation_description() -> None:
    now = datetime.now(timezone.utc)
    buoy = BuoySnapshot(
        buoy_id="buoy-1",
        name="North buoy",
        latitude=None,
        longitude=None,
        status="active",
        last_seen_at=now,
        created_at=now,
    )
    health = SensorHealthSnapshot(
        buoy_id="buoy-1",
        status="degraded",
        checked_at=now,
        temperature_delta_celsius=0.8,
        degraded_sensors=["temperature"],
    )

    class Reader:
        def latest_battery(self, buoy_id: str, device_id: str):
            return None

        def list_locations(self, buoy_id: str, limit: int):
            return []

        def list_device_snapshots(self, buoy_id: str):
            return []

        def __getattr__(self, name):
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel=None: []
            raise AttributeError(name)

    def sensor_health_evaluator(reader, buoy_id, max_age_seconds, checked_at):
        return SimpleNamespace(
            health=health,
            latest_readings={},
            degradation_description=(
                "temperature (A/B delta 0.8 °C > tolerance 0.5 °C; selected B)"
            ),
        )

    result = evaluate_maintenance_buoy(
        Reader(),
        buoy,
        now,
        30,
        1,
        sensor_health_evaluator,
        build_battery_health_snapshot,
        analyze_movement_for_buoy,
        summarize_device_health_for_buoy,
    )

    degraded_sensor_issue = next(
        issue for issue in result.issues if issue.issue_type == "degraded_sensor"
    )
    assert degraded_sensor_issue.message == (
        "Degraded sensors: temperature (A/B delta 0.8 °C > tolerance "
        "0.5 °C; selected B)"
    )


def test_maintenance_checks_reading_quality_for_every_sensor_family() -> None:
    from types import SimpleNamespace

    now = datetime.now(timezone.utc)

    class Reader:
        def latest_battery(self, buoy_id, device_id):
            return None

        def list_locations(self, buoy_id, limit):
            return []

        def list_device_snapshots(self, buoy_id):
            return []

    buoy = BuoySnapshot(
        buoy_id="buoy-1",
        name="North buoy",
        latitude=None,
        longitude=None,
        status="active",
        last_seen_at=now,
        created_at=now,
    )
    sensor_health_result = SimpleNamespace(
        health=SensorHealthSnapshot(
            buoy_id="buoy-1", status="healthy", checked_at=now
        ),
        degradation_description="",
        latest_readings={
            "imu": [SimpleNamespace(quality="suspect", measured_at=now)],
            "ph": [SimpleNamespace(quality="invalid", measured_at=now)],
        },
    )

    result = evaluate_maintenance_buoy(
        Reader(),
        buoy,
        now,
        30,
        1,
        lambda *args: sensor_health_result,
        build_battery_health_snapshot,
        lambda *args: SimpleNamespace(average_speed_mps=None),
        lambda *args: [],
    )

    assert {issue.issue_type for issue in result.issues} == {
        "invalid_reading",
        "suspect_reading",
    }


def test_maintenance_reuses_sensor_health_reads_without_duplicate_queries() -> None:
    now = datetime.now(timezone.utc)
    calls = []

    class Reader:
        def latest_battery(self, buoy_id, device_id):
            return None

        def list_locations(self, buoy_id, limit):
            return []

        def list_device_snapshots(self, buoy_id):
            return []

        def __getattr__(self, name):
            if not name.startswith("list_"):
                raise AttributeError(name)

            def list_readings(buoy_id, limit, sensor_channel):
                calls.append((name, sensor_channel))
                if name == "list_ph" and sensor_channel == "B":
                    return [SimpleNamespace(quality="invalid", measured_at=now)]
                return []

            return list_readings

    buoy = BuoySnapshot(
        buoy_id="buoy-1",
        name="North buoy",
        latitude=None,
        longitude=None,
        status="active",
        last_seen_at=now,
        created_at=now,
    )

    result = evaluate_maintenance_buoy(
        Reader(),
        buoy,
        now,
        30,
        1,
        evaluate_sensor_health_snapshot,
        build_battery_health_snapshot,
        lambda *args: SimpleNamespace(average_speed_mps=None),
        lambda *args: [],
    )

    assert [issue.issue_type for issue in result.issues] == ["invalid_reading"]
    assert len(calls) == 36
    assert len(set(calls)) == 36


def test_maintenance_evaluation_uses_injected_fleet_services() -> None:
    import ast
    from pathlib import Path

    source = Path(__file__).parents[1] / "app" / "application" / "maintenance" / "evaluation.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    imported_modules = {
        (node.module, node.level)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }

    assert ("domain.fleet.device_health", 3) not in imported_modules
    assert ("domain.fleet.movement", 3) not in imported_modules
    assert ("domain.sensors.battery_health", 3) not in imported_modules
    assert "estimate_battery_health" not in {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert ("sensors.battery_health", 2) not in imported_modules
    assert ("sensors.sensor_health", 2) not in imported_modules
    assert ("fleet.device_health", 2) not in imported_modules
    assert ("fleet.movement_analysis", 2) not in imported_modules


def test_maintenance_battery_health_reuses_latest_channel_reads() -> None:
    now = datetime.now(timezone.utc)
    readings = {
        "A": BatteryTelemetrySnapshot("buoy-1", 80, "A", now),
        "B": BatteryTelemetrySnapshot("buoy-1", 65, "B", now),
    }

    class Reader:
        def __init__(self):
            self.battery_queries = []

        def latest_battery(self, buoy_id, device_id):
            self.battery_queries.append((buoy_id, device_id))
            return readings[device_id]

        def list_locations(self, buoy_id, limit):
            return []

        def list_device_snapshots(self, buoy_id):
            return []

        def __getattr__(self, name):
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel=None: []
            raise AttributeError(name)

    reader = Reader()
    buoy = BuoySnapshot(
        buoy_id="buoy-1",
        name="North buoy",
        latitude=None,
        longitude=None,
        status="active",
        last_seen_at=now,
        created_at=now,
    )

    result = evaluate_maintenance_buoy(
        reader,
        buoy,
        now,
        30,
        1,
        evaluate_sensor_health_snapshot,
        build_battery_health_snapshot,
        analyze_movement_for_buoy,
        summarize_device_health_for_buoy,
    )

    assert result.battery_health.status == "degraded"
    assert result.battery_health.delta_percent == 15
    assert result.battery_health.degraded_devices == ("B",)
    assert result.battery_health.checked_at == now
    assert reader.battery_queries == [("buoy-1", "A"), ("buoy-1", "B")]


def test_maintenance_fleet_evaluation_reads_buoys_through_the_port() -> None:
    class Reader:
        def list_buoy_snapshots(self):
            return []

    evaluations = evaluate_maintenance_fleet(
        Reader(),
        datetime.now(timezone.utc),
        30,
        1,
        evaluate_sensor_health_snapshot,
        build_battery_health_snapshot,
        analyze_movement_for_buoy,
        summarize_device_health_for_buoy,
    )

    assert evaluations == []


def test_maintenance_issue_evaluation_publishes_metrics_and_collects_issues() -> None:
    now = datetime.now(timezone.utc)
    buoy = BuoySnapshot(
        buoy_id="buoy-1",
        name="North buoy",
        latitude=None,
        longitude=None,
        status="active",
        last_seen_at=now,
        created_at=now,
    )

    class Reader:
        def list_buoy_snapshots(self):
            return [buoy]

        def latest_battery(self, buoy_id: str, device_id: str):
            return None

        def list_locations(self, buoy_id: str, limit: int):
            return []

        def list_device_snapshots(self, buoy_id: str):
            return []

        def __getattr__(self, name):
            if name.startswith("list_"):
                return lambda buoy_id, limit, channel=None: []
            raise AttributeError(name)

    class Metrics:
        def __init__(self):
            self.evaluations = []

        def record_evaluation(self, buoy_id, battery_health, average_speed_mps):
            self.evaluations.append((buoy_id, battery_health, average_speed_mps))

    metrics = Metrics()

    issues = evaluate_maintenance_issues(
        Reader(),
        metrics,
        now,
        30,
        1,
        evaluate_sensor_health_snapshot,
        build_battery_health_snapshot,
        analyze_movement_for_buoy,
        summarize_device_health_for_buoy,
    )

    assert issues == []
    assert len(metrics.evaluations) == 1
    buoy_id, health, speed = metrics.evaluations[0]
    assert buoy_id == "buoy-1"
    assert health.status == "insufficient_data"
    assert speed is None
