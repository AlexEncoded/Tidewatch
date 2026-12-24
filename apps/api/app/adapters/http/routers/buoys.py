"""HTTP routes for core buoy operations."""

from collections.abc import Sequence
from csv import DictWriter
from datetime import datetime, timezone
from io import StringIO

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response

from ....application.fleet.buoy_location_update import update_buoy_location_and_publish_movement
from ....application.fleet.buoy_registration import register_buoy_and_publish_heartbeat
from ....application.fleet.movement_analysis import analyze_movement_if_buoy_exists
from ....application.fleet.buoy_locations import (
    BuoyLocationRecord,
    InvalidBuoyLocationTimeRange,
    list_buoy_locations as query_buoy_locations,
)
from ....application.fleet.fleet_locations import (
    list_fleet_locations,
)
from ....application.fleet.location_queries import InvalidLocationTimeRange
from ..fleet_dependencies import (
    get_fleet_location_reader,
    get_buoy_location_history_reader,
    get_buoy_summary_reader,
    get_buoy_status_registry,
    get_buoy_location_updater,
    get_buoy_registrar,
    get_movement_analysis_reader,
    get_fleet_metrics,
    get_stale_buoy_reader,
)
from ....application.fleet.ports import (
    BuoyLocationHistoryReader,
    BuoyLocationUpdater,
    BuoySummaryReader,
    BuoyStatusRegistry,
    StaleBuoyReader,
    BuoyRegistrar,
    FleetMetrics,
    FleetLocationReader,
)
from ....application.fleet.ports import MovementAnalysisReader
from ....application.fleet.buoy_status import update_buoy_status as change_buoy_status
from ....application.fleet.buoy_summaries import list_buoy_summaries
from ....application.fleet.stale_buoys import find_stale_buoys
from ..schemas.fleet_summary import BuoySummary
from ..schemas.fleet import (
    Buoy,
    BuoyCreate,
    BuoyHealth,
    BuoyLocationReading,
    BuoyLocationUpdate,
    BuoyStatusUpdate,
    MovementAnalysis,
)


router = APIRouter()


@router.get(
    "/api/v1/buoys/{buoy_id}/movement-analysis",
    response_model=MovementAnalysis,
    tags=["buoys"],
)
def buoy_movement_analysis(
    buoy_id: str,
    window: int = Query(default=100, ge=2, le=500),
    reader: MovementAnalysisReader = Depends(get_movement_analysis_reader),
) -> MovementAnalysis:
    result = analyze_movement_if_buoy_exists(reader, buoy_id, window)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return MovementAnalysis.model_validate(result, from_attributes=True)


def _read_buoy_locations(
    reader: BuoyLocationHistoryReader,
    buoy_id: str,
    limit: int,
    since: datetime | None,
    until: datetime | None,
) -> Sequence[BuoyLocationRecord] | None:
    try:
        return query_buoy_locations(reader, buoy_id, limit, since, until)
    except InvalidBuoyLocationTimeRange as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from None


@router.post("/api/v1/buoys", response_model=Buoy, status_code=status.HTTP_201_CREATED, tags=["buoys"])
def create_buoy(
    payload: BuoyCreate,
    registrar: BuoyRegistrar = Depends(get_buoy_registrar),
    metrics: FleetMetrics = Depends(get_fleet_metrics),
) -> Buoy:
    buoy = register_buoy_and_publish_heartbeat(
        registrar,
        metrics,
        payload.name,
        payload.latitude,
        payload.longitude,
    )
    return Buoy(
        id=buoy.buoy_id,
        name=buoy.name,
        latitude=buoy.latitude,
        longitude=buoy.longitude,
        status=buoy.status,
        last_seen_at=buoy.last_seen_at,
        created_at=buoy.created_at,
    )


@router.patch("/api/v1/buoys/{buoy_id}/status", response_model=Buoy, tags=["buoys"])
def update_buoy_status(
    buoy_id: str,
    payload: BuoyStatusUpdate,
    registry: BuoyStatusRegistry = Depends(get_buoy_status_registry),
) -> Buoy:
    buoy = change_buoy_status(
        registry, buoy_id, payload.status
    )
    if buoy is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return Buoy(
        id=buoy.buoy_id,
        name=buoy.name,
        latitude=buoy.latitude,
        longitude=buoy.longitude,
        status=buoy.status,
        last_seen_at=buoy.last_seen_at,
        created_at=buoy.created_at,
    )


@router.patch("/api/v1/buoys/{buoy_id}/location", response_model=Buoy, tags=["buoys"])
def update_buoy_location(
    buoy_id: str,
    payload: BuoyLocationUpdate,
    updater: BuoyLocationUpdater = Depends(get_buoy_location_updater),
    movement_reader: MovementAnalysisReader = Depends(get_movement_analysis_reader),
    metrics: FleetMetrics = Depends(get_fleet_metrics),
) -> Buoy:
    result = update_buoy_location_and_publish_movement(
        updater,
        movement_reader,
        metrics,
        buoy_id,
        payload.latitude,
        payload.longitude,
    )
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    buoy = result.buoy
    return Buoy(
        id=buoy.buoy_id,
        name=buoy.name,
        latitude=buoy.latitude,
        longitude=buoy.longitude,
        status=buoy.status,
        last_seen_at=buoy.last_seen_at,
        created_at=buoy.created_at,
    )


@router.get("/api/v1/buoys/stale", response_model=list[BuoyHealth], tags=["buoys"])
def stale_buoys(
    max_age_minutes: float = Query(default=30, gt=0, le=10080),
    reader: StaleBuoyReader = Depends(get_stale_buoy_reader),
) -> list[BuoyHealth]:
    return [
        BuoyHealth(
            buoy_id=buoy.buoy_id,
            buoy_name=buoy.name,
            status=buoy.status,
            last_seen_at=buoy.last_seen_at,
            age_seconds=buoy.age_seconds,
            is_stale=True,
        )
        for buoy in find_stale_buoys(reader, max_age_minutes * 60)
    ]


@router.get("/api/v1/buoys", response_model=list[BuoySummary], tags=["buoys"])
def list_buoys(
    reader: BuoySummaryReader = Depends(get_buoy_summary_reader),
) -> list[BuoySummary]:
    return [
        BuoySummary(
            buoy=Buoy(
                id=summary.buoy.buoy_id,
                name=summary.buoy.name,
                latitude=summary.buoy.latitude,
                longitude=summary.buoy.longitude,
                status=summary.buoy.status,
                last_seen_at=summary.buoy.last_seen_at,
                created_at=summary.buoy.created_at,
            ),
            **{
                field_name: reading
                for family, channels in summary.latest_readings.items()
                for field_name, reading in (
                    (f"latest_{family}", channels["latest"]),
                    (f"latest_{family}_a", channels["A"]),
                    (f"latest_{family}_b", channels["B"]),
                )
            }
        )
        for summary in list_buoy_summaries(reader)
    ]


@router.get(
    "/api/v1/buoys/{buoy_id}/locations",
    response_model=list[BuoyLocationReading],
    tags=["buoys"],
)
def list_buoy_locations(
    buoy_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    reader: BuoyLocationHistoryReader = Depends(get_buoy_location_history_reader),
) -> Sequence[BuoyLocationRecord]:
    locations = _read_buoy_locations(reader, buoy_id, limit, since, until)
    if locations is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    return locations


@router.get(
    "/api/v1/buoys/{buoy_id}/locations/export",
    response_class=Response,
    tags=["buoys"],
)
def export_buoy_locations(
    buoy_id: str,
    limit: int = Query(default=500, ge=1, le=5000),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    reader: BuoyLocationHistoryReader = Depends(get_buoy_location_history_reader),
) -> Response:
    locations = _read_buoy_locations(reader, buoy_id, limit, since, until)
    if locations is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Buoy not found")
    output = StringIO()
    fieldnames = [
        "buoy_id",
        "latitude",
        "longitude",
        "measured_at",
        "altitude_meters",
        "speed_mps",
        "velocity_east_mps",
        "velocity_north_mps",
        "velocity_up_mps",
        "hdop",
        "satellites",
        "device_id",
    ]
    writer = DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for location in locations:
        writer.writerow(
            {
                "buoy_id": location.buoy_id,
                "latitude": location.latitude,
                "longitude": location.longitude,
                "measured_at": location.measured_at.isoformat(),
                "altitude_meters": location.altitude_meters,
                "speed_mps": location.speed_mps,
                "velocity_east_mps": location.velocity_east_mps,
                "velocity_north_mps": location.velocity_north_mps,
                "velocity_up_mps": location.velocity_up_mps,
                "hdop": location.hdop,
                "satellites": location.satellites,
                "device_id": location.device_id,
            }
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{buoy_id}-locations.csv"'},
    )


@router.get(
    "/api/v1/locations/export",
    response_class=Response,
    tags=["telemetry"],
)
def export_fleet_locations(
    limit: int = Query(default=5000, ge=1, le=50000),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    reader: FleetLocationReader = Depends(get_fleet_location_reader),
) -> Response:
    try:
        locations = list_fleet_locations(reader, limit, since, until)
    except InvalidLocationTimeRange as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    output = StringIO()
    fieldnames = [
        "buoy_id",
        "latitude",
        "longitude",
        "measured_at",
        "altitude_meters",
        "speed_mps",
        "velocity_east_mps",
        "velocity_north_mps",
        "velocity_up_mps",
        "hdop",
        "satellites",
        "device_id",
    ]
    writer = DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for location in locations:
        writer.writerow(
            {
                "buoy_id": location.buoy_id,
                "latitude": location.latitude,
                "longitude": location.longitude,
                "measured_at": location.measured_at.isoformat(),
                "altitude_meters": location.altitude_meters,
                "speed_mps": location.speed_mps,
                "velocity_east_mps": location.velocity_east_mps,
                "velocity_north_mps": location.velocity_north_mps,
                "velocity_up_mps": location.velocity_up_mps,
                "hdop": location.hdop,
                "satellites": location.satellites,
                "device_id": location.device_id,
            }
        )
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="tidewatch-locations.csv"'},
    )
