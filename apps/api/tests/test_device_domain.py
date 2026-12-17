from collections.abc import Iterable
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import get_type_hints

import pytest

from app.domain.fleet.device_health import assess_device_liveness
from app.domain.fleet.devices import (
    DeviceRegistrationCommand,
    DeviceStatusCommand,
    DeviceSnapshot,
    SensorChannel,
    DeviceRegistrationConflict,
    validate_device_ownership,
    validate_device_registration,
    validate_telemetry_device_channel,
)
from app.domain.shared.device import DeviceOwnershipError
from app.domain.fleet.staleness import stale_age_seconds
from app.application.fleet.device_registration import register_device, register_device_for_buoy
from app.application.fleet.device_listing import list_devices_for_buoy
from app.application.fleet.device_status import update_device_status, update_device_status_for_buoy
from app.application.fleet.device_heartbeat import record_device_heartbeat
from app.application.fleet.device_errors import (
    DeviceNotFound,
    DeviceRegistrationConflictError,
)


def _device(
    device_id: str, sensor_channel: SensorChannel, buoy_id: str = "buoy-1"
) -> DeviceSnapshot:
    return DeviceSnapshot(
        buoy_id=buoy_id,
        device_id=device_id,
        sensor_channel=sensor_channel,
        registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def test_device_liveness_marks_active_device_without_heartbeat_stale() -> None:
    now = datetime(2026, 10, 8, tzinfo=timezone.utc)

    assessment = assess_device_liveness("active", None, now, 60)

    assert assessment.last_seen_at is None
    assert assessment.age_seconds is None
    assert assessment.is_stale


def test_device_liveness_normalizes_naive_heartbeat_and_applies_threshold() -> None:
    now = datetime(2026, 10, 8, 12, tzinfo=timezone.utc)
    last_seen = datetime(2026, 10, 8, 11, 59, 30)

    assessment = assess_device_liveness("active", last_seen, now, 60)

    assert assessment.last_seen_at == last_seen.replace(tzinfo=timezone.utc)
    assert assessment.age_seconds == 30
    assert not assessment.is_stale


@pytest.mark.parametrize("status", ["maintenance", "inactive"])
def test_non_active_device_is_not_marked_stale(status: str) -> None:
    now = datetime(2026, 10, 8, tzinfo=timezone.utc)
    last_seen = now - timedelta(hours=2)

    assessment = assess_device_liveness(status, last_seen, now, 60)

    assert assessment.age_seconds == 7200
    assert not assessment.is_stale


def test_device_liveness_clamps_future_heartbeat_age_to_zero() -> None:
    now = datetime(2026, 10, 8, tzinfo=timezone.utc)

    assessment = assess_device_liveness("active", now + timedelta(seconds=30), now, 60)

    assert assessment.age_seconds == 0
    assert not assessment.is_stale


@pytest.mark.parametrize("max_age_seconds", [0, -1, float("nan"), float("inf")])
def test_device_liveness_rejects_invalid_maximum_age(max_age_seconds: float) -> None:
    now = datetime(2026, 10, 8, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="positive finite number"):
        assess_device_liveness("active", now, now, max_age_seconds)


@pytest.mark.parametrize(
    "device_id, channel, firmware",
    [
        ("", "A", None),
        ("   ", "A", None),
        ("d" * 101, "A", None),
        ("device-a", "C", None),
        ("device-a", "A", "   "),
        ("device-a", "A", "f" * 51),
    ],
)
def test_device_registration_command_rejects_values_outside_domain_bounds(
    device_id, channel, firmware
):
    with pytest.raises(ValueError):
        DeviceRegistrationCommand(device_id, channel, firmware)


def test_device_status_command_rejects_unknown_status() -> None:
    with pytest.raises(ValueError, match="Unsupported device status"):
        DeviceStatusCommand("retired")


def test_device_registration_command_trims_identifier_and_firmware_version() -> None:
    command = DeviceRegistrationCommand(" unit-a ", "A", " v1.2 ")

    assert command.device_id == "unit-a"
    assert command.firmware_version == "v1.2"


def test_device_listing_application_service_returns_domain_snapshots() -> None:
    registered_at = datetime(2026, 9, 24, tzinfo=timezone.utc)
    expected = DeviceSnapshot(
        buoy_id="buoy-1",
        device_id="unit-a",
        sensor_channel="A",
        firmware_version="1.2.3",
        status="active",
        registered_at=registered_at,
    )

    class Reader:
        def buoy_exists(self, buoy_id):
            return True

        def list_device_snapshots(self, buoy_id):
            assert buoy_id == "buoy-1"
            return [expected]

    snapshots = list_devices_for_buoy(Reader(), "buoy-1")

    assert len(snapshots) == 1
    assert snapshots[0].device_id == "unit-a"
    assert snapshots[0].registered_at == registered_at
    assert snapshots[0] is expected


def test_device_listing_use_case_stops_for_unknown_buoy() -> None:
    class Reader:
        def buoy_exists(self, buoy_id):
            return False

        def list_device_snapshots(self, buoy_id):
            raise AssertionError("unknown buoy must not list devices")

    assert list_devices_for_buoy(Reader(), "missing") is None


def test_device_registration_accepts_the_other_redundant_channel() -> None:
    validate_device_registration(
        "device-b",
        "B",
        [_device("device-a", "A")],
    )


def test_device_validators_use_device_snapshot_contracts() -> None:
    ownership = get_type_hints(validate_device_ownership)
    registration = get_type_hints(validate_device_registration)

    assert ownership["device"] == DeviceSnapshot | None
    assert registration["existing_devices"] == Iterable[DeviceSnapshot]
    assert registration["existing_registered_device"] == DeviceSnapshot | None


def test_device_ownership_accepts_device_from_target_buoy() -> None:
    validate_device_ownership(_device("device-a", "A"), "buoy-1")


@pytest.mark.parametrize("device", [None, _device("device-a", "A", "other-buoy")])
def test_device_ownership_rejects_unknown_or_foreign_device(device) -> None:
    with pytest.raises(DeviceOwnershipError, match="Device not found"):
        validate_device_ownership(device, "buoy-1")


def test_fleet_reexports_shared_device_ownership_error() -> None:
    from app.domain.fleet.devices import DeviceOwnershipError as FleetOwnershipError

    assert FleetOwnershipError is DeviceOwnershipError


def test_physical_device_channel_accepts_matching_telemetry_channel() -> None:
    device = DeviceSnapshot(
        buoy_id="buoy-1",
        device_id="unit-a",
        sensor_channel="A",
        registered_at=datetime(2026, 10, 31, tzinfo=timezone.utc),
    )

    validate_telemetry_device_channel(device, ("A", "A"))


def test_physical_device_channel_rejects_mismatched_telemetry_channel() -> None:
    device = DeviceSnapshot(
        buoy_id="buoy-1",
        device_id="unit-a",
        sensor_channel="A",
        registered_at=datetime(2026, 10, 31, tzinfo=timezone.utc),
    )

    with pytest.raises(ValueError, match="Battery channel must match physical device channel A"):
        validate_telemetry_device_channel(device, ("B",), "Battery")


@pytest.mark.parametrize(
    ("device_id", "sensor_channel", "message"),
    [
        ("device-a", "B", "Device already registered"),
        ("device-b", "A", "Sensor channel already registered"),
    ],
)
def test_device_registration_rejects_conflicts(device_id: str, sensor_channel: str, message: str) -> None:
    with pytest.raises(DeviceRegistrationConflict, match=message):
        validate_device_registration(
            device_id,
            sensor_channel,
            [_device("device-a", "A")],
        )


def test_device_registration_rejects_id_registered_to_another_buoy() -> None:
    registered_elsewhere = _device("device-a", "A", "buoy-2")

    with pytest.raises(DeviceRegistrationConflict, match="Device already registered"):
        validate_device_registration(
            "device-a", "B", [], existing_registered_device=registered_elsewhere
        )


def test_register_device_application_service_uses_registry() -> None:
    class Registry:
        def __init__(self):
            self.created = None

        def get_device_snapshot(self, device_id):
            return None

        def list_device_snapshots(self, buoy_id):
            return []

        def create_device_snapshot(self, buoy_id, device):
            self.created = (buoy_id, device)
            return DeviceSnapshot(
                buoy_id=buoy_id,
                device_id=device.device_id,
                sensor_channel=device.sensor_channel,
                firmware_version=getattr(device, "firmware_version", None),
                registered_at=datetime.now(timezone.utc),
            )

    device = SimpleNamespace(device_id="device-a", sensor_channel="A")
    registry = Registry()

    result = register_device(registry, "buoy-1", device)

    assert result.buoy_id == "buoy-1"
    assert result.device_id == "device-a"
    assert result.status == "active"


def test_device_registration_use_case_validates_buoy_and_publishes_heartbeat() -> None:
    events = []

    class Registry:
        def buoy_exists(self, buoy_id):
            events.append(("buoy_exists", buoy_id))
            return True

        def get_device_snapshot(self, device_id):
            events.append(("get_device_snapshot", device_id))
            return None

        def list_device_snapshots(self, buoy_id):
            events.append(("list_device_snapshots", buoy_id))
            return []

        def create_device_snapshot(self, buoy_id, device):
            events.append(("create_device_snapshot", buoy_id, device))
            return DeviceSnapshot(
                buoy_id=buoy_id,
                device_id=device.device_id,
                sensor_channel=device.sensor_channel,
                registered_at=datetime.now(timezone.utc),
            )

    class Metrics:
        def record_device_heartbeat(self, *args):
            events.append(("record_device_heartbeat", *args))

    command = DeviceRegistrationCommand(device_id="device-new", sensor_channel="B")
    result = register_device_for_buoy(
        Registry(), Metrics(), "buoy-1", command.device_id, command.sensor_channel
    )

    assert result is not None
    assert result.device_id == "device-new"
    assert [event[0] for event in events] == [
        "buoy_exists",
        "get_device_snapshot",
        "list_device_snapshots",
        "create_device_snapshot",
        "record_device_heartbeat",
    ]


def test_device_registration_use_case_skips_unknown_buoy() -> None:
    class Registry:
        def buoy_exists(self, buoy_id):
            return False

        def __getattr__(self, name):
            raise AssertionError(f"unexpected registry call: {name}")

    class Metrics:
        def record_device_heartbeat(self, *args):
            raise AssertionError("unknown buoy must not publish a heartbeat")

    command = DeviceRegistrationCommand(device_id="device-new", sensor_channel="B")
    assert (
        register_device_for_buoy(
            Registry(), Metrics(), "missing", command.device_id, command.sensor_channel
        )
        is None
    )


@pytest.mark.parametrize(
    ("existing", "message"),
    [
        ([SimpleNamespace(device_id="device-a", sensor_channel="A")], "Device already registered"),
        ([SimpleNamespace(device_id="device-b", sensor_channel="A")], "Sensor channel already registered"),
    ],
)
def test_register_device_application_service_rejects_conflicts(existing, message: str) -> None:
    class Registry:
        def get_device_snapshot(self, device_id):
            return existing[0] if existing[0].device_id == device_id else None

        def list_device_snapshots(self, buoy_id):
            return existing

        def create_device_snapshot(self, buoy_id, device):
            raise AssertionError("conflicting registrations must not be persisted")

    device_id = existing[0].device_id if message == "Device already registered" else "device-c"
    device = SimpleNamespace(device_id=device_id, sensor_channel="A")

    with pytest.raises(DeviceRegistrationConflictError, match=message):
        register_device(Registry(), "buoy-1", device)


def test_register_device_application_service_translates_persistence_race() -> None:
    class Registry:
        def get_device_snapshot(self, device_id):
            return None

        def list_device_snapshots(self, buoy_id):
            return []

        def create_device_snapshot(self, buoy_id, device):
            raise DeviceRegistrationConflict("Device or sensor channel already registered")

    with pytest.raises(DeviceRegistrationConflictError, match="already registered"):
        register_device(
            Registry(),
            "buoy-1",
            DeviceRegistrationCommand(device_id="device-a", sensor_channel="A"),
        )


def test_update_device_status_application_service_returns_updated_device() -> None:
    class Registry:
        def update_device_status(self, buoy_id, device_id, update):
            return DeviceSnapshot(
                buoy_id=buoy_id,
                device_id=device_id,
                sensor_channel="A",
                status=update.status,
                registered_at=datetime.now(timezone.utc),
                last_seen_at=None,
            )

    update = SimpleNamespace(status="maintenance")

    result = update_device_status(Registry(), "buoy-1", "device-a", update)

    assert result.device_id == "device-a"
    assert result.status == "maintenance"


def test_update_device_status_application_service_rejects_missing_device() -> None:
    class Registry:
        def update_device_status(self, buoy_id, device_id, update):
            return None

    with pytest.raises(DeviceNotFound, match="Device not found"):
        update_device_status(Registry(), "buoy-1", "missing", SimpleNamespace(status="active"))


def test_update_device_status_rejects_foreign_device_snapshot() -> None:
    class Registry:
        def update_device_status(self, buoy_id, device_id, update):
            return DeviceSnapshot(
                buoy_id="other-buoy",
                device_id=device_id,
                sensor_channel="A",
                status=update.status,
                registered_at=datetime.now(timezone.utc),
            )

    with pytest.raises(DeviceNotFound, match="Device not found"):
        update_device_status(
            Registry(), "buoy-1", "device-a", DeviceStatusCommand(status="inactive")
        )


def test_update_device_status_use_case_checks_buoy_before_device() -> None:
    calls = []

    class Registry:
        def buoy_exists(self, buoy_id):
            calls.append(("buoy_exists", buoy_id))
            return True

        def update_device_status(self, buoy_id, device_id, update):
            calls.append(("update_device_status", buoy_id, device_id, update))
            return DeviceSnapshot(
                buoy_id=buoy_id,
                device_id=device_id,
                sensor_channel="A",
                status=update.status,
                registered_at=datetime.now(timezone.utc),
            )

    result = update_device_status_for_buoy(
        Registry(), "buoy-1", "device-a", "maintenance"
    )

    assert result is not None
    assert result.status == "maintenance"
    assert [call[0] for call in calls] == ["buoy_exists", "update_device_status"]


def test_update_device_status_use_case_skips_update_for_unknown_buoy() -> None:
    class Registry:
        def buoy_exists(self, buoy_id):
            return False

        def update_device_status(self, *args):
            raise AssertionError("unknown buoy must not update a device")

    assert (
        update_device_status_for_buoy(
            Registry(), "missing", "device-a", "active"
        )
        is None
    )


def test_record_device_heartbeat_updates_registry_with_supplied_time() -> None:
    class Registry:
        def get_device_snapshot(self, device_id):
            return DeviceSnapshot(
                device_id=device_id,
                buoy_id="buoy-1",
                sensor_channel="A",
                registered_at=seen_at,
                last_seen_at=None,
            )

        def mark_device_seen_by_id(self, device_id, seen_at):
            return DeviceSnapshot(
                device_id=device_id,
                buoy_id="buoy-1",
                sensor_channel="A",
                registered_at=seen_at,
                last_seen_at=seen_at,
            )

    seen_at = datetime(2026, 9, 8, tzinfo=timezone.utc)
    device, timestamp = record_device_heartbeat(Registry(), "buoy-1", "device-a", seen_at)

    assert timestamp == seen_at
    assert device.last_seen_at == seen_at


def test_record_device_heartbeat_rejects_foreign_device() -> None:
    class Registry:
        def get_device_snapshot(self, device_id):
            return DeviceSnapshot(
                device_id=device_id,
                buoy_id="other-buoy",
                sensor_channel="A",
                registered_at=datetime(2026, 9, 8, tzinfo=timezone.utc),
            )

        def mark_device_seen_by_id(self, device_id, seen_at):
            raise AssertionError("foreign devices must not update their heartbeat")

    with pytest.raises(DeviceOwnershipError, match="Device not found"):
        record_device_heartbeat(Registry(), "buoy-1", "device-a")


def test_record_device_heartbeat_rejects_mismatched_sensor_channel() -> None:
    class Registry:
        def get_device_snapshot(self, device_id):
            return DeviceSnapshot(
                device_id=device_id,
                buoy_id="buoy-1",
                sensor_channel="A",
                registered_at=datetime(2026, 9, 8, tzinfo=timezone.utc),
            )

        def mark_device_seen_by_id(self, device_id, seen_at):
            raise AssertionError("mismatched channels must not update the heartbeat")

    with pytest.raises(ValueError, match="must match physical device channel A"):
        record_device_heartbeat(
            Registry(), "buoy-1", "device-a", sensor_channels=("A", "B")
        )


def test_stale_age_seconds_returns_age_only_after_threshold() -> None:
    now = datetime(2026, 9, 8, 12, 0, tzinfo=timezone.utc)

    assert stale_age_seconds("active", now - timedelta(seconds=61), 60, now) == 61
    assert stale_age_seconds("active", now - timedelta(seconds=60), 60, now) is None


def test_stale_age_seconds_ignores_inactive_or_never_seen_buoys() -> None:
    now = datetime(2026, 9, 8, 12, 0, tzinfo=timezone.utc)

    assert stale_age_seconds("maintenance", now - timedelta(hours=1), 60, now) is None
    assert stale_age_seconds("active", None, 60, now) is None


@pytest.mark.parametrize("max_age_seconds", [0, -1, float("nan"), float("inf")])
def test_stale_age_seconds_rejects_invalid_maximum_age(max_age_seconds: float) -> None:
    now = datetime(2026, 10, 8, tzinfo=timezone.utc)

    with pytest.raises(ValueError, match="Maximum buoy age.*positive finite number"):
        stale_age_seconds("active", now, max_age_seconds, now)
