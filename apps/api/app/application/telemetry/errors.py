"""Application errors exposed by telemetry ingestion use cases."""


class TelemetryBuoyNotFound(LookupError):
    """Raised when a telemetry batch references an unknown buoy."""


class TelemetryDeviceNotFound(LookupError):
    """Raised when a batch references an unknown or foreign device."""


class TelemetryBatchInvalid(ValueError):
    """Raised when a telemetry batch violates a device or sensor rule."""


class TelemetryIdempotencyConflict(ValueError):
    """Raised when an idempotency key is reused with a different payload."""
