"""FastAPI application composition root."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
import time

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.base import RequestResponseEndpoint

from ..application.fleet.availability_metrics import initialize_availability_metrics
from ..application.fleet.device_health import summarize_device_health_for_buoy
from ..application.fleet.movement_analysis import analyze_movement_for_buoy
from ..application.maintenance.ports import MaintenanceEvaluators
from ..application.maintenance.notification_ports import (
    MaintenanceNotificationQueueMetricsPublisher,
    MaintenanceNotificationQueueMetricsReader,
    MaintenanceNotificationQueueMetricsUnavailable,
)
from ..application.maintenance.notification_queue_metrics import (
    refresh_maintenance_notification_queue_metrics,
)
from ..application.analytics.temperature_analysis import (
    analyze_temperature_samples_for_alert,
)
from ..application.sensors.battery_health import build_battery_health_snapshot
from ..application.sensors.sensor_health import evaluate_sensor_health_snapshot
from ..application.fleet.device_heartbeat import record_device_heartbeat
from ..application.fleet.movement_metrics import record_buoy_movement_metrics
from ..application.sensors.battery_ingestion import record_battery_reading
from ..application.sensors.sensor_reading_metrics import record_sensor_reading_metrics
from ..application.sensors.sensor_snapshot_factory import DomainSensorTelemetrySnapshotFactory
from ..application.system.ports import SystemMetricsRefresher
from ..application.telemetry.ports import (
    TelemetryBatchCollaborators,
    TelemetryQueueMetricsPublisher,
    TelemetryQueueMetricsReader,
    TelemetryQueueMetricsUnavailable,
)
from ..application.telemetry.queue_metrics import refresh_telemetry_queue_metrics
from ..adapters.postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from ..adapters.postgres.fleet.device_repository import DeviceRepository
from ..adapters.opentelemetry.tracing import configure_telemetry
from ..adapters.postgres.shared.database import SessionLocal
from ..adapters.prometheus.fleet_metrics import PrometheusFleetMetrics
from ..adapters.prometheus.http_request_metrics import PrometheusHttpRequestMetrics
from ..adapters.prometheus.sensor_staleness_metrics import (
    initialize_sensor_staleness_threshold_metrics,
)
from ..adapters.http.routers.alerts import router as alerts_router
from ..adapters.http.routers.acoustic import router as acoustic_router
from ..adapters.http.routers.ambient_light import router as ambient_light_router
from ..adapters.http.routers.analytics import router as analytics_router
from ..adapters.http.routers.battery import router as battery_router
from ..adapters.http.routers.buoys import router as buoys_router
from ..adapters.http.routers.devices import router as devices_router
from ..adapters.http.routers.flow import router as flow_router
from ..adapters.http.routers.ingestion import router as ingestion_router
from ..adapters.http.routers.maintenance import router as maintenance_router
from ..adapters.http.routers.marine_water import router as marine_water_router
from ..adapters.http.routers.motion import router as motion_router
from ..adapters.http.routers.quality import router as quality_router
from ..adapters.http.routers.sensor_health import router as sensor_health_router
from ..adapters.http.routers.system import router as system_router
from ..adapters.http.routers.water_quality import router as water_quality_router
from ..adapters.http.routers.weather import router as weather_router
from ..config.settings import configured_sensor_staleness_thresholds


logger = logging.getLogger("tidewatch.api")


class _SystemMetricsRefresher:
    """Coordinate queue metrics owned by separate application contexts."""

    def __init__(
        self,
        telemetry_reader: TelemetryQueueMetricsReader,
        telemetry_publisher: TelemetryQueueMetricsPublisher,
        maintenance_reader: MaintenanceNotificationQueueMetricsReader,
        maintenance_publisher: MaintenanceNotificationQueueMetricsPublisher,
    ) -> None:
        self.telemetry_reader = telemetry_reader
        self.telemetry_publisher = telemetry_publisher
        self.maintenance_reader = maintenance_reader
        self.maintenance_publisher = maintenance_publisher

    def refresh(self) -> None:
        try:
            refresh_telemetry_queue_metrics(
                self.telemetry_reader, self.telemetry_publisher
            )
        except TelemetryQueueMetricsUnavailable:
            logger.exception("telemetry_queue_metrics_refresh_failed")
        try:
            refresh_maintenance_notification_queue_metrics(
                self.maintenance_reader, self.maintenance_publisher
            )
        except MaintenanceNotificationQueueMetricsUnavailable:
            logger.exception("maintenance_notification_queue_metrics_refresh_failed")


def _create_system_metrics_refresher(
    telemetry_reader: TelemetryQueueMetricsReader,
    telemetry_publisher: TelemetryQueueMetricsPublisher,
    maintenance_reader: MaintenanceNotificationQueueMetricsReader,
    maintenance_publisher: MaintenanceNotificationQueueMetricsPublisher,
) -> SystemMetricsRefresher:
    return _SystemMetricsRefresher(
        telemetry_reader,
        telemetry_publisher,
        maintenance_reader,
        maintenance_publisher,
    )


def create_app() -> FastAPI:
    """Create the API and compose its HTTP, startup, and observability adapters."""
    http_request_metrics = PrometheusHttpRequestMetrics()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        thresholds = configured_sensor_staleness_thresholds()
        try:
            with SessionLocal() as session:
                buoys = BuoyRegistryRepository(session).list_buoy_snapshots()
                initialize_availability_metrics(
                    buoys,
                    DeviceRepository(session).list_all_device_snapshots(),
                    PrometheusFleetMetrics(),
                )
                initialize_sensor_staleness_threshold_metrics(
                    thresholds, [buoy.buoy_id for buoy in buoys]
                )
        except SQLAlchemyError:
            logger.exception("availability_metrics_initialization_failed")
            initialize_sensor_staleness_threshold_metrics(thresholds)
        yield

    app = FastAPI(
        title="Tidewatch API",
        description="API for monitoring autonomous ocean buoys.",
        version="0.2.0",
        lifespan=lifespan,
    )
    app.state.otel_enabled = configure_telemetry(app)
    app.state.maintenance_evaluators = MaintenanceEvaluators(
        sensor_health=evaluate_sensor_health_snapshot,
        battery_health=build_battery_health_snapshot,
        movement=analyze_movement_for_buoy,
        device_health=summarize_device_health_for_buoy,
    )
    app.state.temperature_alert_analyzer = analyze_temperature_samples_for_alert
    app.state.telemetry_batch_collaborators = TelemetryBatchCollaborators(
        snapshot_factory=DomainSensorTelemetrySnapshotFactory(),
        record_battery=record_battery_reading,
        record_heartbeat=record_device_heartbeat,
        record_sensor_metrics=record_sensor_reading_metrics,
        record_movement=record_buoy_movement_metrics,
    )
    app.state.system_metrics_refresher_factory = _create_system_metrics_refresher
    for router in (
        devices_router,
        flow_router,
        buoys_router,
        ingestion_router,
        analytics_router,
        battery_router,
        quality_router,
        alerts_router,
        acoustic_router,
        sensor_health_router,
        ambient_light_router,
        marine_water_router,
        motion_router,
        water_quality_router,
        weather_router,
        maintenance_router,
        system_router,
    ):
        app.include_router(router)

    @app.middleware("http")
    async def request_logging_middleware(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        started_at = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
        http_request_metrics.record_request(
            request.method, response.status_code, duration_ms / 1000
        )
        logger.info(
            "http_request method=%s path=%s status_code=%s duration_ms=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:8080"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["*"],
    )
    return app
