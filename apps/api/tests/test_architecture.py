import ast
import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import get_type_hints

from app.domain.shared.sensor_telemetry import SensorTelemetrySnapshot
from app.domain.shared.reading_quality import latest_usable_reading
from app.domain.sensors.pressure import PressureTelemetrySnapshot
from app.domain.sensors.temperature import TemperatureTelemetrySnapshot
from app.domain.shared.battery import BatteryTelemetrySnapshot
from app.domain.sensors.battery import validate_battery_percentage
from app.domain.shared.location import LocationTelemetrySnapshot
from app.domain.sensors.imu import ImuTelemetrySnapshot
from app.domain.sensors.ambient_light import AmbientLightTelemetrySnapshot
from app.domain.sensors.wind import WindTelemetrySnapshot
from app.domain.sensors.marine_current import MarineCurrentTelemetrySnapshot
from app.domain.sensors.salinity import SalinityTelemetrySnapshot
from app.domain.sensors.turbidity import TurbidityTelemetrySnapshot
from app.domain.sensors.dissolved_oxygen import DissolvedOxygenTelemetrySnapshot
from app.domain.sensors.ph import PHTelemetrySnapshot
from app.domain.sensors.conductivity import ConductivityTelemetrySnapshot
from app.domain.sensors.chlorophyll_a import ChlorophyllATelemetrySnapshot
from app.domain.sensors.rainfall import RainfallTelemetrySnapshot
from app.domain.sensors.humidity import HumidityTelemetrySnapshot
from app.domain.sensors.air_temperature import AirTemperatureTelemetrySnapshot
from app.domain.sensors.atmospheric_pressure import AtmosphericPressureTelemetrySnapshot
from app.domain.sensors.acoustic_altimeter import AcousticAltimeterTelemetrySnapshot
from app.domain.sensors.underwater_acoustic import UnderwaterAcousticTelemetrySnapshot
from app.domain.shared.reading_quality import ReadingQuality
from app.domain.fleet.devices import SensorChannel
from app.adapters.http.schemas import telemetry as telemetry_schemas
from app.adapters.http.schemas.battery import BatteryReadingCreate

from app.application.fleet.ports import BuoySummaryReader
from app.application.maintenance.ports import MaintenanceReader
from app.application.system.ports import DatabaseHealthReader
from app.application.telemetry.ports import (
    TelemetryIngestionGateway,
    TelemetryIngestionJobStore,
    TelemetryIngestionWorkerStore,
)
from app.adapters.postgres.fleet.buoy_activity_repository import BuoyActivityRepository
from app.adapters.postgres.fleet.buoy_location_repository import BuoyLocationRepository
from app.adapters.postgres.fleet.buoy_registry_repository import BuoyRegistryRepository
from app.adapters.postgres.fleet.buoy_summary_repository import BuoySummaryRepository
from app.adapters.postgres.fleet.device_repository import DeviceRepository
from app.adapters.postgres.maintenance.temperature_alert_repository import TemperatureAlertRepository
from app.adapters.postgres.sensors.temperature_repository import TemperatureRepository
from app.adapters.postgres.sensors.pressure_repository import PressureRepository
from app.adapters.postgres.sensors.salinity_repository import SalinityRepository
from app.adapters.postgres.sensors.imu_repository import ImuRepository
from app.adapters.postgres.sensors.ambient_light_repository import AmbientLightRepository
from app.adapters.postgres.sensors.wind_repository import WindRepository
from app.adapters.postgres.sensors.marine_current_repository import MarineCurrentRepository
from app.adapters.postgres.sensors.turbidity_repository import TurbidityRepository
from app.adapters.postgres.sensors.dissolved_oxygen_repository import DissolvedOxygenRepository
from app.adapters.postgres.sensors.ph_repository import PHRepository
from app.adapters.postgres.sensors.conductivity_repository import ConductivityRepository
from app.adapters.postgres.sensors.chlorophyll_a_repository import ChlorophyllARepository
from app.adapters.postgres.sensors.rainfall_repository import RainfallRepository
from app.adapters.postgres.sensors.humidity_repository import HumidityRepository
from app.adapters.postgres.sensors.air_temperature_repository import AirTemperatureRepository
from app.adapters.postgres.sensors.atmospheric_pressure_repository import AtmosphericPressureRepository
from app.adapters.postgres.sensors.acoustic_altimeter_repository import AcousticAltimeterRepository
from app.adapters.postgres.sensors.underwater_acoustic_repository import UnderwaterAcousticRepository
from app.adapters.postgres.sensors.battery_repository import BatteryRepository
from app.adapters.postgres.sensors.sensor_health_repository import SensorHealthRepository
from app.adapters.postgres.telemetry.quality_summary_repository import QualitySummaryRepository
from app.adapters.postgres.telemetry.telemetry_ingestion import TelemetryIngestionRepository
from app.adapters.postgres.maintenance.maintenance_repository import MaintenanceRepository
from app.adapters.postgres.analytics.wave_analysis import WaveAnalysisRepository


API_APP = Path(__file__).parents[1] / "app"


def imported_sensor_domain_modules(source: str, path: Path) -> set[str]:
    imported_modules = set()
    tree = ast.parse(source)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(
                alias.name
                for alias in node.names
                if alias.name == "app.domain.sensors"
                or alias.name.startswith("app.domain.sensors.")
            )
            continue
        if not isinstance(node, ast.ImportFrom):
            continue

        if node.level:
            package_parts = [
                "app",
                *path.relative_to(API_APP).with_suffix("").parts[:-1],
            ]
            package_prefix = package_parts[: len(package_parts) - node.level + 1]
            resolved_module = ".".join(
                [*package_prefix, *(node.module or "").split(".")]
            ).rstrip(".")
        else:
            resolved_module = node.module or ""

        if resolved_module == "app.domain.sensors":
            imported_submodules = {
                alias.name
                for alias in node.names
                if (API_APP / "domain" / "sensors" / f"{alias.name}.py").is_file()
            }
            if imported_submodules:
                imported_modules.update(
                    f"{resolved_module}.{module}" for module in imported_submodules
                )
            else:
                imported_modules.add(resolved_module)
        elif resolved_module.startswith("app.domain.sensors."):
            imported_modules.add(resolved_module)
        elif resolved_module == "app.domain" and any(
            alias.name == "sensors" for alias in node.names
        ):
            imported_modules.add("app.domain.sensors")

    return imported_modules


def untyped_function_signatures(directory: Path) -> list[str]:
    untyped_signatures = []
    for source_file in directory.rglob("*.py"):
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            arguments = [
                *node.args.posonlyargs,
                *node.args.args,
                *node.args.kwonlyargs,
            ]
            if node.args.vararg is not None:
                arguments.append(node.args.vararg)
            if node.args.kwarg is not None:
                arguments.append(node.args.kwarg)
            missing_parameters = [
                argument.arg
                for argument in arguments
                if argument.arg not in {"self", "cls"}
                and argument.annotation is None
            ]
            if missing_parameters or node.returns is None:
                untyped_signatures.append(
                    f"{source_file.relative_to(API_APP)}:{node.lineno}:"
                    f"{node.name} (parameters={missing_parameters}, "
                    f"return={node.returns is None})"
                )
    return untyped_signatures


def test_legacy_analytics_adapter_module_is_removed() -> None:
    assert not (API_APP / "analytics.py").exists()


def test_prometheus_adapters_are_grouped_under_the_adapter_package() -> None:
    package = API_APP / "adapters" / "prometheus"

    assert package.is_dir()
    assert not list(API_APP.glob("prometheus_*.py"))
    assert (package / "instruments.py").is_file()
    assert not (API_APP / "availability_metrics.py").exists()
    assert not (API_APP / "metrics.py").exists()
    assert (API_APP / "application" / "fleet" / "availability_metrics.py").is_file()


def test_prometheus_adapters_do_not_depend_on_postgres_persistence() -> None:
    for path in (API_APP / "adapters" / "prometheus").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        imported_modules.update(
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )

        assert not any(
            module.split(".")[-1] == "postgres"
            or module.split(".")[-1].endswith("entities")
            or module == "sqlalchemy"
            or module.startswith("sqlalchemy.")
            for module in imported_modules
        ), path


def test_opentelemetry_adapter_is_grouped_under_the_adapter_package() -> None:
    package = API_APP / "adapters" / "opentelemetry"

    assert (package / "tracing.py").is_file()
    assert not (API_APP / "telemetry.py").exists()


def test_main_exports_the_application_from_the_composition_root() -> None:
    tree = ast.parse((API_APP / "main.py").read_text(encoding="utf-8"))
    imports_factory = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "composition.api"
        and any(alias.name == "create_app" for alias in node.names)
        for node in tree.body
    )
    creates_application = any(
        isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "app" for target in node.targets)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "create_app"
        for node in tree.body
    )

    assert imports_factory
    assert creates_application


def test_background_workers_are_grouped_under_the_workers_package() -> None:
    workers = API_APP / "workers"

    assert (workers / "telemetry_job_worker.py").is_file()
    assert (workers / "maintenance_notification_worker.py").is_file()
    assert (workers / "runtime.py").is_file()
    assert (API_APP / "composition" / "worker.py").is_file()
    assert not (API_APP / "telemetry_job_worker.py").exists()
    assert not (API_APP / "maintenance_notification_worker.py").exists()


def test_maintenance_webhook_transport_is_grouped_as_an_outbound_adapter() -> None:
    adapters = API_APP / "adapters"

    assert (adapters / "webhook" / "maintenance_notifications.py").is_file()
    assert not (adapters / "http" / "maintenance_notifications.py").exists()


def test_maintenance_worker_uses_the_application_transport_port() -> None:
    source = (API_APP / "workers" / "maintenance_notification_worker.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    imported_roots = {
        alias.name.split(".", maxsplit=1)[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }

    assert "httpx" not in imported_roots
    assert not any(
        module == "httpx" or module.startswith("httpx.")
        for module in imported_modules
    )
    assert "application.maintenance.notifications" in imported_modules


def test_maintenance_worker_depends_on_job_port_not_database_adapters() -> None:
    tree = ast.parse(
        (API_APP / "workers" / "maintenance_notification_worker.py").read_text(
            encoding="utf-8"
        )
    )
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }

    assert not any("adapters" in module.split(".") for module in imported_modules)
    assert not any("sqlalchemy" in module.split(".") for module in imported_modules)
    assert "application.maintenance.notification_ports" in imported_modules


def test_worker_handlers_depend_on_application_and_not_infrastructure() -> None:
    worker_directory = API_APP / "workers"
    worker_handlers = [
        path
        for path in worker_directory.glob("*.py")
        if path.name not in {"__init__.py", "runtime.py"}
    ]
    forbidden_imports = {
        "adapters",
        "domain",
        "fastapi",
        "httpx",
        "sqlalchemy",
    }

    assert worker_handlers
    for path in worker_handlers:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        imported_modules.update(
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )
        imported_parts = {
            part for module in imported_modules for part in module.split(".")
        }

        assert "application" in imported_parts, path.name
        assert not forbidden_imports.intersection(imported_parts), path.name


def test_telemetry_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    from app.adapters.postgres.telemetry.telemetry_ingestion import TelemetryIngestionRepository
    from app.adapters.postgres.telemetry.telemetry_jobs import TelemetryIngestionJobRepository
    from app.adapters.postgres.telemetry.telemetry_unit_of_work import (
        SQLAlchemyTelemetryBatchUnitOfWork,
    )

    expected_module = "app.adapters.postgres.telemetry"
    assert TelemetryIngestionRepository.__module__.startswith(expected_module)
    assert TelemetryIngestionJobRepository.__module__.startswith(expected_module)
    assert SQLAlchemyTelemetryBatchUnitOfWork.__module__.startswith(expected_module)
    assert (API_APP / "adapters" / "postgres" / "telemetry" / "__init__.py").is_file()
    assert not (API_APP / "telemetry_ingestion_repository.py").exists()
    assert not (API_APP / "telemetry_ingestion_job_repository.py").exists()
    assert not (API_APP / "sqlalchemy_telemetry_unit_of_work.py").exists()


def test_telemetry_ingestion_adapter_depends_on_ports_not_other_adapters() -> None:
    modules = imported_modules(
        API_APP / "adapters" / "postgres" / "telemetry" / "telemetry_ingestion.py"
    )

    assert not any(
        module.startswith("app.adapters.postgres.") for module in modules
    )


def test_maintenance_adapter_depends_on_ports_not_other_adapters() -> None:
    modules = imported_modules(
        API_APP / "adapters" / "postgres" / "maintenance" / "maintenance_repository.py"
    )

    assert not any(
        module.startswith("app.adapters.postgres.") for module in modules
    )


def test_quality_summary_adapter_depends_on_ports_not_other_adapters() -> None:
    source = (
        API_APP / "adapters" / "postgres" / "telemetry" / "quality_summary_repository.py"
    ).read_text(encoding="utf-8")
    tree = ast.parse(source)

    assert not any(
        isinstance(node, ast.ImportFrom)
        and node.module is not None
        and "sensors.entities" in node.module
        for node in ast.walk(tree)
    )


def test_temperature_alert_adapter_depends_on_ports_not_other_adapters() -> None:
    modules = imported_modules(
        API_APP / "adapters" / "postgres" / "maintenance" / "temperature_alert_repository.py"
    )

    assert not any(
        module.startswith("app.adapters.postgres.") for module in modules
    )


def test_buoy_summary_adapter_depends_on_ports_not_other_adapters() -> None:
    modules = imported_modules(
        API_APP / "adapters" / "postgres" / "fleet" / "buoy_summary_repository.py"
    )

    assert not any(
        module.startswith("app.adapters.postgres.") for module in modules
    )


def test_wave_analysis_adapter_depends_on_ports_not_other_adapters() -> None:
    modules = imported_modules(
        API_APP / "adapters" / "postgres" / "analytics" / "wave_analysis.py"
    )

    assert not any(
        module.startswith("app.adapters.postgres.") for module in modules
    )


def test_legacy_models_facade_module_is_removed() -> None:
    assert not (API_APP / "models.py").exists()


def test_empty_legacy_telemetry_domain_module_is_removed() -> None:
    assert not (API_APP / "domain" / "telemetry.py").exists()


def test_maintenance_domain_types_are_grouped_by_context() -> None:
    maintenance = API_APP / "domain" / "maintenance"

    assert (maintenance / "policy.py").is_file()
    assert (maintenance / "notification_job.py").is_file()
    assert (maintenance / "temperature_alert.py").is_file()
    assert (API_APP / "application" / "maintenance" / "issue_builder.py").is_file()
    assert not (maintenance / "issues.py").exists()
    assert not (API_APP / "domain" / "maintenance_issues.py").exists()
    assert not (API_APP / "domain" / "maintenance_notification_job.py").exists()
    assert not (API_APP / "domain" / "temperature_alert.py").exists()


def test_shared_domain_primitives_are_grouped_under_shared() -> None:
    shared = API_APP / "domain" / "shared"

    for module in ("analysis.py", "deltas.py", "directions.py", "time_rules.py", "vectors.py"):
        assert (shared / module).is_file()
        assert not (API_APP / "domain" / module).exists()


def test_fleet_domain_types_are_grouped_by_context() -> None:
    fleet = API_APP / "domain" / "fleet"

    for module in (
        "buoy.py",
        "devices.py",
        "device_health.py",
        "location.py",
        "movement.py",
        "staleness.py",
    ):
        assert (fleet / module).is_file()
        assert not (API_APP / "domain" / module).exists()


def test_sensor_health_domain_types_are_grouped_by_context() -> None:
    sensors = API_APP / "domain" / "sensors"

    for module in (
        "reading_quality.py",
        "sensor_completeness.py",
        "sensor_family.py",
        "sensor_health.py",
        "sensor_health_analysis.py",
        "sensor_health_rules.py",
        "sensor_selection.py",
        "sensor_status.py",
        "sensor_telemetry.py",
        "battery.py",
        "battery_health.py",
        "acoustic_altimeter.py",
        "air_temperature.py",
        "ambient_light.py",
        "atmospheric_pressure.py",
        "chlorophyll_a.py",
        "conductivity.py",
        "dissolved_oxygen.py",
        "humidity.py",
        "imu.py",
        "marine_current.py",
        "ph.py",
        "pressure.py",
        "rainfall.py",
        "salinity.py",
        "temperature.py",
        "turbidity.py",
        "underwater_acoustic.py",
        "wind.py",
    ):
        assert (sensors / module).is_file()
        assert not (API_APP / "domain" / module).exists()


def test_sensor_ingestion_services_are_grouped_by_context() -> None:
    application = API_APP / "application"
    sensors = application / "sensors"
    modules = (
        "acoustic_altimeter_ingestion.py",
        "air_temperature_ingestion.py",
        "ambient_light_ingestion.py",
        "atmospheric_pressure_ingestion.py",
        "chlorophyll_a_ingestion.py",
        "conductivity_ingestion.py",
        "dissolved_oxygen_ingestion.py",
        "humidity_ingestion.py",
        "marine_current_ingestion.py",
        "motion_ingestion.py",
        "ph_ingestion.py",
        "pressure_ingestion.py",
        "rainfall_ingestion.py",
        "salinity_ingestion.py",
        "temperature_ingestion.py",
        "turbidity_ingestion.py",
        "underwater_acoustic_ingestion.py",
        "wind_ingestion.py",
    )

    for module in modules:
        assert (sensors / module).is_file()
        assert not (application / module).exists()


def test_battery_application_services_are_grouped_by_sensor_context() -> None:
    application = API_APP / "application"
    sensors = application / "sensors"

    for module in (
        "battery_errors.py",
        "battery_health.py",
        "battery_ingestion.py",
        "battery_ports.py",
        "battery_queries.py",
    ):
        assert (sensors / module).is_file()
        assert not (application / module).exists()


def test_analytics_domain_types_are_grouped_by_context() -> None:
    analytics = API_APP / "domain" / "analytics"

    for module in ("wave.py", "wave_calibration.py", "wave_direction_experiment.py"):
        assert (analytics / module).is_file()
        assert not (API_APP / "domain" / module).exists()


def test_fleet_persistence_entities_are_grouped_by_context() -> None:
    from app.adapters.postgres.sensors.entities import BatteryReadingEntity
    from app.adapters.postgres.fleet.entities import (
        BuoyEntity,
        BuoyLocationReadingEntity,
        DeviceEntity,
    )

    assert BuoyEntity.__module__ == "app.adapters.postgres.fleet.entities"
    assert DeviceEntity.__module__ == "app.adapters.postgres.fleet.entities"
    assert BuoyLocationReadingEntity.__module__ == "app.adapters.postgres.fleet.entities"
    assert BatteryReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert not (API_APP / "adapters" / "postgres" / "fleet_entities.py").exists()
    assert not (API_APP / "adapters" / "postgres" / "sensor_entities.py").exists()
    modules = imported_modules(API_APP / "adapters" / "postgres" / "fleet" / "entities.py")
    assert not any(module.startswith("app.adapters.postgres.sensors") for module in modules)
    assert set(BuoyEntity.__mapper__.relationships.keys()) == {
        "battery_readings",
        "devices",
        "location_readings",
    }
    assert (
        BuoyEntity.__mapper__.relationships["battery_readings"].mapper.class_
        is BatteryReadingEntity
    )


def test_maintenance_alert_entity_resolves_fleet_relationship_by_name() -> None:
    from app.adapters.postgres.fleet.entities import BuoyEntity
    from app.adapters.postgres.maintenance.alert_entities import TemperatureAlertEntity

    modules = imported_modules(
        API_APP / "adapters" / "postgres" / "maintenance" / "alert_entities.py"
    )

    assert not any(module.startswith("app.adapters.postgres.fleet") for module in modules)
    assert TemperatureAlertEntity.__mapper__.relationships["buoy"].mapper.class_ is BuoyEntity


def test_orm_entity_modules_are_grouped_under_postgres_adapters() -> None:
    modules = (
        "maintenance/alert_entities.py",
        "fleet/entities.py",
        "maintenance/maintenance_entities.py",
        "sensors/entities.py",
        "telemetry/telemetry_entities.py",
    )

    for module in modules:
        assert (API_APP / "adapters" / "postgres" / module).is_file()
        if "/" in module:
            assert not (API_APP / "adapters" / "postgres" / Path(module).name).exists()
        assert not (API_APP / module).exists()


def test_sqlalchemy_database_configuration_is_grouped_with_postgres_adapters() -> None:
    assert (API_APP / "adapters" / "postgres" / "shared" / "database.py").is_file()
    assert not (API_APP / "adapters" / "postgres" / "database.py").exists()
    assert not (API_APP / "database.py").exists()


def test_dependency_wiring_is_grouped_under_the_composition_package() -> None:
    assert (API_APP / "composition" / "dependencies.py").is_file()
    assert not (API_APP / "adapter_dependencies.py").exists()


def test_runtime_settings_are_grouped_under_config() -> None:
    assert (API_APP / "config" / "settings.py").is_file()
    assert not (API_APP / "settings.py").exists()


def test_http_inbound_adapters_are_grouped_under_http_adapter_package() -> None:
    routers = API_APP / "adapters" / "http" / "routers"
    schemas = API_APP / "adapters" / "http" / "schemas"
    expected = {
        "alerts.py",
        "analytics.py",
        "battery.py",
        "buoys.py",
        "devices.py",
        "ingestion.py",
        "maintenance.py",
        "quality.py",
        "sensor_health.py",
        "system.py",
    }

    assert routers.is_dir()
    assert schemas.is_dir()
    assert expected.issubset({path.name for path in routers.glob("*.py")})
    assert not (API_APP / "routers").exists()
    assert not (API_APP / "schemas").exists()


def test_dependency_facade_reexports_context_specific_providers() -> None:
    from app.adapters.http import fleet_dependencies
    from app.adapters.http import sensor_dependencies
    from app.adapters.http import telemetry_dependencies
    from app.adapters.http import analytics_dependencies
    from app.adapters.http import operations_dependencies
    from app.adapters.http import maintenance_dependencies
    from app.composition import dependencies

    assert (
        dependencies.get_maintenance_reader
        is maintenance_dependencies.get_maintenance_reader
    )
    assert (
        dependencies.get_temperature_alert_analyzer
        is maintenance_dependencies.get_temperature_alert_analyzer
    )
    assert (
        dependencies.get_quality_summary_reader
        is operations_dependencies.get_quality_summary_reader
    )
    assert (
        dependencies.get_temperature_telemetry_gateway
        is sensor_dependencies.get_temperature_telemetry_gateway
    )
    assert (
        dependencies.get_telemetry_ingestion_gateway
        is telemetry_dependencies.get_telemetry_ingestion_gateway
    )
    assert (
        dependencies.get_telemetry_batch_collaborators
        is telemetry_dependencies.get_telemetry_batch_collaborators
    )
    from app.adapters.http import system_dependencies

    assert (
        dependencies.get_maintenance_notification_queue_metrics_reader
        is system_dependencies.get_maintenance_notification_queue_metrics_reader
    )
    assert (
        dependencies.get_maintenance_notification_queue_metrics_publisher
        is system_dependencies.get_maintenance_notification_queue_metrics_publisher
    )
    assert (
        dependencies.get_system_metrics_refresher
        is system_dependencies.get_system_metrics_refresher
    )
    assert dependencies.get_buoy_summary_reader is fleet_dependencies.get_buoy_summary_reader
    assert (
        dependencies.get_wave_analysis_reader
        is analytics_dependencies.get_wave_analysis_reader
    )
    assert (
        dependencies.get_battery_analysis_reader
        is analytics_dependencies.get_battery_analysis_reader
    )

    providers = {
        name: provider
        for name, provider in vars(dependencies).items()
        if name.startswith("get_")
    }
    assert providers
    assert all(
        provider.__module__.startswith("app.adapters.http.")
        for provider in providers.values()
    )


def test_sensor_orm_mappings_keep_foreign_keys_without_fleet_relationships() -> None:
    from app.adapters.postgres.sensors import entities as sensor_entities

    sensor_mappings = [
        mapping
        for mapping in vars(sensor_entities).values()
        if getattr(mapping, "__module__", None) == sensor_entities.__name__
        and hasattr(mapping, "__table__")
        and mapping is not sensor_entities.BatteryReadingEntity
    ]

    assert sensor_mappings
    assert set(sensor_entities.BatteryReadingEntity.__mapper__.relationships.keys()) == {"buoy"}
    for mapping in sensor_mappings:
        assert not mapping.__mapper__.relationships
        assert mapping.__table__.c.buoy_id.foreign_keys
        assert {
            foreign_key.target_fullname
            for foreign_key in mapping.__table__.c.buoy_id.foreign_keys
        } == {"buoys.id"}


def test_buoy_summary_adapter_consumes_domain_snapshots_not_orm_entities() -> None:
    source = (API_APP / "adapters" / "postgres" / "fleet" / "buoy_summary_repository.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    imported_names = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    called_attributes = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }

    assert "buoy_snapshot" not in imported_names
    assert "list_buoy_snapshots" in called_attributes


def test_buoy_registry_keeps_orm_entity_queries_private() -> None:
    source = (API_APP / "adapters" / "postgres" / "fleet" / "buoy_registry_repository.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    registry_class = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "BuoyRegistryRepository"
    )
    method_names = {
        node.name for node in registry_class.body if isinstance(node, ast.FunctionDef)
    }

    assert "get_buoy" not in method_names
    assert "list_buoys" not in method_names
    assert "_get_buoy_entity" in method_names
    assert "_list_buoy_entities" in method_names
    assert "list_buoy_snapshots" in method_names
    assert "list_buoy_identities" in method_names


def test_device_repository_keeps_orm_entity_queries_private() -> None:
    source = (API_APP / "adapters" / "postgres" / "fleet" / "device_repository.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    repository_class = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "DeviceRepository"
    )
    method_names = {
        node.name
        for node in repository_class.body
        if isinstance(node, ast.FunctionDef)
    }

    assert {"create_device", "list_devices", "get_device", "mark_device_seen"}.isdisjoint(
        method_names
    )
    assert "get_device_snapshot" in method_names
    assert "list_device_snapshots" in method_names
    assert "create_device_snapshot" in method_names


def test_public_repository_contracts_do_not_expose_orm_entities() -> None:
    for path in API_APP.rglob("*_repository.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for repository in (
            node for node in tree.body if isinstance(node, ast.ClassDef)
        ):
            for method in (
                node
                for node in repository.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and not node.name.startswith("_")
            ):
                annotations = [method.returns]
                arguments = [
                    argument.annotation
                    for argument in (
                        *method.args.posonlyargs,
                        *method.args.args,
                        *method.args.kwonlyargs,
                    )
                ]
                if method.args.vararg is not None:
                    arguments.append(method.args.vararg.annotation)
                if method.args.kwarg is not None:
                    arguments.append(method.args.kwarg.annotation)
                annotations.extend(arguments)
                exposed_entities = {
                    name.id
                    for annotation in annotations
                    if annotation is not None
                    for name in ast.walk(annotation)
                    if isinstance(name, ast.Name) and name.id.endswith("Entity")
                }
                assert not exposed_entities, (
                    f"{path.name}.{repository.name}.{method.name} exposes "
                    f"ORM entities: {sorted(exposed_entities)}"
                )


def test_location_ingestion_gateway_returns_domain_snapshot_not_orm_entity() -> None:
    source = (API_APP / "adapters" / "postgres" / "telemetry" / "telemetry_ingestion.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)
    imported_names = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    add_location = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "add_location"
    )

    assert "BuoyLocationReadingEntity" not in imported_names
    assert isinstance(add_location.returns, ast.Name)
    assert add_location.returns.id == "LocationTelemetrySnapshot"


def test_domain_and_application_layers_avoid_framework_and_persistence_imports() -> None:
    for layer in ("domain", "application"):
        for path in (API_APP / layer).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            imported_modules = {
                node.module
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom) and node.module is not None
            }
            imported_modules.update(
                alias.name
                for node in ast.walk(tree)
                if isinstance(node, ast.Import)
                for alias in node.names
            )
            imported_roots = {
                alias.name.split(".", maxsplit=1)[0]
                for node in ast.walk(tree)
                if isinstance(node, ast.Import)
                for alias in node.names
            }

            assert not imported_roots.intersection(
                {
                    "sqlalchemy",
                    "fastapi",
                    "pydantic",
                    "prometheus_client",
                    "database",
                }
            ), path
            assert not any(
                "adapters" in module.split(".")
                or "workers" in module.split(".")
                or module.split(".")[-1].endswith("entities")
                or module.split(".")[-1] == "schemas"
                or module.split(".")[-1] == "settings"
                or module.split(".")[-1] == "routers"
                or "composition" in module.split(".")
                or module.split(".")[-1].endswith("_adapter")
                or module in {"fastapi", "sqlalchemy"}
                or module.startswith("prometheus_client")
                or module.split(".")[-1].endswith("_repository")
                for module in imported_modules
            ), path


def test_external_adapters_do_not_depend_on_http_routers_or_schemas() -> None:
    forbidden_modules = {"routers", "schemas"}
    inbound_routers = API_APP / "adapters" / "http" / "routers"

    for path in (API_APP / "adapters").rglob("*.py"):
        if inbound_routers in path.parents:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        imported_modules.update(
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )

        assert not any(
            forbidden_modules.intersection(module.split("."))
            for module in imported_modules
        ), path


def test_external_adapters_depend_on_application_ports_not_use_cases() -> None:
    inbound_routers = API_APP / "adapters" / "http" / "routers"
    for path in (API_APP / "adapters").rglob("*.py"):
        if inbound_routers in path.parents:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }

        application_imports = [
            module
            for module in imported_modules
            if "application" in module.split(".")
        ]
        assert all(
            module.split(".")[-1].endswith("_ports")
            or module == "application.shared.metrics"
            or module.endswith(".application.shared.metrics")
            or module.endswith((".fleet.ports", ".analytics.ports", ".telemetry.ports", ".maintenance.ports", ".system.ports"))
            for module in application_imports
        ), path


def test_http_routers_do_not_call_application_ports_directly() -> None:
    port_suffixes = (
        "Reader",
        "Gateway",
        "Registry",
        "Updater",
        "Registrar",
        "Store",
        "Metrics",
        "Publisher",
        "Writer",
        "Scraper",
    )

    for path in (API_APP / "adapters" / "http" / "routers").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in (
            node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
        ):
            port_parameters = {
                argument.arg
                for argument in (
                    *function.args.posonlyargs,
                    *function.args.args,
                    *function.args.kwonlyargs,
                )
                if isinstance(argument.annotation, ast.Name)
                and argument.annotation.id.endswith(port_suffixes)
            }
            direct_port_calls = [
                node
                for node in ast.walk(function)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in port_parameters
                and not (
                    node.func.value.id == "scraper" and node.func.attr == "render"
                )
            ]

            assert not direct_port_calls, f"{path}:{function.name} calls an application port"


def test_http_routers_import_providers_from_public_or_http_adapters() -> None:
    for path in (API_APP / "adapters" / "http" / "routers").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        composition_imports = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module is not None
            and "composition" in node.module.split(".")
        }

        assert not composition_imports, path
        http_provider_imports = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module is not None
            and node.module.endswith("_dependencies")
        }
        assert http_provider_imports <= {
            "system_dependencies",
            "fleet_dependencies",
            "sensor_dependencies",
            "telemetry_dependencies",
            "analytics_dependencies",
            "operations_dependencies",
            "maintenance_dependencies",
        }, path


def test_http_routers_do_not_import_orm_entities_or_sqlalchemy() -> None:
    for path in (API_APP / "adapters" / "http" / "routers").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        imported_roots = {
            alias.name.split(".", maxsplit=1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }

        assert "sqlalchemy" not in imported_roots, path
        assert not any(
            module.split(".")[-1].endswith("entities")
            or module.split(".")[-1] == "sqlalchemy"
            for module in imported_modules
        ), path


def test_http_routers_do_not_read_process_environment_directly() -> None:
    for path in (API_APP / "adapters" / "http" / "routers").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported_roots = {
            alias.name.split(".", maxsplit=1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        imported_roots.update(
            node.module.split(".", maxsplit=1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        )

        assert "os" not in imported_roots, path


def test_sensor_adapters_delegate_buoy_heartbeat_to_fleet_repository() -> None:
    for module_name in (
        "temperature_repository.py",
        "pressure_repository.py",
        "salinity_repository.py",
        "dissolved_oxygen_repository.py",
        "conductivity_repository.py",
        "ph_repository.py",
        "chlorophyll_a_repository.py",
        "turbidity_repository.py",
        "rainfall_repository.py",
        "humidity_repository.py",
        "air_temperature_repository.py",
        "atmospheric_pressure_repository.py",
        "wind_repository.py",
        "marine_current_repository.py",
        "imu_repository.py",
        "acoustic_altimeter_repository.py",
        "underwater_acoustic_repository.py",
        "ambient_light_repository.py",
        "battery_repository.py",
    ):
        adapter_directory = API_APP / "adapters" / "postgres" / "sensors"
        tree = ast.parse((adapter_directory / module_name).read_text(encoding="utf-8"))
        called_attributes = {
            node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        assert "get_buoy" not in called_attributes
        assert "mark_buoy_seen_by_id" in called_attributes


def test_sensor_adapters_use_application_buoy_activity_port() -> None:
    for module_name in (
        "temperature_repository.py",
        "pressure_repository.py",
        "salinity_repository.py",
        "turbidity_repository.py",
        "dissolved_oxygen_repository.py",
        "ph_repository.py",
        "conductivity_repository.py",
        "chlorophyll_a_repository.py",
        "rainfall_repository.py",
        "humidity_repository.py",
        "air_temperature_repository.py",
        "atmospheric_pressure_repository.py",
        "wind_repository.py",
        "marine_current_repository.py",
        "imu_repository.py",
        "acoustic_altimeter_repository.py",
        "underwater_acoustic_repository.py",
        "ambient_light_repository.py",
        "sensor_health_repository.py",
        "battery_repository.py",
    ):
        source = (
            API_APP / "adapters" / "postgres" / "sensors" / module_name
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        ]

        assert any(
            node.module == "application.shared.buoy_activity_ports" and node.level == 4
            for node in imports
        ), module_name
        assert not any(
            node.module == "fleet.buoy_registry_repository" and node.level == 2
            for node in imports
        ), module_name


def test_weather_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    modules = (
        "rainfall_repository.py",
        "humidity_repository.py",
        "air_temperature_repository.py",
        "atmospheric_pressure_repository.py",
    )

    for module in modules:
        assert (API_APP / "adapters" / "postgres" / "sensors" / module).is_file()
        assert not (API_APP / "adapters" / "postgres" / module).exists()
        assert not (API_APP / module).exists()


def test_water_quality_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    modules = (
        "salinity_repository.py",
        "dissolved_oxygen_repository.py",
        "conductivity_repository.py",
        "ph_repository.py",
        "chlorophyll_a_repository.py",
        "turbidity_repository.py",
    )

    for module in modules:
        assert (API_APP / "adapters" / "postgres" / "sensors" / module).is_file()
        assert not (API_APP / "adapters" / "postgres" / module).exists()
        assert not (API_APP / module).exists()


def test_motion_and_light_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    modules = ("imu_repository.py", "ambient_light_repository.py")

    for module in modules:
        assert (API_APP / "adapters" / "postgres" / "sensors" / module).is_file()
        assert not (API_APP / "adapters" / "postgres" / module).exists()
        assert not (API_APP / module).exists()


def test_core_environment_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    modules = ("temperature_repository.py", "pressure_repository.py")

    for module in modules:
        assert (API_APP / "adapters" / "postgres" / "sensors" / module).is_file()
        assert not (API_APP / "adapters" / "postgres" / module).exists()
        assert not (API_APP / module).exists()


def test_sensor_health_postgres_adapter_is_grouped_under_sensors() -> None:
    module = "sensor_health_repository.py"
    assert (API_APP / "adapters" / "postgres" / "sensors" / module).is_file()
    assert not (API_APP / "adapters" / "postgres" / module).exists()
    assert not (API_APP / module).exists()


def test_quality_summary_postgres_adapter_is_grouped_under_telemetry() -> None:
    module = "quality_summary_repository.py"
    assert (API_APP / "adapters" / "postgres" / "telemetry" / module).is_file()
    assert not (API_APP / "adapters" / "postgres" / module).exists()
    assert not (API_APP / module).exists()


def test_sensor_telemetry_repository_collection_is_grouped_under_sensors() -> None:
    module = "sensor_telemetry_repositories.py"
    assert (API_APP / "adapters" / "postgres" / "sensors" / module).is_file()
    assert not (API_APP / "adapters" / "postgres" / module).exists()


def test_battery_and_temperature_alert_adapters_are_grouped_under_postgres() -> None:
    assert (API_APP / "adapters" / "postgres" / "sensors" / "battery_repository.py").is_file()
    assert not (API_APP / "adapters" / "postgres" / "battery_repository.py").exists()
    assert (API_APP / "adapters" / "postgres" / "maintenance" / "temperature_alert_repository.py").is_file()
    assert not (API_APP / "adapters" / "postgres" / "temperature_alert_repository.py").exists()
    assert not (API_APP / "battery_repository.py").exists()


def test_fleet_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    fleet = API_APP / "adapters" / "postgres" / "fleet"
    modules = (
        "buoy_activity_repository.py",
        "buoy_location_repository.py",
        "buoy_registry_repository.py",
        "buoy_summary_repository.py",
        "device_repository.py",
    )

    for module in modules:
        assert (fleet / module).is_file()
        assert not (API_APP / "adapters" / "postgres" / module).exists()
        assert not (API_APP / module).exists()


def test_maintenance_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    modules = (
        "maintenance/maintenance_repository.py",
        "maintenance/maintenance_notification_job_repository.py",
    )

    for module in modules:
        assert (API_APP / "adapters" / "postgres" / module).is_file()
        assert not (API_APP / "adapters" / "postgres" / Path(module).name).exists()
        assert not (API_APP / module).exists()


def test_maintenance_repository_composes_sensor_health_instead_of_inheriting() -> None:
    from app.adapters.postgres.maintenance.maintenance_repository import MaintenanceRepository
    from app.adapters.postgres.sensors.sensor_health_repository import (
        SensorHealthRepository,
    )

    assert not issubclass(MaintenanceRepository, SensorHealthRepository)


def test_flow_sensor_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    modules = ("wind_repository.py", "marine_current_repository.py")

    for module in modules:
        assert (API_APP / "adapters" / "postgres" / "sensors" / module).is_file()
        assert not (API_APP / "adapters" / "postgres" / module).exists()
        assert not (API_APP / module).exists()


def test_acoustic_postgres_adapters_are_grouped_under_the_adapter_package() -> None:
    modules = (
        "acoustic_altimeter_repository.py",
        "underwater_acoustic_repository.py",
    )

    for module in modules:
        assert (API_APP / "adapters" / "postgres" / "sensors" / module).is_file()
        assert not (API_APP / "adapters" / "postgres" / module).exists()
        assert not (API_APP / module).exists()


def test_alert_and_ingestion_job_entities_are_grouped_by_context() -> None:
    from app.adapters.postgres.maintenance.alert_entities import TemperatureAlertEntity
    from app.adapters.postgres.telemetry.telemetry_entities import TelemetryIngestionJobEntity

    assert TemperatureAlertEntity.__module__ == "app.adapters.postgres.maintenance.alert_entities"
    assert TelemetryIngestionJobEntity.__module__ == "app.adapters.postgres.telemetry.telemetry_entities"


def test_telemetry_domain_contracts_are_grouped_by_context() -> None:
    telemetry = API_APP / "domain" / "telemetry"

    assert (telemetry / "family.py").is_file()
    assert (telemetry / "job.py").is_file()
    assert (telemetry / "job_retry.py").is_file()
    assert (telemetry / "quality.py").is_file()
    assert not (API_APP / "domain" / "quality.py").exists()
    assert not (API_APP / "domain" / "telemetry_family.py").exists()
    assert not (API_APP / "domain" / "telemetry_job.py").exists()
    assert not (API_APP / "domain" / "telemetry_job_retry.py").exists()


def test_telemetry_ports_are_grouped_by_context() -> None:
    from app.application.telemetry.ports import (
        TelemetryBatchUnitOfWork,
        TelemetryIngestionJobStore,
        TelemetryIngestionWorkerStore,
        TelemetryMetrics,
        TelemetryQueueMetricsReader,
        TelemetryIngestionGateway,
    )

    assert TelemetryBatchUnitOfWork.__module__ == "app.application.telemetry.ports"
    assert TelemetryIngestionJobStore.__module__ == "app.application.telemetry.ports"
    assert TelemetryIngestionWorkerStore.__module__ == "app.application.telemetry.ports"
    assert TelemetryMetrics.__module__ == "app.application.shared.metrics"
    assert TelemetryQueueMetricsReader.__module__ == "app.application.telemetry.ports"
    assert TelemetryIngestionGateway.__module__ == "app.application.telemetry.ports"

    telemetry = API_APP / "application" / "telemetry"
    application = API_APP / "application"
    for module in (
        "batch.py",
        "batch_ingestion.py",
        "ingestion.py",
        "job_queries.py",
        "ports.py",
        "queue_metrics.py",
        "quality_ports.py",
        "quality_summary.py",
    ):
        assert (telemetry / module).is_file()
    for module in (
        "telemetry_batch.py",
        "telemetry_batch_ingestion.py",
        "telemetry_ingestion.py",
        "telemetry_job_queries.py",
        "telemetry_ports.py",
        "telemetry_queue_metrics.py",
        "quality_ports.py",
        "quality_summary.py",
    ):
        assert not (application / module).exists()


def test_fleet_ports_are_grouped_by_context() -> None:
    from app.application.fleet.ports import (
        AvailabilityMetrics,
        BuoyLocationHistoryReader,
        BuoyLocationUpdater,
        BuoyRegistrar,
        BuoyStatusRegistry,
        BuoySummaryReader,
        FleetLocationReader,
        LocationTelemetryReader,
        StaleBuoyReader,
    )

    for port in (
        AvailabilityMetrics,
        BuoyLocationHistoryReader,
        BuoyLocationUpdater,
        BuoyRegistrar,
        BuoyStatusRegistry,
        BuoySummaryReader,
        FleetLocationReader,
        LocationTelemetryReader,
        StaleBuoyReader,
    ):
        assert port.__module__ == "app.application.fleet.ports"


def test_location_reader_port_accepts_sequences_while_postgres_returns_lists() -> None:
    from collections.abc import Sequence
    from typing import get_type_hints

    from app.adapters.postgres.fleet.buoy_location_repository import (
        BuoyLocationRepository,
    )
    from app.application.fleet.ports import LocationTelemetryReader
    from app.domain.shared.location import LocationTelemetrySnapshot

    assert get_type_hints(LocationTelemetryReader.list_locations)["return"] == (
        Sequence[LocationTelemetrySnapshot]
    )
    assert get_type_hints(BuoyLocationRepository.list_locations)["return"] == (
        list[LocationTelemetrySnapshot]
    )


def test_fleet_read_ports_accept_sequences_and_postgres_adapters_return_lists() -> None:
    from collections.abc import Sequence
    from typing import get_type_hints

    from app.adapters.postgres.fleet.buoy_activity_repository import (
        BuoyActivityRepository,
    )
    from app.adapters.postgres.fleet.buoy_summary_repository import (
        BuoySummaryRepository,
    )
    from app.adapters.postgres.fleet.device_repository import DeviceRepository
    from app.adapters.postgres.fleet.buoy_location_repository import (
        BuoyLocationRepository,
    )
    from app.application.fleet.device_ports import (
        DeviceHealthReader,
        DeviceListingReader,
        DeviceRegistry,
    )
    from app.application.fleet.ports import (
        BuoySummarySnapshot,
        BuoySummaryReader,
        FleetLocationReader,
        StaleBuoyReader,
    )
    from app.domain.fleet.buoy import BuoyActivitySnapshot
    from app.domain.shared.device import DeviceSnapshot
    from app.domain.shared.location import LocationTelemetrySnapshot

    expected_port_returns = (
        (FleetLocationReader.list_all_locations, Sequence[LocationTelemetrySnapshot]),
        (StaleBuoyReader.list_buoy_activity, Sequence[BuoyActivitySnapshot]),
        (BuoySummaryReader.list_buoy_summaries, Sequence[BuoySummarySnapshot]),
        (DeviceListingReader.list_device_snapshots, Sequence[DeviceSnapshot]),
        (DeviceHealthReader.list_device_snapshots, Sequence[DeviceSnapshot]),
        (DeviceRegistry.list_device_snapshots, Sequence[DeviceSnapshot]),
    )
    for method, expected in expected_port_returns:
        actual = get_type_hints(method)["return"]
        assert actual == expected

    expected_adapter_returns = (
        (BuoyLocationRepository.list_all_locations, LocationTelemetrySnapshot),
        (BuoyActivityRepository.list_buoy_activity, BuoyActivitySnapshot),
        (BuoySummaryRepository.list_buoy_summaries, BuoySummarySnapshot),
        (DeviceRepository.list_device_snapshots, DeviceSnapshot),
    )
    for method, item_type in expected_adapter_returns:
        actual = get_type_hints(method)["return"]
        assert actual.__origin__ is list
        assert actual.__args__ == (item_type,)


def test_maintenance_read_ports_accept_sequences_and_postgres_returns_lists() -> None:
    from collections.abc import Sequence
    from typing import get_origin, get_type_hints

    from app.adapters.postgres.maintenance.maintenance_repository import (
        MaintenanceRepository,
    )
    from app.adapters.postgres.maintenance.temperature_alert_repository import (
        TemperatureAlertRepository,
    )
    from app.application.maintenance.alert_ports import (
        TemperatureAlertsReader,
        TemperatureAlertStore,
    )
    from app.application.maintenance.ports import MaintenanceReader

    maintenance_reads = (
        "list_buoy_snapshots",
        "list_batteries",
        "list_device_snapshots",
        "list_locations",
    )
    alert_reads = ("list_temperatures", "list_buoy_identities")
    for method_name in maintenance_reads:
        assert get_origin(
            get_type_hints(getattr(MaintenanceReader, method_name))["return"]
        ) is Sequence
        assert get_origin(
            get_type_hints(getattr(MaintenanceRepository, method_name))["return"]
        ) is list
    for method_name in alert_reads:
        assert get_origin(
            get_type_hints(getattr(TemperatureAlertsReader, method_name))["return"]
        ) is Sequence
        assert get_origin(
            get_type_hints(getattr(TemperatureAlertRepository, method_name))["return"]
        ) is list
    assert get_origin(get_type_hints(TemperatureAlertStore.list_alerts)["return"]) is Sequence
    assert get_origin(
        get_type_hints(TemperatureAlertRepository.list_alerts)["return"]
    ) is list


def test_sensor_read_ports_accept_sequences() -> None:
    sensor_ports = API_APP / "application" / "sensors"
    for path in sensor_ports.glob("*_ports.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.name.startswith("list_"):
                continue
            assert isinstance(node.returns, ast.Subscript), path
            assert isinstance(node.returns.value, ast.Name), path
            assert node.returns.value.id == "Sequence", (
                f"{path.name}.{node.name} is a read port and should return Sequence"
            )


def test_sensor_health_metrics_accept_immutable_sequences() -> None:
    from collections.abc import Sequence
    from typing import get_type_hints

    from app.adapters.prometheus.sensor_health_metrics import (
        PrometheusSensorHealthMetrics,
    )
    from app.application.sensors.sensor_health_ports import SensorHealthMetrics

    for method in (
        SensorHealthMetrics.record_evaluation,
        PrometheusSensorHealthMetrics.record_evaluation,
    ):
        annotations = get_type_hints(method)
        assert annotations["degraded_sensors"].__origin__ is Sequence
        assert annotations["missing_sensors"].__origin__ is Sequence


def test_analytics_and_telemetry_read_ports_accept_sequences() -> None:
    from collections.abc import Sequence
    from typing import get_origin, get_type_hints

    from app.adapters.postgres.analytics.wave_analysis import (
        WaveAnalysisRepository,
    )
    from app.adapters.postgres.sensors.pressure_repository import PressureRepository
    from app.adapters.postgres.sensors.temperature_repository import (
        TemperatureRepository,
    )
    from app.adapters.postgres.telemetry.telemetry_ingestion import (
        TelemetryIngestionRepository,
    )
    from app.application.analytics.ports import (
        BatteryAnalysisReader,
        LocationAnalysisReader,
        PressureAnalysisReader,
        TemperatureAnalysisReader,
        WaveAnalysisReader,
    )
    from app.application.telemetry.ports import TelemetryIngestionGateway

    read_ports = (
        (BatteryAnalysisReader.list_batteries, Sequence),
        (PressureAnalysisReader.list_pressures, Sequence),
        (TemperatureAnalysisReader.list_temperatures, Sequence),
        (LocationAnalysisReader.list_locations, Sequence),
        (WaveAnalysisReader.list_imu, Sequence),
        (TelemetryIngestionGateway.list_locations, Sequence),
        (TelemetryIngestionGateway.list_batteries, Sequence),
    )
    for method, _ in read_ports:
        assert get_origin(get_type_hints(method)["return"]) is Sequence

    concrete_adapters = (
        (PressureRepository.list_pressures, list),
        (TemperatureRepository.list_temperatures, list),
        (WaveAnalysisRepository.list_imu, list),
        (WaveAnalysisRepository.list_locations, list),
        (TelemetryIngestionRepository.list_locations, list),
        (TelemetryIngestionRepository.list_batteries, list),
    )
    for method, expected in concrete_adapters:
        assert get_origin(get_type_hints(method)["return"]) is expected


def test_fleet_application_services_are_grouped_by_context() -> None:
    fleet = API_APP / "application" / "fleet"
    application = API_APP / "application"

    for module in (
        "buoy_location_update.py",
        "buoy_locations.py",
        "buoy_registration.py",
        "buoy_status.py",
        "buoy_summaries.py",
        "availability_metrics.py",
        "device_errors.py",
        "device_heartbeat.py",
        "device_health.py",
        "device_listing.py",
        "device_ports.py",
        "device_registration.py",
        "device_status.py",
        "fleet_locations.py",
        "location_queries.py",
        "movement_analysis.py",
        "movement_metrics.py",
        "ports.py",
        "stale_buoys.py",
    ):
        assert (fleet / module).is_file()

    for module in (
        "buoy_location_update.py",
        "buoy_locations.py",
        "buoy_registration.py",
        "buoy_status.py",
        "buoy_summaries.py",
        "availability_metrics.py",
        "device_errors.py",
        "device_heartbeat.py",
        "device_health.py",
        "device_listing.py",
        "device_ports.py",
        "device_registration.py",
        "device_status.py",
        "fleet_locations.py",
        "location_queries.py",
        "fleet_ports.py",
        "stale_buoys.py",
    ):
        assert not (application / module).exists()


def test_analysis_ports_are_grouped_by_context() -> None:
    from app.application.analytics.ports import (
        BatteryAnalysisReader,
        LocationAnalysisReader,
        PressureAnalysisReader,
        TemperatureAnalysisReader,
        WaveAnalysisReader,
    )
    from app.application.fleet.ports import MovementAnalysisReader

    assert MovementAnalysisReader.__module__ == "app.application.fleet.ports"
    for port in (
        BatteryAnalysisReader,
        LocationAnalysisReader,
        PressureAnalysisReader,
        TemperatureAnalysisReader,
        WaveAnalysisReader,
    ):
        assert port.__module__ == "app.application.analytics.ports"

    analytics = API_APP / "application" / "analytics"
    application = API_APP / "application"
    assert (API_APP / "application" / "fleet" / "movement_analysis.py").is_file()
    assert not (analytics / "movement_analysis.py").exists()
    for module in (
        "analysis_queries.py",
        "battery_analysis.py",
        "ports.py",
        "pressure_analysis.py",
        "temperature_analysis.py",
        "wave_analysis.py",
    ):
        assert (analytics / module).is_file()
    for module in (
        "analysis_queries.py",
        "analysis_ports.py",
        "movement_analysis.py",
        "pressure_analysis.py",
        "temperature_analysis.py",
        "wave_analysis.py",
    ):
        assert not (application / module).exists()


def test_ambient_light_port_is_grouped_by_context() -> None:
    from app.application.sensors.ambient_light_ports import AmbientLightTelemetryGateway

    assert AmbientLightTelemetryGateway.__module__ == "app.application.sensors.ambient_light_ports"


def test_motion_ports_are_grouped_by_context() -> None:
    from app.application.sensors.motion_ports import ImuTelemetryGateway, ImuTelemetryReader

    for port in (ImuTelemetryGateway, ImuTelemetryReader):
        assert port.__module__ == "app.application.sensors.motion_ports"


def test_marine_water_ports_are_grouped_by_context() -> None:
    from app.application.sensors.marine_water_ports import (
        PressureTelemetryGateway,
        PressureTelemetryReader,
        SalinityTelemetryGateway,
        TemperatureTelemetryGateway,
        TemperatureTelemetryReader,
    )

    for port in (
        PressureTelemetryGateway,
        PressureTelemetryReader,
        SalinityTelemetryGateway,
        TemperatureTelemetryGateway,
        TemperatureTelemetryReader,
    ):
        assert port.__module__ == "app.application.sensors.marine_water_ports"


def test_flow_ports_are_grouped_by_context() -> None:
    from app.application.sensors.flow_ports import (
        MarineCurrentTelemetryGateway,
        WindTelemetryGateway,
    )

    for port in (MarineCurrentTelemetryGateway, WindTelemetryGateway):
        assert port.__module__ == "app.application.sensors.flow_ports"


def test_water_quality_ports_are_grouped_by_context() -> None:
    from app.application.sensors.water_quality_ports import (
        ChlorophyllATelemetryGateway,
        ConductivityTelemetryGateway,
        DissolvedOxygenTelemetryGateway,
        PHTelemetryGateway,
        TurbidityTelemetryGateway,
    )

    for port in (
        ChlorophyllATelemetryGateway,
        ConductivityTelemetryGateway,
        DissolvedOxygenTelemetryGateway,
        PHTelemetryGateway,
        TurbidityTelemetryGateway,
    ):
        assert port.__module__ == "app.application.sensors.water_quality_ports"


def test_weather_ports_are_grouped_by_context() -> None:
    from app.application.sensors.weather_ports import (
        AirTemperatureTelemetryGateway,
        AtmosphericPressureTelemetryGateway,
        HumidityTelemetryGateway,
        RainfallTelemetryGateway,
    )

    for port in (
        AirTemperatureTelemetryGateway,
        AtmosphericPressureTelemetryGateway,
        HumidityTelemetryGateway,
        RainfallTelemetryGateway,
    ):
        assert port.__module__ == "app.application.sensors.weather_ports"


def test_acoustic_sensor_ports_are_grouped_by_context() -> None:
    from app.application.sensors.acoustic_sensor_ports import (
        AcousticAltimeterTelemetryGateway,
        UnderwaterAcousticTelemetryGateway,
    )

    for port in (
        AcousticAltimeterTelemetryGateway,
        UnderwaterAcousticTelemetryGateway,
    ):
        assert port.__module__ == "app.application.sensors.acoustic_sensor_ports"


def test_battery_port_is_grouped_by_context() -> None:
    from app.application.sensors.battery_ports import BatteryTelemetryReader

    assert BatteryTelemetryReader.__module__ == "app.application.sensors.battery_ports"


def test_quality_summary_port_is_grouped_by_context() -> None:
    from app.application.telemetry.quality_ports import QualitySummaryReader

    assert QualitySummaryReader.__module__ == "app.application.telemetry.quality_ports"


def test_temperature_alert_ports_are_grouped_by_context() -> None:
    from app.application.maintenance.alert_ports import TemperatureAlertsReader, TemperatureAlertStore

    assert TemperatureAlertsReader.__module__ == "app.application.maintenance.alert_ports"
    assert TemperatureAlertStore.__module__ == "app.application.maintenance.alert_ports"


def test_sensor_health_ports_are_grouped_by_context() -> None:
    from app.application.sensors.sensor_health_ports import (
        SensorHealthCheckGateway,
        SensorHealthCheckWriter,
        SensorHealthReader,
    )

    for port in (SensorHealthCheckGateway, SensorHealthCheckWriter, SensorHealthReader):
        assert port.__module__ == "app.application.sensors.sensor_health_ports"

    sensors = API_APP / "application" / "sensors"
    application = API_APP / "application"
    for module in (
        "sensor_health.py",
        "sensor_health_ports.py",
        "sensor_reading_metrics.py",
        "sensor_reading_queries.py",
    ):
        assert (sensors / module).is_file()
        assert not (application / module).exists()


def test_device_ports_are_grouped_by_context() -> None:
    from app.application.fleet.device_ports import (
        DeviceHealthReader,
        DeviceListingReader,
        DeviceRegistry,
        DeviceStatusRegistry,
    )

    for port in (
        DeviceHealthReader,
        DeviceListingReader,
        DeviceRegistry,
        DeviceStatusRegistry,
    ):
        assert port.__module__ == "app.application.fleet.device_ports"


def test_maintenance_reader_is_grouped_with_maintenance_ports() -> None:
    from typing import get_args

    from app.application.maintenance.ports import (
        MaintenanceMetrics,
        MaintenanceReader,
        MaintenanceSensorHealthEvaluator,
    )
    from app.application.shared.sensor_telemetry_reader import SensorHealthEvaluationReader

    assert MaintenanceReader.__module__ == "app.application.maintenance.ports"
    assert MaintenanceMetrics.__module__ == "app.application.maintenance.ports"
    assert issubclass(MaintenanceReader, SensorHealthEvaluationReader)
    assert get_args(MaintenanceSensorHealthEvaluator)[0][0] is SensorHealthEvaluationReader

    maintenance = API_APP / "application" / "maintenance"
    application = API_APP / "application"
    for module in (
        "alert_ports.py",
        "evaluation.py",
        "issue_builder.py",
        "notification_ports.py",
        "notifications.py",
        "ports.py",
        "temperature_alerts.py",
    ):
        assert (maintenance / module).is_file()
    for module in (
        "alert_ports.py",
        "maintenance_evaluation.py",
        "maintenance_issue_builder.py",
        "maintenance_notification_ports.py",
        "maintenance_notifications.py",
        "maintenance_ports.py",
        "temperature_alerts.py",
    ):
        assert not (application / module).exists()


def test_maintenance_application_service_uses_metrics_port_not_prometheus() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "maintenance.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert "..metrics" not in imported_modules

    service_tree = ast.parse(
        (API_APP / "application" / "maintenance" / "evaluation.py").read_text(
            encoding="utf-8"
        )
    )
    helper = next(
        node
        for node in service_tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "evaluate_maintenance_issues"
    )
    calls = {
        node.func.attr
        for node in ast.walk(helper)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "record_evaluation" in calls


def test_wave_analysis_postgres_adapter_is_grouped_by_context() -> None:
    from app.adapters.postgres.analytics.wave_analysis import WaveAnalysisRepository

    assert WaveAnalysisRepository.__module__ == "app.adapters.postgres.analytics.wave_analysis"
    assert (API_APP / "adapters" / "postgres" / "analytics" / "wave_analysis.py").is_file()
    assert not (API_APP / "adapters" / "postgres" / "wave_analysis.py").exists()


def test_wave_analysis_reader_is_grouped_with_cross_context_analysis_ports() -> None:
    from app.application.analytics.ports import WaveAnalysisMetrics, WaveAnalysisReader
    from app.adapters.prometheus.wave_analysis import PrometheusWaveAnalysisMetrics

    assert WaveAnalysisReader.__module__ == "app.application.analytics.ports"
    assert WaveAnalysisMetrics.__module__ == "app.application.analytics.ports"
    assert (
        PrometheusWaveAnalysisMetrics.__module__
        == "app.adapters.prometheus.wave_analysis"
    )


def test_wave_analysis_route_uses_injected_metrics_port() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "analytics.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "buoy_wave_analysis"
    )
    calls = {
        node.func.attr
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "record_analysis" not in calls
    assert "labels" not in calls

    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert "..metrics" not in imported_modules
    application = ast.parse(
        (API_APP / "application" / "analytics" / "wave_analysis.py").read_text(encoding="utf-8")
    )
    application_calls = {
        node.func.attr
        for node in ast.walk(application)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "record_analysis" in application_calls


def test_database_health_reader_is_grouped_with_system_ports() -> None:
    from app.application.system.ports import (
        DatabaseHealthReader as SystemDatabaseHealthReader,
    )

    assert SystemDatabaseHealthReader.__module__ == "app.application.system.ports"
    assert (API_APP / "application" / "system" / "ports.py").is_file()
    assert (API_APP / "application" / "system" / "health.py").is_file()
    assert not (API_APP / "application" / "system_ports.py").exists()
    assert not (API_APP / "application" / "system_health.py").exists()
    assert (API_APP / "adapters" / "postgres" / "system" / "database_health.py").is_file()
    assert not (API_APP / "adapters" / "postgres" / "database_health.py").exists()
    assert not (API_APP / "database_health.py").exists()


def test_persistence_helpers_are_grouped_by_context_or_shared_scope() -> None:
    postgres = API_APP / "adapters" / "postgres"
    assert (postgres / "fleet" / "mappers.py").is_file()
    assert (postgres / "sensors" / "mappers.py").is_file()
    assert (postgres / "fleet" / "utils.py").is_file()
    assert not (postgres / "persistence_mappers.py").exists()
    assert not (postgres / "persistence_utils.py").exists()
    assert not (API_APP / "persistence_utils.py").exists()


def test_core_sensor_persistence_entities_are_grouped_by_context() -> None:
    from app.adapters.postgres.sensors.entities import (
        AcousticAltimeterReadingEntity,
        AirTemperatureReadingEntity,
        AmbientLightReadingEntity,
        AtmosphericPressureReadingEntity,
        ChlorophyllAReadingEntity,
        DissolvedOxygenReadingEntity,
        HumidityReadingEntity,
        ImuReadingEntity,
        MarineCurrentReadingEntity,
        PHReadingEntity,
        PressureReadingEntity,
        RainfallReadingEntity,
        SalinityReadingEntity,
        SensorHealthCheckEntity,
        TemperatureReadingEntity,
        TurbidityReadingEntity,
        UnderwaterAcousticReadingEntity,
        ConductivityReadingEntity,
        WindReadingEntity,
    )

    assert AmbientLightReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert AcousticAltimeterReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert AirTemperatureReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert AtmosphericPressureReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert ChlorophyllAReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert ConductivityReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert DissolvedOxygenReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert HumidityReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert PressureReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert RainfallReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert SalinityReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert SensorHealthCheckEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert TemperatureReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert TurbidityReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert UnderwaterAcousticReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert ImuReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert MarineCurrentReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert PHReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"
    assert WindReadingEntity.__module__ == "app.adapters.postgres.sensors.entities"


def test_orm_compatibility_facade_is_removed_and_never_imported() -> None:
    assert not (API_APP / "entities.py").exists()
    for source_root in (
        API_APP,
        API_APP.parent / "tests",
        API_APP.parent / "alembic",
    ):
        for path in source_root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            compatibility_imports = [
                node
                for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom)
                and (node.module == "app.entities" or (node.module == "entities" and node.level == 0))
            ]
            assert not compatibility_imports, path.relative_to(API_APP.parent)


def test_alembic_registers_context_entities_without_compatibility_facade() -> None:
    migration_env = ast.parse(
        (API_APP.parent / "alembic" / "env.py").read_text(encoding="utf-8")
    )
    imported_contexts = {
        alias.name
        for node in ast.walk(migration_env)
        if isinstance(node, ast.ImportFrom) and node.module == "app.adapters.postgres"
        for alias in node.names
    }

    assert not imported_contexts
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "app.adapters.postgres.maintenance"
        and any(alias.name == "alert_entities" for alias in node.names)
        for node in ast.walk(migration_env)
    )
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "app.adapters.postgres.maintenance"
        and any(alias.name == "maintenance_entities" for alias in node.names)
        for node in ast.walk(migration_env)
    )
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "app.adapters.postgres.sensors"
        and any(alias.name == "entities" for alias in node.names)
        for node in ast.walk(migration_env)
    )
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "app.adapters.postgres.fleet"
        and any(alias.name == "entities" for alias in node.names)
        for node in ast.walk(migration_env)
    )
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "app.adapters.postgres.telemetry"
        and any(alias.name == "telemetry_entities" for alias in node.names)
        for node in ast.walk(migration_env)
    )


def test_buoy_registry_operations_use_the_fleet_adapter() -> None:
    from app.composition.dependencies import (
        get_buoy_registrar,
        get_buoy_status_registry,
    )

    class EmptySession:
        def scalars(self, query):
            return self

        def all(self):
            return []

    session = EmptySession()
    assert isinstance(get_buoy_registrar(session), BuoyRegistryRepository)
    assert isinstance(get_buoy_status_registry(session), BuoyRegistryRepository)
    assert get_buoy_registrar(session).list_buoy_snapshots() == []


def test_legacy_buoy_repository_module_is_removed_and_never_imported() -> None:
    assert not (API_APP / "repository.py").exists()
    production_files = API_APP.rglob("*.py")

    for path in production_files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imports_legacy_adapter = any(
            isinstance(node, ast.ImportFrom)
            and (
                node.module in {"repository", "app.repository"}
                or any(alias.name == "BuoyRepository" for alias in node.names)
            )
            for node in ast.walk(tree)
        )
        assert not imports_legacy_adapter, path.relative_to(API_APP)


def test_stale_buoy_queries_use_the_fleet_activity_adapter() -> None:
    from app.composition.dependencies import get_stale_buoy_reader

    assert isinstance(get_stale_buoy_reader(object()), BuoyActivityRepository)


def test_buoy_location_updates_use_the_location_adapter() -> None:
    from app.composition.dependencies import (
        get_buoy_location_updater,
        get_buoy_location_history_reader,
        get_fleet_location_reader,
        get_movement_analysis_reader,
        get_wave_analysis_reader,
    )

    session = object()
    assert isinstance(get_buoy_location_updater(session), BuoyLocationRepository)
    assert isinstance(get_buoy_location_history_reader(session), BuoyLocationRepository)
    assert isinstance(get_fleet_location_reader(session), BuoyLocationRepository)
    assert isinstance(get_movement_analysis_reader(session), BuoyLocationRepository)
    wave_reader = get_wave_analysis_reader(session)
    assert WaveAnalysisRepository.__module__ == "app.adapters.postgres.analytics.wave_analysis"
    assert isinstance(wave_reader, WaveAnalysisRepository)
    assert callable(wave_reader.list_imu)
    assert callable(wave_reader.list_locations)
    assert isinstance(wave_reader.location_reader, BuoyLocationRepository)
    assert isinstance(wave_reader.imu_reader, ImuRepository)
    assert wave_reader.location_reader.db is session
    assert wave_reader.imu_reader.db is session


def test_temperature_alert_ports_use_the_composed_alert_adapter() -> None:
    from app.composition.dependencies import (
        get_temperature_alert_store,
        get_temperature_alerts_reader,
    )

    session = object()
    for reader in (
        get_temperature_alerts_reader(session),
        get_temperature_alert_store(session),
    ):
        assert isinstance(reader, TemperatureAlertRepository)
        assert reader.db is session
        assert isinstance(reader.temperature_reader, TemperatureRepository)
        assert isinstance(reader.buoy_identity_reader, BuoyRegistryRepository)
        assert reader.temperature_reader.buoy_activity is reader.buoy_identity_reader


def test_battery_analysis_port_uses_the_battery_repository_adapter() -> None:
    from app.adapters.postgres.sensors.battery_repository import BatteryRepository
    from app.composition.dependencies import get_battery_analysis_reader

    reader = get_battery_analysis_reader(object())

    assert isinstance(reader, BatteryRepository)
    assert callable(reader.buoy_exists)
    assert callable(reader.list_batteries)


def test_maintenance_http_provider_composes_context_owned_evaluators() -> None:
    from app.adapters.http.maintenance_dependencies import get_maintenance_evaluators
    from app.application.fleet.device_health import summarize_device_health_for_buoy
    from app.application.fleet.movement_analysis import analyze_movement_for_buoy
    from app.application.sensors.battery_health import build_battery_health_snapshot
    from app.application.sensors.sensor_health import evaluate_sensor_health_snapshot
    from app.main import app
    from types import SimpleNamespace

    evaluators = app.state.maintenance_evaluators
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(maintenance_evaluators=evaluators)
        )
    )

    assert evaluators.sensor_health is evaluate_sensor_health_snapshot
    assert evaluators.battery_health is build_battery_health_snapshot
    assert evaluators.movement is analyze_movement_for_buoy
    assert evaluators.device_health is summarize_device_health_for_buoy
    assert get_maintenance_evaluators(request) is evaluators


def test_temperature_alert_provider_reads_analyzer_composed_at_root() -> None:
    from types import SimpleNamespace

    from app.adapters.http.maintenance_dependencies import (
        get_temperature_alert_analyzer,
    )
    from app.application.analytics.temperature_analysis import (
        analyze_temperature_samples_for_alert,
    )
    from app.main import app

    request = SimpleNamespace(app=SimpleNamespace(state=app.state))

    assert app.state.temperature_alert_analyzer is analyze_temperature_samples_for_alert
    assert get_temperature_alert_analyzer(request) is analyze_temperature_samples_for_alert


def test_telemetry_batch_provider_reads_collaborators_composed_at_root() -> None:
    from app.adapters.http.telemetry_dependencies import (
        get_telemetry_batch_collaborators,
    )
    from app.application.fleet.device_heartbeat import record_device_heartbeat
    from app.application.fleet.movement_metrics import record_buoy_movement_metrics
    from app.application.sensors.battery_ingestion import record_battery_reading
    from app.application.sensors.sensor_reading_metrics import (
        record_sensor_reading_metrics,
    )
    from app.main import app
    from types import SimpleNamespace

    collaborators = app.state.telemetry_batch_collaborators
    request = SimpleNamespace(app=SimpleNamespace(state=app.state))

    assert collaborators.record_battery is record_battery_reading
    assert collaborators.record_heartbeat is record_device_heartbeat
    assert collaborators.record_sensor_metrics is record_sensor_reading_metrics
    assert collaborators.record_movement is record_buoy_movement_metrics
    assert collaborators.snapshot_factory.__class__.__name__ == (
        "DomainSensorTelemetrySnapshotFactory"
    )
    assert get_telemetry_batch_collaborators(request) is collaborators


def test_system_metrics_refresher_composes_both_queue_collectors() -> None:
    from app.adapters.http.system_dependencies import get_system_metrics_refresher
    from app.composition.api import _SystemMetricsRefresher

    class Reader:
        def observability_snapshot(self) -> object:
            return object()

    class Publisher:
        def __init__(self) -> None:
            self.published = 0

        def publish_snapshot(self, snapshot: object) -> None:
            self.published += 1

        def record_collection_failure(self) -> None:
            raise AssertionError("unexpected collection failure")

    telemetry_publisher = Publisher()
    maintenance_publisher = Publisher()

    class Request:
        class App:
            class State:
                system_metrics_refresher_factory = staticmethod(
                    lambda *args: _SystemMetricsRefresher(*args)
                )

            state = State()

        app = App()

    refresher = get_system_metrics_refresher(
        Request(), Reader(), telemetry_publisher, Reader(), maintenance_publisher
    )

    assert isinstance(refresher, _SystemMetricsRefresher)
    refresher.refresh()
    assert telemetry_publisher.published == 1
    assert maintenance_publisher.published == 1


def test_telemetry_job_http_port_is_implemented_by_sql_adapter() -> None:
    from app.composition.dependencies import get_telemetry_ingestion_job_repository

    adapter = get_telemetry_ingestion_job_repository(object())

    assert isinstance(adapter, TelemetryIngestionJobStore)
    assert isinstance(adapter, TelemetryIngestionWorkerStore)
    route_source = (API_APP / "adapters" / "http" / "routers" / "ingestion.py").read_text(encoding="utf-8")
    assert "from ..adapters.postgres.telemetry.telemetry_jobs import" not in route_source


def test_temperature_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import (
        get_temperature_analysis_reader,
        get_temperature_telemetry_gateway,
    )

    session = object()
    assert isinstance(get_temperature_telemetry_gateway(session), TemperatureRepository)
    assert isinstance(get_temperature_analysis_reader(session), TemperatureRepository)


def test_pressure_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import (
        get_pressure_analysis_reader,
        get_pressure_telemetry_gateway,
    )

    session = object()
    assert isinstance(get_pressure_telemetry_gateway(session), PressureRepository)
    assert isinstance(get_pressure_analysis_reader(session), PressureRepository)


def test_salinity_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_salinity_telemetry_gateway

    session = object()
    assert isinstance(get_salinity_telemetry_gateway(session), SalinityRepository)


def test_imu_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_imu_telemetry_gateway

    session = object()
    assert isinstance(get_imu_telemetry_gateway(session), ImuRepository)


def test_ambient_light_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_ambient_light_telemetry_gateway

    session = object()
    assert isinstance(
        get_ambient_light_telemetry_gateway(session), AmbientLightRepository
    )


def test_wind_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_wind_telemetry_gateway

    session = object()
    assert isinstance(get_wind_telemetry_gateway(session), WindRepository)


def test_marine_current_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_marine_current_telemetry_gateway

    session = object()
    assert isinstance(
        get_marine_current_telemetry_gateway(session), MarineCurrentRepository
    )


def test_turbidity_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_turbidity_telemetry_gateway

    session = object()
    assert isinstance(get_turbidity_telemetry_gateway(session), TurbidityRepository)


def test_dissolved_oxygen_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_dissolved_oxygen_telemetry_gateway

    session = object()
    assert isinstance(
        get_dissolved_oxygen_telemetry_gateway(session), DissolvedOxygenRepository
    )


def test_ph_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_ph_telemetry_gateway

    session = object()
    assert isinstance(get_ph_telemetry_gateway(session), PHRepository)


def test_conductivity_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_conductivity_telemetry_gateway

    session = object()
    assert isinstance(
        get_conductivity_telemetry_gateway(session), ConductivityRepository
    )


def test_chlorophyll_a_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_chlorophyll_a_telemetry_gateway

    session = object()
    assert isinstance(
        get_chlorophyll_a_telemetry_gateway(session), ChlorophyllARepository
    )


def test_rainfall_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_rainfall_telemetry_gateway

    session = object()
    assert isinstance(get_rainfall_telemetry_gateway(session), RainfallRepository)


def test_humidity_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_humidity_telemetry_gateway

    session = object()
    assert isinstance(get_humidity_telemetry_gateway(session), HumidityRepository)


def test_air_temperature_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_air_temperature_telemetry_gateway

    session = object()
    assert isinstance(
        get_air_temperature_telemetry_gateway(session), AirTemperatureRepository
    )


def test_atmospheric_pressure_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_atmospheric_pressure_telemetry_gateway

    session = object()
    assert isinstance(
        get_atmospheric_pressure_telemetry_gateway(session),
        AtmosphericPressureRepository,
    )


def test_acoustic_altimeter_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_acoustic_altimeter_telemetry_gateway

    session = object()
    assert isinstance(
        get_acoustic_altimeter_telemetry_gateway(session),
        AcousticAltimeterRepository,
    )


def test_underwater_acoustic_telemetry_uses_the_dedicated_adapter() -> None:
    from app.composition.dependencies import get_underwater_acoustic_telemetry_gateway

    session = object()
    assert isinstance(
        get_underwater_acoustic_telemetry_gateway(session),
        UnderwaterAcousticRepository,
    )


def test_battery_telemetry_uses_its_adapter_and_device_composition() -> None:
    from app.composition.dependencies import get_battery_telemetry_reader

    session = object()
    adapter = get_battery_telemetry_reader(session)
    assert isinstance(adapter, BatteryRepository)
    assert adapter.db is session
    assert isinstance(adapter.devices, DeviceRepository)


def test_sensor_health_ports_use_the_composed_sensor_health_adapter() -> None:
    from app.composition.dependencies import (
        get_sensor_health_check_gateway,
        get_sensor_health_reader,
    )

    session = object()
    assert isinstance(get_sensor_health_reader(session), SensorHealthRepository)
    assert isinstance(
        get_sensor_health_check_gateway(session), SensorHealthRepository
    )


def test_quality_summary_uses_its_dedicated_repository() -> None:
    from app.composition.dependencies import get_quality_summary_reader

    session = object()
    reader = get_quality_summary_reader(session)
    assert isinstance(reader, QualitySummaryRepository)
    assert isinstance(reader.buoy_activity, BuoyRegistryRepository)
    assert reader.buoy_activity.db is session
    assert reader.sensor_quality_reader.db is session


def test_batch_ingestion_uses_composed_sensor_and_fleet_adapters() -> None:
    from app.composition.dependencies import get_telemetry_ingestion_gateway
    from app.adapters.postgres.sensors.sensor_telemetry_repositories import (
        SensorTelemetryRepositories,
    )

    session = object()
    gateway = get_telemetry_ingestion_gateway(session)
    assert isinstance(gateway, TelemetryIngestionRepository)
    assert isinstance(gateway, TelemetryIngestionGateway)
    assert gateway.locations.db is session
    assert gateway.battery.db is session
    assert isinstance(gateway.sensors, SensorTelemetryRepositories)
    assert gateway.sensors.temperature.db is session


def test_batch_ingestion_delegates_sensor_reads_to_focused_adapters() -> None:
    from app.composition.dependencies import get_telemetry_ingestion_gateway

    gateway = get_telemetry_ingestion_gateway(object())
    expected_temperature = object()
    expected_pressure = object()
    gateway.sensors.list_sensor_readings = lambda family, *_: {
        "temperature": expected_temperature,
        "pressure": expected_pressure,
    }[family]

    assert gateway.list_temperatures("buoy-1", 10) is expected_temperature
    assert gateway.list_pressures("buoy-1", 10) is expected_pressure


def test_maintenance_reader_uses_its_composed_read_adapter() -> None:
    from app.composition.dependencies import get_maintenance_reader

    session = object()
    reader = get_maintenance_reader(session)
    assert isinstance(reader, MaintenanceRepository)
    assert isinstance(reader, MaintenanceReader)
    assert reader.battery.db is session
    assert reader.locations.db is session
    assert reader.registry.db is session
    assert reader.devices.db is session
    assert reader.sensor_health.db is session
    assert reader.sensor_health.buoy_activity is reader.registry
    assert reader.battery.buoy_activity is reader.registry
    assert reader.battery.devices is reader.devices


def imported_modules(directory: Path) -> set[str]:
    modules = set()
    for source_file in directory.rglob("*.py"):
        package_parts = ["app", *source_file.relative_to(API_APP).parent.parts]
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.level:
                    parent_parts = package_parts[: len(package_parts) - node.level + 1]
                    modules.add(".".join((*parent_parts, *node.module.split("."))))
                else:
                    modules.add(node.module)
            elif isinstance(node, ast.ImportFrom) and node.level:
                parent_parts = package_parts[: len(package_parts) - node.level + 1]
                modules.add(".".join(parent_parts))
    return modules


def imported_application_contexts(
    source: str, package: str, contexts: set[str]
) -> set[str]:
    import importlib.util

    imported_contexts = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported_modules = (alias.name for alias in node.names)
            for imported_module in imported_modules:
                if imported_module == "app.application":
                    imported_contexts.add("")
                elif imported_module.startswith("app.application."):
                    target = imported_module[len("app.application.") :].split(
                        ".", 1
                    )[0]
                    if target in contexts:
                        imported_contexts.add(target)
            continue
        if not isinstance(node, ast.ImportFrom):
            continue

        if node.level:
            imported_module = importlib.util.resolve_name(
                "." * node.level + (node.module or ""), package
            )
        else:
            imported_module = node.module or ""
        if imported_module == "app.application":
            imported_contexts.update(
                alias.name for alias in node.names if alias.name in contexts
            )
            if not any(alias.name in contexts for alias in node.names):
                imported_contexts.add("")
        elif imported_module.startswith("app.application."):
            target = imported_module[len("app.application.") :].split(
                ".", 1
            )[0]
            if target in contexts:
                imported_contexts.add(target)
    return imported_contexts


def imports_package(modules: set[str], package: str) -> bool:
    return any(module == package or module.startswith(f"{package}.") for module in modules)


def test_runtime_does_not_import_compatibility_facades() -> None:
    modules = imported_modules(API_APP)
    compatibility_facades = {
        "app.application.observability.ports",
        "app.domain.fleet.location",
        "app.domain.sensors.reading_quality",
        "app.domain.sensors.sensor_family",
        "app.domain.sensors.sensor_selection",
        "app.domain.sensors.sensor_telemetry",
        "app.domain.telemetry.family",
    }

    assert not modules.intersection(compatibility_facades)


def test_shared_domain_primitives_do_not_depend_on_bounded_contexts() -> None:
    modules = imported_modules(API_APP / "domain" / "shared")

    assert not any(
        module.startswith("app.domain.")
        and not module.startswith("app.domain.shared.")
        for module in modules
    )


def test_domain_layer_does_not_depend_on_outer_layers() -> None:
    domain = API_APP / "domain"
    modules = imported_modules(domain)
    forbidden_prefixes = (
        "app.application",
        "application",
        "app.workers",
        "workers",
        "app.config",
        "config",
        "app.database",
        "database",
    )

    assert not any(
        module in forbidden_prefixes
        or module.startswith(tuple(f"{prefix}." for prefix in forbidden_prefixes))
        for module in modules
    )

    for path in domain.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            imported_names = {alias.name for alias in node.names}
            assert not (
                node.module == "app"
                and imported_names.intersection(
                    {"application", "workers", "config", "database"}
                )
            ), path
            assert not (
                node.level
                and node.module is None
                and imported_names.intersection(
                    {"application", "workers", "config", "database"}
                )
            ), path


def test_bounded_contexts_depend_only_on_themselves_and_shared() -> None:
    contexts = ("fleet", "telemetry", "sensors", "maintenance", "analytics")

    for context in contexts:
        modules = imported_modules(API_APP / "domain" / context)
        external_context_imports = {
            module
            for module in modules
            if module.startswith("app.domain.")
            and not module.startswith(f"app.domain.{context}.")
            and not module.startswith("app.domain.shared.")
        }

        assert not external_context_imports, (
            f"domain/{context} imports another bounded context: "
            f"{sorted(external_context_imports)}"
        )


def test_non_fleet_modules_use_shared_domain_contracts() -> None:
    import ast

    contexts = ("analytics", "maintenance", "sensors", "telemetry")
    module_roots = [API_APP / "application" / context for context in contexts]
    module_roots.append(API_APP / "adapters" / "http")
    module_roots.extend(
        API_APP / "adapters" / "postgres" / context for context in contexts
    )
    module_roots.append(API_APP / "adapters" / "prometheus")

    for module_root in module_roots:
        for path in module_root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom):
                    continue
                if node.level and node.module == "domain.sensors.reading_quality":
                    raise AssertionError(
                        f"{path.relative_to(API_APP)} imports shared reading-quality "
                        "contracts from sensors; use domain.shared.reading_quality"
                    )
                if node.level and node.module == "domain.fleet.devices":
                    imported_names = {alias.name for alias in node.names}
                    assert "SensorChannel" not in imported_names, (
                        f"{path.relative_to(API_APP)} imports SensorChannel from "
                        "fleet; use domain.shared.device instead"
                    )
                    assert "DeviceSnapshot" not in imported_names, (
                        f"{path.relative_to(API_APP)} imports DeviceSnapshot from "
                        "fleet; use domain.shared.device instead"
                    )
                    assert "DeviceOperationalStatus" not in imported_names, (
                        f"{path.relative_to(API_APP)} imports operational status "
                        "from fleet; use domain.shared.device instead"
                    )
                if node.level and node.module == "domain.fleet.location":
                    assert "LocationTelemetrySnapshot" not in {
                        alias.name for alias in node.names
                    }, (
                        f"{path.relative_to(API_APP)} imports "
                        "LocationTelemetrySnapshot from fleet; use "
                        "domain.shared.location instead"
                    )
                if node.level and node.module == "domain.fleet.device_health":
                    assert "DeviceHealthSnapshot" not in {
                        alias.name for alias in node.names
                    }, (
                        f"{path.relative_to(API_APP)} imports DeviceHealthSnapshot "
                        "from fleet; use domain.shared.device instead"
                    )
                if node.level and node.module == "domain.fleet.buoy":
                    imported_names = {alias.name for alias in node.names}
                    assert "BuoyIdentitySnapshot" not in imported_names, (
                        f"{path.relative_to(API_APP)} imports "
                        "BuoyIdentitySnapshot from fleet; use "
                        "domain.shared.buoy instead"
                    )
                    assert "BuoySnapshot" not in imported_names, (
                        f"{path.relative_to(API_APP)} imports BuoySnapshot from "
                        "fleet; use domain.shared.buoy instead"
                    )
                    assert "BuoyOperationalStatus" not in imported_names, (
                        f"{path.relative_to(API_APP)} imports "
                        "BuoyOperationalStatus from fleet; use "
                        "domain.shared.buoy_status instead"
                    )


def test_fleet_location_consumers_use_shared_domain_contract() -> None:
    application_modules = imported_modules(API_APP / "application" / "fleet")
    persistence_modules = imported_modules(
        API_APP / "adapters" / "postgres" / "fleet"
    )

    assert not imports_package(application_modules, "app.domain.fleet.location")
    assert not imports_package(persistence_modules, "app.domain.fleet.location")


def test_fleet_device_consumers_use_shared_device_contracts() -> None:
    roots = (
        API_APP / "application" / "fleet",
        API_APP / "adapters" / "postgres" / "fleet",
    )
    shared_contracts = {
        "DEVICE_FIRMWARE_MAX_LENGTH",
        "DEVICE_ID_MAX_LENGTH",
        "DEVICE_ID_MIN_LENGTH",
        "SENSOR_ID_MAX_LENGTH",
        "DeviceOperationalStatus",
        "DeviceOwnershipError",
        "DeviceSnapshot",
        "SensorChannel",
        "VALID_SENSOR_CHANNELS",
        "validate_sensor_channel_assignment",
    }

    for root in roots:
        for path in root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom):
                    continue
                if node.level and node.module == "domain.fleet.devices":
                    imported_names = {alias.name for alias in node.names}
                    assert not imported_names.intersection(shared_contracts), path


def test_fleet_device_health_uses_shared_device_contracts() -> None:
    source = (API_APP / "domain" / "fleet" / "device_health.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level and node.module == "devices":
            imported_names = {alias.name for alias in node.names}
            assert not imported_names.intersection(
                {"DeviceOperationalStatus", "DeviceSnapshot"}
            )

    application_source = (
        API_APP / "application" / "fleet" / "device_health.py"
    ).read_text(encoding="utf-8")
    application_tree = ast.parse(application_source)
    assert not any(
        isinstance(node, ast.ImportFrom)
        and node.level
        and node.module == "domain.fleet.device_health"
        and any(alias.name == "DeviceHealthSnapshot" for alias in node.names)
        for node in ast.walk(application_tree)
    )


def test_fleet_buoy_consumers_use_shared_contracts() -> None:
    roots = (
        API_APP / "application" / "fleet",
        API_APP / "adapters" / "postgres" / "fleet",
    )
    shared_contracts = {
        "BuoyIdentitySnapshot",
        "BuoyOperationalStatus",
        "BuoySnapshot",
    }

    for root in roots:
        for path in root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level:
                    if node.module == "domain.fleet.buoy":
                        imported_names = {alias.name for alias in node.names}
                        assert not imported_names.intersection(shared_contracts), path

    staleness_source = (API_APP / "domain" / "fleet" / "staleness.py").read_text(
        encoding="utf-8"
    )
    staleness_tree = ast.parse(staleness_source)
    assert not any(
        isinstance(node, ast.ImportFrom)
        and node.level
        and node.module == "buoy"
        and any(alias.name == "BuoyOperationalStatus" for alias in node.names)
        for node in ast.walk(staleness_tree)
    )


def test_battery_application_validates_devices_through_scoped_reader_port() -> None:
    for module_name in ("battery_ingestion.py", "battery_queries.py"):
        source = (
            API_APP / "application" / "sensors" / module_name
        ).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported_modules = {
            (node.module, node.level)
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        }
        assert ("domain.fleet.devices", 3) not in imported_modules
        assert "get_device_snapshot_for_buoy" in source


def test_http_adapters_import_shared_device_contracts_from_shared_domain() -> None:
    for path in (API_APP / "adapters" / "http").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            if node.level and node.module == "domain.fleet.devices":
                names = {alias.name for alias in node.names}
                assert "SensorChannel" not in names
                assert "DeviceSensorChannel" not in names
                assert "DEVICE_ID_MAX_LENGTH" not in names
                assert "DEVICE_ID_MIN_LENGTH" not in names
                assert "DEVICE_FIRMWARE_MAX_LENGTH" not in names


def test_fleet_domain_does_not_depend_on_sensor_context() -> None:
    modules = imported_modules(API_APP / "domain" / "fleet")

    assert not imports_package(modules, "app.domain.sensors")


def test_sensor_domain_does_not_depend_on_fleet_context() -> None:
    modules = imported_modules(API_APP / "domain" / "sensors")

    assert not imports_package(modules, "app.domain.fleet")


def test_telemetry_domain_does_not_depend_on_sensor_context() -> None:
    modules = imported_modules(API_APP / "domain" / "telemetry")

    assert not imports_package(modules, "app.domain.sensors")
    assert not imports_package(modules, "app.domain.fleet")


def test_telemetry_family_contract_is_shared_across_contexts() -> None:
    from app.domain.shared.telemetry_family import (
        TELEMETRY_READING_FAMILIES,
        TELEMETRY_RESULT_FAMILIES,
        TelemetryInputFamily,
        TelemetryResultFamily,
    )
    from app.domain.telemetry.family import (
        TELEMETRY_READING_FAMILIES as LegacyReadingFamilies,
        TELEMETRY_RESULT_FAMILIES as LegacyResultFamilies,
        TelemetryInputFamily as LegacyInputFamily,
        TelemetryResultFamily as LegacyResultFamily,
    )

    assert LegacyReadingFamilies is TELEMETRY_READING_FAMILIES
    assert LegacyResultFamilies is TELEMETRY_RESULT_FAMILIES
    assert LegacyInputFamily is TelemetryInputFamily
    assert LegacyResultFamily is TelemetryResultFamily
    assert (API_APP / "domain" / "shared" / "telemetry_family.py").is_file()
    assert (API_APP / "domain" / "telemetry" / "family.py").is_file()
    assert not imports_package(
        imported_modules(API_APP / "application" / "sensors"),
        "app.domain.telemetry",
    )


def test_analytics_domain_does_not_depend_on_fleet_or_sensor_contexts() -> None:
    modules = imported_modules(API_APP / "domain" / "analytics")

    assert not imports_package(modules, "app.domain.fleet")
    assert not imports_package(modules, "app.domain.sensors")


def test_maintenance_domain_does_not_depend_on_fleet_or_sensor_contexts() -> None:
    modules = imported_modules(API_APP / "domain" / "maintenance")

    assert not imports_package(modules, "app.domain.fleet")
    assert not imports_package(modules, "app.domain.sensors")


def test_domain_does_not_depend_on_api_or_persistence_frameworks() -> None:
    modules = imported_modules(API_APP / "domain")

    assert "app.domain.shared.device" in modules
    assert "app.domain.shared.reading_quality" in modules
    assert "app.domain.telemetry_types" not in modules
    assert not any(
        module == "app"
        or (module.startswith("app.") and not module.startswith("app.domain."))
        for module in modules
    )
    assert not imports_package(modules, "fastapi")
    assert not imports_package(modules, "sqlalchemy")
    assert not imports_package(modules, "pydantic")


def test_fleet_device_facade_preserves_shared_contract_exports() -> None:
    from app.domain.fleet.devices import (
        DeviceOperationalStatus as LegacyDeviceOperationalStatus,
        DeviceSnapshot as LegacyDeviceSnapshot,
        SensorChannel as LegacySensorChannel,
    )
    from app.domain.shared.device import (
        DeviceOperationalStatus,
        DeviceSnapshot,
        SensorChannel,
    )

    assert LegacyDeviceOperationalStatus is DeviceOperationalStatus
    assert LegacyDeviceSnapshot is DeviceSnapshot
    assert LegacySensorChannel is SensorChannel


def test_domain_functions_declare_input_and_return_annotations() -> None:
    untyped_signatures = untyped_function_signatures(API_APP / "domain")

    assert not untyped_signatures, (
        "Domain functions must type all inputs and outputs: "
        f"{', '.join(untyped_signatures)}"
    )


def test_application_functions_declare_input_and_return_annotations() -> None:
    untyped_signatures = untyped_function_signatures(API_APP / "application")

    assert not untyped_signatures, (
        "Application functions must type all inputs and outputs: "
        f"{', '.join(untyped_signatures)}"
    )


def test_adapter_and_composition_functions_declare_input_and_return_annotations() -> None:
    untyped_signatures = [
        signature
        for layer in ("adapters", "composition", "workers")
        for signature in untyped_function_signatures(API_APP / layer)
    ]

    assert not untyped_signatures, (
        "Adapter, composition, and worker functions must type all inputs and "
        f"outputs: {', '.join(untyped_signatures)}"
    )


def test_application_does_not_depend_on_http_or_database_frameworks() -> None:
    modules = imported_modules(API_APP / "application")
    infrastructure_packages = (
        "fastapi",
        "httpx",
        "opentelemetry",
        "prometheus_client",
        "psycopg",
        "pydantic",
        "requests",
        "sqlalchemy",
        "starlette",
    )

    assert "app.application.ports" not in modules
    assert not (API_APP / "application" / "ports.py").exists()
    assert "app.domain.analytics.wave" in modules
    assert not any(
        module == "app"
        or (
            module.startswith("app.")
            and not module.startswith(("app.application.", "app.domain."))
        )
        for module in modules
    )
    assert not any(
        imports_package(modules, package) for package in infrastructure_packages
    )
    assert "os" not in modules


def test_application_context_domain_imports_follow_the_allowlist() -> None:
    contexts = (
        "analytics",
        "fleet",
        "maintenance",
        "observability",
        "sensors",
        "system",
        "telemetry",
    )
    allowed_cross_context_domain_imports: set[tuple[str, str]] = set()

    violations = []
    for context in contexts:
        modules = imported_modules(API_APP / "application" / context)
        imported_contexts = {
            module.split(".")[2]
            for module in modules
            if module.startswith("app.domain.")
            and len(module.split(".")) > 2
            and module.split(".")[2] not in {"shared", context}
        }
        violations.extend(
            (context, imported_context)
            for imported_context in imported_contexts
            if (context, imported_context) not in allowed_cross_context_domain_imports
        )

    assert not violations, (
        "Application contexts imported unapproved domain contexts: "
        f"{sorted(violations)}"
    )


def test_domain_contexts_do_not_import_each_other_directly() -> None:
    contexts = {"analytics", "fleet", "maintenance", "sensors", "telemetry"}
    violations = []

    for context in contexts:
        modules = imported_modules(API_APP / "domain" / context)
        imported_contexts = {
            module.split(".")[2]
            for module in modules
            if module.startswith("app.domain.")
            and len(module.split(".")) > 2
            and module.split(".")[2] not in {"shared", context}
        }
        violations.extend((context, dependency) for dependency in imported_contexts)

    assert not violations, (
        "Domain contexts imported each other instead of using shared contracts: "
        f"{sorted(violations)}"
    )


def test_postgres_adapter_context_imports_follow_approved_matrix() -> None:
    contexts = {"analytics", "fleet", "maintenance", "sensors", "system", "telemetry"}
    allowed = {
        "analytics": {"fleet", "sensors"},
        "fleet": {"sensors"},
        "maintenance": {"fleet", "sensors"},
        "sensors": set(),
        "system": set(),
        "telemetry": {"fleet", "sensors"},
    }
    violations = []

    for context in contexts:
        modules = imported_modules(API_APP / "adapters" / "postgres" / context)
        imported_contexts = {
            module.split(".")[3]
            for module in modules
            if module.startswith("app.adapters.postgres.")
            and len(module.split(".")) > 3
            and module.split(".")[3] not in {"shared", context}
        }
        violations.extend(
            (context, dependency)
            for dependency in imported_contexts
            if dependency not in allowed[context]
        )

    assert not violations, (
        "PostgreSQL adapter contexts added unapproved cross-context imports: "
        f"{sorted(violations)}"
    )


def test_telemetry_application_uses_shared_sensor_contracts() -> None:
    telemetry_application = API_APP / "application" / "telemetry"
    imported_sensor_modules = set()

    for path in telemetry_application.rglob("*.py"):
        imported_sensor_modules.update(
            imported_sensor_domain_modules(
                path.read_text(encoding="utf-8"), path
            )
        )

    assert imported_sensor_modules == set()


def test_sensor_import_allowlist_resolves_all_import_forms() -> None:
    source = "\n".join(
        (
            "import app.domain.sensors.temperature",
            "from app.domain import sensors",
            "from app.domain.sensors import temperature",
            "from app.domain.sensors import SensorTelemetrySnapshot",
        )
    )

    assert imported_sensor_domain_modules(
        source, API_APP / "application" / "telemetry" / "imports.py"
    ) == {
        "app.domain.sensors",
        "app.domain.sensors.temperature",
    }


def test_analytics_application_ports_use_structural_sensor_contracts() -> None:
    modules = imported_modules(API_APP / "application" / "analytics")

    assert not imports_package(modules, "app.domain.sensors")

    from app.application.analytics.ports import (
        ImuWaveReading,
        PressureAnalysisReading,
        TemperatureAnalysisReading,
    )

    assert ImuWaveReading.__module__ == "app.application.analytics.ports"
    assert PressureAnalysisReading.__module__ == "app.application.analytics.ports"
    assert TemperatureAnalysisReading.__module__ == "app.application.analytics.ports"


def test_maintenance_application_ports_use_structural_sensor_contracts() -> None:
    from collections.abc import Mapping, Sequence

    modules = imported_modules(API_APP / "application" / "maintenance")

    assert not imports_package(modules, "app.domain.sensors")

    from app.application.maintenance.contracts import (
        MaintenanceSensorHealth,
        MaintenanceTemperatureReading,
    )
    from app.application.maintenance.ports import MaintenanceSensorHealthResult
    from app.domain.shared.reading_quality import MeasuredReading
    from app.domain.shared.sensor_family import SensorFamily

    assert (
        MaintenanceTemperatureReading.__module__
        == "app.application.maintenance.contracts"
    )
    assert get_type_hints(MaintenanceSensorHealthResult) == {
        "health": MaintenanceSensorHealth,
        "degradation_description": str,
        "latest_readings": Mapping[SensorFamily, Sequence[MeasuredReading]],
    }


def test_maintenance_application_does_not_depend_on_analytics_domain() -> None:
    modules = imported_modules(API_APP / "application" / "maintenance")

    assert not imports_package(modules, "app.domain.analytics")

    from app.application.maintenance.alert_ports import TemperatureAlertAnalyzer

    assert TemperatureAlertAnalyzer.__module__ == "app.application.maintenance.alert_ports"


def test_shared_sensor_reader_uses_the_shared_telemetry_snapshot() -> None:
    from typing import get_args, get_origin, get_type_hints

    from app.adapters.postgres.sensors.sensor_health_repository import SensorHealthRepository
    from app.application.shared.sensor_telemetry_reader import SensorTelemetryReader
    from app.domain.shared.sensor_telemetry import SensorTelemetrySnapshot

    modules = imported_modules(API_APP / "application" / "shared")
    assert not imports_package(modules, "app.domain.sensors")
    assert get_type_hints(SensorTelemetrySnapshot) == {
        "buoy_id": str,
        "measured_at": datetime,
        "sensor_channel": SensorChannel,
        "quality": ReadingQuality,
        "device_id": str | None,
        "sensor_id": str | None,
        "firmware_version": str | None,
    }
    sensor_snapshots = (
        TemperatureTelemetrySnapshot,
        PressureTelemetrySnapshot,
        SalinityTelemetrySnapshot,
        ImuTelemetrySnapshot,
        AmbientLightTelemetrySnapshot,
        WindTelemetrySnapshot,
        MarineCurrentTelemetrySnapshot,
        TurbidityTelemetrySnapshot,
        DissolvedOxygenTelemetrySnapshot,
        PHTelemetrySnapshot,
        ConductivityTelemetrySnapshot,
        ChlorophyllATelemetrySnapshot,
        RainfallTelemetrySnapshot,
        HumidityTelemetrySnapshot,
        AirTemperatureTelemetrySnapshot,
        AtmosphericPressureTelemetrySnapshot,
        AcousticAltimeterTelemetrySnapshot,
        UnderwaterAcousticTelemetrySnapshot,
    )
    assert all(
        issubclass(snapshot, SensorTelemetrySnapshot) for snapshot in sensor_snapshots
    )

    reader_methods = (
        "list_temperatures",
        "list_pressures",
        "list_salinity",
        "list_imu",
        "list_ambient_light",
        "list_wind",
        "list_marine_current",
        "list_turbidity",
        "list_dissolved_oxygen",
        "list_ph",
        "list_conductivity",
        "list_chlorophyll_a",
        "list_rainfall",
        "list_humidity",
        "list_air_temperature",
        "list_atmospheric_pressure",
        "list_acoustic_altimeter",
        "list_underwater_acoustic",
    )
    for method_name in reader_methods:
        method = getattr(SensorTelemetryReader, method_name)
        assert get_type_hints(method)["return"] == Sequence[SensorTelemetrySnapshot]
        adapter_method = getattr(SensorHealthRepository, method_name)
        adapter_return = get_type_hints(adapter_method)["return"]
        assert get_origin(adapter_return) is list
        concrete_snapshot = get_args(adapter_return)[0]
        assert issubclass(concrete_snapshot, SensorTelemetrySnapshot)


def test_sensor_reading_quality_contracts_reexport_from_shared_domain() -> None:
    from app.domain.shared.reading_quality import (
        MeasuredReading,
        classify_latest_readings,
        latest_usable_reading,
    )
    from app.domain.sensors.reading_quality import (
        MeasuredReading as SensorMeasuredReading,
        classify_latest_readings as classify_sensor_readings,
        latest_usable_reading as latest_sensor_reading,
    )

    assert SensorMeasuredReading is MeasuredReading
    assert classify_sensor_readings is classify_latest_readings
    assert latest_sensor_reading is latest_usable_reading
    assert classify_latest_readings.__module__ == "app.domain.shared.reading_quality"


def test_telemetry_schemas_and_domain_snapshots_share_channel_and_quality_types() -> None:
    reading_schemas = [
        model
        for model in vars(telemetry_schemas).values()
        if isinstance(model, type)
        and model.__module__ == telemetry_schemas.__name__
        and model.__name__.endswith("ReadingCreate")
        and "sensor_channel" in model.model_fields
    ]
    assert reading_schemas
    for model in reading_schemas:
        assert model.model_fields["sensor_channel"].annotation is SensorChannel
        assert model.model_fields["quality"].annotation is ReadingQuality

    assert BatteryReadingCreate.model_fields["device_id"].annotation is SensorChannel
    assert BatteryTelemetrySnapshot.__module__ == "app.domain.shared.battery"
    from app.domain.sensors.battery import BatteryTelemetrySnapshot as LegacyBatterySnapshot

    assert LegacyBatterySnapshot is BatteryTelemetrySnapshot
    assert validate_battery_percentage.__module__ == "app.domain.sensors.battery"
    assert LocationTelemetrySnapshot.__module__ == "app.domain.shared.location"
    from app.domain.fleet.location import LocationTelemetrySnapshot as FleetLocationSnapshot

    assert FleetLocationSnapshot is LocationTelemetrySnapshot
    from app.domain.fleet.buoy import BuoyIdentitySnapshot as FleetBuoyIdentitySnapshot
    from app.domain.shared.buoy import BuoyIdentitySnapshot

    assert BuoyIdentitySnapshot.__module__ == "app.domain.shared.buoy"
    assert FleetBuoyIdentitySnapshot is BuoyIdentitySnapshot
    from app.domain.fleet.device_health import DeviceHealthSnapshot as FleetDeviceHealthSnapshot
    from app.domain.shared.device import DeviceHealthSnapshot

    assert DeviceHealthSnapshot.__module__ == "app.domain.shared.device"
    assert FleetDeviceHealthSnapshot is DeviceHealthSnapshot
    assert ImuTelemetrySnapshot.__module__ == "app.domain.sensors.imu"
    assert AmbientLightTelemetrySnapshot.__module__ == "app.domain.sensors.ambient_light"
    assert WindTelemetrySnapshot.__module__ == "app.domain.sensors.wind"
    assert MarineCurrentTelemetrySnapshot.__module__ == "app.domain.sensors.marine_current"
    assert SalinityTelemetrySnapshot.__module__ == "app.domain.sensors.salinity"
    assert TurbidityTelemetrySnapshot.__module__ == "app.domain.sensors.turbidity"
    assert DissolvedOxygenTelemetrySnapshot.__module__ == "app.domain.sensors.dissolved_oxygen"
    assert PHTelemetrySnapshot.__module__ == "app.domain.sensors.ph"
    assert ConductivityTelemetrySnapshot.__module__ == "app.domain.sensors.conductivity"
    assert ChlorophyllATelemetrySnapshot.__module__ == "app.domain.sensors.chlorophyll_a"
    assert RainfallTelemetrySnapshot.__module__ == "app.domain.sensors.rainfall"
    assert HumidityTelemetrySnapshot.__module__ == "app.domain.sensors.humidity"
    assert AirTemperatureTelemetrySnapshot.__module__ == "app.domain.sensors.air_temperature"
    assert AtmosphericPressureTelemetrySnapshot.__module__ == "app.domain.sensors.atmospheric_pressure"
    assert AcousticAltimeterTelemetrySnapshot.__module__ == "app.domain.sensors.acoustic_altimeter"
    assert UnderwaterAcousticTelemetrySnapshot.__module__ == "app.domain.sensors.underwater_acoustic"
    assert SensorTelemetrySnapshot.__module__ == "app.domain.shared.sensor_telemetry"
    from app.domain.sensors.sensor_telemetry import (
        SensorTelemetrySnapshot as LegacySensorTelemetrySnapshot,
    )

    assert LegacySensorTelemetrySnapshot is SensorTelemetrySnapshot
    assert latest_usable_reading.__module__ == "app.domain.shared.reading_quality"

    sensor_snapshots = (
        PressureTelemetrySnapshot,
        TemperatureTelemetrySnapshot,
        ImuTelemetrySnapshot,
        AmbientLightTelemetrySnapshot,
        WindTelemetrySnapshot,
        MarineCurrentTelemetrySnapshot,
        SalinityTelemetrySnapshot,
        TurbidityTelemetrySnapshot,
        DissolvedOxygenTelemetrySnapshot,
        PHTelemetrySnapshot,
        ConductivityTelemetrySnapshot,
        ChlorophyllATelemetrySnapshot,
        RainfallTelemetrySnapshot,
        HumidityTelemetrySnapshot,
        AirTemperatureTelemetrySnapshot,
        AtmosphericPressureTelemetrySnapshot,
        AcousticAltimeterTelemetrySnapshot,
        UnderwaterAcousticTelemetrySnapshot,
    )
    for model in sensor_snapshots:
        annotations = get_type_hints(model)
        assert annotations["sensor_channel"] is SensorChannel
        assert annotations["quality"] is ReadingQuality


def test_sensor_application_ports_use_the_domain_channel_type() -> None:
    from collections.abc import Iterable

    from app.application.maintenance.alert_ports import TemperatureAlertsReader
    from app.application.sensors.battery_ports import BatteryMetrics
    from app.application.fleet.device_heartbeat import record_device_heartbeat
    from app.application.fleet.ports import FleetMetrics
    from app.application.sensors.sensor_health_ports import SensorHealthReader
    from app.application.sensors.flow_ports import WindTelemetryGateway
    from app.application.fleet.ports import AvailabilityMetrics
    from app.application.sensors.sensor_reading_metrics import record_sensor_reading_metrics
    from app.domain.fleet.devices import validate_device_registration

    assert get_type_hints(WindTelemetryGateway.list_wind)["sensor_channel"] == (
        SensorChannel | None
    )
    assert get_type_hints(SensorHealthReader.list_wind)["sensor_channel"] == (
        SensorChannel | None
    )
    assert (
        get_type_hints(TemperatureAlertsReader.list_temperatures)["sensor_channel"]
        == SensorChannel | None
    )
    assert (
        get_type_hints(BatteryMetrics.record_reading)["sensor_channel"]
        is SensorChannel
    )
    assert (
        get_type_hints(FleetMetrics.record_device_heartbeat)["sensor_channel"]
        is SensorChannel
    )
    assert (
        get_type_hints(AvailabilityMetrics.restore_device_heartbeat)["sensor_channel"]
        is SensorChannel
    )
    assert (
        get_type_hints(record_sensor_reading_metrics)["sensor_channel"]
        is SensorChannel
    )
    assert (
        get_type_hints(record_device_heartbeat)["sensor_channels"]
        == Iterable[SensorChannel]
    )
    assert get_type_hints(record_sensor_reading_metrics)["quality"] is ReadingQuality
    assert get_type_hints(validate_device_registration)["sensor_channel"] is SensorChannel


def test_sensor_channel_adapters_use_domain_type_outside_http_boundary() -> None:
    offenders = []
    for path in API_APP.rglob("*.py"):
        if "routers" in path.parts or "schemas" in path.parts:
            continue
        module = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(module):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for argument in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs):
                if argument.arg != "sensor_channel" or argument.annotation is None:
                    continue
                if any(
                    isinstance(annotation, ast.Name) and annotation.id == "str"
                    for annotation in ast.walk(argument.annotation)
                ):
                    offenders.append(f"{path.relative_to(API_APP)}:{node.name}")
    assert not offenders, f"Sensor channel adapters still use str: {offenders}"


def test_temperature_alert_status_uses_domain_type() -> None:
    from app.application.maintenance.alert_ports import TemperatureAlertStore
    from app.application.maintenance.temperature_alerts import list_stored_temperature_alerts
    from app.domain.maintenance.temperature_alert import (
        TemperatureAlertSnapshot,
        TemperatureAlertSeverity,
        TemperatureAlertStatus,
        TemperatureAnomalySnapshot,
    )
    from app.adapters.postgres.maintenance.temperature_alert_repository import TemperatureAlertRepository

    assert (
        get_type_hints(TemperatureAlertSnapshot)["status"]
        is TemperatureAlertStatus
    )
    assert (
        get_type_hints(TemperatureAlertStore.list_alerts)["status"]
        is TemperatureAlertStatus
    )
    assert (
        get_type_hints(list_stored_temperature_alerts)["status"]
        is TemperatureAlertStatus
    )
    assert (
        get_type_hints(TemperatureAlertRepository.list_alerts)["status"]
        is TemperatureAlertStatus
    )
    assert (
        get_type_hints(TemperatureAlertSnapshot)["severity"]
        is TemperatureAlertSeverity
    )
    assert (
        get_type_hints(TemperatureAnomalySnapshot)["severity"]
        is TemperatureAlertSeverity
    )


def test_sensor_health_results_keep_domain_status_and_decision_types() -> None:
    from collections.abc import Mapping

    from app.domain.shared.reading_quality import MeasuredReading
    from app.domain.fleet.devices import SensorChannel
    from app.domain.sensors.sensor_family import SensorFamily
    from app.domain.sensors.sensor_health import SensorHealthEvaluation, SensorHealthSnapshot
    from app.domain.sensors.sensor_status import sensor_health_status
    from app.domain.shared.sensor_health import (
        ChannelDecision,
        SensorHealthStatus,
    )
    from app.application.sensors.sensor_health_ports import SensorHealthMetrics
    from app.adapters.prometheus.sensor_health_metrics import PrometheusSensorHealthMetrics

    assert get_type_hints(sensor_health_status)["return"] is SensorHealthStatus
    assert get_type_hints(SensorHealthEvaluation)["status"] is SensorHealthStatus
    assert get_type_hints(SensorHealthSnapshot)["status"] is SensorHealthStatus
    from app.domain.sensors.sensor_health import ChannelDecision as LegacyDecision
    from app.domain.sensors.sensor_status import SensorHealthStatus as LegacyStatus

    assert LegacyDecision is ChannelDecision
    assert LegacyStatus is SensorHealthStatus
    assert get_type_hints(SensorHealthEvaluation)["decisions"] == dict[SensorFamily, ChannelDecision]
    assert (
        get_type_hints(SensorHealthSnapshot)["decisions"]
        == dict[SensorFamily, ChannelDecision] | None
    )
    assert (
        get_type_hints(SensorHealthMetrics.record_evaluation)["decisions"]
        == Mapping[SensorFamily, ChannelDecision]
    )
    assert (
        get_type_hints(PrometheusSensorHealthMetrics.record_evaluation)["decisions"]
        == Mapping[SensorFamily, ChannelDecision]
    )
    assert (
        get_type_hints(SensorHealthMetrics.record_evaluation)["readings"]
        == Mapping[SensorFamily, Mapping[SensorChannel, MeasuredReading | None]]
    )
    assert (
        get_type_hints(PrometheusSensorHealthMetrics.record_evaluation)["readings"]
        == Mapping[SensorFamily, Mapping[SensorChannel, MeasuredReading | None]]
    )


def test_sensor_health_calculations_use_explicit_key_types() -> None:
    from collections.abc import Mapping, Sequence

    from app.domain.fleet.devices import SensorChannel
    from app.domain.sensors.sensor_completeness import missing_sensor_channels
    from app.domain.shared.sensor_health import MissingSensorChannelLabel
    from app.domain.sensors.sensor_family import SensorFamily
    from app.domain.shared.reading_quality import MeasuredReading
    from app.domain.sensors.sensor_health_analysis import calculate_sensor_health_deltas
    from app.domain.shared.sensor_telemetry import SensorTelemetrySnapshot
    from app.domain.sensors.sensor_health_rules import (
        DegradedSensorName,
        SensorHealthDeltaName,
        degraded_sensor_names,
    )

    assert (
        get_type_hints(calculate_sensor_health_deltas)["readings"]
        == Mapping[SensorFamily, Mapping[SensorChannel, Sequence[SensorTelemetrySnapshot]]]
    )
    assert (
        get_type_hints(calculate_sensor_health_deltas)["return"]
        == dict[SensorHealthDeltaName, float | None]
    )
    assert get_type_hints(missing_sensor_channels)["return"] == list[MissingSensorChannelLabel]
    assert (
        get_type_hints(missing_sensor_channels)["sensor_readings"]
        == Mapping[SensorFamily, Mapping[SensorChannel, MeasuredReading | None]]
    )
    assert (
        get_type_hints(degraded_sensor_names)["return"]
        == list[DegradedSensorName]
    )


def test_sensor_health_collector_maps_batch_families_explicitly() -> None:
    from typing import get_args

    from app.application.sensors.sensor_health import (
        SENSOR_HEALTH_READING_FAMILIES,
        SensorHealthReadings,
        SensorHealthSnapshot,
        collect_sensor_readings,
    )
    from app.domain.sensors.sensor_family import SensorFamily
    from app.domain.sensors.sensor_health_rules import SensorHealthDeltaName
    from app.domain.shared.telemetry_family import TELEMETRY_READING_FAMILIES

    batch_families = [batch for batch, _ in SENSOR_HEALTH_READING_FAMILIES]
    sensor_families = [sensor for _, sensor in SENSOR_HEALTH_READING_FAMILIES]
    assert len(batch_families) == len(set(batch_families))
    assert len(sensor_families) == len(set(sensor_families))
    assert {batch for batch, _ in SENSOR_HEALTH_READING_FAMILIES} == (
        set(TELEMETRY_READING_FAMILIES) - {"battery"}
    )
    assert set(sensor_families) == set(get_args(SensorFamily))
    assert get_type_hints(collect_sensor_readings)["return"] == SensorHealthReadings
    assert get_type_hints(SensorHealthSnapshot)["readings"] == SensorHealthReadings
    assert get_type_hints(SensorHealthSnapshot)["deltas"] == dict[
        SensorHealthDeltaName, float | None
    ]


def test_battery_health_results_keep_domain_status_and_channel_types() -> None:
    from app.domain.sensors.battery_health import (
        BatteryHealthEstimate,
        BatteryHealthSnapshot,
        BatteryHealthStatus,
        estimate_battery_health,
    )
    from app.domain.fleet.devices import SensorChannel

    assert get_type_hints(BatteryHealthSnapshot)["status"] is BatteryHealthStatus
    assert get_type_hints(BatteryHealthEstimate)["status"] is BatteryHealthStatus
    assert get_type_hints(estimate_battery_health)["return"] is BatteryHealthEstimate
    assert (
        get_type_hints(BatteryHealthSnapshot)["degraded_devices"]
        == tuple[SensorChannel, ...]
    )
    assert (
        get_type_hints(BatteryHealthEstimate)["degraded_devices"]
        == tuple[SensorChannel, ...]
    )


def test_buoy_status_uses_domain_operational_type() -> None:
    from app.domain.fleet.buoy import (
        BuoyOperationalStatus,
        BuoySnapshot,
        BuoyStatusCommand,
        StaleBuoySnapshot,
    )
    from app.domain.maintenance import is_buoy_silent
    from app.domain.fleet.staleness import stale_age_seconds

    assert get_type_hints(BuoySnapshot)["status"] is BuoyOperationalStatus
    from app.domain.shared.buoy import BuoySnapshot as SharedBuoySnapshot

    assert BuoySnapshot.__module__ == "app.domain.shared.buoy"
    assert SharedBuoySnapshot is BuoySnapshot
    assert get_type_hints(StaleBuoySnapshot)["status"] is BuoyOperationalStatus
    assert get_type_hints(BuoyStatusCommand)["status"] is BuoyOperationalStatus
    assert get_type_hints(stale_age_seconds)["status"] is BuoyOperationalStatus
    assert get_type_hints(is_buoy_silent)["status"] is BuoyOperationalStatus


def test_maintenance_issue_contracts_use_domain_value_types() -> None:
    from app.domain.fleet.buoy import BuoyOperationalStatus
    from app.domain.maintenance import (
        MaintenanceIssueSnapshot,
        MaintenanceIssueType,
        MaintenanceSeverity,
    )
    from app.application.maintenance.issue_builder import (
        build_maintenance_issues_for_buoy,
        build_operational_maintenance_issues,
        build_sensor_health_maintenance_issues,
    )
    from app.application.maintenance.contracts import MaintenanceSensorHealth

    assert get_type_hints(MaintenanceIssueSnapshot)["issue_type"] is MaintenanceIssueType
    assert get_type_hints(MaintenanceIssueSnapshot)["severity"] is MaintenanceSeverity
    assert (
        get_type_hints(build_operational_maintenance_issues)["status"]
        is BuoyOperationalStatus
    )
    assert (
        get_type_hints(build_maintenance_issues_for_buoy)["status"]
        is BuoyOperationalStatus
    )
    assert (
        get_type_hints(build_sensor_health_maintenance_issues)["health"]
        is MaintenanceSensorHealth
    )
    assert (
        get_type_hints(build_maintenance_issues_for_buoy)["sensor_health"]
        is MaintenanceSensorHealth
    )
    issue_builder_path = (
        API_APP / "application" / "maintenance" / "issue_builder.py"
    )
    issue_builder_ast = ast.parse(issue_builder_path.read_text(encoding="utf-8"))
    assert not any(
        isinstance(node, ast.ImportFrom)
        and node.module is not None
        and node.module.startswith("app.domain.sensors.")
        for node in ast.walk(issue_builder_ast)
    )


def test_basic_analytics_use_domain_confidence_and_sea_state_types() -> None:
    from app.domain.shared.analysis import AnalysisConfidence, SeaState
    from app.domain.analytics.battery import (
        BatteryAnalysisSnapshot,
        BatteryDischargeEstimate,
    )
    from app.domain.fleet.movement import MovementAnalysisSnapshot, MovementEstimate
    from app.domain.analytics.pressure import PressureAnalysisSnapshot, PressureEstimate

    for model in (
        BatteryAnalysisSnapshot,
        BatteryDischargeEstimate,
        MovementAnalysisSnapshot,
        MovementEstimate,
        PressureAnalysisSnapshot,
        PressureEstimate,
    ):
        assert get_type_hints(model)["confidence"] is AnalysisConfidence
    for model in (PressureAnalysisSnapshot, PressureEstimate):
        assert get_type_hints(model)["sea_state"] is SeaState


def test_wave_analytics_use_the_wave_confidence_type() -> None:
    from app.domain.analytics.wave import (
        WaveAnalysisSnapshot,
        WaveConfidence,
        WaveEstimate,
        WavePeriodEstimate,
    )

    assert get_type_hints(WaveEstimate)["confidence"] is WaveConfidence
    assert get_type_hints(WavePeriodEstimate)["confidence"] is WaveConfidence
    assert get_type_hints(WaveAnalysisSnapshot)["confidence"] is WaveConfidence
    assert get_type_hints(WaveAnalysisSnapshot)["period_confidence"] is WaveConfidence


def test_sensor_family_catalog_matches_metric_adapters() -> None:
    from typing import get_args

    from app.application.sensors.sensor_reading_metrics import (
        _SENSOR_METRICS,
        record_sensor_reading_metrics,
    )
    from app.domain.shared.sensor_family import SensorFamily, VALID_SENSOR_FAMILIES

    catalog = set(get_args(SensorFamily))
    assert catalog == set(VALID_SENSOR_FAMILIES)
    assert catalog == set(_SENSOR_METRICS)
    assert (
        get_type_hints(record_sensor_reading_metrics)["sensor_family"]
        is SensorFamily
    )
    from app.domain.sensors.sensor_family import SensorFamily as LegacySensorFamily

    assert LegacySensorFamily is SensorFamily


def test_frontend_sensor_measurement_catalog_covers_every_api_family() -> None:
    from app.domain.shared.sensor_family import VALID_SENSOR_FAMILIES

    frontend_formatting = API_APP.parents[1] / "frontend" / "sensor-format.js"
    source = frontend_formatting.read_text(encoding="utf-8")
    configured_families = re.findall(r'\{ family: "([a-z_]+)", label:', source)

    repeated_families = {
        family for family in configured_families if configured_families.count(family) > 1
    }
    assert repeated_families == {"wind", "marine_current"}
    assert set(configured_families) == set(VALID_SENSOR_FAMILIES) | {"battery"}


def test_sensor_family_catalog_matches_postgres_ingestion_registry() -> None:
    from app.adapters.postgres.telemetry.telemetry_ingestion import (
        _SENSOR_SNAPSHOT_TYPES,
    )
    from app.application.sensors.sensor_snapshot_factory import _SNAPSHOT_TYPES
    from app.adapters.postgres.sensors.sensor_telemetry_repositories import (
        SensorTelemetryRepositories,
    )
    from app.domain.shared.sensor_family import VALID_SENSOR_FAMILIES

    assert set(_SENSOR_SNAPSHOT_TYPES) == set(VALID_SENSOR_FAMILIES)
    assert _SNAPSHOT_TYPES == _SENSOR_SNAPSHOT_TYPES
    repositories = SensorTelemetryRepositories(db=object(), buoy_activity=object())
    for family in VALID_SENSOR_FAMILIES:
        writer = getattr(getattr(repositories, family), f"add_{family}")
        assert callable(writer)
        writer_types = get_type_hints(writer)
        assert writer_types["reading"] is _SENSOR_SNAPSHOT_TYPES[family]
        assert writer_types["return"] is _SENSOR_SNAPSHOT_TYPES[family]


def test_telemetry_ingestion_catalog_covers_each_sensor_family_once() -> None:
    from app.domain.shared.sensor_family import VALID_SENSOR_FAMILIES
    from app.domain.shared.telemetry_family import (
        TELEMETRY_READING_FAMILIES,
        TELEMETRY_SENSOR_FAMILIES,
    )

    input_families = [input_family for input_family, _ in TELEMETRY_SENSOR_FAMILIES]
    sensor_families = [sensor_family for _, sensor_family in TELEMETRY_SENSOR_FAMILIES]

    assert len(input_families) == len(set(input_families))
    assert len(sensor_families) == len(set(sensor_families))
    assert set(input_families) == set(TELEMETRY_READING_FAMILIES) - {"battery"}
    assert set(sensor_families) == set(VALID_SENSOR_FAMILIES)


def test_sensor_application_uses_shared_sensor_family_contract() -> None:
    modules = imported_modules(API_APP / "application" / "sensors")

    assert not imports_package(modules, "app.domain.sensors.sensor_family")


def test_http_schemas_preserve_domain_value_types() -> None:
    from app.domain.shared.analysis import AnalysisConfidence, SeaState
    from app.domain.sensors.battery_health import BatteryHealthStatus
    from app.domain.fleet.buoy import BuoyOperationalStatus
    from app.domain.maintenance import MaintenanceIssueType, MaintenanceSeverity
    from app.domain.sensors.sensor_family import SensorFamily
    from app.domain.shared.sensor_health import ChannelDecision
    from app.domain.sensors.sensor_health_rules import DegradedSensorName
    from app.domain.shared.sensor_health import SensorHealthStatus
    from app.domain.analytics.temperature import TemperatureTrend
    from app.domain.maintenance.temperature_alert import TemperatureAlertSeverity, TemperatureAlertStatus
    from app.domain.analytics.wave import WaveConfidence
    from app.adapters.http.schemas.analytics import (
        BatteryAnalysis,
        PressureAnalysis,
        TemperatureAnalysis,
        WaveAnalysis,
    )
    from app.adapters.http.schemas.battery import BatteryHealth
    from app.adapters.http.schemas.fleet import Buoy, BuoyHealth, MovementAnalysis
    from app.adapters.http.schemas.maintenance import (
        MaintenanceIssue,
        StoredTemperatureAlert,
        TemperatureAlert,
    )
    from app.adapters.http.schemas.sensors import SensorHealth

    assert get_type_hints(PressureAnalysis)["confidence"] is AnalysisConfidence
    assert get_type_hints(PressureAnalysis)["sea_state"] is SeaState
    assert get_type_hints(WaveAnalysis)["confidence"] is WaveConfidence
    assert get_type_hints(WaveAnalysis)["period_confidence"] is WaveConfidence
    assert get_type_hints(MovementAnalysis)["confidence"] is AnalysisConfidence
    assert get_type_hints(TemperatureAnalysis)["trend"] is TemperatureTrend
    assert get_type_hints(TemperatureAlert)["severity"] is TemperatureAlertSeverity
    assert get_type_hints(StoredTemperatureAlert)["status"] is TemperatureAlertStatus
    assert get_type_hints(BatteryAnalysis)["confidence"] is AnalysisConfidence
    assert get_type_hints(BatteryHealth)["status"] is BatteryHealthStatus
    assert get_type_hints(Buoy)["status"] is BuoyOperationalStatus
    assert get_type_hints(BuoyHealth)["status"] is BuoyOperationalStatus
    assert get_type_hints(MaintenanceIssue)["issue_type"] is MaintenanceIssueType
    assert get_type_hints(MaintenanceIssue)["severity"] is MaintenanceSeverity
    assert get_type_hints(SensorHealth)["status"] is SensorHealthStatus
    assert get_type_hints(SensorHealth)["degraded_sensors"] == list[DegradedSensorName]
    assert get_type_hints(SensorHealth)["decisions"] == dict[SensorFamily, ChannelDecision]


def test_http_schema_exports_domain_literals_as_openapi_enums() -> None:
    from app.adapters.http.schemas.analytics import (
        PressureAnalysis,
        WaveAnalysis,
    )
    from app.adapters.http.schemas.battery import BatteryHealth
    from app.adapters.http.schemas.fleet import Buoy
    from app.adapters.http.schemas.maintenance import MaintenanceIssue, TemperatureAlert
    from app.adapters.http.schemas.sensors import SensorHealth

    assert PressureAnalysis.model_json_schema()["properties"]["confidence"]["enum"] == [
        "experimental",
        "insufficient_data",
    ]
    assert WaveAnalysis.model_json_schema()["properties"]["period_confidence"]["enum"] == [
        "insufficient_data",
        "partial",
        "sensor_disagreement",
        "experimental",
    ]
    assert TemperatureAlert.model_json_schema()["properties"]["severity"]["const"] == "warning"
    assert BatteryHealth.model_json_schema()["properties"]["status"]["enum"] == [
        "insufficient_data",
        "consistent",
        "degraded",
    ]
    assert Buoy.model_json_schema()["properties"]["status"]["enum"] == [
        "active",
        "maintenance",
        "inactive",
    ]
    assert SensorHealth.model_json_schema()["properties"]["status"]["enum"] == [
        "consistent",
        "degraded",
        "insufficient_data",
    ]
    maintenance_schema = MaintenanceIssue.model_json_schema()["properties"]
    assert maintenance_schema["severity"]["enum"] == ["warning", "critical"]
    assert maintenance_schema["issue_type"]["enum"] == [
        "invalid_reading",
        "suspect_reading",
        "low_battery",
        "missing_redundant_device",
        "degraded_battery",
        "silent_buoy",
        "drift_detected",
        "degraded_sensor",
        "missing_sensor_channel",
        "stale_device",
    ]


def test_telemetry_batch_family_keys_use_domain_catalog() -> None:
    from typing import Any, Mapping, get_args

    from app.adapters.http.schemas.ingestion import TelemetryBatchCreate
    from app.application.telemetry.batch import (
        TELEMETRY_READING_FAMILIES,
        TelemetryBatchCommand,
    )
    from app.domain.shared.telemetry_family import TelemetryInputFamily

    assert TELEMETRY_READING_FAMILIES == get_args(TelemetryInputFamily)
    assert (
        get_type_hints(TelemetryBatchCommand)["readings"]
        == Mapping[TelemetryInputFamily, tuple[Mapping[str, Any], ...]]
    )
    batch_metadata_fields = {
        "device_id",
        "location",
        "device_runtime",
        "device_communications",
    }
    assert set(TelemetryBatchCreate.model_fields) - batch_metadata_fields == set(
        TELEMETRY_READING_FAMILIES
    )


def test_telemetry_ingest_result_families_use_domain_catalog() -> None:
    from typing import get_args

    from app.application.telemetry.batch_ingestion import TelemetryIngestOutcome
    from app.application.telemetry.ingestion import (
        TELEMETRY_FAMILIES,
        empty_accepted_reading_counts,
    )
    from app.domain.shared.telemetry_family import (
        TELEMETRY_RESULT_FAMILIES,
        TelemetryResultFamily,
    )
    from app.adapters.http.schemas.telemetry import TelemetryIngestResponse

    assert TELEMETRY_FAMILIES == TELEMETRY_RESULT_FAMILIES
    assert TELEMETRY_FAMILIES == get_args(TelemetryResultFamily)
    expected_counts = dict[TelemetryResultFamily, int]
    assert get_type_hints(TelemetryIngestOutcome)["accepted_by_family"] == expected_counts
    assert get_type_hints(empty_accepted_reading_counts)["return"] == expected_counts
    assert (
        get_type_hints(TelemetryIngestResponse)["accepted_by_family"]
        == expected_counts
    )


def test_imports_package_recognizes_nested_framework_modules() -> None:
    assert imports_package({"sqlalchemy.orm", "typing"}, "sqlalchemy")
    assert not imports_package({"sqlalchemy.orm", "typing"}, "fastapi")


def test_device_router_uses_scoped_http_contracts() -> None:
    device_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "devices.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module for node in ast.walk(device_router) if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.devices" in imported_modules
    assert "models" not in imported_modules


def test_fleet_router_uses_scoped_http_contracts() -> None:
    buoy_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module for node in ast.walk(buoy_router) if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.fleet" in imported_modules
    assert "models" not in imported_modules


def test_quality_router_uses_scoped_http_contracts() -> None:
    quality_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "quality.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for node in ast.walk(quality_router)
        if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.quality" in imported_modules
    assert "models" not in imported_modules


def test_battery_router_uses_scoped_http_contracts() -> None:
    battery_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "battery.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for node in ast.walk(battery_router)
        if isinstance(node, ast.ImportFrom)
    }
    called_attributes = {
        node.func.attr
        for node in ast.walk(battery_router)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "schemas.battery" in imported_modules
    assert "telemetry.ingestion" not in imported_modules
    assert "models" not in imported_modules
    assert "get_device_snapshot" not in called_attributes
    assert "get_device" not in called_attributes
    assert "battery_analysis" not in {
        node.name for node in battery_router.body if isinstance(node, ast.FunctionDef)
    }
    battery_queries = ast.parse(
        (API_APP / "application" / "sensors" / "battery_queries.py").read_text(encoding="utf-8")
    )
    query_calls = {
        node.func.attr
        for node in ast.walk(battery_queries)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "get_device_snapshot_for_buoy" in query_calls


def test_analytics_routers_use_scoped_http_contracts() -> None:
    analytics_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "analytics.py").read_text(encoding="utf-8")
    )
    alert_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "alerts.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for tree in (analytics_router, alert_router)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.analytics" in imported_modules
    alert_application_contexts = {
        node.module.split(".")[1]
        for node in ast.walk(alert_router)
        if isinstance(node, ast.ImportFrom)
        and node.module
        and node.module.startswith("application.")
    }
    assert alert_application_contexts == {"maintenance"}
    route_names = {
        node.name for node in analytics_router.body if isinstance(node, ast.FunctionDef)
    }
    assert "battery_analysis" in route_names
    assert "analytics_dependencies" in imported_modules
    assert "models" not in imported_modules


def test_sensor_health_router_uses_scoped_http_contracts() -> None:
    sensor_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "sensor_health.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for node in ast.walk(sensor_router)
        if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.sensors" in imported_modules
    assert "models" not in imported_modules


def test_maintenance_router_uses_scoped_http_contracts() -> None:
    maintenance_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "maintenance.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for node in ast.walk(maintenance_router)
        if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.maintenance" in imported_modules
    assert "models" not in imported_modules


def test_ingestion_router_uses_scoped_http_contracts() -> None:
    ingestion_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "ingestion.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for node in ast.walk(ingestion_router)
        if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.ingestion" in imported_modules
    assert "models" not in imported_modules
    application_contexts = {
        node.module.split(".")[1]
        for node in ast.walk(ingestion_router)
        if isinstance(node, ast.ImportFrom)
        and node.module
        and node.module.startswith("application.")
    }
    assert application_contexts == {"shared", "telemetry"}


def test_core_sensor_http_contracts_use_scoped_schema_modules() -> None:
    sensor_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "sensor_health.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for node in ast.walk(sensor_router)
        if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.sensors" in imported_modules
    assert "models" not in imported_modules

    ingestion_router = ast.parse(
        (API_APP / "adapters" / "http" / "routers" / "ingestion.py").read_text(encoding="utf-8")
    )
    ingestion_imports = {
        node.module
        for node in ast.walk(ingestion_router)
        if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.ingestion" in ingestion_imports
    assert "models" not in ingestion_imports

    fleet_router = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    fleet_imports = {
        node.module
        for node in ast.walk(fleet_router)
        if isinstance(node, ast.ImportFrom)
    }
    assert "schemas.fleet_summary" in fleet_imports
    assert "models" not in fleet_imports


def test_batch_ingestion_route_uses_injected_gateway() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "ingestion.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "ingest_telemetry"
    )
    calls = {
        child.func.id
        for child in ast.walk(route)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    gateway_parameter = next(
        argument for argument in route.args.args if argument.arg == "gateway"
    )
    assert "BuoyRepository" not in calls
    assert isinstance(gateway_parameter.annotation, ast.Name)
    assert gateway_parameter.annotation.id == "TelemetryIngestionGateway"
    collaborators_parameter = next(
        argument for argument in route.args.args if argument.arg == "collaborators"
    )
    assert isinstance(collaborators_parameter.annotation, ast.Name)
    assert collaborators_parameter.annotation.id == "TelemetryBatchCollaborators"

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "telemetry_dependencies"
        for alias in node.names
    }
    assert "get_telemetry_ingestion_gateway" in imported_dependencies
    assert "get_telemetry_batch_collaborators" in imported_dependencies


def test_database_health_route_uses_injected_reader() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "system.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "health"
    )
    calls = {
        child.func.id
        for child in ast.walk(route)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    reader_parameter = next(
        argument for argument in route.args.args if argument.arg == "reader"
    )
    assert "text" not in calls
    assert isinstance(reader_parameter.annotation, ast.Name)
    assert reader_parameter.annotation.id == "DatabaseHealthReader"

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "system_dependencies"
        for alias in node.names
    }
    assert "get_database_health_reader" in imported_dependencies


def test_buoy_summary_port_uses_composed_fleet_adapter() -> None:
    from app.adapters.http.fleet_dependencies import get_buoy_summary_reader

    adapter = get_buoy_summary_reader(object())

    assert isinstance(adapter, BuoySummaryRepository)
    assert isinstance(adapter, BuoySummaryReader)
    assert isinstance(adapter.registry, BuoyRegistryRepository)
    assert len(adapter.telemetry_readers) == 18
    assert all(callable(reader) for reader in adapter.telemetry_readers.values())
    assert callable(adapter.battery_reader)


def test_buoy_summary_route_uses_injected_reader() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "list_buoys"
    )
    calls = {
        child.func.id
        for child in ast.walk(route)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    reader_parameter = next(
        argument for argument in route.args.args if argument.arg == "reader"
    )
    assert "BuoyRepository" not in calls
    assert isinstance(reader_parameter.annotation, ast.Name)
    assert reader_parameter.annotation.id == "BuoySummaryReader"

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "fleet_dependencies"
        for alias in node.names
    }
    assert "get_buoy_summary_reader" in imported_dependencies


def test_maintenance_routes_use_injected_reader() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "maintenance.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }
    for name in ("maintenance_issues", "notify_maintenance"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        reader_parameter = next(
            argument for argument in route.args.args if argument.arg == "reader"
        )
        assert "BuoyRepository" not in calls
        assert "maintenance_issues" not in calls
        assert isinstance(reader_parameter.annotation, ast.Name)
        assert reader_parameter.annotation.id == "MaintenanceReader"

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "maintenance_dependencies"
        for alias in node.names
    }
    assert "get_maintenance_reader" in imported_dependencies
    assert "get_maintenance_evaluators" in imported_dependencies
    application_contexts = {
        node.module.split(".")[1]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module
        and node.module.startswith("application.")
    }
    assert application_contexts == {"maintenance"}


def test_main_only_assembles_the_api_and_does_not_define_routes() -> None:
    tree = ast.parse((API_APP / "main.py").read_text(encoding="utf-8"))
    route_decorators = {"get", "post", "put", "patch", "delete"}

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute):
                assert not (
                    isinstance(decorator.func.value, ast.Name)
                    and decorator.func.value.id == "app"
                    and decorator.func.attr in route_decorators
                )


def test_http_routers_do_not_import_other_http_adapters() -> None:
    for source_file in (API_APP / "adapters" / "http" / "routers").glob("*.py"):
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        assert not any(
            isinstance(node, ast.ImportFrom)
            and node.level == 1
            and node.module != "sensor_reading_http"
            for node in ast.walk(tree)
        ), f"{source_file.name} must depend on application ports, not sibling routers"


def test_http_routers_do_not_construct_telemetry_response_models_for_writes() -> None:
    for source_file in (API_APP / "adapters" / "http" / "routers").glob("*.py"):
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        constructions = [
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id.endswith("Reading")
        ]
        assert not constructions, (
            f"{source_file.name} must map telemetry through application services; "
            f"found direct reading model construction: {constructions}"
        )


def test_http_routers_do_not_import_persistence_adapters() -> None:
    for source_file in (API_APP / "adapters" / "http" / "routers").glob("*.py"):
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        assert "sqlalchemy.orm" not in modules
        assert "database" not in modules
        assert "repository" not in modules


def test_http_routers_do_not_import_domain_exceptions() -> None:
    exception_bases = {
        "Exception",
        "ValueError",
        "LookupError",
        "RuntimeError",
        "TypeError",
        "KeyError",
    }
    domain_exception_names = set()
    for source_file in (API_APP / "domain").rglob("*.py"):
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        domain_exception_names.update(
            node.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
            and any(
                isinstance(base, ast.Name) and base.id in exception_bases
                for base in node.bases
            )
        )

    imported_domain_exceptions = {
        (source_file.name, alias.name)
        for source_file in (API_APP / "adapters" / "http" / "routers").glob("*.py")
        for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8")))
        if isinstance(node, ast.ImportFrom)
        and node.module is not None
        and node.module.startswith("domain.")
        for alias in node.names
        if alias.name in domain_exception_names
    }

    assert not imported_domain_exceptions, (
        "HTTP routers must translate application errors, not import domain "
        f"exceptions: {sorted(imported_domain_exceptions)}"
    )


def test_http_routers_use_application_contracts_instead_of_domain_models() -> None:
    for path in (API_APP / "adapters" / "http" / "routers").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        domain_imports = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            and node.module is not None
            and node.module.startswith("domain.")
        }

        assert not domain_imports, (
            f"HTTP router {path.name} imports domain contracts directly: "
            f"{sorted(domain_imports)}"
        )


def test_http_routers_do_not_import_sqlalchemy() -> None:
    for source_file in (API_APP / "adapters" / "http" / "routers").glob("*.py"):
        tree = ast.parse(source_file.read_text(encoding="utf-8"))
        modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        assert not any(module == "sqlalchemy" or module.startswith("sqlalchemy.") for module in modules), (
            f"{source_file.name} must translate persistence errors outside the HTTP adapter"
        )


def test_telemetry_router_uses_unit_of_work_port_for_transactions() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "ingestion.py").read_text(encoding="utf-8"))
    infrastructure_attributes = {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and node.attr in {"db", "info", "commit", "rollback"}
    }

    assert not infrastructure_attributes


def test_telemetry_router_maps_application_idempotency_error() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "ingestion.py").read_text(encoding="utf-8"))
    imports = {
        (node.module, alias.name)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }

    assert ("domain.telemetry.job", "TelemetryJobIdempotencyConflict") not in imports
    assert ("application.telemetry.errors", "TelemetryIdempotencyConflict") in imports


def test_telemetry_worker_does_not_depend_on_http_composition() -> None:
    tree = ast.parse(
        (API_APP / "workers" / "telemetry_job_worker.py").read_text(encoding="utf-8")
    )
    imported = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }

    assert not any("composition" in module.split(".") for module in imported)
    assert not any(module == "fastapi" or module.startswith("fastapi.") for module in imported)
    assert not any("schemas" in module.split(".") for module in imported)


def test_telemetry_worker_receives_ports_instead_of_infrastructure() -> None:
    tree = ast.parse(
        (API_APP / "workers" / "telemetry_job_worker.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }

    assert not any("adapters" in module.split(".") for module in imported_modules)
    assert not any("sqlalchemy" in module.split(".") for module in imported_modules)
    assert "application.telemetry.ports" in imported_modules


def test_worker_runtime_composes_both_job_consumers() -> None:
    tree = ast.parse((API_APP / "composition" / "worker.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }

    assert "workers.maintenance_notification_worker" in imported_modules
    assert "workers.telemetry_job_worker" in imported_modules


def test_worker_entrypoint_delegates_composition_to_composition_package() -> None:
    tree = ast.parse((API_APP / "workers" / "runtime.py").read_text(encoding="utf-8"))
    assert any(
        isinstance(node, ast.ImportFrom)
        and node.module == "composition.worker"
        and any(alias.name == "run_worker" for alias in node.names)
        for node in tree.body
    )


def test_telemetry_batch_processor_is_independent_of_http_frameworks() -> None:
    tree = ast.parse(
        (API_APP / "application" / "telemetry" / "batch_ingestion.py").read_text(
            encoding="utf-8"
        )
    )
    modules = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }

    assert not imports_package(modules, "fastapi")
    assert not imports_package(modules, "starlette")
    assert not imports_package(modules, "prometheus_client")
    assert not imports_package(modules, "pydantic")
    assert not imports_package(modules, "schemas")
    assert not any(
        isinstance(node, ast.Attribute) and node.attr == "model_dump"
        for node in ast.walk(tree)
    )
    assert not any(
        isinstance(node, ast.ImportFrom)
        and node.level > 0
        and node.module == "metrics"
        for node in ast.walk(tree)
    )
    assert not any(
        isinstance(node, ast.ImportFrom)
        and node.level > 0
        and node.module is not None
        and node.module.startswith("routers")
        for node in ast.walk(tree)
    )


def test_prometheus_telemetry_metrics_resolves_registered_instruments() -> None:
    from app.adapters.prometheus.telemetry_metrics import PrometheusTelemetryMetrics

    metrics = PrometheusTelemetryMetrics()
    processor_tree = ast.parse(
        (API_APP / "application" / "telemetry" / "batch_ingestion.py").read_text(
            encoding="utf-8"
        )
    )
    metric_names = {
        node.args[0].value
        for node in ast.walk(processor_tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "metric"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    }
    assert metric_names
    for metric_name in metric_names:
        assert metrics.metric(metric_name) is not None

    try:
        metrics.metric("missing_telemetry_metric")
    except KeyError as error:
        assert "Unknown telemetry metric" in str(error)
    else:
        raise AssertionError("Unknown metrics must fail clearly")


def test_fleet_routers_use_metrics_port_instead_of_prometheus() -> None:
    for router_name in ("buoys.py", "devices.py"):
        tree = ast.parse(
            (API_APP / "adapters" / "http" / "routers" / router_name).read_text(encoding="utf-8")
        )
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        }
        assert "metrics" not in imported_modules
        assert "application.fleet.ports" in imported_modules


def test_system_router_uses_system_metrics_refresher_port() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "system.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "metrics" not in imported_modules
    assert "application.system.ports" in imported_modules
    assert "application.telemetry.ports" not in imported_modules
    assert "application.maintenance.notification_ports" not in imported_modules
    assert "application.sensors.sensor_reading_metrics" not in imported_modules
    assert "record_buoy_heartbeat" not in {
        node.name for node in tree.body if isinstance(node, ast.FunctionDef)
    }
    health_route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "health"
    )
    health_calls = {
        node.func.id
        for node in ast.walk(health_route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert "check_database_health" in health_calls
    assert "check_database" not in {
        node.func.attr
        for node in ast.walk(health_route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    metrics_route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "metrics"
    )
    calls = {
        node.func.attr
        for node in ast.walk(metrics_route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert "refresh" in calls
    assert "refresh_telemetry_queue_metrics" not in calls
    assert "refresh_maintenance_notification_queue_metrics" not in calls
    assert "record_collection_failure" not in {
        node.func.attr
        for node in ast.walk(metrics_route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }


def test_battery_router_uses_metrics_port_instead_of_prometheus() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "battery.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "metrics" not in imported_modules
    assert "application.sensors.battery_ports" in imported_modules


def test_sensor_health_publication_uses_metrics_port() -> None:
    tree = ast.parse(
        (API_APP / "application" / "sensors" / "sensor_health.py").read_text(
            encoding="utf-8"
        )
    )
    helper = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "evaluate_and_publish_sensor_health"
    )
    metric_calls = {
        node.func.attr
        for node in ast.walk(helper)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }

    assert "record_evaluation" in metric_calls
    assert "labels" not in metric_calls


def test_sensor_health_router_uses_its_application_metrics_port() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "sensor_health.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "metrics" not in imported_modules
    assert "application.sensors.sensor_health_ports" in imported_modules


def test_batch_ingestion_delegates_sensor_metrics_to_application_use_cases() -> None:
    batch_source = (API_APP / "application" / "telemetry" / "batch_ingestion.py").read_text(
        encoding="utf-8"
    )
    sensor_source = (
        API_APP / "application" / "telemetry" / "sensor_ingestion.py"
    ).read_text(encoding="utf-8")
    queued_source = (
        API_APP / "application" / "telemetry" / "queued_ingestion.py"
    ).read_text(encoding="utf-8")
    tree = ast.parse(batch_source)
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "ingest_sensor_readings" in calls
    assert "enqueue_telemetry_batch" in calls
    assert "record_sensor_metrics" not in calls
    assert "record_sensor_metrics(" in sensor_source
    assert "record_sensor_metrics(" in queued_source
    assert "record_quality_metric" not in calls


def test_availability_initializer_uses_metrics_port_not_prometheus() -> None:
    tree = ast.parse(
        (API_APP / "application" / "fleet" / "availability_metrics.py").read_text(encoding="utf-8")
    )
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "metrics" not in imported_modules
    assert "ports" in imported_modules


def test_api_composition_uses_http_metrics_adapter_not_prometheus_instruments() -> None:
    tree = ast.parse((API_APP / "composition" / "api.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "metrics" not in imported_modules
    assert "adapters.prometheus.http_request_metrics" in imported_modules


def test_system_router_uses_metrics_scraper_instead_of_prometheus_client() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "system.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "prometheus_client" not in imported_modules
    assert "application.system.ports" in imported_modules


def test_http_routers_do_not_import_prometheus_or_metric_instruments() -> None:
    for router_path in (API_APP / "adapters" / "http" / "routers").glob("*.py"):
        tree = ast.parse(router_path.read_text(encoding="utf-8"))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        }
        imported_names = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }

        assert "metrics" not in imported_modules, router_path.name
        assert "app.metrics" not in imported_modules, router_path.name
        assert not any(
            module.startswith("prometheus_client") for module in imported_modules
        ), router_path.name
        assert "prometheus_client" not in imported_names, router_path.name


def test_quality_router_depends_on_sensor_port_not_repository_adapter() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "quality.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "repository" not in imported_modules
    assert "application.telemetry.quality_ports" in imported_modules


def test_fleet_telemetry_router_depends_on_application_port_not_repository_adapter() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "repository" not in imported_modules
    assert "application.fleet.ports" in imported_modules


def test_movement_route_uses_injected_reader_and_not_repository_constructor() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "buoy_movement_analysis"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "BuoyRepository" not in calls
    assert "analyze_movement_if_buoy_exists" in calls


def test_pressure_analysis_route_uses_injected_reader_not_repository_constructor() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "analytics.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "pressure_analysis"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "BuoyRepository" not in calls
    assert "analyze_pressure_for_buoy" in calls


def test_wave_analysis_route_uses_injected_reader_not_repository_constructor() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "analytics.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "buoy_wave_analysis"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "BuoyRepository" not in calls
    assert "analyze_and_publish_wave_for_buoy" in calls
    assert "record_analysis" not in calls


def test_temperature_analysis_route_uses_injected_reader_not_repository_constructor() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "analytics.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "temperature_analysis"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "BuoyRepository" not in calls
    assert "analyze_temperature_for_buoy" in calls


def test_temperature_alerts_route_delegates_to_application_service() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "alerts.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "temperature_alerts"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "BuoyRepository" not in calls
    assert "find_temperature_anomalies" in calls


def test_persisted_temperature_alert_routes_use_application_services() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "alerts.py").read_text(encoding="utf-8"))
    calls_by_route = {
        node.name: {
            child.func.id
            for child in ast.walk(node)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    assert "evaluate_and_store_temperature_alerts" in calls_by_route["evaluate_temperature_alerts"]
    assert "list_stored_temperature_alerts" in calls_by_route["stored_temperature_alerts"]
    assert "resolve_stored_temperature_alert" in calls_by_route["resolve_temperature_alert"]
    assert all("BuoyRepository" not in calls for calls in calls_by_route.values())


def test_analytics_router_has_no_database_or_repository_dependency() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "analytics.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "repository" not in imported_modules
    assert "database" not in imported_modules
    assert "sqlalchemy.orm" not in imported_modules


def test_device_router_has_no_database_or_repository_dependency() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "devices.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }

    assert "repository" not in imported_modules
    assert "database" not in imported_modules
    assert "sqlalchemy.orm" not in imported_modules
    assert "entities" not in imported_modules


def test_maintenance_notification_route_delegates_evaluation_and_enqueue() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "maintenance.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "notify_maintenance"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "evaluate_and_enqueue_maintenance_notification" in calls
    assert "evaluate_maintenance_issues" not in calls
    assert "enqueue_maintenance_notification" not in calls


def test_maintenance_notification_status_route_uses_application_query() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "maintenance.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "maintenance_notification_status"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "find_maintenance_notification_job" in calls
    assert "get" not in calls


def test_device_registration_route_delegates_heartbeat_to_application() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "devices.py").read_text(encoding="utf-8"))
    domain_imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "domain.fleet.devices"
        for alias in node.names
    }
    application_imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "application.fleet.device_errors"
        for alias in node.names
    }
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "register_device"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    metric_calls = {
        node.func.attr
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }

    assert "register_device_for_buoy" in calls
    assert "record_device_heartbeat" not in metric_calls
    assert "DeviceRegistrationConflict" not in domain_imports
    assert "DeviceOwnershipError" not in domain_imports
    assert "DeviceRegistrationConflictError" in application_imports
    assert "DeviceNotFound" in application_imports


def test_device_status_route_delegates_buoy_validation_to_application() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "devices.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "update_device_status"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "update_device_status_for_buoy" in calls
    assert "buoy_exists" not in calls


def test_device_listing_route_delegates_buoy_validation_to_application() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "devices.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "list_devices"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "list_devices_for_buoy" in calls
    assert "buoy_exists" not in calls


def test_device_health_route_delegates_buoy_validation_to_application() -> None:
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "devices.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "device_health"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "get_device_health_for_buoy" in calls
    assert "buoy_exists" not in calls


def test_buoy_location_routes_delegate_to_application_service():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    routes = {
        node.name: {
            child.func.id
            for child in ast.walk(node)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    assert "_read_buoy_locations" in routes["list_buoy_locations"]
    assert "_read_buoy_locations" in routes["export_buoy_locations"]
    assert "query_buoy_locations" in routes["_read_buoy_locations"]
    assert all("BuoyRepository" not in routes[name] for name in (
        "list_buoy_locations",
        "export_buoy_locations",
    ))


def test_stale_buoy_route_delegates_to_application_service():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "stale_buoys"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "find_stale_buoys" in calls
    assert "BuoyRepository" not in calls


def test_buoy_status_route_delegates_to_application_service():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "update_buoy_status"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "change_buoy_status" in calls
    assert "BuoyRepository" not in calls


def test_buoy_location_update_route_delegates_to_application_service():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "update_buoy_location"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "update_buoy_location_and_publish_movement" in calls
    metric_calls = {
        child.func.attr
        for child in ast.walk(route)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute)
    }
    assert "record_buoy_movement" not in metric_calls
    assert "BuoyRepository" not in calls


def test_buoy_creation_route_delegates_to_application_service():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "create_buoy"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }

    assert "register_buoy_and_publish_heartbeat" in calls
    assert "record_buoy_heartbeat" not in calls
    assert "BuoyRepository" not in calls


def test_buoy_summary_route_delegates_query_to_application():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "list_buoys"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    port_calls = {
        node.func.attr
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }

    assert "list_buoy_summaries" in calls
    assert "list_buoy_summaries" not in port_calls


def test_fleet_location_export_delegates_range_validation_to_application():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "export_fleet_locations"
    )
    calls = {
        node.func.id
        for node in ast.walk(route)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    comparisons = [node for node in ast.walk(route) if isinstance(node, ast.Compare)]

    assert "list_fleet_locations" in calls
    assert not comparisons


def test_battery_routes_use_injected_telemetry_port():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "battery.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    routes = {
        node.name: {
            child.func.id
            for child in ast.walk(node)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    assert "repository" not in imported_modules
    assert "database" not in imported_modules
    assert "sensor_dependencies" in imported_modules
    assert all("BuoyRepository" not in calls for calls in routes.values())
    assert "ingest_battery_reading" in routes["record_battery"]
    assert "domain.fleet.devices" not in imported_modules
    assert "get_latest_battery" in routes["latest_battery"]
    assert "list_battery_history" in routes["battery_history"]
    assert "ensure_buoy_exists" not in routes["latest_battery"]
    assert "ensure_buoy_exists" not in routes["battery_history"]
    assert "_ensure_device_belongs_to_buoy" not in routes
    assert "ensure_buoy_exists" not in routes["battery_health"]
    assert "evaluate_battery_health_for_buoy" in routes["battery_health"]
    assert "record_health" not in routes["battery_health"]
    assert "battery_analysis" not in routes
    assert all("buoy_exists" not in calls for calls in routes.values())


def test_temperature_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "marine_water.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_temperature", "list_temperatures"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "TemperatureTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_temperature"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_temperature_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_temperature_telemetry_gateway" in imported_dependencies


def test_pressure_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "marine_water.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_pressure", "list_pressures"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "PressureTelemetryGateway"

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_pressure_telemetry_gateway" in imported_dependencies
    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_pressure"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_pressure_reading" in record_calls


def test_salinity_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "marine_water.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_salinity", "list_salinity"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "SalinityTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_salinity"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_salinity_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_salinity_telemetry_gateway" in imported_dependencies


def test_imu_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "motion.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_imu", "list_imu"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "ImuTelemetryGateway"

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_imu_telemetry_gateway" in imported_dependencies
    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_imu"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_imu_reading" in record_calls


def test_ambient_light_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "ambient_light.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_ambient_light", "list_ambient_light"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "AmbientLightTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_ambient_light"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_ambient_light_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_ambient_light_telemetry_gateway" in imported_dependencies


def test_wind_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "flow.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_wind", "list_wind"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "WindTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_wind"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_wind_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_wind_telemetry_gateway" in imported_dependencies


def test_marine_current_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "flow.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_marine_current", "list_marine_current"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "MarineCurrentTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_marine_current"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_marine_current_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_marine_current_telemetry_gateway" in imported_dependencies


def test_turbidity_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "water_quality.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_turbidity", "list_turbidity"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "TurbidityTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_turbidity"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_turbidity_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_turbidity_telemetry_gateway" in imported_dependencies


def test_dissolved_oxygen_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "water_quality.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_dissolved_oxygen", "list_dissolved_oxygen"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "DissolvedOxygenTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_dissolved_oxygen"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_dissolved_oxygen_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_dissolved_oxygen_telemetry_gateway" in imported_dependencies


def test_ph_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "water_quality.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_ph", "list_ph"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "PHTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_ph"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_ph_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_ph_telemetry_gateway" in imported_dependencies


def test_conductivity_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "water_quality.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_conductivity", "list_conductivity"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "ConductivityTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_conductivity"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_conductivity_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_conductivity_telemetry_gateway" in imported_dependencies


def test_chlorophyll_a_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "water_quality.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_chlorophyll_a", "list_chlorophyll_a"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "ChlorophyllATelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_chlorophyll_a"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_chlorophyll_a_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_chlorophyll_a_telemetry_gateway" in imported_dependencies


def test_rainfall_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "weather.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_rainfall", "list_rainfall"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "RainfallTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_rainfall"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_rainfall_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_rainfall_telemetry_gateway" in imported_dependencies


def test_humidity_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "weather.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_humidity", "list_humidity"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "HumidityTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_humidity"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_humidity_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_humidity_telemetry_gateway" in imported_dependencies


def test_air_temperature_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "weather.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_air_temperature", "list_air_temperature"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "AirTemperatureTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_air_temperature"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_air_temperature_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_air_temperature_telemetry_gateway" in imported_dependencies


def test_atmospheric_pressure_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "weather.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_atmospheric_pressure", "list_atmospheric_pressure"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "AtmosphericPressureTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_atmospheric_pressure"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_atmospheric_pressure_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_atmospheric_pressure_telemetry_gateway" in imported_dependencies


def test_acoustic_altimeter_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "acoustic.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_acoustic_altimeter", "list_acoustic_altimeter"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "AcousticAltimeterTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_acoustic_altimeter"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_acoustic_altimeter_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_acoustic_altimeter_telemetry_gateway" in imported_dependencies


def test_underwater_acoustic_routes_use_injected_telemetry_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "acoustic.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("record_underwater_acoustic", "list_underwater_acoustic"):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        gateway_parameter = next(
            argument for argument in route.args.args if argument.arg == "gateway"
        )
        assert "BuoyRepository" not in calls
        assert isinstance(gateway_parameter.annotation, ast.Name)
        assert gateway_parameter.annotation.id == "UnderwaterAcousticTelemetryGateway"

    record_calls = {
        child.func.id
        for child in ast.walk(routes["record_underwater_acoustic"])
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    assert "ingest_underwater_acoustic_reading" in record_calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_underwater_acoustic_telemetry_gateway" in imported_dependencies


def test_sensor_health_route_uses_injected_reader():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "sensor_health.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "sensor_health"
    )
    calls = {
        child.func.id
        for child in ast.walk(route)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    reader_parameter = next(
        argument for argument in route.args.args if argument.arg == "reader"
    )
    assert "BuoyRepository" not in calls
    assert isinstance(reader_parameter.annotation, ast.Name)
    assert reader_parameter.annotation.id == "SensorHealthReader"
    assert "evaluate_and_publish_sensor_health" in calls

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_sensor_health_reader" in imported_dependencies


def test_sensor_health_history_route_uses_injected_reader():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "sensor_health.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "sensor_health_history"
    )
    calls = {
        child.func.id
        for child in ast.walk(route)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    reader_parameter = next(
        argument for argument in route.args.args if argument.arg == "reader"
    )
    assert "BuoyRepository" not in calls
    assert "list_sensor_health_check_history" in calls
    assert "buoy_exists" not in calls
    assert isinstance(reader_parameter.annotation, ast.Name)
    assert reader_parameter.annotation.id == "SensorHealthReader"

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_sensor_health_reader" in imported_dependencies


def test_sensor_health_check_route_uses_injected_gateway():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "sensor_health.py").read_text(encoding="utf-8"))
    route = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "record_sensor_health_check"
    )
    calls = {
        child.func.id
        for child in ast.walk(route)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }
    gateway_parameter = next(
        argument for argument in route.args.args if argument.arg == "gateway"
    )
    assert "BuoyRepository" not in calls
    assert "sensor_health" not in calls
    assert "evaluate_and_persist_sensor_health_check" in calls
    assert isinstance(gateway_parameter.annotation, ast.Name)
    assert gateway_parameter.annotation.id == "SensorHealthCheckGateway"

    imported_dependencies = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module == "sensor_dependencies"
        for alias in node.names
    }
    assert "get_sensor_health_check_gateway" in imported_dependencies


def test_sensor_read_routes_delegate_buoy_validation_and_queries_to_application():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "sensor_health.py").read_text(encoding="utf-8"))
    ambient_tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "ambient_light.py").read_text(encoding="utf-8"))
    flow_tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "flow.py").read_text(encoding="utf-8"))
    marine_water_tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "marine_water.py").read_text(encoding="utf-8"))
    motion_tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "motion.py").read_text(encoding="utf-8"))
    water_quality_tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "water_quality.py").read_text(encoding="utf-8"))
    weather_tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "weather.py").read_text(encoding="utf-8"))
    acoustic_tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "acoustic.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }
    routes.update({
        node.name: node
        for node in ambient_tree.body
        if isinstance(node, ast.FunctionDef)
    })
    routes.update({
        node.name: node
        for node in flow_tree.body
        if isinstance(node, ast.FunctionDef)
    })
    routes.update({
        node.name: node
        for node in marine_water_tree.body
        if isinstance(node, ast.FunctionDef)
    })
    routes.update({
        node.name: node
        for node in motion_tree.body
        if isinstance(node, ast.FunctionDef)
    })
    routes.update({
        node.name: node
        for node in water_quality_tree.body
        if isinstance(node, ast.FunctionDef)
    })
    routes.update({
        node.name: node
        for node in weather_tree.body
        if isinstance(node, ast.FunctionDef)
    })
    routes.update({
        node.name: node
        for node in acoustic_tree.body
        if isinstance(node, ast.FunctionDef)
    })
    read_route_names = (
        "list_wind",
        "list_ambient_light",
        "list_imu",
        "list_temperatures",
        "list_pressures",
        "list_salinity",
        "list_marine_current",
        "list_turbidity",
        "list_dissolved_oxygen",
        "list_ph",
        "list_conductivity",
        "list_chlorophyll_a",
        "list_rainfall",
        "list_humidity",
        "list_air_temperature",
        "list_atmospheric_pressure",
        "list_acoustic_altimeter",
        "list_underwater_acoustic",
    )

    for name in read_route_names:
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        if name in {
            "list_ambient_light",
            "list_wind",
            "list_marine_current",
            "list_temperatures",
            "list_pressures",
            "list_salinity",
            "list_imu",
            "list_turbidity",
            "list_dissolved_oxygen",
            "list_ph",
            "list_conductivity",
            "list_chlorophyll_a",
            "list_rainfall",
            "list_humidity",
            "list_air_temperature",
            "list_atmospheric_pressure",
            "list_acoustic_altimeter",
            "list_underwater_acoustic",
        }:
            assert "list_sensor_readings_or_404" in calls
        else:
            assert "_list_sensor_readings" in calls
        assert "buoy_exists" not in calls


def test_buoy_analysis_routes_delegate_existence_check_to_application():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "analytics.py").read_text(encoding="utf-8"))
    routes = {
        node.name: node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in (
        "pressure_analysis",
        "buoy_wave_analysis",
        "temperature_analysis",
    ):
        route = routes[name]
        calls = {
            child.func.id
            for child in ast.walk(route)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
        }
        if name == "buoy_wave_analysis":
            assert "analyze_and_publish_wave_for_buoy" in calls
        else:
            assert "_analyze_buoy" in calls
        assert "buoy_exists" not in calls


def test_movement_route_lives_in_fleet_router_and_checks_buoy_in_application():
    tree = ast.parse((API_APP / "adapters" / "http" / "routers" / "buoys.py").read_text(encoding="utf-8"))
    route = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "buoy_movement_analysis"
    )
    calls = {
        child.func.id
        for child in ast.walk(route)
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name)
    }

    assert "analyze_movement_if_buoy_exists" in calls
    assert "buoy_exists" not in calls


def test_application_context_imports_follow_the_approved_matrix() -> None:
    contexts = {
        "analytics",
        "fleet",
        "maintenance",
        "observability",
        "sensors",
        "system",
        "telemetry",
    }
    allowed = {
        "analytics": set(),
        "fleet": set(),
        "maintenance": set(),
        "observability": set(),
        "sensors": set(),
        "system": set(),
        "telemetry": set(),
    }
    application = API_APP / "application"
    graph = {context: set() for context in contexts}

    for path in application.rglob("*.py"):
        relative = path.relative_to(application)
        if len(relative.parts) < 2 or relative.parts[0] not in contexts:
            continue
        source = relative.parts[0]
        package_parts = (
            relative.parent.parts
            if path.name == "__init__.py"
            else relative.with_suffix("").parent.parts
        )
        package = "app.application." + ".".join(package_parts)
        source_text = path.read_text(encoding="utf-8")

        for target in imported_application_contexts(source_text, package, contexts):
            if target != source:
                assert target in allowed[source], (
                    f"application/{source} imports application/{target} "
                    f"at {path.relative_to(API_APP)}"
                )
                graph[source].add(target)

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(context: str) -> None:
        assert context not in visiting, (
            f"application context dependency cycle includes {context}"
        )
        if context in visited:
            return
        visiting.add(context)
        for dependency in graph[context]:
            visit(dependency)
        visiting.remove(context)
        visited.add(context)

    for context in contexts:
        visit(context)


def test_application_context_guard_resolves_absolute_and_package_imports() -> None:
    contexts = {
        "analytics",
        "fleet",
        "maintenance",
        "observability",
        "sensors",
        "system",
        "telemetry",
    }
    source = "\n".join(
        (
            "import app.application.analytics",
            "from app.application import maintenance",
            "from ..telemetry.ports import TelemetryIngestionGateway",
        )
    )

    assert imported_application_contexts(
        source, "app.application.fleet", contexts
    ) == {"analytics", "maintenance", "telemetry"}
    assert imported_application_contexts(
        "import app.application", "app.application.fleet", contexts
    ) == {""}


def test_telemetry_batch_delegates_movement_metrics_to_fleet_port() -> None:
    import ast

    ingestion = API_APP / "application" / "telemetry" / "batch_ingestion.py"
    tree = ast.parse(ingestion.read_text(encoding="utf-8"))
    imported_modules = {
        (node.module, node.level)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }

    assert ("domain.fleet.movement", 3) not in imported_modules
    assert ("domain.shared.device", 3) not in imported_modules
    assert ("domain.fleet.devices", 3) not in imported_modules
    device_ingestion = ast.parse(
        (API_APP / "application" / "telemetry" / "device_ingestion.py").read_text(
            encoding="utf-8"
        )
    )
    device_imports = {
        (node.module, node.level)
        for node in ast.walk(device_ingestion)
        if isinstance(node, ast.ImportFrom)
    }
    assert ("domain.shared.device", 3) in device_imports
    process_batch = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name == "process_telemetry_batch"
    )
    assert "record_movement" in {
        argument.arg
        for argument in (*process_batch.args.args, *process_batch.args.kwonlyargs)
    }
    assert ("fleet.movement_analysis", 2) not in imported_modules
    assert ("fleet.device_heartbeat", 2) not in imported_modules
    assert ("sensors.battery_ingestion", 2) not in imported_modules
    assert ("sensors.sensor_reading_metrics", 2) not in imported_modules
