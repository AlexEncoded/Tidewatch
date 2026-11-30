from datetime import datetime, timezone

from prometheus_client import generate_latest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.application.fleet.availability_metrics import initialize_availability_metrics
from app.adapters.postgres.shared.database import Base
from app.adapters.postgres.fleet.entities import BuoyEntity, DeviceEntity
from app.adapters.postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from app.adapters.postgres.fleet.device_repository import DeviceRepository
from app.adapters.prometheus.fleet_metrics import PrometheusFleetMetrics


def test_initialize_availability_metrics_includes_unseen_registered_entities() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    buoy_id = "availability-seed-test"
    device_id = "availability-seed-device"
    seen_buoy_id = "availability-recent-device-test"
    seen_device_id = "availability-recent-device"
    buoy_seen_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
    device_seen_at = datetime(2026, 1, 2, tzinfo=timezone.utc)
    with Session(engine) as session:
        session.add(
            BuoyEntity(
                id=buoy_id,
                name="Seed test",
                status="active",
                last_seen_at=None,
                created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            )
        )
        session.flush()
        session.add(
            DeviceEntity(
                device_id=device_id,
                buoy_id=buoy_id,
                sensor_channel="A",
                status="active",
                registered_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                last_seen_at=None,
            )
        )
        session.add(
            BuoyEntity(
                id=seen_buoy_id,
                name="Recent device test",
                status="active",
                last_seen_at=buoy_seen_at,
                created_at=buoy_seen_at,
            )
        )
        session.flush()
        session.add(
            DeviceEntity(
                device_id=seen_device_id,
                buoy_id=seen_buoy_id,
                sensor_channel="B",
                status="active",
                registered_at=buoy_seen_at,
                last_seen_at=device_seen_at,
            )
        )
        session.commit()

        initialize_availability_metrics(
            BuoyRegistryRepository(session).list_buoy_snapshots(),
            DeviceRepository(session).list_all_device_snapshots(),
            PrometheusFleetMetrics(),
        )

    metrics = generate_latest().decode("utf-8")
    assert (
        f'tidewatch_buoy_last_seen_timestamp_seconds{{buoy_id="{buoy_id}"}} 0.0'
        in metrics
    )
    assert (
        'tidewatch_device_last_seen_timestamp_seconds'
        f'{{buoy_id="{buoy_id}",device_id="{device_id}",sensor_channel="A"}} 0.0'
    ) in metrics
    assert any(
        line.startswith(
            "tidewatch_buoy_last_seen_timestamp_seconds"
            f'{{buoy_id="{seen_buoy_id}"}} '
        )
        and float(line.rsplit(" ", 1)[1]) == device_seen_at.timestamp()
        for line in metrics.splitlines()
    )
    engine.dispose()
