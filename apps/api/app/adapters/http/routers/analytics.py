"""HTTP routes for buoy analytics."""

from collections.abc import Callable
from typing import TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ....application.analytics.battery_analysis import analyze_battery_for_buoy
from ....application.analytics.pressure_analysis import analyze_pressure_for_buoy
from ....application.analytics.temperature_analysis import (
    analyze_temperature_for_buoy,
)
from ....application.analytics.wave_analysis import analyze_and_publish_wave_for_buoy
from ....application.analytics.analysis_queries import (
    BuoyAnalysisReader,
    analyze_if_buoy_exists,
)
from ..analytics_dependencies import (
    get_battery_analysis_reader,
    get_pressure_analysis_reader,
    get_wave_analysis_reader,
    get_wave_analysis_metrics,
    get_temperature_analysis_reader,
)
from ....application.analytics.ports import (
    BatteryAnalysisReader,
    PressureAnalysisReader,
    TemperatureAnalysisReader,
    WaveAnalysisMetrics,
    WaveAnalysisReader,
)
from ..schemas.battery import BatteryAnalysis
from ..schemas.analytics import (
    PressureAnalysis,
    TemperatureAnalysis,
    WaveAnalysis,
)
from ....config.settings import configured_wave_imu_factor, configured_wave_max_gnss_hdop
router = APIRouter()
AnalysisT = TypeVar("AnalysisT")


@router.get(
    "/api/v1/buoys/{buoy_id}/battery-analysis",
    response_model=BatteryAnalysis,
    tags=["battery"],
)
def battery_analysis(
    buoy_id: str,
    device_id: str = Query(default="A", pattern="^(A|B)$"),
    window: int = Query(default=50, ge=1, le=500),
    reader: BatteryAnalysisReader = Depends(get_battery_analysis_reader),
) -> BatteryAnalysis:
    result = analyze_if_buoy_exists(
        reader,
        buoy_id,
        lambda: analyze_battery_for_buoy(reader, buoy_id, device_id, window),
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found"
        )
    return BatteryAnalysis.model_validate(result, from_attributes=True)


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
