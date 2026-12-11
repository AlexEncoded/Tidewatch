"""Runtime configuration read by the API composition root and adapters."""

import json
import os
from math import isfinite
from typing import cast

from ..domain.analytics.wave import (
    DEFAULT_IMU_WAVE_HEIGHT_FACTOR,
    MAX_IMU_WAVE_HEIGHT_FACTOR,
    MIN_IMU_WAVE_HEIGHT_FACTOR,
)
from ..domain.shared.sensor_family import SensorFamily, VALID_SENSOR_FAMILIES


def configured_sensor_staleness_thresholds() -> dict[SensorFamily, float]:
    """Return optional per-family stale-reading limits configured as JSON."""
    raw_value = os.getenv("SENSOR_STALENESS_THRESHOLDS_SECONDS", "").strip()
    if not raw_value:
        return {}
    try:
        configured = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "SENSOR_STALENESS_THRESHOLDS_SECONDS must be a JSON object"
        ) from exc
    if not isinstance(configured, dict):
        raise ValueError("SENSOR_STALENESS_THRESHOLDS_SECONDS must be a JSON object")

    unknown_families = set(configured).difference(VALID_SENSOR_FAMILIES)
    if unknown_families:
        raise ValueError(
            "Unknown sensor families in SENSOR_STALENESS_THRESHOLDS_SECONDS: "
            + ", ".join(sorted(str(family) for family in unknown_families))
        )

    thresholds: dict[SensorFamily, float] = {}
    for family, value in configured.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(
                "Sensor staleness thresholds must be positive finite seconds: "
                f"{family}"
            )
        try:
            threshold_seconds = float(value)
        except OverflowError as exc:
            raise ValueError(
                "Sensor staleness thresholds must be positive finite seconds: "
                f"{family}"
            ) from exc
        if not isfinite(threshold_seconds) or threshold_seconds <= 0:
            raise ValueError(
                "Sensor staleness thresholds must be positive finite seconds: "
                f"{family}"
            )
        thresholds[cast(SensorFamily, family)] = threshold_seconds
    return thresholds


def configured_wave_imu_factor() -> float:
    """Return the bounded experimental IMU calibration factor."""
    try:
        value = float(
            os.getenv(
                "WAVE_IMU_WAVE_HEIGHT_FACTOR",
                str(DEFAULT_IMU_WAVE_HEIGHT_FACTOR),
            )
        )
    except ValueError:
        return DEFAULT_IMU_WAVE_HEIGHT_FACTOR
    if not isfinite(value):
        return DEFAULT_IMU_WAVE_HEIGHT_FACTOR
    return max(MIN_IMU_WAVE_HEIGHT_FACTOR, min(MAX_IMU_WAVE_HEIGHT_FACTOR, value))


def configured_wave_max_gnss_hdop() -> float | None:
    """Return the optional positive HDOP ceiling for wave-analysis GNSS fixes."""
    configured_value = os.getenv("WAVE_MAX_GNSS_HDOP", "").strip()
    if not configured_value:
        return None
    try:
        value = float(configured_value)
    except ValueError:
        return None
    return value if isfinite(value) and value > 0 else None


def telemetry_ingestion_is_queued() -> bool:
    """Return whether telemetry ingestion is configured to use the queue."""
    return os.getenv("TELEMETRY_INGESTION_MODE", "sync").lower() == "queued"


def configured_maintenance_webhook_url() -> str | None:
    """Return the configured maintenance notification endpoint, if any."""
    value = os.getenv("MAINTENANCE_WEBHOOK_URL")
    return value if value else None


def maintenance_notification_lease_seconds() -> int:
    """Return a valid maintenance-job lease, defaulting to 30 seconds."""
    return _configured_positive_integer(
        "MAINTENANCE_NOTIFICATION_LEASE_SECONDS", default=30, minimum=10
    )


def maintenance_notification_max_attempts() -> int:
    """Return a valid delivery-attempt limit, defaulting to five attempts."""
    return _configured_positive_integer(
        "MAINTENANCE_NOTIFICATION_MAX_ATTEMPTS", default=5, minimum=1
    )


def _configured_positive_integer(name: str, *, default: int, minimum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        return default
    return max(minimum, value)


def telemetry_job_lease_seconds() -> int:
    """Return the telemetry-job lease in seconds (default 300, minimum 1)."""
    return _configured_positive_integer(
        "TELEMETRY_JOB_LEASE_SECONDS", default=300, minimum=1
    )


def telemetry_job_max_attempts() -> int:
    """Return the maximum telemetry-job attempts (default 5, minimum 1)."""
    return _configured_positive_integer(
        "TELEMETRY_JOB_MAX_ATTEMPTS", default=5, minimum=1
    )


def telemetry_job_poll_seconds() -> float:
    """Return a finite worker poll interval in seconds (default 2, minimum 0.1)."""
    try:
        value = float(os.getenv("TELEMETRY_JOB_POLL_SECONDS", "2"))
    except ValueError:
        return 2.0
    if not isfinite(value):
        return 2.0
    return max(0.1, value)
