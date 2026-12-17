from datetime import datetime, timezone

import pytest

from app.adapters.http.schemas.battery import BatteryReadingCreate
from app.adapters.http.schemas.devices import (
    DeviceCommunicationTelemetry,
    DeviceRuntimeTelemetry,
)
from app.adapters.http.schemas.fleet import BuoyLocationReadingCreate
from app.domain.shared.battery import BatteryTelemetrySnapshot
from app.domain.shared.location import LocationTelemetrySnapshot


NAIVE_MEASURED_AT = datetime(2026, 12, 17, 12, 30)


@pytest.mark.parametrize(
    "schema, payload",
    [
        (BatteryReadingCreate, {"battery_percent": 80}),
        (DeviceRuntimeTelemetry, {"cpu_usage_percent": 20, "memory_usage_percent": 30}),
        (DeviceCommunicationTelemetry, {"packet_loss_percent": 1}),
        (BuoyLocationReadingCreate, {"latitude": 12, "longitude": 23}),
    ],
)
def test_http_measurement_schemas_interpret_naive_timestamps_as_utc(schema, payload):
    reading = schema(**payload, measured_at=NAIVE_MEASURED_AT)

    assert reading.measured_at == NAIVE_MEASURED_AT.replace(tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "snapshot",
    [
        lambda timestamp: BatteryTelemetrySnapshot("buoy-1", 80, "A", timestamp),
        lambda timestamp: LocationTelemetrySnapshot("buoy-1", 12, 23, timestamp),
    ],
)
def test_domain_measurement_snapshots_interpret_naive_timestamps_as_utc(snapshot):
    reading = snapshot(NAIVE_MEASURED_AT)

    assert reading.measured_at == NAIVE_MEASURED_AT.replace(tzinfo=timezone.utc)


def test_measurement_schema_preserves_explicit_timezone_offset():
    explicit_timestamp = datetime.fromisoformat("2026-12-17T12:30:00+02:00")

    reading = BatteryReadingCreate(battery_percent=80, measured_at=explicit_timestamp)

    assert reading.measured_at == explicit_timestamp
    assert reading.measured_at.utcoffset().total_seconds() == 7200
