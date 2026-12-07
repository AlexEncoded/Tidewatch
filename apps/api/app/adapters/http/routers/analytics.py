"""HTTP routes for buoy analytics."""

from collections.abc import Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ....application.fleet.movement_analysis import analyze_movement_for_buoy
from ....application.analytics.pressure_analysis import analyze_pressure_for_buoy
from ....application.analytics.temperature_analysis import (
    analyze_temperature_for_buoy,
    analyze_temperature_samples_for_alert,
)
from ....application.maintenance.temperature_alerts import find_temperature_anomalies
from ....application.analytics.wave_analysis import analyze_and_publish_wave_for_buoy
from ....application.analytics.analysis_queries import (
    BuoyAnalysisReader,
    analyze_if_buoy_exists,
)
from ..fleet_dependencies import get_movement_analysis_reader
from ..analytics_dependencies import (
    get_pressure_analysis_reader,
    get_wave_analysis_reader,
    get_wave_analysis_metrics,
    get_temperature_analysis_reader,
    get_temperature_alerts_reader,
)
from ....application.fleet.ports import MovementAnalysisReader
from ....application.analytics.ports import (
    PressureAnalysisReader,
    TemperatureAnalysisReader,
    WaveAnalysisMetrics,
    WaveAnalysisReader,
)
from ....application.maintenance.alert_ports import TemperatureAlertsReader
from ..schemas.analytics import (
    MovementAnalysis,
    PressureAnalysis,
    TemperatureAlert,
    TemperatureAnalysis,
    WaveAnalysis,
)
from ....config.settings import configured_wave_imu_factor, configured_wave_max_gnss_hdop
router = APIRouter()
AnalysisT = TypeVar("AnalysisT")


def _analyze_buoy(
    reader: BuoyAnalysisReader,
    buoy_id: str,
    analyze: Callable[[], AnalysisT],
) -> AnalysisT:
    result = analyze_if_buoy_exists(reader, buoy_id, analyze)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found"
        )
    return result


@router.get("/api/v1/buoys/{buoy_id}/pressure-analysis", response_model=PressureAnalysis, tags=["pressure"])
def pressure_analysis(
    buoy_id: str,
    window: int = Query(default=50, ge=1, le=500),
    reader: PressureAnalysisReader = Depends(get_pressure_analysis_reader),
) -> PressureAnalysis:
    result = _analyze_buoy(
        reader, buoy_id, lambda: analyze_pressure_for_buoy(reader, buoy_id, window)
    )
    return PressureAnalysis.model_validate(result, from_attributes=True)


@router.get("/api/v1/buoys/{buoy_id}/movement-analysis", response_model=MovementAnalysis, tags=["buoys"])
def buoy_movement_analysis(
    buoy_id: str,
    window: int = Query(default=100, ge=2, le=500),
    reader: MovementAnalysisReader = Depends(get_movement_analysis_reader),
) -> MovementAnalysis:
    result = _analyze_buoy(
        reader, buoy_id, lambda: analyze_movement_for_buoy(reader, buoy_id, window)
    )
    return MovementAnalysis.model_validate(result, from_attributes=True)


@router.get("/api/v1/buoys/{buoy_id}/wave-analysis", response_model=WaveAnalysis, tags=["analytics"])
def buoy_wave_analysis(
    buoy_id: str,
    window: int = Query(default=100, ge=2, le=500),
    reader: WaveAnalysisReader = Depends(get_wave_analysis_reader),
    metrics: WaveAnalysisMetrics = Depends(get_wave_analysis_metrics),
) -> WaveAnalysis:
    result = analyze_and_publish_wave_for_buoy(
        reader,
        metrics,
        buoy_id,
        window,
        configured_wave_imu_factor(),
        configured_wave_max_gnss_hdop(),
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found"
        )
    return WaveAnalysis.model_validate(result, from_attributes=True)


@router.get(
    "/api/v1/buoys/{buoy_id}/temperature-analysis",
    response_model=TemperatureAnalysis,
    tags=["temperature"],
)
def temperature_analysis(
    buoy_id: str,
    threshold: float = Query(default=2.0, gt=0, le=20),
    window: int = Query(default=50, ge=1, le=500),
    reader: TemperatureAnalysisReader = Depends(get_temperature_analysis_reader),
) -> TemperatureAnalysis:
    result = _analyze_buoy(
        reader,
        buoy_id,
        lambda: analyze_temperature_for_buoy(reader, buoy_id, window, threshold),
    )
    return TemperatureAnalysis.model_validate(result, from_attributes=True)


@router.get(
    "/api/v1/alerts/temperature",
    response_model=list[TemperatureAlert],
    tags=["alerts"],
)
def temperature_alerts(
    threshold: float = Query(default=2.0, gt=0, le=20),
    window: int = Query(default=50, ge=1, le=500),
    reader: TemperatureAlertsReader = Depends(get_temperature_alerts_reader),
) -> list[TemperatureAlert]:
    return [
        TemperatureAlert.model_validate(alert, from_attributes=True)
        for alert in find_temperature_anomalies(
            reader, analyze_temperature_samples_for_alert, threshold, window
        )
    ]
