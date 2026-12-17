"""Device registration conflicts and ownership boundaries."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.adapters.postgres.shared.database import Base, get_db
from app.adapters.postgres.fleet.device_repository import DeviceRepository
from app.main import app


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)

    def database():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = database
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


@pytest.mark.parametrize("same_id", [True, False])
def test_registration_handles_conflict_after_precheck(client, monkeypatch, same_id):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Race"}).json()["id"]
    path = f"/api/v1/buoys/{buoy_id}/devices"
    original_create = DeviceRepository._create_device_entity

    def conflicting_create(repository, buoy_id, payload):
        # The precheck succeeded, but a competing insert has claimed the key.
        winner = replace(
            payload,
            **({"sensor_channel": "B"} if same_id else {"device_id": "winner"}),
        )
        original_create(repository, buoy_id, winner)
        return original_create(repository, buoy_id, payload)

    monkeypatch.setattr(
        DeviceRepository, "_create_device_entity", conflicting_create
    )
    response = client.post(path, json={"device_id": "other", "sensor_channel": "A"})
    assert response.status_code == 409
    assert len(client.get(path).json()) == 1


@pytest.mark.parametrize(
    "payload",
    [
        {"device_id": "   ", "sensor_channel": "A"},
        {"device_id": "unit-a", "sensor_channel": "A", "firmware_version": "   "},
    ],
)
def test_device_registration_rejects_blank_identifiers(client, payload):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Whitespace ID"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json=payload,
    )

    assert response.status_code == 422


def test_buoy_registration_trims_outer_name_whitespace(client):
    response = client.post("/api/v1/buoys", json={"name": "  North buoy  "})

    assert response.status_code == 201
    assert response.json()["name"] == "North buoy"


def test_device_registration_trims_identifier_and_firmware_version(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Trimmed device"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={
            "device_id": " unit-a ",
            "sensor_channel": "A",
            "firmware_version": " v1.2 ",
        },
    )

    assert response.status_code == 201
    assert response.json()["device_id"] == "unit-a"
    assert response.json()["firmware_version"] == "v1.2"


def test_device_status_cannot_be_changed_from_another_buoy(client):
    owner = client.post("/api/v1/buoys", json={"name": "Owner"}).json()["id"]
    other = client.post("/api/v1/buoys", json={"name": "Other"}).json()["id"]
    path = f"/api/v1/buoys/{owner}/devices"
    client.post(path, json={"device_id": "unit", "sensor_channel": "A"})
    response = client.patch(
        f"/api/v1/buoys/{other}/devices/unit/status", json={"status": "inactive"}
    )
    assert response.status_code == 404
    assert client.get(path).json()[0]["status"] == "active"


def test_batch_telemetry_records_device_heartbeat(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Heartbeat"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "heartbeat-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": "heartbeat-unit", "location": {"latitude": 1, "longitude": 2}},
    )

    assert response.status_code == 200
    device = client.get(f"/api/v1/buoys/{buoy_id}/devices").json()[0]
    assert device["last_seen_at"] is not None
    metrics = client.get("/metrics").text
    assert "tidewatch_device_last_seen_timestamp_seconds" in metrics
    assert (
        f'tidewatch_buoy_last_seen_timestamp_seconds{{buoy_id="{buoy_id}"}} '
        in metrics
    )


def test_newly_registered_buoy_and_device_start_as_unseen_in_metrics(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Unseen metrics"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "unseen-unit", "sensor_channel": "A"},
    )

    assert response.status_code == 201
    metrics = client.get("/metrics").text
    assert (
        f'tidewatch_buoy_last_seen_timestamp_seconds{{buoy_id="{buoy_id}"}} 0.0'
        in metrics
    )
    assert (
        f'tidewatch_device_last_seen_timestamp_seconds{{buoy_id="{buoy_id}",'
        'device_id="unseen-unit",sensor_channel="A"} 0.0'
    ) in metrics


def test_individual_sensor_ingestion_uses_receipt_time_for_buoy_heartbeat(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Sensor clock"}).json()["id"]
    response = client.post(
        f"/api/v1/buoys/{buoy_id}/pressures",
        json={
            "pressure_kpa": 101.3,
            "measured_at": "2020-01-01T00:00:00Z",
        },
    )

    assert response.status_code == 201
    metrics = client.get("/metrics").text
    metric_sample = next(
        line
        for line in metrics.splitlines()
        if line.startswith(
            f'tidewatch_buoy_last_seen_timestamp_seconds{{buoy_id="{buoy_id}"}} '
        )
    )
    assert float(metric_sample.rsplit(" ", 1)[1]) > 1_700_000_000


def test_batch_telemetry_rejects_channel_mismatch_before_writing(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Channel mismatch"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "channel-a-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "channel-a-unit",
            "temperatures": [
                {"temperature_celsius": 18.5, "sensor_channel": "B"}
            ],
        },
    )

    assert response.status_code == 422
    assert "must match physical device channel A" in response.json()["detail"]
    assert client.get(f"/api/v1/buoys/{buoy_id}/temperatures").json() == []
    device = client.get(f"/api/v1/buoys/{buoy_id}/devices").json()[0]
    assert device["last_seen_at"] is None


def test_device_health_endpoint_exposes_stale_registered_unit(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Device health"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "health-unit", "sensor_channel": "A"},
    )

    response = client.get(f"/api/v1/buoys/{buoy_id}/devices/health")

    assert response.status_code == 200
    assert response.json()[0]["device_id"] == "health-unit"
    assert response.json()[0]["is_stale"] is True


def test_stale_device_is_included_in_maintenance_queue(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Maintenance device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "maintenance-unit", "sensor_channel": "A"},
    )

    response = client.get("/api/v1/maintenance/issues")

    assert response.status_code == 200
    assert any(
        issue["issue_type"] == "stale_device"
        and "maintenance-unit" in issue["message"]
        for issue in response.json()
    )


def test_battery_reading_can_be_linked_to_registered_physical_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Battery unit link"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "battery-unit-a", "sensor_channel": "A"},
    )
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "battery-unit-b", "sensor_channel": "B"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/battery",
        json={
            "battery_percent": 87.5,
            "device_id": "A",
            "physical_device_id": "battery-unit-a",
        },
    )

    assert response.status_code == 201
    assert response.json()["device_id"] == "A"
    assert response.json()["physical_device_id"] == "battery-unit-a"
    backup_response = client.post(
        f"/api/v1/buoys/{buoy_id}/battery",
        json={
            "battery_percent": 65,
            "device_id": "B",
            "physical_device_id": "battery-unit-b",
        },
    )
    assert backup_response.status_code == 201
    devices = client.get(f"/api/v1/buoys/{buoy_id}/devices").json()
    assert devices[0]["last_seen_at"] is not None
    latest = client.get(f"/api/v1/buoys/{buoy_id}/battery?device_id=A")
    assert latest.json()["physical_device_id"] == "battery-unit-a"
    physical_latest = client.get(
        f"/api/v1/buoys/{buoy_id}/battery?physical_device_id=battery-unit-a"
    )
    assert physical_latest.json()["physical_device_id"] == "battery-unit-a"
    physical_history = client.get(
        f"/api/v1/buoys/{buoy_id}/battery/history?physical_device_id=battery-unit-a"
    )
    assert [item["physical_device_id"] for item in physical_history.json()] == [
        "battery-unit-a"
    ]
    combined_filter = client.get(
        f"/api/v1/buoys/{buoy_id}/battery/history"
        "?device_id=A&physical_device_id=battery-unit-a"
    )
    assert len(combined_filter.json()) == 1
    assert combined_filter.json()[0]["battery_percent"] == 87.5


def test_battery_query_rejects_physical_device_from_another_buoy(client):
    owner = client.post("/api/v1/buoys", json={"name": "Battery owner"}).json()["id"]
    other = client.post("/api/v1/buoys", json={"name": "Battery other"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{owner}/devices",
        json={"device_id": "owned-battery-unit", "sensor_channel": "A"},
    )

    response = client.get(
        f"/api/v1/buoys/{other}/battery?physical_device_id=owned-battery-unit"
    )

    assert response.status_code == 404


def test_battery_reading_rejects_physical_device_channel_mismatch(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Battery channel mismatch"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "battery-unit-b", "sensor_channel": "B"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/battery",
        json={
            "battery_percent": 87.5,
            "device_id": "A",
            "physical_device_id": "battery-unit-b",
        },
    )

    assert response.status_code == 422
    assert "channel must match" in response.json()["detail"]


def test_battery_reading_rejects_unknown_physical_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Battery unknown unit"}).json()["id"]

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/battery",
        json={"battery_percent": 87.5, "physical_device_id": "unknown-unit"},
    )

    assert response.status_code == 404


def test_batch_battery_uses_envelope_physical_device_and_records_heartbeat(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Batch battery unit"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "batch-battery-a", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "batch-battery-a",
            "battery": [{
                "battery_percent": 75,
                "device_id": "A",
                "measured_at": "2020-01-01T00:00:00Z",
            }],
        },
    )

    assert response.status_code == 200
    reading = client.get(f"/api/v1/buoys/{buoy_id}/battery?device_id=A").json()
    assert reading["physical_device_id"] == "batch-battery-a"
    device = client.get(f"/api/v1/buoys/{buoy_id}/devices").json()[0]
    assert device["last_seen_at"] is not None
    assert device["last_seen_at"] > "2020-01-01T00:00:00"
    metrics = client.get("/metrics").text
    metric_sample = next(
        line
        for line in metrics.splitlines()
        if line.startswith(
            f'tidewatch_device_last_seen_timestamp_seconds{{buoy_id="{buoy_id}",'
            'device_id="batch-battery-a",sensor_channel="A"} '
        )
    )
    assert float(metric_sample.rsplit(" ", 1)[1]) > 1_700_000_000


def test_batch_location_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "GNSS Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "gnss-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": "gnss-unit", "location": {"latitude": 1, "longitude": 2}},
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/locations").json()[0]["device_id"] == "gnss-unit"


def test_batch_imu_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "IMU Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "imu-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "imu-unit",
            "imu": [{
                "acceleration_x_mps2": 0,
                "acceleration_y_mps2": 0,
                "acceleration_z_mps2": 9.8,
                "angular_velocity_x_dps": 0,
                "angular_velocity_y_dps": 0,
                "angular_velocity_z_dps": 0,
            }],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/imu").json()[0]["device_id"] == "imu-unit"


def test_batch_core_sensors_keep_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Core Sensors"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "core-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "core-unit",
            "temperatures": [{"temperature_celsius": 20}],
            "pressures": [{"pressure_kpa": 101}],
            "salinity": [{"salinity_psu": 35}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/temperatures").json()[0]["device_id"] == "core-unit"
    assert client.get(f"/api/v1/buoys/{buoy_id}/pressures").json()[0]["device_id"] == "core-unit"
    assert client.get(f"/api/v1/buoys/{buoy_id}/salinity").json()[0]["device_id"] == "core-unit"


def test_batch_ambient_light_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Light Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "light-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": "light-unit", "ambient_light": [{"illuminance_lux": 400}]},
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/ambient-light").json()[0]["device_id"] == "light-unit"


def test_batch_wind_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Wind Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "wind-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "wind-unit",
            "wind": [{"wind_speed_mps": 4, "wind_direction_degrees": 90}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/wind").json()[0]["device_id"] == "wind-unit"


def test_batch_marine_current_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Current Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "current-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "current-unit",
            "marine_current": [{"current_speed_mps": 1.2, "current_direction_degrees": 180}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/marine-current").json()[0]["device_id"] == "current-unit"


def test_batch_turbidity_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Turbidity Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "turbidity-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": "turbidity-unit", "turbidity": [{"turbidity_ntu": 12}]},
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/turbidity").json()[0]["device_id"] == "turbidity-unit"


def test_batch_dissolved_oxygen_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Oxygen Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "oxygen-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "oxygen-unit",
            "dissolved_oxygen": [{"dissolved_oxygen_mg_l": 8}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/dissolved-oxygen").json()[0]["device_id"] == "oxygen-unit"


def test_batch_ph_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "pH Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "ph-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": "ph-unit", "ph": [{"ph": 8.1}]},
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/ph").json()[0]["device_id"] == "ph-unit"


def test_batch_conductivity_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Conductivity Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "conductivity-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "conductivity-unit",
            "conductivity": [{"conductivity_us_cm": 50000}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/conductivity").json()[0]["device_id"] == "conductivity-unit"


def test_batch_chlorophyll_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Chlorophyll Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "chlorophyll-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "chlorophyll-unit",
            "chlorophyll_a": [{"chlorophyll_a_ug_l": 3}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/chlorophyll-a").json()[0]["device_id"] == "chlorophyll-unit"


def test_batch_rainfall_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Rain Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "rain-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": "rain-unit", "rainfall": [{"rainfall_mm_h": 2.5}]},
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/rainfall").json()[0]["device_id"] == "rain-unit"


def test_batch_humidity_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Humidity Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "humidity-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={"device_id": "humidity-unit", "humidity": [{"humidity_percent": 60}]},
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/humidity").json()[0]["device_id"] == "humidity-unit"


def test_batch_air_temperature_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Air Temperature Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "air-temperature-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "air-temperature-unit",
            "air_temperature": [{"air_temperature_celsius": 22}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/air-temperature").json()[0]["device_id"] == "air-temperature-unit"


def test_batch_atmospheric_pressure_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Atmospheric Pressure Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "atmospheric-pressure-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "atmospheric-pressure-unit",
            "atmospheric_pressure": [{"atmospheric_pressure_kpa": 101.3}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/atmospheric-pressure").json()[0]["device_id"] == "atmospheric-pressure-unit"


def test_batch_acoustic_altimeter_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Altimeter Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "altimeter-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "altimeter-unit",
            "acoustic_altimeter": [{"depth_meters": 25}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/acoustic-altimeter").json()[0]["device_id"] == "altimeter-unit"


def test_batch_underwater_acoustic_keeps_originating_device(client):
    buoy_id = client.post("/api/v1/buoys", json={"name": "Underwater Acoustic Device"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{buoy_id}/devices",
        json={"device_id": "underwater-acoustic-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{buoy_id}/telemetry",
        json={
            "device_id": "underwater-acoustic-unit",
            "underwater_acoustic": [{"echo_intensity_db": -42}],
        },
    )

    assert response.status_code == 200
    assert client.get(f"/api/v1/buoys/{buoy_id}/underwater-acoustic").json()[0]["device_id"] == "underwater-acoustic-unit"


def test_batch_telemetry_rejects_device_from_another_buoy(client):
    owner = client.post("/api/v1/buoys", json={"name": "Owner"}).json()["id"]
    other = client.post("/api/v1/buoys", json={"name": "Other"}).json()["id"]
    client.post(
        f"/api/v1/buoys/{owner}/devices",
        json={"device_id": "owned-unit", "sensor_channel": "A"},
    )

    response = client.post(
        f"/api/v1/buoys/{other}/telemetry",
        json={"device_id": "owned-unit", "location": {"latitude": 1, "longitude": 2}},
    )

    assert response.status_code == 404
