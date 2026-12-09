"""Shared helpers for preserving physical-device telemetry provenance."""

from ...domain.telemetry.provenance import resolve_telemetry_device_id


def with_device_provenance(
    reading_data: dict,
    batch_device_id: str | None,
) -> dict:
    """Return a copy with the batch device when no owner is explicit."""
    normalized = dict(reading_data)
    normalized["device_id"] = resolve_telemetry_device_id(
        normalized.get("device_id"), batch_device_id
    )
    return normalized
