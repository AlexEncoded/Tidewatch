from datetime import datetime, timezone

import pytest

from app.application.fleet.fleet_locations import list_fleet_locations
from app.application.fleet.location_queries import InvalidLocationTimeRange
from app.application.fleet.movement_metrics import record_buoy_movement_metrics
from app.domain.fleet.location import LocationTelemetrySnapshot


class FakeFleetLocationReader:
    def __init__(self) -> None:
        self.query = None

    def list_all_locations(self, limit, since=None, until=None):
        self.query = (limit, since, until)
        return [
            LocationTelemetrySnapshot(
                buoy_id="buoy-1",
                latitude=12.0,
                longitude=23.0,
                measured_at=datetime(2026, 9, 26, tzinfo=timezone.utc),
            )
        ]


def test_fleet_location_query_delegates_filters_to_reader_port() -> None:
    reader = FakeFleetLocationReader()
    since = datetime(2026, 9, 1, tzinfo=timezone.utc)
    until = datetime(2026, 9, 26, tzinfo=timezone.utc)

    locations = list_fleet_locations(reader, 100, since, until)

    assert reader.query == (100, since, until)
    assert len(locations) == 1
    assert locations[0].buoy_id == "buoy-1"


def test_fleet_location_query_rejects_invalid_range_before_reader_call() -> None:
    reader = FakeFleetLocationReader()
    since = datetime(2026, 9, 26, tzinfo=timezone.utc)
    until = datetime(2026, 9, 1, tzinfo=timezone.utc)

    with pytest.raises(InvalidLocationTimeRange):
        list_fleet_locations(reader, 100, since, until)

    assert reader.query is None


def test_movement_metrics_use_recent_location_history() -> None:
    class Reader:
        def __init__(self) -> None:
            self.query = None

        def list_locations(self, buoy_id, limit, since=None, until=None):
            self.query = (buoy_id, limit, since, until)
            return [
                LocationTelemetrySnapshot(
                    buoy_id=buoy_id,
                    latitude=0,
                    longitude=0.001,
                    measured_at=datetime(2026, 9, 1, 0, 1, tzinfo=timezone.utc),
                ),
                LocationTelemetrySnapshot(
                    buoy_id=buoy_id,
                    latitude=0,
                    longitude=0,
                    measured_at=datetime(2026, 9, 1, tzinfo=timezone.utc),
                ),
            ]

    class Metric:
        def __init__(self) -> None:
            self.labels_value = None
            self.value = None

        def labels(self, **labels):
            self.labels_value = labels
            return self

        def set(self, value):
            self.value = value

    class Metrics:
        def __init__(self) -> None:
            self.metric_value = Metric()
            self.name = None

        def metric(self, name):
            self.name = name
            return self.metric_value

    reader = Reader()
    metrics = Metrics()

    record_buoy_movement_metrics(reader, metrics, "buoy-1")

    assert reader.query == ("buoy-1", 50, None, None)
    assert metrics.name == "buoy_movement_speed_mps"
    assert metrics.metric_value.labels_value == {"buoy_id": "buoy-1"}
    assert metrics.metric_value.value == pytest.approx(1.853)
