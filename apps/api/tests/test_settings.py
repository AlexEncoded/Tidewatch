import pytest

from app.config.settings import (
    configured_maintenance_webhook_url,
    configured_sensor_staleness_thresholds,
    configured_wave_max_gnss_hdop,
    maintenance_notification_lease_seconds,
    maintenance_notification_max_attempts,
    telemetry_job_lease_seconds,
    telemetry_job_max_attempts,
    telemetry_job_poll_seconds,
    telemetry_ingestion_is_queued,
)


def test_telemetry_ingestion_defaults_to_synchronous_mode(monkeypatch) -> None:
    monkeypatch.delenv("TELEMETRY_INGESTION_MODE", raising=False)

    assert telemetry_ingestion_is_queued() is False


def test_telemetry_ingestion_mode_is_case_insensitive(monkeypatch) -> None:
    monkeypatch.setenv("TELEMETRY_INGESTION_MODE", "QUEUED")

    assert telemetry_ingestion_is_queued() is True


def test_unknown_telemetry_ingestion_mode_remains_synchronous(monkeypatch) -> None:
    monkeypatch.setenv("TELEMETRY_INGESTION_MODE", "unknown")

    assert telemetry_ingestion_is_queued() is False


def test_maintenance_webhook_url_is_optional(monkeypatch) -> None:
    monkeypatch.delenv("MAINTENANCE_WEBHOOK_URL", raising=False)

    assert configured_maintenance_webhook_url() is None


def test_maintenance_webhook_url_returns_configured_value(monkeypatch) -> None:
    monkeypatch.setenv("MAINTENANCE_WEBHOOK_URL", "https://hooks.example.test/tidewatch")

    assert configured_maintenance_webhook_url() == "https://hooks.example.test/tidewatch"


def test_wave_gnss_hdop_filter_is_optional_and_validated(monkeypatch) -> None:
    monkeypatch.delenv("WAVE_MAX_GNSS_HDOP", raising=False)
    assert configured_wave_max_gnss_hdop() is None

    monkeypatch.setenv("WAVE_MAX_GNSS_HDOP", "2.5")
    assert configured_wave_max_gnss_hdop() == 2.5

    for value in ("", "invalid", "nan", "inf", "0", "-1"):
        monkeypatch.setenv("WAVE_MAX_GNSS_HDOP", value)
        assert configured_wave_max_gnss_hdop() is None


def test_sensor_staleness_thresholds_are_optional_and_family_specific(monkeypatch) -> None:
    monkeypatch.delenv("SENSOR_STALENESS_THRESHOLDS_SECONDS", raising=False)
    assert configured_sensor_staleness_thresholds() == {}

    monkeypatch.setenv(
        "SENSOR_STALENESS_THRESHOLDS_SECONDS",
        '{"temperature": 300, "ph": 1800}',
    )
    assert configured_sensor_staleness_thresholds() == {
        "temperature": 300.0,
        "ph": 1800.0,
    }


@pytest.mark.parametrize(
    "value",
    [
        "not-json",
        "[]",
        '{"unknown_sensor": 60}',
        '{"temperature": 0}',
        '{"temperature": -1}',
        '{"temperature": NaN}',
        '{"temperature": true}',
    ],
)
def test_sensor_staleness_thresholds_reject_invalid_configuration(
    monkeypatch, value: str
) -> None:
    monkeypatch.setenv("SENSOR_STALENESS_THRESHOLDS_SECONDS", value)

    with pytest.raises(ValueError, match="SENSOR_STALENESS_THRESHOLDS_SECONDS|positive finite"):
        configured_sensor_staleness_thresholds()


def test_maintenance_worker_settings_use_defaults_for_invalid_values(monkeypatch) -> None:
    monkeypatch.setenv("MAINTENANCE_NOTIFICATION_LEASE_SECONDS", "invalid")
    monkeypatch.setenv("MAINTENANCE_NOTIFICATION_MAX_ATTEMPTS", "invalid")

    assert maintenance_notification_lease_seconds() == 30
    assert maintenance_notification_max_attempts() == 5


def test_maintenance_worker_settings_enforce_minimums(monkeypatch) -> None:
    monkeypatch.setenv("MAINTENANCE_NOTIFICATION_LEASE_SECONDS", "2")
    monkeypatch.setenv("MAINTENANCE_NOTIFICATION_MAX_ATTEMPTS", "0")

    assert maintenance_notification_lease_seconds() == 10
    assert maintenance_notification_max_attempts() == 1


def test_telemetry_worker_settings_default_and_validate_values(monkeypatch) -> None:
    monkeypatch.delenv("TELEMETRY_JOB_LEASE_SECONDS", raising=False)
    monkeypatch.delenv("TELEMETRY_JOB_MAX_ATTEMPTS", raising=False)
    monkeypatch.delenv("TELEMETRY_JOB_POLL_SECONDS", raising=False)
    assert telemetry_job_lease_seconds() == 300
    assert telemetry_job_max_attempts() == 5
    assert telemetry_job_poll_seconds() == 2.0

    monkeypatch.setenv("TELEMETRY_JOB_LEASE_SECONDS", "invalid")
    monkeypatch.setenv("TELEMETRY_JOB_MAX_ATTEMPTS", "0")
    monkeypatch.setenv("TELEMETRY_JOB_POLL_SECONDS", "nan")
    assert telemetry_job_lease_seconds() == 300
    assert telemetry_job_max_attempts() == 1
    assert telemetry_job_poll_seconds() == 2.0


def test_telemetry_worker_poll_interval_enforces_minimum(monkeypatch) -> None:
    monkeypatch.setenv("TELEMETRY_JOB_POLL_SECONDS", "0")

    assert telemetry_job_poll_seconds() == 0.1
