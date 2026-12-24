"""HTTP contracts for telemetry analytics and temperature alerts."""

from pydantic import BaseModel

from ....domain.shared.analysis import AnalysisConfidence, SeaState
from ....domain.analytics.temperature import TemperatureTrend
from ....domain.analytics.wave import WaveConfidence


class PressureAnalysis(BaseModel):
    buoy_id: str
    sample_count: int
    latest_pressure_kpa: float | None = None
    average_pressure_kpa: float | None = None
    minimum_pressure_kpa: float | None = None
    maximum_pressure_kpa: float | None = None
    pressure_range_kpa: float | None = None
    estimated_wave_height_m: float | None = None
    confidence: AnalysisConfidence = "insufficient_data"
    sea_state: SeaState = "unknown"


class WaveAnalysis(BaseModel):
    buoy_id: str
    sample_count: int
    gnss_quality_eligible_sample_count: int = 0
    rejected_gnss_sample_count: int = 0
    rejected_gnss_satellite_sample_count: int = 0
    rejected_gnss_hdop_sample_count: int = 0
    gnss_vertical_range_m: float | None = None
    imu_vertical_acceleration_range_mps2: float | None = None
    estimated_wave_height_m: float | None = None
    estimated_period_seconds: float | None = None
    period_confidence: WaveConfidence = "insufficient_data"
    confidence: WaveConfidence = "insufficient_data"


class TemperatureAnalysis(BaseModel):
    buoy_id: str
    sample_count: int
    latest_temperature: float | None = None
    average_temperature: float | None = None
    minimum_temperature: float | None = None
    maximum_temperature: float | None = None
    change_celsius: float | None = None
    trend: TemperatureTrend = "insufficient_data"
    is_anomaly: bool = False
    anomaly_reason: str | None = None


class BatteryAnalysis(BaseModel):
    buoy_id: str
    device_id: str
    sample_count: int
    latest_percent: float | None = None
    oldest_percent: float | None = None
    change_percent: float | None = None
    discharge_rate_percent_per_hour: float | None = None
    estimated_hours_remaining: float | None = None
    confidence: AnalysisConfidence = "insufficient_data"
