"""HTTP routes for system health and observability endpoints."""

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from ..system_dependencies import (
    get_database_health_reader,
    get_metrics_scraper,
    get_system_metrics_refresher,
)
from ....application.system.ports import (
    DatabaseHealthReader,
    MetricsScraper,
    SystemMetricsRefresher,
)
from ....application.system.health import check_database_health


router = APIRouter()


@router.get("/health", tags=["system"])
def health(
    reader: DatabaseHealthReader = Depends(get_database_health_reader),
) -> dict[str, str]:
    check_database_health(reader)
    return {"status": "ok"}


@router.get("/metrics", include_in_schema=False)
def metrics(
    refresher: SystemMetricsRefresher = Depends(get_system_metrics_refresher),
    scraper: MetricsScraper = Depends(get_metrics_scraper),
) -> Response:
    refresher.refresh()
    return Response(
        content=scraper.render(),
        headers={"Content-Type": scraper.content_type},
    )
