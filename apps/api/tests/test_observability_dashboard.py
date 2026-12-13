import itertools
import json
import re
from pathlib import Path

from app.application.sensors.sensor_reading_metrics import _SENSOR_METRICS


def _dashboard() -> dict[str, object]:
    dashboard_path = (
        Path(__file__).resolve().parents[3]
        / "observability"
        / "grafana"
        / "dashboards"
        / "tidewatch-overview.json"
    )
    return json.loads(dashboard_path.read_text(encoding="utf-8"))


def test_sensor_reading_rate_dashboard_panel_covers_every_sensor_family() -> None:
    dashboard = _dashboard()
    panel = next(
        panel
        for panel in dashboard["panels"]
        if panel["title"] == "Sensor reading rate by family"
    )
    metric_names = {
        match.group(1)
        for target in panel["targets"]
        if (
            match := re.search(
                r"rate\((tidewatch_[a-z0-9_]+_readings_total)\[5m\]\)",
                target["expr"],
            )
        )
    }

    assert metric_names == {
        f"tidewatch_{metric}" for metric, _ in _SENSOR_METRICS.values()
    }


def test_grafana_dashboard_panels_do_not_overlap() -> None:
    panels = _dashboard()["panels"]
    for first, second in itertools.combinations(panels, 2):
        a = first["gridPos"]
        b = second["gridPos"]
        overlaps = (
            a["x"] < b["x"] + b["w"]
            and b["x"] < a["x"] + a["w"]
            and a["y"] < b["y"] + b["h"]
            and b["y"] < a["y"] + a["h"]
        )
        assert not overlaps, f"Panels {first['id']} and {second['id']} overlap"


def test_sensor_reading_age_panel_uses_last_ingested_timestamp() -> None:
    dashboard = _dashboard()
    panel = next(
        panel
        for panel in dashboard["panels"]
        if panel["title"] == "Time since last reading by sensor family"
    )

    assert panel["targets"][0]["expr"] == (
        "time() - tidewatch_sensor_last_reading_ingested_timestamp_seconds"
    )
    assert panel["targets"][0]["legendFormat"] == (
        "{{sensor_family}} / {{buoy_id}} / {{sensor_channel}}"
    )


def test_sensor_freshness_limit_panel_compares_age_with_configured_limit() -> None:
    dashboard = _dashboard()
    panel = next(
        panel
        for panel in dashboard["panels"]
        if panel["title"] == "Sensor freshness limit usage"
    )

    assert panel["targets"][0]["expr"] == "tidewatch:sensor_freshness_limit_ratio"
    assert panel["fieldConfig"]["defaults"]["unit"] == "percentunit"
    assert panel["fieldConfig"]["defaults"]["thresholds"]["steps"] == [
        {"color": "green", "value": None},
        {"color": "orange", "value": 0.8},
        {"color": "red", "value": 1},
    ]


def test_dashboard_lists_observed_sensor_families_without_freshness_limits() -> None:
    dashboard = _dashboard()
    panel = next(
        panel
        for panel in dashboard["panels"]
        if panel["title"] == "Sensor families without freshness limits"
    )

    assert panel["type"] == "table"
    assert panel["targets"][0]["expr"] == (
        "group by (sensor_family) (tidewatch_sensor_last_reading_ingested_timestamp_seconds "
        "unless on (sensor_family) tidewatch_sensor_staleness_threshold_seconds)"
    )
    assert panel["targets"][0]["instant"] is True


def test_device_radio_metrics_are_visible_in_grafana_dashboard() -> None:
    dashboard_path = (
        Path(__file__).resolve().parents[3]
        / "observability"
        / "grafana"
        / "dashboards"
        / "tidewatch-overview.json"
    )
    dashboard = json.loads(dashboard_path.read_text(encoding="utf-8"))
    panels = dashboard["panels"]
    panel_ids = [panel["id"] for panel in panels]
    panel_targets = {
        target["expr"]
        for panel in panels
        for target in panel.get("targets", [])
    }

    assert len(panel_ids) == len(set(panel_ids))
    assert "tidewatch_device_signal_strength_dbm" in panel_targets
    assert "tidewatch_device_signal_to_noise_ratio_db" in panel_targets


def test_wave_gnss_rejection_metrics_are_visible_in_grafana_dashboard() -> None:
    dashboard_path = (
        Path(__file__).resolve().parents[3]
        / "observability"
        / "grafana"
        / "dashboards"
        / "tidewatch-overview.json"
    )
    dashboard = json.loads(dashboard_path.read_text(encoding="utf-8"))
    panels = dashboard["panels"]
    panel = next(
        panel
        for panel in panels
        if panel["title"] == "GNSS fixes rejected by wave analysis"
    )

    assert panel["targets"][0]["expr"] == "tidewatch_wave_analysis_rejected_gnss_samples"
    assert panel["targets"][0]["legendFormat"] == "{{buoy_id}} / {{reason}}"
    rate_panel = next(
        panel
        for panel in panels
        if panel["title"] == "GNSS rejection rate in wave analysis"
    )
    assert rate_panel["targets"][0]["expr"] == "100 * tidewatch:wave_gnss_rejection_ratio"


def test_maintenance_notification_queue_metrics_are_visible_in_grafana_dashboard() -> None:
    dashboard = _dashboard()
    panels = dashboard["panels"]
    assert dashboard["version"] == 15

    expected_metrics = {
        "tidewatch_maintenance_notification_jobs{status=\"pending\"}",
        "tidewatch_maintenance_notification_oldest_pending_seconds",
        "tidewatch_maintenance_notification_jobs{status=\"failed\"}",
        "tidewatch_maintenance_notification_expired_leases",
        "tidewatch_maintenance_notification_retried_jobs",
        "tidewatch_maintenance_notification_metrics_collection_success",
        "tidewatch_maintenance_notification_jobs",
    }
    queue_panels = [
        panel
        for panel in panels
        if "maintenance notification" in panel["title"].lower()
        or "notification queue metrics" in panel["title"].lower()
    ]
    panel_metrics = {
        target["expr"]
        for panel in queue_panels
        for target in panel.get("targets", [])
    }

    assert len(queue_panels) == 7
    assert panel_metrics == expected_metrics
