"""HTTP contracts for maintenance issues and notification responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from ....domain.maintenance import MaintenanceIssueType, MaintenanceSeverity
from ....domain.maintenance.temperature_alert import (
    TemperatureAlertSeverity,
    TemperatureAlertStatus,
)


class MaintenanceIssue(BaseModel):
    buoy_id: str
    buoy_name: str
    issue_type: MaintenanceIssueType
    severity: MaintenanceSeverity
    message: str


class MaintenanceNotificationResult(BaseModel):
    job_id: str
    status: Literal["pending", "processing", "sent", "failed"]
    status_url: str
    issue_count: int


class MaintenanceNotificationJobStatus(BaseModel):
    job_id: str
    status: Literal["pending", "processing", "sent", "failed"]
    issue_count: int
    attempts: int
    created_at: datetime
    completed_at: datetime | None = None
    error: str | None = None


class TemperatureAlert(BaseModel):
    buoy_id: str
    buoy_name: str
    severity: TemperatureAlertSeverity
    temperature_celsius: float
    average_temperature: float
    created_at: datetime
    message: str


class StoredTemperatureAlert(TemperatureAlert):
    id: int
    status: TemperatureAlertStatus
    resolved_at: datetime | None = None
