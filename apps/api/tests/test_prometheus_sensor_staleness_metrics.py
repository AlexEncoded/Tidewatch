from app.adapters.prometheus.instruments import (
    sensor_freshness_monitoring_started_timestamp_seconds,
    sensor_staleness_threshold_seconds,
)
from app.adapters.prometheus.sensor_staleness_metrics import (
    initialize_sensor_staleness_threshold_metrics,
)


def test_sensor_staleness_threshold_metrics_publish_only_configured_families() -> None:
    previous_samples = [
        (sample.labels, sample.value)
        for metric in sensor_staleness_threshold_seconds.collect()
        for sample in metric.samples
    ]
    previous_baselines = [
        (sample.labels, sample.value)
        for metric in sensor_freshness_monitoring_started_timestamp_seconds.collect()
        for sample in metric.samples
    ]
    try:
        initialize_sensor_staleness_threshold_metrics(
            {"temperature": 300.0, "ph": 1800.0},
            ["buoy-a"],
            monitoring_started_at=123.0,
        )

        values = {
            sample.labels["sensor_family"]: sample.value
            for metric in sensor_staleness_threshold_seconds.collect()
            for sample in metric.samples
        }
        assert values == {"temperature": 300.0, "ph": 1800.0}
        baselines = {
            (
                sample.labels["buoy_id"],
                sample.labels["sensor_family"],
                sample.labels["sensor_channel"],
            ): sample.value
            for metric in sensor_freshness_monitoring_started_timestamp_seconds.collect()
            for sample in metric.samples
        }
        assert baselines == {
            ("buoy-a", family, channel): 123.0
            for family in ("temperature", "ph")
            for channel in ("A", "B")
        }

        initialize_sensor_staleness_threshold_metrics({"ph": 2400.0})
        values = {
            sample.labels["sensor_family"]: sample.value
            for metric in sensor_staleness_threshold_seconds.collect()
            for sample in metric.samples
        }
        assert values == {"ph": 2400.0}
    finally:
        sensor_staleness_threshold_seconds.clear()
        for labels, value in previous_samples:
            sensor_staleness_threshold_seconds.labels(**labels).set(value)
        sensor_freshness_monitoring_started_timestamp_seconds.clear()
        for labels, value in previous_baselines:
            sensor_freshness_monitoring_started_timestamp_seconds.labels(**labels).set(value)
