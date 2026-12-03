"""Application service for evaluating maintenance state per buoy."""

from dataclasses import dataclass
from datetime import datetime

from .ports import (
    MaintenanceDeviceHealthEvaluator,
    MaintenanceMetrics,
    MaintenanceMovementEstimator,
    MaintenanceReader,
    MaintenanceSensorHealthEvaluator,
)
from ...domain.sensors.battery_health import (
    BatteryHealthSnapshot,
    estimate_battery_health,
)
from ...domain.shared.buoy import BuoySnapshot
from ...domain.maintenance import MaintenanceIssueSnapshot
from .issue_builder import build_maintenance_issues_for_buoy


@dataclass(frozen=True)
class MaintenanceBuoyEvaluation:
    """Maintenance result plus values needed by the metrics adapter."""

    issues: list[MaintenanceIssueSnapshot]
    battery_health: BatteryHealthSnapshot
    average_speed_mps: float | None


def evaluate_maintenance_fleet(
    reader: MaintenanceReader,
    now: datetime,
    max_age_minutes: float,
    drift_speed_mps: float,
    sensor_health_evaluator: MaintenanceSensorHealthEvaluator,
    movement_estimator: MaintenanceMovementEstimator,
    device_health_evaluator: MaintenanceDeviceHealthEvaluator,
) -> list[tuple[BuoySnapshot, MaintenanceBuoyEvaluation]]:
    """Evaluate every buoy through the maintenance input port."""
    return [
        (
            buoy,
            evaluate_maintenance_buoy(
                reader,
                buoy,
                now,
                max_age_minutes,
                drift_speed_mps,
                sensor_health_evaluator,
                movement_estimator,
                device_health_evaluator,
            ),
        )
        for buoy in reader.list_buoy_snapshots()
    ]


def evaluate_maintenance_issues(
    reader: MaintenanceReader,
    metrics: MaintenanceMetrics,
    now: datetime,
    max_age_minutes: float,
    drift_speed_mps: float,
    sensor_health_evaluator: MaintenanceSensorHealthEvaluator,
    movement_estimator: MaintenanceMovementEstimator,
    device_health_evaluator: MaintenanceDeviceHealthEvaluator,
) -> list[MaintenanceIssueSnapshot]:
    """Evaluate the fleet, publish operational metrics, and collect issues."""
    issues = []
    for buoy, evaluation in evaluate_maintenance_fleet(
        reader,
        now,
        max_age_minutes,
        drift_speed_mps,
        sensor_health_evaluator,
        movement_estimator,
        device_health_evaluator,
    ):
        metrics.record_evaluation(
            buoy.buoy_id, evaluation.battery_health, evaluation.average_speed_mps
        )
        issues.extend(evaluation.issues)
    return issues


def evaluate_maintenance_buoy(
    reader: MaintenanceReader,
    buoy: BuoySnapshot,
    now: datetime,
    max_age_minutes: float,
    drift_speed_mps: float,
    sensor_health_evaluator: MaintenanceSensorHealthEvaluator,
    movement_estimator: MaintenanceMovementEstimator,
    device_health_evaluator: MaintenanceDeviceHealthEvaluator,
) -> MaintenanceBuoyEvaluation:
    """Evaluate all maintenance rules for one buoy through application ports."""
    buoy_id = buoy.buoy_id
    sensor_health_snapshot = sensor_health_evaluator(
        reader, buoy_id, max_age_minutes * 60, now
    )
    sensor_health = sensor_health_snapshot.health
    latest_readings = {
        "temperature": reader.list_temperatures(buoy_id, 1),
        "pressure": reader.list_pressures(buoy_id, 1),
        "salinity": reader.list_salinity(buoy_id, 1),
    }
    latest_batteries = {
        device_id: reader.latest_battery(buoy_id, device_id)
        for device_id in ("A", "B")
    }
    battery_estimate = estimate_battery_health(
        latest_batteries["A"].battery_percent if latest_batteries["A"] else None,
        latest_batteries["B"].battery_percent if latest_batteries["B"] else None,
        threshold=10,
    )
    battery_health = BatteryHealthSnapshot(
        buoy_id=buoy_id,
        status=battery_estimate.status,
        device_a_percent=battery_estimate.device_a_percent,
        device_b_percent=battery_estimate.device_b_percent,
        delta_percent=battery_estimate.delta_percent,
        degraded_devices=battery_estimate.degraded_devices,
        checked_at=now,
    )
    movement = movement_estimator(reader, buoy_id, 50)
    device_health = device_health_evaluator(
        reader, buoy_id, now, max_age_minutes * 60
    )
    issues = build_maintenance_issues_for_buoy(
        buoy_id,
        buoy.name,
        buoy.status,
        buoy.last_seen_at,
        now,
        max_age_minutes,
        drift_speed_mps,
        sensor_health,
        latest_readings,
        latest_batteries,
        battery_health,
        movement.average_speed_mps,
        device_health,
        sensor_health_snapshot.last_valid_readings,
    )
    return MaintenanceBuoyEvaluation(
        issues=issues,
        battery_health=battery_health,
        average_speed_mps=movement.average_speed_mps,
    )
