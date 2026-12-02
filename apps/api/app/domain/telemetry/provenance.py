"""Rules for preserving device provenance in telemetry readings."""


def resolve_telemetry_device_id(
    reading_device_id: str | None,
    batch_device_id: str | None,
) -> str | None:
    """Prefer an explicit reading owner, falling back to the batch device."""
    return reading_device_id if reading_device_id is not None else batch_device_id
