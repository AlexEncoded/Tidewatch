"""Compatibility export for the shared retry schedule."""

from ..shared.retry import retry_delay_seconds


telemetry_job_retry_delay_seconds = retry_delay_seconds

__all__ = ["telemetry_job_retry_delay_seconds"]
