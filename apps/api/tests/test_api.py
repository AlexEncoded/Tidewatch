from datetime import datetime, timedelta, timezone
from csv import DictReader
from io import StringIO
import logging
from typing import get_args

import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI
from sqlalchemy import delete

from app.adapters.postgres.shared.database import SessionLocal, create_tables, resolve_database_url
from app.adapters.postgres.sensors.entities import (
    AcousticAltimeterReadingEntity,
    AirTemperatureReadingEntity,
    AmbientLightReadingEntity,
    AtmosphericPressureReadingEntity,
    ChlorophyllAReadingEntity,
    ConductivityReadingEntity,
    DissolvedOxygenReadingEntity,
    HumidityReadingEntity,
    ImuReadingEntity,
    MarineCurrentReadingEntity,
    PHReadingEntity,
    PressureReadingEntity,
    RainfallReadingEntity,
    SalinityReadingEntity,
    SensorHealthCheckEntity,
    TemperatureReadingEntity,
    TurbidityReadingEntity,
    UnderwaterAcousticReadingEntity,
    WindReadingEntity,
)
from app.adapters.postgres.fleet.entities import (
    BuoyEntity,
    DeviceEntity,
    BuoyLocationReadingEntity,
)
from app.adapters.postgres.sensors.entities import BatteryReadingEntity
from app.adapters.postgres.telemetry.telemetry_entities import TelemetryIngestionJobEntity
from app.adapters.postgres.maintenance.maintenance_entities import (
    MaintenanceNotificationJobEntity,
)
from app.adapters.http.telemetry_dependencies import get_telemetry_trace_context
from app.adapters.http.maintenance_dependencies import (
    get_maintenance_notification_trace_context,
)
from app.main import app
from app.config.settings import configured_wave_imu_factor
from app.adapters.http.schemas.ingestion import TelemetryBatchCreate
from app.adapters.http.schemas.fleet_summary import BuoySummary
from app.application.telemetry.ingestion import TELEMETRY_FAMILIES
from app.adapters.http.routers.alerts import router as alerts_router
from app.adapters.http.routers.acoustic import router as acoustic_router
from app.adapters.http.routers.ambient_light import router as ambient_light_router
from app.adapters.http.routers.analytics import router as analytics_router
from app.adapters.http.routers.battery import router as battery_router
from app.adapters.http.routers.buoys import router as buoys_router
from app.adapters.http.routers.devices import router as devices_router
from app.adapters.http.routers.flow import router as flow_router
from app.adapters.http.routers.ingestion import router as ingestion_router
from app.adapters.http.routers.maintenance import router as maintenance_router
from app.adapters.http.routers.marine_water import router as marine_water_router
from app.adapters.http.routers.motion import router as motion_router
from app.adapters.http.routers.quality import router as quality_router
import app.adapters.http.routers.maintenance as maintenance_module
from app.adapters.http.routers.sensor_health import router as sensor_health_router
from app.adapters.http.routers.system import router as system_router
from app.adapters.http.routers.water_quality import router as water_quality_router
from app.adapters.http.routers.weather import router as weather_router
from app.adapters.postgres.telemetry.telemetry_jobs import TelemetryIngestionJobRepository
from app.adapters.postgres.maintenance.maintenance_notification_job_repository import (
    MaintenanceNotificationJobRepository,
)
from app.workers.maintenance_notification_worker import process_next_maintenance_notification_job
from app.application.analytics.wave_analysis import analyze_wave_for_buoy
from app.adapters.opentelemetry.tracing import configure_telemetry
import app.main as main_module

client = TestClient(app)
create_tables()


def test_opentelemetry_is_disabled_by_default(monkeypatch) -> None:
    monkeypatch.delenv("OTEL_ENABLED", raising=False)
    telemetry_app = FastAPI()

    assert configure_telemetry(telemetry_app) is False


def test_database_url_can_be_resolved_from_mounted_secret(tmp_path, monkeypatch) -> None:
    secret_file = tmp_path / "DATABASE_URL"
    secret_file.write_text("postgresql+psycopg://user:pass@db/tidewatch\n", encoding="utf-8")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL_FILE", str(secret_file))

    assert resolve_database_url() == "postgresql+psycopg://user:pass@db/tidewatch"


def setup_function() -> None:
    with SessionLocal() as db:
        db.execute(delete(DeviceEntity))
        db.execute(delete(PressureReadingEntity))
        db.execute(delete(SalinityReadingEntity))
        db.execute(delete(BatteryReadingEntity))
        db.execute(delete(ImuReadingEntity))
        db.execute(delete(AmbientLightReadingEntity))
        db.execute(delete(WindReadingEntity))
        db.execute(delete(MarineCurrentReadingEntity))
        db.execute(delete(TurbidityReadingEntity))
        db.execute(delete(DissolvedOxygenReadingEntity))
        db.execute(delete(PHReadingEntity))
        db.execute(delete(ConductivityReadingEntity))
        db.execute(delete(ChlorophyllAReadingEntity))
        db.execute(delete(RainfallReadingEntity))
        db.execute(delete(HumidityReadingEntity))
        db.execute(delete(AirTemperatureReadingEntity))
        db.execute(delete(AtmosphericPressureReadingEntity))
        db.execute(delete(AcousticAltimeterReadingEntity))
        db.execute(delete(UnderwaterAcousticReadingEntity))
        db.execute(delete(TelemetryIngestionJobEntity))
        db.execute(delete(MaintenanceNotificationJobEntity))
        db.execute(delete(TemperatureReadingEntity))
        db.execute(delete(SensorHealthCheckEntity))
        db.execute(delete(BuoyLocationReadingEntity))
        db.execute(delete(BuoyEntity))
        db.commit()


def test_health() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_empty_telemetry_batch_returns_stable_family_counters() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Empty telemetry buoy"}
    ).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"location": {"latitude": 36.9, "longitude": 2.7}},
    )

    assert response.status_code == 200
    counts = response.json()["accepted_by_family"]
    assert tuple(counts) == TELEMETRY_FAMILIES
    assert all(value == 0 for value in counts.values())


def test_queued_telemetry_returns_job_location_and_hides_payload(monkeypatch) -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Queued telemetry buoy"}
    ).json()["id"]
    monkeypatch.setenv("TELEMETRY_INGESTION_MODE", "queued")

    headers = {"Idempotency-Key": "queued-batch-001"}
    accepted = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"temperatures": [{"temperature_celsius": 19.5}]},
        headers=headers,
    )

    assert accepted.status_code == 202
    assert accepted.headers["location"] == accepted.json()["status_url"]
    assert accepted.json()["status"] == "pending"
    metrics_after_enqueue = client.get("/metrics")
    assert metrics_after_enqueue.status_code == 200
    assert (
        f'tidewatch_temperature_readings_total{{buoy_id="{buoy_id}",sensor_channel="A"}} 1.0'
        in metrics_after_enqueue.text
    )
    assert any(
        line.startswith("tidewatch_sensor_last_reading_ingested_timestamp_seconds{")
        and f'buoy_id="{buoy_id}"' in line
        and 'sensor_family="temperature"' in line
        and 'sensor_channel="A"' in line
        for line in metrics_after_enqueue.text.splitlines()
    )
    accepted_metric_lines = tuple(
        next(
            line
            for line in metrics_after_enqueue.text.splitlines()
            if line.startswith(metric_name + "{")
            and f'buoy_id="{buoy_id}"' in line
            and 'sensor_channel="A"' in line
            and (
                metric_name == "tidewatch_temperature_readings_total"
                or 'sensor_family="temperature"' in line
            )
        )
        for metric_name in (
            "tidewatch_temperature_readings_total",
            "tidewatch_sensor_last_reading_ingested_timestamp_seconds",
        )
    )
    retried = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"temperatures": [{"temperature_celsius": 19.5}]},
        headers=headers,
    )
    assert retried.status_code == 202
    assert retried.json()["job_id"] == accepted.json()["job_id"]
    metrics_after_retry = client.get("/metrics")
    assert metrics_after_retry.status_code == 200
    retried_metric_lines = tuple(
        next(
            line
            for line in metrics_after_retry.text.splitlines()
            if line.startswith(metric_name + "{")
            and f'buoy_id="{buoy_id}"' in line
            and 'sensor_channel="A"' in line
            and (
                metric_name == "tidewatch_temperature_readings_total"
                or 'sensor_family="temperature"' in line
            )
        )
        for metric_name in (
            "tidewatch_temperature_readings_total",
            "tidewatch_sensor_last_reading_ingested_timestamp_seconds",
        )
    )
    assert retried_metric_lines == accepted_metric_lines


    conflicting_retry = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"temperatures": [{"temperature_celsius": 20.5}]},
        headers=headers,
    )
    assert conflicting_retry.status_code == 409
    status_response = client.get(accepted.json()["status_url"])
    assert status_response.status_code == 200
    assert status_response.json()["job_id"] == accepted.json()["job_id"]
    assert status_response.json()["status"] == "pending"
    assert "payload" not in status_response.json()
    with SessionLocal() as db:
        job = db.get(TelemetryIngestionJobEntity, accepted.json()["job_id"])
        job.status = "completed"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
    completed_retry = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"temperatures": [{"temperature_celsius": 19.5}]},
        headers=headers,
    )
    assert completed_retry.status_code == 200
    assert completed_retry.json()["job_id"] == accepted.json()["job_id"]
    assert completed_retry.json()["status"] == "completed"
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert 'tidewatch_telemetry_ingestion_jobs{status="completed"} 1.0' in metrics.text
    assert "tidewatch_telemetry_ingestion_oldest_pending_seconds" in metrics.text


def test_queued_telemetry_persists_trace_context_outside_sensor_payload(monkeypatch) -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Traced telemetry buoy"}
    ).json()["id"]
    monkeypatch.setenv("TELEMETRY_INGESTION_MODE", "queued")
    trace_context = {
        "traceparent": "00-11111111111111111111111111111111-2222222222222222-01",
        "tracestate": "vendor=value",
    }
    monkeypatch.setitem(
        app.dependency_overrides,
        get_telemetry_trace_context,
        lambda: trace_context,
    )

    accepted = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"temperatures": [{"temperature_celsius": 19.5}]},
    )

    assert accepted.status_code == 202
    with SessionLocal() as db:
        job = db.get(TelemetryIngestionJobEntity, accepted.json()["job_id"])
        assert job is not None
        assert job.trace_context == trace_context
        assert "traceparent" not in job.payload


def test_queued_telemetry_validates_device_ownership_before_enqueue(monkeypatch) -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Queue owner buoy"}
    ).json()["id"]
    other_buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Queue other buoy"}
    ).json()["id"]
    client.post(
        f"/api/v1/buoys/{other_buoy_id}/devices",
        json={"device_id": "foreign-queue-unit", "sensor_channel": "A"},
    )
    monkeypatch.setenv("TELEMETRY_INGESTION_MODE", "queued")

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": "foreign-queue-unit", "temperatures": [{"temperature_celsius": 19.5}]},
    )

    assert response.status_code == 404
    with SessionLocal() as db:
        assert db.query(TelemetryIngestionJobEntity).filter_by(buoy_id=buoy_id).count() == 0


def test_queued_telemetry_validates_device_channel_before_enqueue(monkeypatch) -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Queue channel buoy"}
    ).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "queue-channel-a", "sensor_channel": "A"},
    )
    monkeypatch.setenv("TELEMETRY_INGESTION_MODE", "queued")

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "queue-channel-a",
            "temperatures": [{"temperature_celsius": 19.5, "sensor_channel": "B"}],
        },
    )

    assert response.status_code == 422
    assert client.get(f"/api/v1/buoys/{buoy_id}/devices").json()[0]["last_seen_at"] is None
    with SessionLocal() as db:
        assert db.query(TelemetryIngestionJobEntity).filter_by(buoy_id=buoy_id).count() == 0


def test_queued_telemetry_records_device_heartbeat_when_accepted(monkeypatch) -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Queue heartbeat buoy"}
    ).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "queue-heartbeat-unit", "sensor_channel": "A"},
    )
    monkeypatch.setenv("TELEMETRY_INGESTION_MODE", "queued")

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "queue-heartbeat-unit",
            "temperatures": [{"temperature_celsius": 19.5, "sensor_channel": "A"}],
        },
    )

    assert response.status_code == 202
    device = client.get(f"/api/v1/buoys/{buoy_id}/devices").json()[0]
    assert device["last_seen_at"] is not None


def test_queued_telemetry_records_buoy_heartbeat_without_physical_device(monkeypatch) -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Queue buoy heartbeat"}
    ).json()["id"]
    monkeypatch.setenv("TELEMETRY_INGESTION_MODE", "queued")

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"temperatures": [{"temperature_celsius": 19.5}]},
    )

    assert response.status_code == 202
    with SessionLocal() as db:
        buoy = db.get(BuoyEntity, buoy_id)
        assert buoy is not None
        assert buoy.last_seen_at is not None
        last_seen_at = buoy.last_seen_at.replace(tzinfo=timezone.utc)
        assert last_seen_at >= datetime.now(timezone.utc) - timedelta(minutes=1)


def test_failed_job_status_redacts_internal_error_text() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Failed job status buoy"}
    ).json()["id"]
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        jobs = TelemetryIngestionJobRepository(db)
        job = jobs.enqueue(buoy_id, {"temperatures": []}, now)
        claim = jobs.claim_next(now, lease_seconds=60)
        assert claim is not None
        jobs.fail(
            job.job_id,
            claim.attempts,
            "database error with private-value",
            now,
            max_attempts=1,
            retry_delay_seconds=0,
        )

    response = client.get(f"/api/v1/telemetry/jobs/{job.job_id}")

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["error"] == "processing_failed"
    assert "private-value" not in response.text


def test_fleet_summary_schema_covers_every_telemetry_family_and_channel() -> None:
    summary_fields = BuoySummary.model_fields

    for family in TELEMETRY_FAMILIES:
        assert f"latest_{family}" in summary_fields
        assert f"latest_{family}_a" in summary_fields
        assert f"latest_{family}_b" in summary_fields


def test_buoy_summary_keeps_latest_sensor_channels() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Summary telemetry buoy"}
    ).json()["id"]
    for channel, temperature in (("A", 18.5), ("B", 19.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={"temperature_celsius": temperature, "sensor_channel": channel},
        )
        assert response.status_code == 201

    response = client.get("/api/v1/buoys")
    assert response.status_code == 200
    summary = next(item for item in response.json() if item["buoy"]["id"] == buoy_id)
    assert summary["latest_temperature_a"]["temperature_celsius"] == 18.5
    assert summary["latest_temperature_b"]["temperature_celsius"] == 19.0
    assert summary["latest_temperature"]["temperature_celsius"] == 18.5

    for channel, depth in (("A", 12.5), ("B", 18.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/acoustic-altimeter",
            json={"depth_meters": depth, "sensor_channel": channel},
        )
        assert response.status_code == 201
    for channel, intensity in (("A", 42.5), ("B", 48.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/underwater-acoustic",
            json={"echo_intensity_db": intensity, "sensor_channel": channel},
        )
        assert response.status_code == 201

    response = client.get("/api/v1/buoys")
    summary = next(item for item in response.json() if item["buoy"]["id"] == buoy_id)
    assert summary["latest_acoustic_altimeter_a"]["depth_meters"] == 12.5
    assert summary["latest_acoustic_altimeter_b"]["depth_meters"] == 18.0
    assert summary["latest_acoustic_altimeter"]["depth_meters"] == 12.5
    assert summary["latest_underwater_acoustic_a"]["echo_intensity_db"] == 42.5
    assert summary["latest_underwater_acoustic_b"]["echo_intensity_db"] == 48.0
    assert summary["latest_underwater_acoustic"]["echo_intensity_db"] == 42.5


def test_buoy_summary_falls_back_to_b_when_a_quality_is_invalid() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Summary fallback buoy"}
    ).json()["id"]
    for channel, quality, temperature in (
        ("A", "invalid", 18.5),
        ("B", "good", 19.0),
    ):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": temperature,
                "sensor_channel": channel,
                "quality": quality,
            },
        )
        assert response.status_code == 201

    response = client.get("/api/v1/buoys")
    summary = next(item for item in response.json() if item["buoy"]["id"] == buoy_id)

    assert summary["latest_temperature"]["temperature_celsius"] == 19.0
    assert summary["latest_temperature"]["sensor_channel"] == "B"
    assert summary["latest_temperature_a"]["quality"] == "invalid"
    assert summary["latest_temperature_b"]["quality"] == "good"


def test_modularized_sensor_routes_remain_registered() -> None:
    openapi_paths = app.openapi()["paths"]

    expected_paths = {
        "/health",
        "/api/v1/buoys/{buoy_id}/battery",
        "/api/v1/buoys/{buoy_id}/battery/history",
        "/api/v1/buoys/{buoy_id}/battery-analysis",
        "/api/v1/buoys/{buoy_id}/battery-health",
        "/api/v1/buoys/{buoy_id}/quality-summary",
        "/api/v1/buoys/{buoy_id}/movement-analysis",
        "/api/v1/buoys/{buoy_id}/wave-analysis",
        "/api/v1/buoys/{buoy_id}/temperature-analysis",
        "/api/v1/buoys/{buoy_id}/temperatures",
        "/api/v1/buoys/{buoy_id}/pressures",
        "/api/v1/buoys/{buoy_id}/salinity",
        "/api/v1/buoys/{buoy_id}/imu",
        "/api/v1/buoys/{buoy_id}/ambient-light",
        "/api/v1/buoys/{buoy_id}/wind",
        "/api/v1/buoys/{buoy_id}/marine-current",
        "/api/v1/buoys/{buoy_id}/underwater-acoustic",
        "/api/v1/buoys/{buoy_id}/acoustic-altimeter",
        "/api/v1/buoys/{buoy_id}/atmospheric-pressure",
        "/api/v1/buoys/{buoy_id}/air-temperature",
        "/api/v1/buoys/{buoy_id}/humidity",
        "/api/v1/buoys/{buoy_id}/rainfall",
        "/api/v1/buoys/{buoy_id}/chlorophyll-a",
        "/api/v1/buoys/{buoy_id}/conductivity",
        "/api/v1/buoys/{buoy_id}/ph",
        "/api/v1/buoys/{buoy_id}/dissolved-oxygen",
        "/api/v1/buoys/{buoy_id}/turbidity",
        "/api/v1/alerts/temperature",
        "/api/v1/alerts/temperature/evaluate",
        "/api/v1/alerts/temperature/stored",
        "/api/v1/alerts/temperature/{alert_id}/resolve",
        "/api/v1/buoys/{buoy_id}/sensor-health",
        "/api/v1/buoys/{buoy_id}/sensor-health/check",
        "/api/v1/buoys/{buoy_id}/sensor-health/history",
        "/api/v1/maintenance/issues",
        "/api/v1/maintenance/notifications",
    }

    assert expected_paths <= openapi_paths.keys()


def test_modularized_routes_are_owned_by_routers() -> None:
    modularized_paths = {
        "/health",
        "/api/v1/buoys/{buoy_id}/temperatures",
        "/api/v1/buoys/{buoy_id}/pressures",
        "/api/v1/buoys/{buoy_id}/salinity",
        "/api/v1/buoys/{buoy_id}/imu",
        "/api/v1/buoys/{buoy_id}/ambient-light",
        "/api/v1/buoys/{buoy_id}/wind",
        "/api/v1/buoys/{buoy_id}/marine-current",
        "/api/v1/buoys/{buoy_id}/sensor-health/history",
        "/api/v1/buoys/{buoy_id}/pressure-analysis",
        "/api/v1/buoys/{buoy_id}/telemetry",
        "/api/v1/locations/export",
        "/api/v1/maintenance/issues",
        "/api/v1/maintenance/notifications",
    }
    route_modules = {
        route.path: route.endpoint.__module__
        for router in (
            alerts_router,
            acoustic_router,
            ambient_light_router,
            analytics_router,
            battery_router,
            buoys_router,
            devices_router,
            flow_router,
            ingestion_router,
            maintenance_router,
            marine_water_router,
            motion_router,
            quality_router,
            sensor_health_router,
            system_router,
            water_quality_router,
            weather_router,
        )
        for route in router.routes
    }

    assert all(module.startswith("app.adapters.http.routers.") for module in route_modules.values())
    assert route_modules["/api/v1/locations/export"] == (
        "app.adapters.http.routers.buoys"
    )
    assert all(
        route_modules[path].startswith("app.adapters.http.routers.") for path in modularized_paths
    )
    assert route_modules["/api/v1/buoys/{buoy_id}/ambient-light"] == (
        "app.adapters.http.routers.ambient_light"
    )
    assert route_modules["/api/v1/buoys/{buoy_id}/wind"] == (
        "app.adapters.http.routers.flow"
    )
    assert route_modules["/api/v1/buoys/{buoy_id}/marine-current"] == (
        "app.adapters.http.routers.flow"
    )
    for path in (
        "/api/v1/buoys/{buoy_id}/temperatures",
        "/api/v1/buoys/{buoy_id}/pressures",
        "/api/v1/buoys/{buoy_id}/salinity",
    ):
        assert route_modules[path] == "app.adapters.http.routers.marine_water"
    assert route_modules["/api/v1/buoys/{buoy_id}/imu"] == (
        "app.adapters.http.routers.motion"
    )
    assert route_modules["/api/v1/buoys/{buoy_id}/turbidity"] == (
        "app.adapters.http.routers.water_quality"
    )
    assert route_modules["/api/v1/buoys/{buoy_id}/dissolved-oxygen"] == (
        "app.adapters.http.routers.water_quality"
    )
    for path in (
        "/api/v1/buoys/{buoy_id}/rainfall",
        "/api/v1/buoys/{buoy_id}/humidity",
        "/api/v1/buoys/{buoy_id}/air-temperature",
        "/api/v1/buoys/{buoy_id}/atmospheric-pressure",
    ):
        assert route_modules[path] == "app.adapters.http.routers.weather"
    for path in (
        "/api/v1/buoys/{buoy_id}/acoustic-altimeter",
        "/api/v1/buoys/{buoy_id}/underwater-acoustic",
    ):
        assert route_modules[path] == "app.adapters.http.routers.acoustic"
    for path in (
        "/api/v1/buoys/{buoy_id}/ph",
        "/api/v1/buoys/{buoy_id}/conductivity",
        "/api/v1/buoys/{buoy_id}/chlorophyll-a",
    ):
        assert route_modules[path] == "app.adapters.http.routers.water_quality"


def test_current_telemetry_contracts_preserve_device_provenance() -> None:
    for field_name, field in TelemetryBatchCreate.model_fields.items():
        if field_name in {
            "device_id",
            "device_runtime",
            "device_communications",
        }:
            continue
        reading_types = [
            candidate
            for candidate in get_args(field.annotation)
            if hasattr(candidate, "model_fields")
        ]
        if not reading_types:
            reading_types = [field.annotation]

        for reading_type in reading_types:
            assert "device_id" in reading_type.model_fields, (
                f"Telemetry family {field_name} must preserve device provenance"
            )


def test_http_requests_are_logged(caplog) -> None:
    with caplog.at_level(logging.INFO, logger="tidewatch.api"):
        response = client.get("/health")

    assert response.status_code == 200
    assert "http_request method=GET path=/health status_code=200" in caplog.text


def test_http_request_metrics_are_exposed() -> None:
    client.get("/health")

    metrics = client.get("/metrics")

    assert metrics.status_code == 200
    assert "tidewatch_http_requests_total" in metrics.text
    assert 'method="GET",status_code="200"' in metrics.text
    assert "tidewatch_http_request_duration_seconds" in metrics.text


def test_create_buoy_and_record_temperature() -> None:
    buoy = client.post(
        "/api/v1/buoys",
        json={
            "name": "Mediterranean Sentinel",
            "latitude": 36.7,
            "longitude": 3.1,
        },
    )
    buoy_id = buoy.json()["id"]

    reading = client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={"temperature_celsius": 19.7},
    )

    assert buoy.status_code == 201
    assert buoy.json()["id"].startswith("TW-")
    assert buoy.json()["latitude"] == 36.7
    assert buoy.json()["longitude"] == 3.1
    assert buoy.json()["status"] == "active"
    assert reading.status_code == 201
    assert reading.json()["buoy_id"] == buoy_id
    assert reading.json()["temperature_celsius"] == 19.7
    assert reading.json()["quality"] == "good"


def test_buoy_operational_status_can_be_updated_and_unknown_buoy_returns_404() -> None:
    buoy = client.post("/api/v1/buoys", json={"name": "Status Buoy"}).json()

    updated = client.patch(
        f"/api/v1/buoys/{buoy['id']}/status",
        json={"status": "maintenance"},
    )
    missing = client.patch(
        "/api/v1/buoys/unknown/status",
        json={"status": "inactive"},
    )

    assert updated.status_code == 200
    assert updated.json()["id"] == buoy["id"]
    assert updated.json()["status"] == "maintenance"
    assert missing.status_code == 404


def test_buoy_can_register_two_physical_devices() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Redundant Device Buoy"}).json()["id"]

    device_a = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "buoy-unit-a", "sensor_channel": "A", "firmware_version": "3.0.0"},
    )
    device_b = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "buoy-unit-b", "sensor_channel": "B"},
    )

    assert device_a.status_code == 201
    assert device_a.json()["buoy_id"] == buoy_id
    assert device_a.json()["status"] == "active"
    assert device_b.status_code == 201
    assert [device["sensor_channel"] for device in client.get(f"/api/v1/buoys/{buoy_id}/devices").json()] == ["A", "B"]

    duplicate_channel = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "buoy-unit-a2", "sensor_channel": "A"},
    )
    assert duplicate_channel.status_code == 409

    status_update = client.patch(
        f"/api/v1/buoys/{buoy_id}/devices/buoy-unit-b/status",
        json={"status": "maintenance"},
    )
    assert status_update.status_code == 200
    assert status_update.json()["status"] == "maintenance"


def test_batch_telemetry_ingestion_accepts_all_sensor_families() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Batch Buoy"}).json()["id"]
    device_id = "batch-device-a"
    registered_device = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": device_id, "sensor_channel": "A"},
    )
    assert registered_device.status_code == 201

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": device_id,
            "temperatures": [{
                "temperature_celsius": 19.8,
                "sensor_channel": "A",
                "sensor_id": "temp-a-01",
                "firmware_version": "2.4.1",
            }],
            "pressures": [{
                "pressure_kpa": 101.4,
                "sensor_channel": "A",
                "sensor_id": "pressure-a-01",
                "firmware_version": "2.4.1",
            }],
            "salinity": [{
                "salinity_psu": 35.1,
                "sensor_id": "salinity-a-01",
                "firmware_version": "2.4.1",
            }],
            "imu": [{
                "acceleration_x_mps2": 0.12,
                "acceleration_y_mps2": -0.08,
                "acceleration_z_mps2": 9.79,
                "angular_velocity_x_dps": 0.4,
                "angular_velocity_y_dps": -0.2,
                "angular_velocity_z_dps": 0.1,
                "sensor_channel": "A",
                "sensor_id": "imu-a-01",
                "firmware_version": "2.4.1",
            }],
            "ambient_light": [{"illuminance_lux": 100}],
            "wind": [{"wind_speed_mps": 3, "wind_direction_degrees": 90}],
            "marine_current": [{"current_speed_mps": 0.5, "current_direction_degrees": 90}],
            "turbidity": [{"turbidity_ntu": 1}],
            "dissolved_oxygen": [{"dissolved_oxygen_mg_l": 7}],
            "ph": [{"ph": 8.1}],
            "conductivity": [{"conductivity_us_cm": 500}],
            "chlorophyll_a": [{"chlorophyll_a_ug_l": 0.5}],
            "rainfall": [{"rainfall_mm_h": 0}],
            "humidity": [{"humidity_percent": 50}],
            "air_temperature": [{"air_temperature_celsius": 20}],
            "atmospheric_pressure": [{"atmospheric_pressure_kpa": 101.3}],
            "acoustic_altimeter": [{"depth_meters": 5}],
            "underwater_acoustic": [{"echo_intensity_db": -42}],
            "battery": {"battery_percent": 87.5},
            "location": {"latitude": 36.9, "longitude": 2.7},
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "buoy_id": buoy_id,
        "accepted_readings": 19,
        "accepted_by_family": {
            "temperature": 1,
            "pressure": 1,
            "salinity": 1,
            "imu": 1,
            "ambient_light": 1,
            "wind": 1,
            "marine_current": 1,
            "turbidity": 1,
            "dissolved_oxygen": 1,
            "ph": 1,
            "conductivity": 1,
            "chlorophyll_a": 1,
            "rainfall": 1,
            "humidity": 1,
            "air_temperature": 1,
            "atmospheric_pressure": 1,
            "acoustic_altimeter": 1,
            "underwater_acoustic": 1,
            "battery": 1,
        },
    }
    summary = client.get("/api/v1/buoys").json()[0]
    assert summary["latest_temperature"]["temperature_celsius"] == 19.8
    assert summary["latest_imu"]["acceleration_z_mps2"] == 9.79
    assert summary["latest_ambient_light"]["illuminance_lux"] == 100
    assert summary["latest_wind"]["wind_speed_mps"] == 3
    assert summary["latest_marine_current"]["current_speed_mps"] == 0.5
    assert summary["latest_turbidity"]["turbidity_ntu"] == 1
    assert summary["latest_dissolved_oxygen"]["dissolved_oxygen_mg_l"] == 7
    assert summary["latest_ph"]["ph"] == 8.1
    assert summary["latest_conductivity"]["conductivity_us_cm"] == 500
    assert summary["latest_chlorophyll_a"]["chlorophyll_a_ug_l"] == 0.5
    assert summary["latest_rainfall"]["rainfall_mm_h"] == 0
    assert summary["latest_humidity"]["humidity_percent"] == 50
    assert summary["latest_air_temperature"]["air_temperature_celsius"] == 20
    assert summary["latest_atmospheric_pressure"]["atmospheric_pressure_kpa"] == 101.3
    assert summary["latest_acoustic_altimeter"]["depth_meters"] == 5
    assert summary["latest_underwater_acoustic"]["echo_intensity_db"] == -42
    family_paths = (
        "temperatures",
        "pressures",
        "salinity",
        "imu",
        "ambient-light",
        "wind",
        "marine-current",
        "turbidity",
        "dissolved-oxygen",
        "ph",
        "conductivity",
        "chlorophyll-a",
        "rainfall",
        "humidity",
        "air-temperature",
        "atmospheric-pressure",
        "acoustic-altimeter",
        "underwater-acoustic",
    )
    for family_path in family_paths:
        readings = client.get(
            f"/api/v1/buoys/{buoy_id}/{family_path}"
        ).json()
        assert readings[0]["device_id"] == device_id, family_path
    metrics = client.get("/metrics")
    assert "tidewatch_imu_readings_total" in metrics.text
    assert 'tidewatch_current_imu_acceleration_mps2{axis="z"' in metrics.text
    assert summary["latest_temperature_a"]["temperature_celsius"] == 19.8
    assert summary["latest_temperature_b"] is None
    assert summary["latest_pressure"]["pressure_kpa"] == 101.4
    assert summary["latest_pressure_a"]["pressure_kpa"] == 101.4
    assert summary["latest_pressure_b"] is None
    assert summary["latest_salinity"]["salinity_psu"] == 35.1
    assert summary["latest_salinity_a"]["salinity_psu"] == 35.1
    assert summary["latest_salinity_b"] is None
    assert summary["latest_battery"]["battery_percent"] == 87.5
    assert summary["buoy"]["latitude"] == 36.9
    assert summary["buoy"]["longitude"] == 2.7
    temperature = client.get(f"/api/v1/buoys/{buoy_id}/temperatures").json()[0]
    assert temperature["sensor_id"] == "temp-a-01"
    assert temperature["firmware_version"] == "2.4.1"
    pressure = client.get(f"/api/v1/buoys/{buoy_id}/pressures").json()[0]
    assert pressure["sensor_id"] == "pressure-a-01"
    salinity = client.get(f"/api/v1/buoys/{buoy_id}/salinity").json()[0]
    assert salinity["sensor_id"] == "salinity-a-01"
    locations = client.get(f"/api/v1/buoys/{buoy_id}/locations")
    assert locations.status_code == 200
    assert locations.json()[0]["latitude"] == 36.9
    assert locations.json()[0]["longitude"] == 2.7


def test_physical_device_b_can_ingest_all_sensor_families() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Batch Buoy B"}).json()["id"]
    device_id = "batch-device-b"
    registered_device = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": device_id, "sensor_channel": "B"},
    )
    assert registered_device.status_code == 201

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": device_id,
            "temperatures": [{"temperature_celsius": 18.5, "sensor_channel": "B"}],
            "pressures": [{"pressure_kpa": 101.3, "sensor_channel": "B"}],
            "salinity": [{"salinity_psu": 35, "sensor_channel": "B"}],
            "imu": [{
                "acceleration_x_mps2": 0,
                "acceleration_y_mps2": 0,
                "acceleration_z_mps2": 9.8,
                "angular_velocity_x_dps": 0,
                "angular_velocity_y_dps": 0,
                "angular_velocity_z_dps": 0,
                "sensor_channel": "B",
            }],
            "ambient_light": [{"illuminance_lux": 100, "sensor_channel": "B"}],
            "wind": [{"wind_speed_mps": 3, "wind_direction_degrees": 90, "sensor_channel": "B"}],
            "marine_current": [{
                "current_speed_mps": 0.5,
                "current_direction_degrees": 90,
                "sensor_channel": "B",
            }],
            "turbidity": [{"turbidity_ntu": 1, "sensor_channel": "B"}],
            "dissolved_oxygen": [{"dissolved_oxygen_mg_l": 7, "sensor_channel": "B"}],
            "ph": [{"ph": 8.1, "sensor_channel": "B"}],
            "conductivity": [{"conductivity_us_cm": 500, "sensor_channel": "B"}],
            "chlorophyll_a": [{"chlorophyll_a_ug_l": 0.5, "sensor_channel": "B"}],
            "rainfall": [{"rainfall_mm_h": 0, "sensor_channel": "B"}],
            "humidity": [{"humidity_percent": 50, "sensor_channel": "B"}],
            "air_temperature": [{"air_temperature_celsius": 20, "sensor_channel": "B"}],
            "atmospheric_pressure": [{"atmospheric_pressure_kpa": 101.3, "sensor_channel": "B"}],
            "acoustic_altimeter": [{"depth_meters": 5, "sensor_channel": "B"}],
            "underwater_acoustic": [{"echo_intensity_db": -42, "sensor_channel": "B"}],
        },
    )

    assert response.status_code == 200
    assert response.json()["accepted_readings"] == 18
    family_paths = (
        "temperatures",
        "pressures",
        "salinity",
        "imu",
        "ambient-light",
        "wind",
        "marine-current",
        "turbidity",
        "dissolved-oxygen",
        "ph",
        "conductivity",
        "chlorophyll-a",
        "rainfall",
        "humidity",
        "air-temperature",
        "atmospheric-pressure",
        "acoustic-altimeter",
        "underwater-acoustic",
    )
    for family_path in family_paths:
        readings = client.get(
            f"/api/v1/buoys/{buoy_id}/{family_path}?sensor_channel=B"
        ).json()
        assert len(readings) == 1, family_path
        assert readings[0]["device_id"] == device_id, family_path


def test_batch_telemetry_accepts_redundant_batteries() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Dual Battery Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "battery": [
                {"battery_percent": 92, "device_id": "A"},
                {"battery_percent": 88, "device_id": "B"},
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["accepted_readings"] == 2
    assert response.json()["accepted_by_family"]["battery"] == 2
    assert client.get(f"/api/v1/buoys/{buoy_id}/battery?device_id=A").json()["battery_percent"] == 92
    assert client.get(f"/api/v1/buoys/{buoy_id}/battery?device_id=B").json()["battery_percent"] == 88
    summary = client.get("/api/v1/buoys").json()[0]
    assert summary["latest_battery_a"]["battery_percent"] == 92
    assert summary["latest_battery_b"]["battery_percent"] == 88


def test_batch_telemetry_publishes_device_clock_offset() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Clock Offset Buoy"}).json()["id"]
    device_id = "clock-device-a"
    registered = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": device_id, "sensor_channel": "A"},
    )
    assert registered.status_code == 201

    measured_at = datetime.now(timezone.utc) + timedelta(minutes=3)
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": device_id,
            "temperatures": [
                {
                    "temperature_celsius": 18.5,
                    "sensor_channel": "A",
                    "measured_at": measured_at.isoformat(),
                }
            ],
        },
    )

    assert response.status_code == 200
    samples = [
        line
        for line in client.get("/metrics").text.splitlines()
        if line.startswith("tidewatch_device_clock_offset_seconds{")
        and f'device_id="{device_id}"' in line
    ]
    assert len(samples) == 1
    assert float(samples[0].rsplit(" ", 1)[-1]) > 175


def test_synchronous_telemetry_rejects_any_channel_mismatch_before_persisting() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Channel Guard Buoy"}
    ).json()["id"]
    device_id = "channel-guard-device-a"
    registered = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": device_id, "sensor_channel": "A"},
    )
    assert registered.status_code == 201

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": device_id,
            "temperatures": [{"temperature_celsius": 18.5}],
            "pressures": [{"pressure_kpa": 101.3}],
            "salinity": [{"salinity_psu": 35}],
            "imu": [{
                "acceleration_x_mps2": 0,
                "acceleration_y_mps2": 0,
                "acceleration_z_mps2": 9.8,
                "angular_velocity_x_dps": 0,
                "angular_velocity_y_dps": 0,
                "angular_velocity_z_dps": 0,
            }],
            "ambient_light": [{"illuminance_lux": 100}],
            "wind": [{"wind_speed_mps": 3, "wind_direction_degrees": 90}],
            "marine_current": [{"current_speed_mps": 0.5, "current_direction_degrees": 90}],
            "turbidity": [{"turbidity_ntu": 1}],
            "dissolved_oxygen": [{"dissolved_oxygen_mg_l": 7}],
            "ph": [{"ph": 8.1}],
            "conductivity": [{"conductivity_us_cm": 500}],
            "chlorophyll_a": [{"chlorophyll_a_ug_l": 0.5}],
            "rainfall": [{"rainfall_mm_h": 0}],
            "humidity": [{"humidity_percent": 50}],
            "air_temperature": [{"air_temperature_celsius": 20}],
            "atmospheric_pressure": [{"atmospheric_pressure_kpa": 101.3}],
            "acoustic_altimeter": [{"depth_meters": 5}],
            "underwater_acoustic": [{
                "echo_intensity_db": -42,
                "sensor_channel": "B",
            }],
        },
    )

    assert response.status_code == 422
    family_paths = (
        "temperatures",
        "pressures",
        "salinity",
        "imu",
        "ambient-light",
        "wind",
        "marine-current",
        "turbidity",
        "dissolved-oxygen",
        "ph",
        "conductivity",
        "chlorophyll-a",
        "rainfall",
        "humidity",
        "air-temperature",
        "atmospheric-pressure",
        "acoustic-altimeter",
        "underwater-acoustic",
    )
    for family_path in family_paths:
        readings = client.get(
            f"/api/v1/buoys/{buoy_id}/{family_path}"
        ).json()
        assert readings == [], family_path


def test_batch_telemetry_publishes_per_device_runtime_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Runtime Metrics Buoy"}).json()["id"]
    device_id = "runtime-device-a"
    registered = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": device_id, "sensor_channel": "A"},
    )
    assert registered.status_code == 201

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": device_id,
            "device_runtime": {
                "cpu_usage_percent": 73.5,
                "memory_usage_percent": 81.25,
            },
            "temperatures": [
                {"temperature_celsius": 18.5, "sensor_channel": "A"}
            ],
        },
    )
    assert response.status_code == 200
    assert response.json()["accepted_readings"] == 1

    metrics = client.get("/metrics").text.splitlines()
    for metric_name, expected in (
        ("tidewatch_device_cpu_usage_percent", 73.5),
        ("tidewatch_device_memory_usage_percent", 81.25),
    ):
        sample = next(
            line
            for line in metrics
            if line.startswith(f"{metric_name}{{")
            and f'device_id="{device_id}"' in line
        )
        assert float(sample.rsplit(" ", 1)[-1]) == expected


@pytest.mark.parametrize(
    ("field", "report"),
    (
        (
            "device_runtime",
            {"cpu_usage_percent": 73.5, "memory_usage_percent": 81.25},
        ),
        ("device_communications", {"packet_loss_percent": 7.5}),
    ),
)
def test_device_health_only_batch_is_accepted(field: str, report: dict) -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": f"Health Only {field} Buoy"}
    ).json()["id"]
    device_id = f"health-only-{field}"
    registered = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": device_id, "sensor_channel": "A"},
    )
    assert registered.status_code == 201

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": device_id, field: report},
    )

    assert response.status_code == 200
    assert response.json()["accepted_readings"] == 0


def test_batch_telemetry_rejects_out_of_range_device_runtime_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Invalid Runtime Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "runtime-device-a",
            "device_runtime": {
                "cpu_usage_percent": 101,
                "memory_usage_percent": 30,
            },
            "temperatures": [
                {"temperature_celsius": 18.5, "sensor_channel": "A"}
            ],
        },
    )
    assert response.status_code == 422


def test_batch_telemetry_publishes_device_communication_metrics() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Communication Metrics Buoy"}
    ).json()["id"]
    device_id = "communication-device-a"
    registered = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": device_id, "sensor_channel": "A"},
    )
    assert registered.status_code == 201

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": device_id,
            "temperatures": [
                {"temperature_celsius": 18.5, "sensor_channel": "A"}
            ],
            "device_communications": {
                "packet_loss_percent": 7.5,
                "round_trip_latency_ms": 2450,
                "signal_strength_dbm": -83.5,
                "signal_to_noise_ratio_db": 12.25,
            },
        },
    )
    assert response.status_code == 200

    metrics = client.get("/metrics").text.splitlines()
    for metric_name, expected in (
        ("tidewatch_device_packet_loss_percent", 7.5),
        ("tidewatch_device_round_trip_latency_ms", 2450),
        ("tidewatch_device_signal_strength_dbm", -83.5),
        ("tidewatch_device_signal_to_noise_ratio_db", 12.25),
    ):
        sample = next(
            line
            for line in metrics
            if line.startswith(f"{metric_name}{{")
            and f'device_id="{device_id}"' in line
        )
        assert float(sample.rsplit(" ", 1)[-1]) == expected


def test_batch_telemetry_rejects_empty_device_communication_report() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Empty Communication Report Buoy"}
    ).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "communication-device-a",
            "temperatures": [
                {"temperature_celsius": 18.5, "sensor_channel": "A"}
            ],
            "device_communications": {},
        },
    )
    assert response.status_code == 422


def test_batch_telemetry_rejects_out_of_range_radio_signal_measurements() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Invalid Radio Signal Buoy"}
    ).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "radio-device-a",
            "temperatures": [
                {"temperature_celsius": 18.5, "sensor_channel": "A"}
            ],
            "device_communications": {"signal_strength_dbm": 1},
        },
    )
    assert response.status_code == 422


def test_batch_telemetry_rejects_duplicate_battery_devices() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Duplicate Battery Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "battery": [
                {"battery_percent": 92, "device_id": "A"},
                {"battery_percent": 91, "device_id": "A"},
            ]
        },
    )

    assert response.status_code == 422


def test_batch_telemetry_rejects_duplicate_sensor_channels() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Duplicate Sensor Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "temperatures": [
                {"temperature_celsius": 20, "sensor_channel": "A"},
                {"temperature_celsius": 20.1, "sensor_channel": "A"},
            ]
        },
    )

    assert response.status_code == 422


def test_empty_telemetry_batch_is_rejected() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Empty Batch Buoy"}).json()["id"]

    response = client.post(f"/api/v1/buoys/{buoy_id}/telemetry", json={})

    assert response.status_code == 422


def test_temperature_updates_buoy_last_seen_and_status_can_change() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Operational Buoy"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={"temperature_celsius": 20},
    )

    updated = client.patch(
        f"/api/v1/buoys/{buoy_id}/status",
        json={"status": "maintenance"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "maintenance"
    assert updated.json()["last_seen_at"] is not None


def test_buoy_location_can_be_updated() -> None:
    buoy_id = client.post(
        "/api/v1/buoys",
        json={"name": "Moving Buoy", "latitude": 36.7, "longitude": 3.1},
    ).json()["id"]

    updated = client.patch(
        f"/api/v1/buoys/{buoy_id}/location",
        json={"latitude": 37.2, "longitude": 2.8},
    )

    assert updated.status_code == 200
    assert updated.json()["latitude"] == 37.2
    assert updated.json()["longitude"] == 2.8
    locations = client.get(f"/api/v1/buoys/{buoy_id}/locations")
    assert locations.status_code == 200
    assert locations.json()[0]["latitude"] == 37.2


def test_buoy_location_rejects_invalid_coordinates() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Coordinate Buoy"}).json()["id"]

    response = client.patch(
        f"/api/v1/buoys/{buoy_id}/location",
        json={"latitude": 95, "longitude": 2},
    )

    assert response.status_code == 422


def test_gnss_metadata_is_persisted_with_location() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "GNSS Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "location": {
                "latitude": 36.7,
                "longitude": 3.1,
                "altitude_meters": 2.4,
                "speed_mps": 0.8,
                "velocity_east_mps": 0.6,
                "velocity_north_mps": -0.3,
                "velocity_up_mps": 0.12,
                "hdop": 0.9,
                "satellites": 14,
            }
        },
    )

    assert response.status_code == 200
    location = client.get(f"/api/v1/buoys/{buoy_id}/locations").json()[0]
    assert location["altitude_meters"] == 2.4
    assert location["speed_mps"] == 0.8
    assert location["velocity_east_mps"] == 0.6
    assert location["velocity_north_mps"] == -0.3
    assert location["velocity_up_mps"] == 0.12
    assert location["hdop"] == 0.9
    assert location["satellites"] == 14
    metrics = client.get("/metrics")
    assert "tidewatch_current_gnss_altitude_meters" in metrics.text
    assert "tidewatch_current_gnss_speed_mps" in metrics.text
    assert "tidewatch_current_gnss_velocity_east_mps" in metrics.text
    assert "tidewatch_current_gnss_velocity_north_mps" in metrics.text
    assert "tidewatch_current_gnss_velocity_up_mps" in metrics.text
    assert "tidewatch_current_gnss_hdop" in metrics.text
    assert "tidewatch_current_gnss_satellites" in metrics.text
    buoy_export = client.get(f"/api/v1/buoys/{buoy_id}/locations/export")
    fleet_export = client.get("/api/v1/locations/export")
    assert buoy_export.status_code == 200
    assert fleet_export.status_code == 200
    for export in (buoy_export, fleet_export):
        rows = list(DictReader(StringIO(export.text)))
        assert rows[0]["velocity_east_mps"] == "0.6"
        assert rows[0]["velocity_north_mps"] == "-0.3"
        assert rows[0]["velocity_up_mps"] == "0.12"
        assert rows[0]["altitude_meters"] == "2.4"
        assert rows[0]["satellites"] == "14"


def test_movement_analysis_estimates_distance_and_speed() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Drifting Buoy", "latitude": 0, "longitude": 0}
    ).json()["id"]
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    for index, longitude in enumerate((0, 0.01, 0.02)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/telemetry",
            json={
                "temperatures": [{"temperature_celsius": 20}],
                "location": {
                    "latitude": 0,
                    "longitude": longitude,
                    "measured_at": (start + timedelta(minutes=30 * index)).isoformat(),
                },
            },
        )
        assert response.status_code == 200

    analysis = client.get(f"/api/v1/buoys/{buoy_id}/movement-analysis")

    assert analysis.status_code == 200
    assert analysis.json()["sample_count"] == 3
    assert 2200 < analysis.json()["distance_travelled_m"] < 2250
    assert analysis.json()["displacement_m"] == analysis.json()["distance_travelled_m"]
    assert 0.6 < analysis.json()["average_speed_mps"] < 0.7
    assert analysis.json()["confidence"] == "experimental"
    metrics = client.get("/metrics")
    assert "tidewatch_buoy_movement_speed_mps" in metrics.text
    assert f'buoy_id="{buoy_id}"' in metrics.text
    filtered_locations = client.get(
        f"/api/v1/buoys/{buoy_id}/locations",
        params={
            "since": (start + timedelta(minutes=30)).isoformat(),
            "until": (start + timedelta(minutes=60)).isoformat(),
        },
    )
    assert filtered_locations.status_code == 200
    assert [item["longitude"] for item in filtered_locations.json()] == [0.02, 0.01]
    export = client.get(
        f"/api/v1/buoys/{buoy_id}/locations/export",
        params={"limit": 2},
    )
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("text/csv")
    assert export.headers["content-disposition"] == (
        f'attachment; filename="{buoy_id}-locations.csv"'
    )
    assert export.text.splitlines()[0] == (
        "buoy_id,latitude,longitude,measured_at,altitude_meters,speed_mps,"
        "velocity_east_mps,velocity_north_mps,velocity_up_mps,hdop,satellites,device_id"
    )
    assert len(export.text.splitlines()) == 3
    fleet_export = client.get("/api/v1/locations/export?limit=2")
    assert fleet_export.status_code == 200
    assert fleet_export.headers["content-disposition"] == (
        'attachment; filename="tidewatch-locations.csv"'
    )
    assert len(fleet_export.text.splitlines()) == 3
    invalid_fleet_export = client.get(
        "/api/v1/locations/export",
        params={
            "since": (start + timedelta(hours=1)).isoformat(),
            "until": start.isoformat(),
        },
    )
    assert invalid_fleet_export.status_code == 422
    invalid_window = client.get(
        f"/api/v1/buoys/{buoy_id}/locations",
        params={
            "since": (start + timedelta(hours=1)).isoformat(),
            "until": start.isoformat(),
        },
    )
    assert invalid_window.status_code == 422
    invalid_export_window = client.get(
        f"/api/v1/buoys/{buoy_id}/locations/export",
        params={
            "since": (start + timedelta(hours=1)).isoformat(),
            "until": start.isoformat(),
        },
    )
    assert invalid_export_window.status_code == 422


def test_movement_analysis_returns_not_found_for_unknown_buoy() -> None:
    response = client.get("/api/v1/buoys/unknown-buoy/movement-analysis")

    assert response.status_code == 404
    assert response.json()["detail"] == "Buoy not found"


def test_maintenance_issues_detect_buoy_drift() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Drift Alert Buoy", "latitude": 0, "longitude": 0}
    ).json()["id"]
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    for index, longitude in enumerate((0, 0.01, 0.02)):
        client.post(
            f"/api/v1/buoys/{buoy_id}/telemetry",
            json={
                "temperatures": [{"temperature_celsius": 20}],
                "location": {
                    "latitude": 0,
                    "longitude": longitude,
                    "measured_at": (start + timedelta(minutes=30 * index)).isoformat(),
                },
            },
        )

    issues = client.get("/api/v1/maintenance/issues?drift_speed_mps=0.5")

    assert issues.status_code == 200
    drift_issue = next(issue for issue in issues.json() if issue["issue_type"] == "drift_detected")
    assert drift_issue["buoy_id"] == buoy_id
    assert drift_issue["severity"] == "warning"


def test_stale_buoy_is_reported_for_maintenance() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Silent Buoy"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={
            "temperature_celsius": 20,
            "measured_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
        },
    )

    stale = client.get("/api/v1/buoys/stale?max_age_minutes=30")

    assert stale.status_code == 200
    assert len(stale.json()) == 1
    assert stale.json()[0]["buoy_id"] == buoy_id
    assert stale.json()[0]["is_stale"] is True


def test_temperature_must_be_in_valid_range() -> None:
    buoy = client.post("/api/v1/buoys", json={"name": "Test Buoy"}).json()

    response = client.post(
        f"/api/v1/buoys/{buoy['id']}/temperatures",
        json={"temperature_celsius": 80},
    )

    assert response.status_code == 422


def test_unknown_buoy_returns_not_found() -> None:
    response = client.post(
        "/api/v1/buoys/UNKNOWN/temperatures",
        json={"temperature_celsius": 20},
    )

    assert response.status_code == 404


def test_pressure_reading_is_recorded_and_returned_in_buoy_summary() -> None:
    buoy = client.post("/api/v1/buoys", json={"name": "Pressure Buoy"}).json()
    response = client.post(
        f"/api/v1/buoys/{buoy['id']}/pressures",
        json={"pressure_kpa": 101.325},
    )

    assert response.status_code == 201
    assert response.json()["buoy_id"] == buoy["id"]
    assert response.json()["pressure_kpa"] == 101.325

    summary = client.get("/api/v1/buoys")
    assert summary.status_code == 200
    assert summary.json()[0]["latest_pressure"]["pressure_kpa"] == 101.325


def test_reading_quality_is_persisted() -> None:
    buoy = client.post("/api/v1/buoys", json={"name": "Quality Buoy"}).json()
    response = client.post(
        f"/api/v1/buoys/{buoy['id']}/pressures",
        json={"pressure_kpa": 101.2, "quality": "suspect"},
    )

    assert response.status_code == 201
    assert response.json()["quality"] == "suspect"
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "tidewatch_reading_quality_total" in metrics.text
    assert f'buoy_id="{buoy["id"]}"' in metrics.text
    assert 'quality="suspect"' in metrics.text


def test_reading_quality_is_validated() -> None:
    buoy = client.post("/api/v1/buoys", json={"name": "Invalid Quality Buoy"}).json()
    response = client.post(
        f"/api/v1/buoys/{buoy['id']}/pressures",
        json={"pressure_kpa": 101.2, "quality": "unknown"},
    )

    assert response.status_code == 422


def test_invalid_temperature_is_kept_but_excluded_from_analysis() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Quality Analysis Buoy"}).json()["id"]
    measured_at = datetime.now(timezone.utc)
    for index, temperature in enumerate((20, 20.1, 19.9)):
        client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": temperature,
                "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
            },
        )

    invalid = client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={
            "temperature_celsius": 45,
            "quality": "invalid",
            "measured_at": (measured_at + timedelta(minutes=3)).isoformat(),
        },
    )
    analysis = client.get(f"/api/v1/buoys/{buoy_id}/temperature-analysis")
    readings = client.get(f"/api/v1/buoys/{buoy_id}/temperatures?limit=10")

    assert invalid.status_code == 201
    assert analysis.status_code == 200
    assert analysis.json()["sample_count"] == 3
    assert readings.json()[0]["quality"] == "invalid"


def test_invalid_latest_reading_creates_maintenance_issue() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Invalid Reading Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/pressures",
        json={"pressure_kpa": 101.0, "quality": "invalid"},
    )

    assert response.status_code == 201
    issues = client.get("/api/v1/maintenance/issues")

    assert issues.status_code == 200
    assert any(issue["issue_type"] == "invalid_reading" for issue in issues.json())


def test_suspect_latest_reading_creates_warning_issue() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Suspect Reading Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/salinity",
        json={"salinity_psu": 35.4, "quality": "suspect"},
    )

    assert response.status_code == 201
    issues = client.get("/api/v1/maintenance/issues")

    assert issues.status_code == 200
    assert any(
        issue["issue_type"] == "suspect_reading"
        and issue["severity"] == "warning"
        for issue in issues.json()
    )


def test_quality_summary_counts_all_sensor_readings() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Quality Summary Buoy"}).json()["id"]
    for quality in ("good", "suspect", "invalid"):
        client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={"temperature_celsius": 20, "quality": quality},
        )
    client.post(
        f"/api/v1/buoys/{buoy_id}/pressures",
        json={"pressure_kpa": 101.3},
    )
    readings = [
        ("salinity", {"salinity_psu": 35}),
        ("imu", {
            "acceleration_x_mps2": 0, "acceleration_y_mps2": 0,
            "acceleration_z_mps2": 0, "angular_velocity_x_dps": 0,
            "angular_velocity_y_dps": 0, "angular_velocity_z_dps": 0,
        }),
        ("ambient-light", {"illuminance_lux": 100}),
        ("wind", {"wind_speed_mps": 3, "wind_direction_degrees": 90}),
        ("marine-current", {"current_speed_mps": 0.5, "current_direction_degrees": 90}),
        ("turbidity", {"turbidity_ntu": 1}),
        ("dissolved-oxygen", {"dissolved_oxygen_mg_l": 7}),
        ("ph", {"ph": 8.1, "quality": "suspect"}),
        ("conductivity", {"conductivity_us_cm": 500}),
        ("chlorophyll-a", {"chlorophyll_a_ug_l": 0.5}),
        ("rainfall", {"rainfall_mm_h": 0}),
        ("humidity", {"humidity_percent": 50}),
        ("air-temperature", {"air_temperature_celsius": 20}),
        ("atmospheric-pressure", {"atmospheric_pressure_kpa": 101.3}),
        ("acoustic-altimeter", {"depth_meters": 5}),
        ("underwater-acoustic", {"echo_intensity_db": 20, "quality": "invalid"}),
    ]
    for sensor, payload in readings:
        response = client.post(f"/api/v1/buoys/{buoy_id}/{sensor}", json=payload)
        assert response.status_code == 201, response.text

    summary = client.get(f"/api/v1/buoys/{buoy_id}/quality-summary")

    assert summary.status_code == 200
    assert summary.json() == {
        "buoy_id": buoy_id,
        "total_readings": 20,
        "good_readings": 16,
        "suspect_readings": 2,
        "invalid_readings": 2,
    }


def test_pressure_must_be_in_sensor_range() -> None:
    buoy = client.post("/api/v1/buoys", json={"name": "Pressure Range Buoy"}).json()

    response = client.post(
        f"/api/v1/buoys/{buoy['id']}/pressures",
        json={"pressure_kpa": 200},
    )

    assert response.status_code == 422


def test_pressure_analysis_estimates_wave_height() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Wave Buoy"}).json()["id"]
    measured_at = datetime.now(timezone.utc)

    for index, pressure in enumerate((101.3, 101.8, 100.8)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/pressures",
            json={
                "pressure_kpa": pressure,
                "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
            },
        )
        assert response.status_code == 201

    analysis = client.get(f"/api/v1/buoys/{buoy_id}/pressure-analysis")

    assert analysis.status_code == 200
    assert analysis.json()["sample_count"] == 3
    assert analysis.json()["pressure_range_kpa"] == 1
    assert analysis.json()["estimated_wave_height_m"] == 0.102
    assert analysis.json()["confidence"] == "experimental"
    assert analysis.json()["sea_state"] == "calm"


def test_wave_analysis_combines_gnss_altitude_and_imu_motion() -> None:
    measured_at = datetime.now(timezone.utc)
    imu_readings = [
        type(
            "Imu",
            (),
            {"acceleration_z_mps2": value, "measured_at": measured_at, "quality": "good"},
        )()
        for value in (9.7, 10.2, 9.9)
    ]
    locations = [
        type(
            "Location",
            (),
            {"altitude_meters": value, "measured_at": measured_at, "quality": "good"},
        )()
        for value in (2.0, 2.4, 2.1)
    ]

    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return imu_readings

        def list_locations(self, buoy_id, limit):
            return locations

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-WAVE", 10, 0.1)

    assert analysis.sample_count == 3
    assert analysis.gnss_vertical_range_m == 0.4
    assert analysis.imu_vertical_acceleration_range_mps2 == 0.5
    assert analysis.estimated_wave_height_m == 0.225
    assert analysis.confidence == "experimental"


def test_wave_calibration_factor_from_environment_is_bounded(monkeypatch) -> None:
    monkeypatch.setenv("WAVE_IMU_WAVE_HEIGHT_FACTOR", "25")
    assert configured_wave_imu_factor() == 10.0

    monkeypatch.setenv("WAVE_IMU_WAVE_HEIGHT_FACTOR", "invalid")
    assert configured_wave_imu_factor() == 0.1


def test_wave_calibration_factor_uses_default_for_non_finite_values(monkeypatch) -> None:
    for value in ("nan", "inf", "-inf"):
        monkeypatch.setenv("WAVE_IMU_WAVE_HEIGHT_FACTOR", value)

        assert configured_wave_imu_factor() == 0.1


def test_wave_analysis_reports_partial_gnss_data() -> None:
    measured_at = datetime.now(timezone.utc)
    locations = [
        type(
            "Location",
            (),
            {"altitude_meters": value, "measured_at": measured_at, "quality": "good"},
        )()
        for value in (2.0, 2.4)
    ]

    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return []

        def list_locations(self, buoy_id, limit):
            return locations

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-GNSS-ONLY", 10, 0.1)

    assert analysis.estimated_wave_height_m == 0.4
    assert analysis.confidence == "partial"
    assert analysis.imu_vertical_acceleration_range_mps2 is None


def test_wave_analysis_endpoint_uses_recent_gnss_and_imu_samples() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Wave Fusion Buoy"}).json()["id"]
    measured_at = datetime.now(timezone.utc)
    for index, (altitude, acceleration) in enumerate(((2.0, 9.7), (2.4, 10.2))):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/telemetry",
            json={
                "imu": [{
                    "acceleration_x_mps2": 0,
                    "acceleration_y_mps2": 0,
                    "acceleration_z_mps2": acceleration,
                    "angular_velocity_x_dps": 0,
                    "angular_velocity_y_dps": 0,
                    "angular_velocity_z_dps": 0,
                    "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
                }],
                "location": {
                    "latitude": 36.7,
                    "longitude": 3.1,
                    "altitude_meters": altitude,
                    "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
                },
            },
        )
        assert response.status_code == 200

    analysis = client.get(f"/api/v1/buoys/{buoy_id}/wave-analysis")

    assert analysis.status_code == 200
    assert analysis.json()["estimated_wave_height_m"] == 0.225
    assert analysis.json()["confidence"] == "experimental"
    assert "tidewatch_current_estimated_wave_height_m" in client.get("/metrics").text


def test_wave_analysis_endpoint_exposes_experimental_period() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Wave Period Buoy"}).json()["id"]
    measured_at = datetime.now(timezone.utc)
    for index, altitude in enumerate((-1.0, 1.0, -1.0, 1.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/telemetry",
            json={
                "location": {
                    "latitude": 36.7,
                    "longitude": 3.1,
                    "altitude_meters": altitude,
                    "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
                },
            },
        )
        assert response.status_code == 200

    analysis = client.get(f"/api/v1/buoys/{buoy_id}/wave-analysis")

    assert analysis.status_code == 200
    assert analysis.json()["estimated_period_seconds"] == 120.0
    assert analysis.json()["period_confidence"] == "partial"
    assert "tidewatch_current_estimated_wave_period_seconds" in client.get("/metrics").text


def test_wave_analysis_endpoint_handles_insufficient_samples() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Sparse Wave Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "location": {
                "latitude": 36.7,
                "longitude": 3.1,
                "altitude_meters": 1.0,
            },
        },
    )
    assert response.status_code == 200

    analysis = client.get(f"/api/v1/buoys/{buoy_id}/wave-analysis")

    assert analysis.status_code == 200
    assert analysis.json()["estimated_wave_height_m"] is None
    assert analysis.json()["estimated_period_seconds"] is None
    assert analysis.json()["period_confidence"] == "insufficient_data"
    assert analysis.json()["rejected_gnss_sample_count"] == 0


def test_wave_analysis_reports_gnss_samples_rejected_for_satellite_count() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Weak GNSS Wave Buoy"}).json()["id"]
    measured_at = datetime.now(timezone.utc)
    for index, (altitude, satellites) in enumerate(((0.0, 3), (8.0, 3))):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/telemetry",
            json={
                "location": {
                    "latitude": 36.7,
                    "longitude": 3.1,
                    "altitude_meters": altitude,
                    "satellites": satellites,
                    "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
                },
            },
        )
        assert response.status_code == 200

    analysis = client.get(f"/api/v1/buoys/{buoy_id}/wave-analysis")

    assert analysis.status_code == 200
    assert analysis.json()["rejected_gnss_sample_count"] == 2
    assert analysis.json()["gnss_quality_eligible_sample_count"] == 2
    assert analysis.json()["rejected_gnss_satellite_sample_count"] == 2
    assert analysis.json()["rejected_gnss_hdop_sample_count"] == 0
    assert analysis.json()["estimated_wave_height_m"] is None


def test_wave_analysis_reports_hdop_rejections_and_prometheus_metric(monkeypatch) -> None:
    from app.adapters.prometheus.instruments import (
        wave_analysis_gnss_quality_eligible_samples,
        wave_analysis_rejected_gnss_samples,
    )

    monkeypatch.setenv("WAVE_MAX_GNSS_HDOP", "2")
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "HDOP Filter Wave Buoy"}
    ).json()["id"]
    measured_at = datetime.now(timezone.utc)
    for index, (altitude, hdop) in enumerate(((0.0, 1.0), (1.0, 1.5), (10.0, 8.0))):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/telemetry",
            json={
                "location": {
                    "latitude": 36.7,
                    "longitude": 3.1,
                    "altitude_meters": altitude,
                    "satellites": 8,
                    "hdop": hdop,
                    "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
                },
            },
        )
        assert response.status_code == 200

    analysis = client.get(f"/api/v1/buoys/{buoy_id}/wave-analysis")

    assert analysis.status_code == 200
    assert analysis.json()["rejected_gnss_sample_count"] == 1
    assert analysis.json()["gnss_quality_eligible_sample_count"] == 3
    assert analysis.json()["rejected_gnss_satellite_sample_count"] == 0
    assert analysis.json()["rejected_gnss_hdop_sample_count"] == 1
    metric_value = wave_analysis_rejected_gnss_samples.labels(
        buoy_id=buoy_id, reason="hdop"
    )._value.get()
    eligible_metric_value = wave_analysis_gnss_quality_eligible_samples.labels(
        buoy_id=buoy_id
    )._value.get()
    assert metric_value == 1
    assert eligible_metric_value == 3


def test_wave_period_sensor_disagreement_is_exported_as_metric() -> None:
    from math import pi, sin
    from types import SimpleNamespace

    from app.composition.dependencies import get_wave_analysis_reader
    from app.adapters.prometheus.instruments import (
        wave_analysis_last_run_timestamp_seconds,
        wave_period_sensor_disagreement,
    )

    buoy_id = "TW-WAVE-PERIOD-DISAGREEMENT"
    start = datetime.now(timezone.utc)
    timestamps = range(0, 601, 10)
    state = {"imu_period_seconds": 120}

    class FakeReader:
        def buoy_exists(self, requested_buoy_id):
            return requested_buoy_id == buoy_id

        def list_locations(self, requested_buoy_id, limit):
            return [
                SimpleNamespace(
                    measured_at=start + timedelta(seconds=seconds),
                    altitude_meters=sin(2 * pi * seconds / 60),
                    quality="good",
                )
                for seconds in timestamps
            ]

        def list_imu(self, requested_buoy_id, limit, sensor_channel):
            return [
                SimpleNamespace(
                    measured_at=start + timedelta(seconds=seconds),
                    acceleration_z_mps2=9.81
                    + sin(2 * pi * seconds / state["imu_period_seconds"]),
                    quality="good",
                )
                for seconds in timestamps
            ]

    app.dependency_overrides[get_wave_analysis_reader] = FakeReader
    try:
        analysis = client.get(f"/api/v1/buoys/{buoy_id}/wave-analysis")
        state["imu_period_seconds"] = 60
        consistent_analysis = client.get(f"/api/v1/buoys/{buoy_id}/wave-analysis")
        metric_value = wave_period_sensor_disagreement.labels(buoy_id=buoy_id)._value.get()
        last_run = wave_analysis_last_run_timestamp_seconds.labels(
            buoy_id=buoy_id
        )._value.get()
    finally:
        app.dependency_overrides.pop(get_wave_analysis_reader, None)

    assert analysis.status_code == 200
    assert analysis.json()["period_confidence"] == "sensor_disagreement"
    assert consistent_analysis.json()["period_confidence"] == "experimental"
    assert metric_value == 0
    assert last_run > 0


def test_wave_analysis_returns_not_found_for_unknown_buoy() -> None:
    response = client.get("/api/v1/buoys/unknown/wave-analysis")

    assert response.status_code == 404


def test_salinity_reading_is_recorded_and_validated() -> None:
    buoy = client.post("/api/v1/buoys", json={"name": "Salinity Buoy"}).json()
    response = client.post(
        f"/api/v1/buoys/{buoy['id']}/salinity",
        json={"salinity_psu": 35.2},
    )

    assert response.status_code == 201
    assert response.json()["salinity_psu"] == 35.2
    summary = client.get("/api/v1/buoys").json()[0]
    assert summary["latest_salinity"]["salinity_psu"] == 35.2

    invalid = client.post(
        f"/api/v1/buoys/{buoy['id']}/salinity",
        json={"salinity_psu": 60},
    )
    assert invalid.status_code == 422


def test_sensor_health_compares_redundant_channels() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Redundant Buoy"}).json()["id"]

    for channel, temperature, pressure, salinity in (
        ("A", 20.0, 101.3, 35.2),
        ("B", 20.1, 101.4, 35.25),
    ):
        measured_at = datetime.now(timezone.utc).isoformat()
        client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": temperature,
                "sensor_channel": channel,
                "measured_at": measured_at,
            },
        )
        client.post(
            f"/api/v1/buoys/{buoy_id}/pressures",
            json={
                "pressure_kpa": pressure,
                "sensor_channel": channel,
                "measured_at": measured_at,
            },
        )
        client.post(
            f"/api/v1/buoys/{buoy_id}/salinity",
            json={
                "salinity_psu": salinity,
                "sensor_channel": channel,
                "measured_at": measured_at,
            },
        )

    health = client.get(f"/api/v1/buoys/{buoy_id}/sensor-health")

    assert health.status_code == 200
    assert health.json()["status"] == "consistent"
    assert health.json()["temperature_delta_celsius"] == 0.1
    assert health.json()["pressure_delta_kpa"] == 0.1
    assert health.json()["degraded_sensors"] == []


def test_sensor_health_identifies_degraded_sensor() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Degraded Buoy"}).json()["id"]
    measured_at = datetime.now(timezone.utc).isoformat()
    for channel, temperature in (("A", 20.0), ("B", 21.0)):
        client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": temperature,
                "sensor_channel": channel,
                "measured_at": measured_at,
            },
        )

    health = client.get(f"/api/v1/buoys/{buoy_id}/sensor-health")

    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert health.json()["degraded_sensors"] == ["temperature"]


@pytest.mark.parametrize(
    ("quality_a", "quality_b", "expected_decision"),
    [
        ("good", "good", "average"),
        ("good", "suspect", "fallback_a"),
        ("suspect", "good", "fallback_b"),
        ("invalid", "good", "fallback_b"),
        ("good", "invalid", "fallback_a"),
        ("invalid", "invalid", "invalid"),
    ],
)
def test_sensor_health_channel_decision_matches_reading_quality(
    quality_a: str,
    quality_b: str,
    expected_decision: str,
) -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Channel Decision Buoy"}).json()["id"]
    for channel, quality in (("A", quality_a), ("B", quality_b)):
        client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": 20.0,
                "sensor_channel": channel,
                "quality": quality,
            },
        )

    health = client.get(f"/api/v1/buoys/{buoy_id}/sensor-health")

    assert health.status_code == 200
    assert health.json()["decisions"]["temperature"] == expected_decision


def test_sensor_health_identifies_missing_redundant_channel() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Missing Sensor Buoy"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={"temperature_celsius": 20, "sensor_channel": "A"},
    )
    idempotency_key = f"maintenance-cycle-{buoy_id}"

    health = client.get(f"/api/v1/buoys/{buoy_id}/sensor-health")

    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert health.json()["degraded_sensors"] == []
    assert health.json()["missing_sensors"] == ["temperature:B"]

    metrics = client.get("/metrics")
    assert 'tidewatch_sensor_channel_missing{buoy_id="' in metrics.text
    assert 'sensor="temperature",sensor_channel="B"} 1.0' in metrics.text


def test_maintenance_issues_reports_missing_sensor_channel() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Missing Sensor Maintenance"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/pressures",
        json={"pressure_kpa": 101.3, "sensor_channel": "B"},
    )

    issues = client.get("/api/v1/maintenance/issues")

    missing_issue = next(
        issue for issue in issues.json() if issue["issue_type"] == "missing_sensor_channel"
    )
    assert missing_issue["buoy_id"] == buoy_id
    assert "pressure:A" in missing_issue["message"]


def test_maintenance_notification_requires_webhook_configuration(
    monkeypatch,
) -> None:
    monkeypatch.delenv("MAINTENANCE_WEBHOOK_URL", raising=False)

    response = client.post("/api/v1/maintenance/notifications")

    assert response.status_code == 503
    assert "not configured" in response.json()["detail"]


def test_maintenance_notification_is_durable_idempotent_and_delivers_current_issues(
    monkeypatch,
) -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Webhook Buoy"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={"temperature_celsius": 20, "sensor_channel": "A"},
    )
    idempotency_key = f"maintenance-cycle-{buoy_id}"
    captured = {}
    trace_context = {
        "traceparent": "00-33333333333333333333333333333333-4444444444444444-01",
        "tracestate": "vendor=value",
    }
    monkeypatch.setitem(
        app.dependency_overrides,
        get_maintenance_notification_trace_context,
        lambda: trace_context,
    )

    class WebhookResponse:
        def raise_for_status(self) -> None:
            return None

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["payload"] = kwargs["json"]
        return WebhookResponse()

    monkeypatch.setenv("MAINTENANCE_WEBHOOK_URL", "https://hooks.example.test/tidewatch")
    response = client.post(
        "/api/v1/maintenance/notifications",
        headers={"Idempotency-Key": idempotency_key},
    )

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    queue_metrics = client.get("/metrics")
    assert queue_metrics.status_code == 200
    assert (
        'tidewatch_maintenance_notification_jobs{status="pending"} 1.0'
        in queue_metrics.text
    )
    assert "tidewatch_maintenance_notification_oldest_pending_seconds" in queue_metrics.text
    with SessionLocal() as db:
        queued_job = MaintenanceNotificationJobRepository(db).get(
            response.json()["job_id"]
        )
        assert queued_job.trace_context == trace_context
        assert "traceparent" not in queued_job.payload
    duplicate = client.post(
        "/api/v1/maintenance/notifications",
        headers={"Idempotency-Key": idempotency_key},
    )
    assert duplicate.status_code == 202
    assert duplicate.json()["job_id"] == response.json()["job_id"]

    with SessionLocal() as db:
        assert process_next_maintenance_notification_job(
            MaintenanceNotificationJobRepository(db),
            transport=fake_post,
            lease_seconds=60,
            max_attempts=5,
            webhook_url="https://hooks.example.test/tidewatch",
        ) is True

    completed = client.get(response.json()["status_url"])
    assert completed.status_code == 200
    assert completed.json()["status"] == "sent"
    assert completed.json()["attempts"] == 1
    assert captured["url"] == "https://hooks.example.test/tidewatch"
    assert captured["payload"]["source"] == "tidewatch"
    assert captured["payload"]["notification_idempotency_key"] == idempotency_key
    assert any(
        issue["issue_type"] == "missing_sensor_channel"
        for issue in captured["payload"]["issues"]
    )
    app.dependency_overrides.pop(get_maintenance_notification_trace_context, None)


def test_sensor_health_reports_stale_redundant_channel_as_missing() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Stale Sensor Buoy"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={
            "temperature_celsius": 20,
            "sensor_channel": "A",
            "measured_at": (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat(),
        },
    )
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={"temperature_celsius": 20.1, "sensor_channel": "B"},
    )

    health = client.get(f"/api/v1/buoys/{buoy_id}/sensor-health?max_age_minutes=30")

    assert health.status_code == 200
    assert health.json()["missing_sensors"] == ["temperature:A"]
    assert health.json()["status"] == "degraded"


def test_sensor_health_check_is_persisted_and_retrievable() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Health History Buoy"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={"temperature_celsius": 20, "sensor_channel": "A"},
    )

    check = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")
    history = client.get(f"/api/v1/buoys/{buoy_id}/sensor-health/history")

    assert check.status_code == 201
    assert check.json()["status"] == "degraded"
    assert check.json()["missing_sensors"] == ["temperature:B"]
    assert check.json()["decisions"]["temperature"] == "fallback_a"
    assert history.status_code == 200
    assert history.json()[0]["id"] == check.json()["id"]
    assert history.json()[0]["decisions"]["temperature"] == "fallback_a"
    metrics = client.get("/metrics")
    assert 'tidewatch_sensor_health_decision{buoy_id="' in metrics.text
    assert 'decision="fallback_a",sensor="temperature"} 1.0' in metrics.text


def test_sensor_health_compares_redundant_imu_acceleration() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "IMU Health Buoy"}).json()["id"]
    for channel, x_value in (("A", 0.10), ("B", 0.25)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/imu",
            json={
                "acceleration_x_mps2": x_value,
                "acceleration_y_mps2": 0.0,
                "acceleration_z_mps2": 9.8,
                "angular_velocity_x_dps": 0.1,
                "angular_velocity_y_dps": 0.1,
                "angular_velocity_z_dps": 0.1,
                "sensor_channel": channel,
            },
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["imu_acceleration_delta_mps2"] == 0.15
    assert health.json()["decisions"]["imu"] == "average"


def test_ambient_light_ingestion_exposes_latest_lux() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Light Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/ambient-light",
        json={
            "illuminance_lux": 845.5,
            "sensor_channel": "A",
            "sensor_id": "ambient-light-a-01",
            "firmware_version": "2.4.1",
        },
    )

    assert response.status_code == 201
    assert response.json()["illuminance_lux"] == 845.5
    listing = client.get(f"/api/v1/buoys/{buoy_id}/ambient-light")
    assert listing.status_code == 200
    assert listing.json()[0]["buoy_id"] == buoy_id
    metrics = client.get("/metrics")
    assert "tidewatch_ambient_light_readings_total" in metrics.text
    assert "tidewatch_current_ambient_light_lux" in metrics.text


def test_sensor_health_compares_redundant_ambient_light() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Light Health Buoy"}).json()["id"]
    for channel, lux in (("A", 800.0), ("B", 1200.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/ambient-light",
            json={"illuminance_lux": lux, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["ambient_light_delta_lux"] == 400.0
    assert health.json()["decisions"]["ambient_light"] == "average"


def test_wind_ingestion_exposes_speed_and_direction() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Wind Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/wind",
        json={
            "wind_speed_mps": 6.4,
            "wind_direction_degrees": 275.0,
            "sensor_channel": "A",
            "sensor_id": "wind-a-01",
            "firmware_version": "2.4.1",
        },
    )

    assert response.status_code == 201
    assert response.json()["wind_speed_mps"] == 6.4
    assert client.get(f"/api/v1/buoys/{buoy_id}/wind").json()[0]["wind_direction_degrees"] == 275.0
    metrics = client.get("/metrics")
    assert "tidewatch_wind_readings_total" in metrics.text
    assert "tidewatch_current_wind_speed_mps" in metrics.text
    assert "tidewatch_current_wind_direction_degrees" in metrics.text


def test_sensor_health_compares_wind_direction_circularly() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Wind Health Buoy"}).json()["id"]
    for channel, direction in (("A", 359.0), ("B", 1.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/wind",
            json={
                "wind_speed_mps": 5.0,
                "wind_direction_degrees": direction,
                "sensor_channel": channel,
            },
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["wind_speed_delta_mps"] == 0.0
    assert health.json()["wind_direction_delta_degrees"] == 2.0
    assert health.json()["decisions"]["wind"] == "average"


def test_marine_current_ingestion_and_circular_health() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Current Buoy"}).json()["id"]
    for channel, direction in (("A", 359.0), ("B", 1.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/marine-current",
            json={
                "current_speed_mps": 0.8,
                "current_direction_degrees": direction,
                "sensor_channel": channel,
            },
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["marine_current_speed_delta_mps"] == 0.0
    assert health.json()["marine_current_direction_delta_degrees"] == 2.0
    assert health.json()["decisions"]["marine_current"] == "average"
    assert client.get(f"/api/v1/buoys/{buoy_id}/marine-current").json()[0]["current_speed_mps"] == 0.8
    metrics = client.get("/metrics")
    assert "tidewatch_marine_current_readings_total" in metrics.text


def test_turbidity_ingestion_exposes_latest_ntu() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Turbidity Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/turbidity",
        json={
            "turbidity_ntu": 12.5,
            "sensor_channel": "A",
            "sensor_id": "turbidity-a-01",
            "firmware_version": "2.4.1",
        },
    )

    assert response.status_code == 201
    assert response.json()["turbidity_ntu"] == 12.5
    assert client.get(f"/api/v1/buoys/{buoy_id}/turbidity").json()[0]["turbidity_ntu"] == 12.5
    assert "tidewatch_turbidity_readings_total" in client.get("/metrics").text


def test_sensor_health_compares_redundant_turbidity() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Turbidity Health Buoy"}).json()["id"]
    for channel, turbidity in (("A", 10.0), ("B", 12.5)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/turbidity",
            json={"turbidity_ntu": turbidity, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["turbidity_delta_ntu"] == 2.5
    assert health.json()["decisions"]["turbidity"] == "average"


def test_dissolved_oxygen_ingestion_exposes_latest_concentration() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Dissolved Oxygen Buoy"}
    ).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/dissolved-oxygen",
        json={
            "dissolved_oxygen_mg_l": 7.5,
            "sensor_channel": "A",
            "sensor_id": "dissolved-oxygen-a-01",
            "firmware_version": "2.4.1",
        },
    )

    assert response.status_code == 201
    assert response.json()["dissolved_oxygen_mg_l"] == 7.5
    assert (
        client.get(f"/api/v1/buoys/{buoy_id}/dissolved-oxygen").json()[0][
            "dissolved_oxygen_mg_l"
        ]
        == 7.5
    )
    assert "tidewatch_dissolved_oxygen_readings_total" in client.get(
        "/metrics"
    ).text


def test_sensor_health_compares_redundant_dissolved_oxygen() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Dissolved Oxygen Health Buoy"}
    ).json()["id"]
    for channel, concentration in (("A", 7.0), ("B", 7.5)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/dissolved-oxygen",
            json={
                "dissolved_oxygen_mg_l": concentration,
                "sensor_channel": channel,
            },
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["dissolved_oxygen_delta_mg_l"] == 0.5
    assert health.json()["decisions"]["dissolved_oxygen"] == "average"


def test_ph_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "pH Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/ph",
        json={
            "ph": 8.1,
            "sensor_channel": "A",
            "sensor_id": "ph-a-01",
            "firmware_version": "2.4.1",
        },
    )

    assert response.status_code == 201
    assert response.json()["ph"] == 8.1
    assert client.get(f"/api/v1/buoys/{buoy_id}/ph").json()[0]["ph"] == 8.1
    assert client.get(f"/api/v1/buoys/{buoy_id}/ph").json()[0]["sensor_id"] == "ph-a-01"
    assert "tidewatch_ph_readings_total" in client.get("/metrics").text

    invalid = client.post(f"/api/v1/buoys/{buoy_id}/ph", json={"ph": 15})
    assert invalid.status_code == 422


def test_sensor_health_compares_redundant_ph() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "pH Health Buoy"}).json()["id"]
    for channel, value in (("A", 8.0), ("B", 8.1)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/ph",
            json={"ph": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["ph_delta"] == 0.1
    assert health.json()["decisions"]["ph"] == "average"


def test_conductivity_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Conductivity Buoy"}
    ).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/conductivity",
        json={
            "conductivity_us_cm": 51000,
            "sensor_channel": "A",
            "sensor_id": "conductivity-a-01",
        },
    )

    assert response.status_code == 201
    assert response.json()["conductivity_us_cm"] == 51000
    assert client.get(f"/api/v1/buoys/{buoy_id}/conductivity").json()[0][
        "conductivity_us_cm"
    ] == 51000
    assert "tidewatch_conductivity_readings_total" in client.get("/metrics").text
    invalid = client.post(
        f"/api/v1/buoys/{buoy_id}/conductivity",
        json={"conductivity_us_cm": 200001},
    )
    assert invalid.status_code == 422


def test_sensor_health_compares_redundant_conductivity() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Conductivity Health Buoy"}
    ).json()["id"]
    for channel, value in (("A", 51000), ("B", 52000)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/conductivity",
            json={"conductivity_us_cm": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["conductivity_delta_us_cm"] == 1000
    assert health.json()["decisions"]["conductivity"] == "average"


def test_chlorophyll_a_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Chlorophyll Buoy"}
    ).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/chlorophyll-a",
        json={
            "chlorophyll_a_ug_l": 4.2,
            "sensor_channel": "A",
            "sensor_id": "chlorophyll-a-01",
        },
    )

    assert response.status_code == 201
    assert response.json()["chlorophyll_a_ug_l"] == 4.2
    assert client.get(f"/api/v1/buoys/{buoy_id}/chlorophyll-a").json()[0][
        "chlorophyll_a_ug_l"
    ] == 4.2
    assert "tidewatch_chlorophyll_a_readings_total" in client.get("/metrics").text
    invalid = client.post(
        f"/api/v1/buoys/{buoy_id}/chlorophyll-a",
        json={"chlorophyll_a_ug_l": 1001},
    )
    assert invalid.status_code == 422


def test_rainfall_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Rainfall Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/rainfall",
        json={
            "rainfall_mm_h": 12.5,
            "sensor_channel": "A",
            "sensor_id": "rain-gauge-a-01",
        },
    )

    assert response.status_code == 201
    assert response.json()["rainfall_mm_h"] == 12.5
    assert client.get(f"/api/v1/buoys/{buoy_id}/rainfall").json()[0]["rainfall_mm_h"] == 12.5
    assert "tidewatch_rainfall_readings_total" in client.get("/metrics").text
    invalid = client.post(
        f"/api/v1/buoys/{buoy_id}/rainfall", json={"rainfall_mm_h": 501}
    )
    assert invalid.status_code == 422


def test_humidity_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Humidity Buoy"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/humidity",
        json={
            "humidity_percent": 78.5,
            "sensor_channel": "A",
            "sensor_id": "humidity-a-01",
        },
    )

    assert response.status_code == 201
    assert response.json()["humidity_percent"] == 78.5
    assert client.get(f"/api/v1/buoys/{buoy_id}/humidity").json()[0]["humidity_percent"] == 78.5
    assert "tidewatch_humidity_readings_total" in client.get("/metrics").text
    invalid = client.post(
        f"/api/v1/buoys/{buoy_id}/humidity", json={"humidity_percent": 101}
    )
    assert invalid.status_code == 422


def test_air_temperature_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Air Temperature Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/air-temperature",
        json={"air_temperature_celsius": 24.5, "sensor_channel": "A", "sensor_id": "air-temp-a-01"},
    )

    assert response.status_code == 201
    assert response.json()["air_temperature_celsius"] == 24.5
    assert client.get(f"/api/v1/buoys/{buoy_id}/air-temperature").json()[0]["air_temperature_celsius"] == 24.5
    assert "tidewatch_air_temperature_readings_total" in client.get("/metrics").text
    invalid = client.post(f"/api/v1/buoys/{buoy_id}/air-temperature", json={"air_temperature_celsius": 61})
    assert invalid.status_code == 422


def test_atmospheric_pressure_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Atmospheric Pressure Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/atmospheric-pressure",
        json={"atmospheric_pressure_kpa": 101.3, "sensor_channel": "A", "sensor_id": "barometer-a-01"},
    )

    assert response.status_code == 201
    assert response.json()["atmospheric_pressure_kpa"] == 101.3
    assert client.get(f"/api/v1/buoys/{buoy_id}/atmospheric-pressure").json()[0]["atmospheric_pressure_kpa"] == 101.3
    assert "tidewatch_atmospheric_pressure_readings_total" in client.get("/metrics").text
    invalid = client.post(f"/api/v1/buoys/{buoy_id}/atmospheric-pressure", json={"atmospheric_pressure_kpa": 121})
    assert invalid.status_code == 422


def test_sensor_health_compares_redundant_atmospheric_pressure() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Atmospheric Pressure Health Buoy"}).json()["id"]
    for channel, value in (("A", 101.0), ("B", 101.2)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/atmospheric-pressure",
            json={"atmospheric_pressure_kpa": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["atmospheric_pressure_delta_kpa"] == 0.2
    assert health.json()["decisions"]["atmospheric_pressure"] == "average"


def test_acoustic_altimeter_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Altimeter Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/acoustic-altimeter",
        json={"depth_meters": 12.5, "sensor_channel": "A", "sensor_id": "altimeter-a-01"},
    )

    assert response.status_code == 201
    assert response.json()["depth_meters"] == 12.5
    assert client.get(f"/api/v1/buoys/{buoy_id}/acoustic-altimeter").json()[0]["depth_meters"] == 12.5
    assert "tidewatch_acoustic_altimeter_readings_total" in client.get("/metrics").text
    invalid = client.post(f"/api/v1/buoys/{buoy_id}/acoustic-altimeter", json={"depth_meters": -1})
    assert invalid.status_code == 422


def test_underwater_acoustic_ingestion_exposes_latest_value_and_metrics() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Underwater Acoustic Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/underwater-acoustic",
        json={"echo_intensity_db": -42.5, "sensor_channel": "A", "sensor_id": "sonar-a-01"},
    )

    assert response.status_code == 201
    assert response.json()["echo_intensity_db"] == -42.5
    assert client.get(f"/api/v1/buoys/{buoy_id}/underwater-acoustic").json()[0]["echo_intensity_db"] == -42.5
    assert "tidewatch_underwater_acoustic_readings_total" in client.get("/metrics").text
    invalid = client.post(f"/api/v1/buoys/{buoy_id}/underwater-acoustic", json={"echo_intensity_db": -201})
    assert invalid.status_code == 422


def test_telemetry_batch_rejects_duplicate_underwater_acoustic_channels() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Duplicate Acoustic Buoy"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "underwater_acoustic": [
                {"echo_intensity_db": -42, "sensor_channel": "A"},
                {"echo_intensity_db": -41, "sensor_channel": "A"},
            ]
        },
    )

    assert response.status_code == 422


def test_sensor_health_compares_redundant_underwater_acoustic() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Underwater Acoustic Health Buoy"}).json()["id"]
    for channel, value in (("A", -42.0), ("B", -35.5)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/underwater-acoustic",
            json={"echo_intensity_db": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["underwater_acoustic_delta_db"] == 6.5
    assert health.json()["decisions"]["underwater_acoustic"] == "invalid"


def test_sensor_health_compares_redundant_acoustic_altimeter() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Altimeter Health Buoy"}).json()["id"]
    for channel, value in (("A", 12.0), ("B", 12.3)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/acoustic-altimeter",
            json={"depth_meters": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["acoustic_altimeter_delta_meters"] == 0.3
    assert health.json()["decisions"]["acoustic_altimeter"] == "average"


def test_sensor_health_compares_redundant_air_temperature() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Air Temperature Health Buoy"}).json()["id"]
    for channel, value in (("A", 24.0), ("B", 24.3)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/air-temperature",
            json={"air_temperature_celsius": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["air_temperature_delta_celsius"] == 0.3
    assert health.json()["decisions"]["air_temperature"] == "average"


def test_sensor_health_decision_uses_the_better_quality_channel() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Quality Selection Buoy"}
    ).json()["id"]
    for channel, quality, temperature in (
        ("A", "suspect", 18.5),
        ("B", "good", 18.6),
    ):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": temperature,
                "sensor_channel": channel,
                "quality": quality,
            },
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["decisions"]["temperature"] == "fallback_b"
    history = client.get(
        f"/api/v1/buoys/{buoy_id}/sensor-health/history"
    )
    assert history.status_code == 200
    assert history.json()[0]["decisions"]["temperature"] == "fallback_b"


def test_sensor_health_compares_redundant_humidity() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Humidity Health Buoy"}).json()["id"]
    for channel, value in (("A", 75.0), ("B", 78.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/humidity",
            json={"humidity_percent": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["humidity_delta_percent"] == 3.0
    assert health.json()["decisions"]["humidity"] == "average"


def test_sensor_health_compares_redundant_rainfall() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Rainfall Health Buoy"}).json()["id"]
    for channel, value in (("A", 10.0), ("B", 15.0)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/rainfall",
            json={"rainfall_mm_h": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["rainfall_delta_mm_h"] == 5.0
    assert health.json()["decisions"]["rainfall"] == "average"


def test_sensor_health_compares_redundant_chlorophyll_a() -> None:
    buoy_id = client.post(
        "/api/v1/buoys", json={"name": "Chlorophyll Health Buoy"}
    ).json()["id"]
    for channel, value in (("A", 4.0), ("B", 4.8)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/chlorophyll-a",
            json={"chlorophyll_a_ug_l": value, "sensor_channel": channel},
        )
        assert response.status_code == 201

    health = client.post(f"/api/v1/buoys/{buoy_id}/sensor-health/check")

    assert health.status_code == 201
    assert health.json()["chlorophyll_a_delta_ug_l"] == 0.8
    assert health.json()["decisions"]["chlorophyll_a"] == "average"


def test_maintenance_issues_reports_degraded_sensor() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Maintenance Buoy"}).json()["id"]
    for channel, temperature in (("A", 20.0), ("B", 21.0)):
        client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={"temperature_celsius": temperature, "sensor_channel": channel},
        )

    issues = client.get("/api/v1/maintenance/issues")

    assert issues.status_code == 200
    assert issues.json()[0]["issue_type"] == "degraded_sensor"
    assert issues.json()[0]["buoy_id"] == buoy_id
    assert (
        "temperature (A/B delta 1 °C > tolerance 0.5 °C; no channel selected;"
        in issues.json()[0]["message"]
    )
    assert "last good: A=20.0 °C at " in issues.json()[0]["message"]
    assert "B=21.0 °C at " in issues.json()[0]["message"]


def test_invalid_reading_is_ignored_by_sensor_health_comparison() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Invalid Health Buoy"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={"temperature_celsius": 20, "sensor_channel": "A"},
    )
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={
            "temperature_celsius": 45,
            "sensor_channel": "A",
            "quality": "invalid",
        },
    )
    client.post(
        f"/api/v1/buoys/{buoy_id}/temperatures",
        json={"temperature_celsius": 20.1, "sensor_channel": "B"},
    )

    health = client.get(f"/api/v1/buoys/{buoy_id}/sensor-health")

    assert health.status_code == 200
    assert health.json()["status"] == "consistent"
    assert health.json()["temperature_delta_celsius"] == 0.1


def test_low_battery_creates_maintenance_issue() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Low Battery Buoy"}).json()["id"]
    battery = client.post(
        f"/api/v1/buoys/{buoy_id}/battery",
        json={"battery_percent": 12.5},
    )

    assert battery.status_code == 201
    assert battery.json()["battery_percent"] == 12.5
    assert battery.json()["device_id"] == "A"
    backup_battery = client.post(
        f"/api/v1/buoys/{buoy_id}/battery",
        json={
            "battery_percent": 96,
            "device_id": "B",
            "measured_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        },
    )
    assert backup_battery.status_code == 201
    assert backup_battery.json()["device_id"] == "B"
    latest_backup = client.get(f"/api/v1/buoys/{buoy_id}/battery?device_id=B")
    assert latest_backup.status_code == 200
    assert latest_backup.json()["battery_percent"] == 96
    battery_history = client.get(
        f"/api/v1/buoys/{buoy_id}/battery/history?device_id=B"
    )
    assert battery_history.status_code == 200
    assert battery_history.json()[0]["device_id"] == "B"
    assert battery_history.json()[0]["battery_percent"] == 96
    battery_analysis = client.get(
        f"/api/v1/buoys/{buoy_id}/battery-analysis?device_id=A"
    )
    assert battery_analysis.status_code == 200
    assert battery_analysis.json()["sample_count"] == 1
    assert battery_analysis.json()["confidence"] == "insufficient_data"
    health = client.get(f"/api/v1/buoys/{buoy_id}/battery-health")
    assert health.status_code == 200
    assert health.json()["status"] == "degraded"
    assert health.json()["degraded_devices"] == ["A"]
    metrics = client.get("/metrics")
    assert "tidewatch_battery_device_percent" in metrics.text
    assert 'device_id="A"' in metrics.text
    assert "tidewatch_battery_delta_percent" in metrics.text
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "tidewatch_battery_percent" in metrics.text
    assert f'buoy_id="{buoy_id}"' in metrics.text
    issues = client.get("/api/v1/maintenance/issues")

    low_battery_issue = next(
        issue for issue in issues.json() if issue["issue_type"] == "low_battery"
    )
    assert "device A" in low_battery_issue["message"]


def test_missing_redundant_battery_device_creates_maintenance_issue() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Single Battery Buoy"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/battery",
        json={"battery_percent": 80, "device_id": "A"},
    )

    issues = client.get("/api/v1/maintenance/issues")

    missing_issue = next(
        issue for issue in issues.json() if issue["issue_type"] == "missing_redundant_device"
    )
    assert missing_issue["buoy_id"] == buoy_id
    assert "device B" in missing_issue["message"]


def test_battery_physical_device_must_belong_to_buoy_and_match_channel() -> None:
    owner = client.post("/api/v1/buoys", json={"name": "Battery Owner"}).json()["id"]
    other = client.post("/api/v1/buoys", json={"name": "Battery Other"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{owner}/devices",
        json={"device_id": "battery-unit-a", "sensor_channel": "A"},
    )
    client.post(
        f"/api/v1/buoys/{other}/devices",
        json={"device_id": "battery-unit-b", "sensor_channel": "B"},
    )

    accepted = client.post(
        f"/api/v1/buoys/{owner}/battery",
        json={
            "battery_percent": 80,
            "device_id": "A",
            "physical_device_id": "battery-unit-a",
        },
    )
    foreign = client.post(
        f"/api/v1/buoys/{owner}/battery",
        json={
            "battery_percent": 70,
            "device_id": "B",
            "physical_device_id": "battery-unit-b",
        },
    )
    mismatch = client.post(
        f"/api/v1/buoys/{owner}/battery",
        json={
            "battery_percent": 60,
            "device_id": "B",
            "physical_device_id": "battery-unit-a",
        },
    )

    assert accepted.status_code == 201
    assert foreign.status_code == 404
    assert mismatch.status_code == 422


def test_battery_analysis_estimates_discharge_rate() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Battery Analysis Buoy"}).json()["id"]
    now = datetime.now(timezone.utc)
    for hours_ago, battery_percent in ((2, 80), (1, 70), (0, 60)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/battery",
            json={
                "battery_percent": battery_percent,
                "device_id": "A",
                "measured_at": (now - timedelta(hours=hours_ago)).isoformat(),
            },
        )
        assert response.status_code == 201

    analysis = client.get(f"/api/v1/buoys/{buoy_id}/battery-analysis?device_id=A")

    assert analysis.status_code == 200
    assert analysis.json()["sample_count"] == 3
    assert analysis.json()["change_percent"] == -20
    assert analysis.json()["discharge_rate_percent_per_hour"] == 10
    assert analysis.json()["estimated_hours_remaining"] == 6
    assert analysis.json()["confidence"] == "experimental"
    metrics = client.get("/metrics")
    assert "tidewatch_redundant_device_missing" in metrics.text
    assert f'buoy_id="{buoy_id}"' in metrics.text
    assert 'device_id="B"' in metrics.text


def test_battery_analysis_returns_not_found_for_unknown_buoy() -> None:
    response = client.get(
        "/api/v1/buoys/missing-battery-analysis-buoy/battery-analysis"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Buoy not found"


def test_temperature_analysis_detects_anomaly() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Analysis Buoy"}).json()["id"]

    measured_at = datetime.now(timezone.utc)
    for index, temperature in enumerate((20, 20.1, 19.9, 25)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": temperature,
                "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
            },
        )
        assert response.status_code == 201

    analysis = client.get(
        f"/api/v1/buoys/{buoy_id}/temperature-analysis?threshold=2"
    )

    assert analysis.status_code == 200
    assert analysis.json()["sample_count"] == 4
    assert analysis.json()["is_anomaly"] is True
    assert analysis.json()["trend"] == "rising"
    assert analysis.json()["change_celsius"] == 5


def test_temperature_alerts_returns_anomalous_buoy() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Alert Buoy"}).json()["id"]

    measured_at = datetime.now(timezone.utc)
    for index, temperature in enumerate((18, 18.1, 17.9, 24)):
        response = client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": temperature,
                "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
            },
        )
        assert response.status_code == 201

    alerts = client.get("/api/v1/alerts/temperature?threshold=2")

    assert alerts.status_code == 200
    assert len(alerts.json()) == 1
    assert alerts.json()[0]["buoy_id"] == buoy_id
    assert alerts.json()[0]["severity"] == "warning"


def test_temperature_alert_can_be_persisted_and_resolved() -> None:
    buoy_id = client.post("/api/v1/buoys", json={"name": "Persistent Alert Buoy"}).json()["id"]

    measured_at = datetime.now(timezone.utc)
    for index, temperature in enumerate((18, 18.1, 17.9, 24)):
        client.post(
            f"/api/v1/buoys/{buoy_id}/temperatures",
            json={
                "temperature_celsius": temperature,
                "measured_at": (measured_at + timedelta(minutes=index)).isoformat(),
            },
        )

    evaluated = client.post("/api/v1/alerts/temperature/evaluate?threshold=2")
    assert evaluated.status_code == 200
    assert len(evaluated.json()) == 1
    alert_id = evaluated.json()[0]["id"]

    resolved = client.post(f"/api/v1/alerts/temperature/{alert_id}/resolve")
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
