from datetime import datetime, timedelta, timezone

from app.application.fleet.device_health import get_device_health_for_buoy, summarize_device_health_for_buoy
from app.domain.fleet.device_health import summarize_device_health
from app.domain.fleet.devices import DeviceSnapshot


def test_device_health_marks_missing_and_old_active_heartbeats_stale() -> None:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    devices = [
        DeviceSnapshot(
            buoy_id="buoy-1",
            device_id="unit-a",
            sensor_channel="A",
            status="active",
            registered_at=now - timedelta(days=1),
            last_seen_at=now - timedelta(minutes=31),
        ),
        DeviceSnapshot(
            buoy_id="buoy-1",
            device_id="unit-b",
            sensor_channel="B",
            status="active",
            registered_at=now - timedelta(days=1),
            last_seen_at=None,
        ),
    ]

    health = summarize_device_health(devices, now, 30 * 60)

    assert [item.is_stale for item in health] == [True, True]
    assert health[0].age_seconds == 1860.0
    assert health[1].age_seconds is None


def test_device_health_does_not_mark_maintenance_device_stale() -> None:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    device = DeviceSnapshot(
        buoy_id="buoy-1",
        device_id="unit-a",
        sensor_channel="A",
        status="maintenance",
        registered_at=now - timedelta(days=1),
        last_seen_at=None,
    )

    health = summarize_device_health([device], now, 30 * 60)

    assert health[0].is_stale is False


def test_device_health_reads_devices_through_application_port() -> None:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    device = DeviceSnapshot(
        buoy_id="buoy-1",
        device_id="unit-a",
        sensor_channel="A",
        status="active",
        registered_at=now,
        last_seen_at=now,
    )

    class Reader:
        def buoy_exists(self, buoy_id: str) -> bool:
            return True

        def list_device_snapshots(self, buoy_id: str) -> list[DeviceSnapshot]:
            assert buoy_id == "buoy-1"
            return [device]

    health = summarize_device_health_for_buoy(Reader(), "buoy-1", now, 1800)

    assert health[0].device_id == "unit-a"
    assert health[0].is_stale is False


def test_device_health_query_returns_none_for_unknown_buoy() -> None:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    class Reader:
        def buoy_exists(self, buoy_id: str) -> bool:
            return False

        def list_device_snapshots(self, buoy_id: str):
            raise AssertionError("unknown buoy must not query devices")

    assert get_device_health_for_buoy(Reader(), "missing", now, 1800) is None
