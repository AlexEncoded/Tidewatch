from datetime import datetime, timezone

from app.application.fleet.movement_analysis import analyze_movement_for_buoy
from app.application.fleet.device_health import summarize_device_health_for_buoy
from app.application.sensors.battery_health import build_battery_health_snapshot
from app.application.maintenance.notifications import (
    MaintenanceNotificationTransport,
    build_maintenance_notification_payload,
    deliver_maintenance_notification,
    deliver_maintenance_notification_payload,
    evaluate_and_enqueue_maintenance_notification,
    find_maintenance_notification_job,
    enqueue_maintenance_notification,
    maintenance_notification_idempotency_key,
)
from app.domain.maintenance import MaintenanceIssueSnapshot
from app.application.maintenance.issue_builder import build_reading_quality_issues


def test_callable_satisfies_notification_transport_port() -> None:
    def transport(url: str, *, json: dict, timeout: float):
        return None

    assert isinstance(transport, MaintenanceNotificationTransport)


def test_maintenance_notification_payload_serializes_issue_contracts() -> None:
    issue = MaintenanceIssueSnapshot(
        buoy_id="buoy-1",
        buoy_name="North buoy",
        issue_type="low_battery",
        severity="warning",
        message="Battery level is low",
    )

    payload = build_maintenance_notification_payload([issue])

    assert payload["source"] == "tidewatch"
    assert payload["issues"] == [
        {
            "buoy_id": issue.buoy_id,
            "buoy_name": issue.buoy_name,
            "issue_type": issue.issue_type,
            "severity": issue.severity,
            "message": issue.message,
        }
    ]


def test_enqueue_maintenance_notification_persists_domain_issue_and_key() -> None:
    issue = MaintenanceIssueSnapshot(
        buoy_id="buoy-1",
        buoy_name="North buoy",
        issue_type="low_battery",
        severity="warning",
        message="Battery level is low",
    )
    requested_at = datetime(2026, 11, 11, 12, tzinfo=timezone.utc)
    stored = object()

    class JobStore:
        def enqueue(self, idempotency_key, payload, issue_count, now, trace_context=None):
            self.arguments = (idempotency_key, payload, issue_count, now, trace_context)
            return stored

    jobs = JobStore()

    trace_context = {"traceparent": "00-" + "1" * 32 + "-" + "2" * 16 + "-01"}
    result = enqueue_maintenance_notification(
        jobs, [issue], requested_at, "client-request-1", trace_context
    )

    assert result is stored
    key, payload, issue_count, enqueued_at, stored_trace_context = jobs.arguments
    assert key == "client-request-1"
    assert payload["source"] == "tidewatch"
    assert payload["issues"] == [
        {
            "buoy_id": "buoy-1",
            "buoy_name": "North buoy",
            "issue_type": "low_battery",
            "severity": "warning",
            "message": "Battery level is low",
        }
    ]
    assert payload["notification_idempotency_key"] == key
    assert issue_count == 1
    assert enqueued_at == requested_at
    assert stored_trace_context == trace_context


def test_maintenance_notification_use_case_evaluates_then_enqueues(monkeypatch) -> None:
    evaluated_at = datetime(2026, 11, 11, 12, tzinfo=timezone.utc)
    requested_at = datetime(2026, 11, 11, 12, 0, 1, tzinfo=timezone.utc)
    issue = MaintenanceIssueSnapshot(
        buoy_id="buoy-1",
        buoy_name="North buoy",
        issue_type="low_battery",
        severity="warning",
        message="Battery level is low",
    )
    events = []
    expected_job = object()

    evaluator = lambda *args: None

    def evaluate(
        reader, metrics, now, max_age_minutes, drift_speed_mps,
        sensor_health_evaluator, battery_health_evaluator, movement_estimator,
        device_health_evaluator,
    ):
        events.append(
            (
                "evaluate",
                reader,
                metrics,
                now,
                max_age_minutes,
                drift_speed_mps,
                sensor_health_evaluator,
                battery_health_evaluator,
                movement_estimator,
                device_health_evaluator,
            )
        )
        return [issue]

    def enqueue(jobs, issues, now, key, trace_context):
        events.append(("enqueue", jobs, issues, now, key, trace_context))
        return expected_job

    monkeypatch.setattr(
        "app.application.maintenance.notifications.evaluate_maintenance_issues",
        evaluate,
    )
    monkeypatch.setattr(
        "app.application.maintenance.notifications.enqueue_maintenance_notification",
        enqueue,
    )

    result = evaluate_and_enqueue_maintenance_notification(
        "reader",
        "metrics",
        "jobs",
        evaluated_at,
        requested_at,
        45,
        1.5,
        evaluator,
        build_battery_health_snapshot,
        analyze_movement_for_buoy,
        summarize_device_health_for_buoy,
        "key-1",
        {"traceparent": "trace-header"},
    )

    assert result is expected_job
    assert [event[0] for event in events] == ["evaluate", "enqueue"]
    assert events[0][3:] == (
        evaluated_at,
        45,
        1.5,
        evaluator,
        build_battery_health_snapshot,
        analyze_movement_for_buoy,
        summarize_device_health_for_buoy,
    )
    assert events[1][2:] == (
        [issue], requested_at, "key-1", {"traceparent": "trace-header"}
    )


def test_generated_notification_key_is_stable_within_its_time_bucket() -> None:
    payload = {"source": "tidewatch", "issues": []}
    first_time = datetime(2026, 11, 11, 12, 1, tzinfo=timezone.utc)
    same_bucket = datetime(2026, 11, 11, 12, 14, tzinfo=timezone.utc)
    next_bucket = datetime(2026, 11, 11, 12, 16, tzinfo=timezone.utc)

    first_key = maintenance_notification_idempotency_key(payload, None, first_time)

    assert maintenance_notification_idempotency_key(payload, None, same_bucket) == first_key
    assert maintenance_notification_idempotency_key(payload, None, next_bucket) != first_key


def test_notification_job_lookup_uses_the_store_port():
    expected = object()

    class JobStore:
        def get(self, job_id):
            assert job_id == "job-123"
            return expected

    assert find_maintenance_notification_job(JobStore(), "job-123") is expected


def test_maintenance_notification_delivery_uses_injected_transport() -> None:
    issue = MaintenanceIssueSnapshot(
        buoy_id="buoy-1",
        buoy_name="North buoy",
        issue_type="silent_buoy",
        severity="warning",
        message="No telemetry",
    )
    calls = []

    class Response:
        def raise_for_status(self) -> None:
            calls.append("raised")

    def transport(url: str, *, json: dict, timeout: float) -> Response:
        calls.append((url, json, timeout))
        return Response()

    assert deliver_maintenance_notification(
        "https://example.test/hook", [issue], transport
    ) == 1
    assert calls[0][0] == "https://example.test/hook"
    assert calls[0][2] == 5
    assert calls[1] == "raised"


def test_persisted_notification_payload_is_delivered_unchanged() -> None:
    payload = {
        "source": "tidewatch",
        "issues": [],
        "notification_idempotency_key": "request-1",
    }
    calls = []

    class Response:
        def raise_for_status(self) -> None:
            calls.append("raised")

    def transport(url: str, *, json: dict, timeout: float) -> Response:
        calls.append((url, json, timeout))
        return Response()

    deliver_maintenance_notification_payload(
        "https://example.test/hook", payload, transport
    )

    assert calls == [
        ("https://example.test/hook", payload, 5),
        "raised",
    ]


def test_reading_quality_issues_are_built_without_api_dependencies() -> None:
    issues = build_reading_quality_issues(
        "buoy-1",
        "North buoy",
        {
            "temperature": [
                type(
                    "Reading",
                    (),
                    {
                        "quality": "invalid",
                        "measured_at": datetime(2024, 1, 1, tzinfo=timezone.utc),
                    },
                )()
            ],
            "pressure": [],
            "salinity": [],
        },
    )

    assert len(issues) == 1
    assert issues[0].issue_type == "invalid_reading"
