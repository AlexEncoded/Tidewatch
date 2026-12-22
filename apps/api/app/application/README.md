# Application layer

[English](README.md) | [Español](README.es.md)

This package contains the application services that coordinate Tidewatch use
cases. Services depend on context-specific input ports and call domain
services. HTTP adapters map application and domain results to response models.

The intended dependency direction is:

```text
HTTP/API adapters -> application services -> domain services
                         ^
                         |
                 persistence input ports
```

Application services must not import SQLAlchemy sessions, FastAPI objects, or
Pydantic HTTP contracts.
Repository implementations satisfy the protocols structurally, so the use
cases remain testable without PostgreSQL.

Sensor-health, battery, and sensor-telemetry ingestion use cases live under
`sensors/`, along with the modality-specific ingestion gateway ports. The reader in
`sensors/sensor_health_ports.py` lists supported A/B sensor families and
persisted checks, while its writer and
gateway ports persist completed evaluations as domain snapshots. This explicit
query contract prevents passing untyped repositories into the use case.
SQLAlchemy repositories satisfy the contracts structurally; the application
layer does not depend on repository implementations or HTTP response models.

Fleet lifecycle, device, and location use cases and contracts live under `fleet/`, with
their ports in `fleet/ports.py`. Device use cases and contracts also live under
`fleet/`, with device contracts in `fleet/device_ports.py`.
battery telemetry in `sensors/battery_ports.py`, availability metrics in
`fleet/ports.py`, quality summaries in `telemetry/quality_ports.py`, temperature anomaly and alert
contracts in `maintenance/alert_ports.py`, and durable telemetry, queueing, metrics, and
unit-of-work contracts in `telemetry/ports.py`.
The composite telemetry ingestion gateway is grouped there alongside its
queueing, transaction, and metrics contracts.
The maintenance read contract lives in `maintenance/ports.py` and declares its
required queries locally against domain snapshots, without importing ports from
the fleet or sensor application contexts.
Cross-context pressure, temperature, and wave analysis contracts, including
wave analysis combining sensor and fleet reads, live in `analytics/ports.py`.
`WaveAnalysisMetrics` is the output port for publishing analysis results; the
Prometheus adapter implements it outside the HTTP route.
Maintenance evaluation exposes its battery and movement metric output through
`MaintenanceMetrics`, also implemented by the Prometheus adapter.
The maintenance application service evaluates the fleet, publishes those
metrics through the port, and returns domain issues for HTTP or notification
use cases to map independently.
Maintenance notification requests now combine fleet evaluation and durable
job enqueueing in one application use case, while the HTTP adapter maps
idempotency conflicts to the response contract.
Notification-job status lookups also go through the application query before
HTTP maps the job snapshot or missing-job result to its response.
The database liveness/readiness contracts live in `system/ports.py`, and the
readiness use case lives in `system/health.py`.
The old generic `ports.py` facade has been removed; each context-specific port
module is now the canonical contract.
An architecture test currently requires every application context to avoid
imports from other application contexts. Cross-context data exchange uses
domain snapshots and locally owned application ports; shared metric contracts
live in `application/shared/metrics.py`. The test also requires the resulting
dependency graph to remain acyclic.
An additional architecture guard checks imports from application contexts into
domain contexts. Application contexts now depend only on their own domain and
shared domain contracts. Telemetry batch ingestion creates sensor snapshots
through a shared factory port; the sensor application owns the implementation,
and the PostgreSQL adapter dispatches family-specific writes while verifying
that each snapshot matches its declared family.

Batch ingestion composes focused telemetry use cases: `sensor_ingestion.py`
builds and persists catalogued sensor families, `location_ingestion.py` handles
GNSS persistence and movement, and `battery_ingestion.py` handles physical
battery readings. `device_ingestion.py` validates device ownership and channel
membership and records the device heartbeat. `device_health_metrics.py` publishes clock,
runtime, and communications metrics; `queued_ingestion.py` owns durable job
enqueueing and idempotency. `batch_ingestion.py` selects synchronous or queued
processing, translates application errors, and combines family counts.

Device registration coordinates buoy existence, domain uniqueness checks,
device persistence, and heartbeat publication through `DeviceRegistry` and
`FleetMetrics` ports.
Device-status updates validate buoy existence and device ownership in the
application service before returning the updated device snapshot to HTTP.
Device listing also checks buoy existence through its application reader
before loading device snapshots.
Device-health queries apply the same existence check before summarizing device
heartbeats; fleet maintenance can keep using the lower-level summary service.
Buoy-location updates also publish calculated movement through `FleetMetrics`
from application, alongside the persisted coordinates and analysis result.
Buoy registration publishes its initial heartbeat from application after the
registrar persists the new buoy snapshot.

Sensor-health reads and persisted-check writes use
`sensors/sensor_health_ports.py`.
The persisted sensor-health check use case validates buoy existence, evaluates
the current readings, publishes the evaluation through `SensorHealthMetrics`,
and stores the result through the check gateway.
The non-persisting health query uses the same application evaluation and
metrics flow, without storing a check.
Sensor-ingestion gateway ports also live under `sensors/`, grouped by
measurement family. Ambient-light gateways live in `sensors/ambient_light_ports.py`;
IMU gateways live in
`sensors/motion_ports.py`; wind and
marine-current gateways live in
`sensors/flow_ports.py`. Water temperature, pressure, and salinity gateways live in
`sensors/marine_water_ports.py`;
acoustic altimeter and underwater echo gateways live in
`sensors/acoustic_sensor_ports.py`. Turbidity, dissolved oxygen, pH, conductivity, and
chlorophyll-A gateways live in `sensors/water_quality_ports.py`; rainfall, humidity,
air temperature, and atmospheric pressure gateways live in `sensors/weather_ports.py`.
Cross-sensor health, quality, and analysis contracts live in their
context-specific port modules.

Maintenance quality evaluation checks the latest reading from every catalogued
sensor family across both redundant channels, reusing the raw samples collected
by sensor-health evaluation. The same domain catalog drives direct and durable
telemetry ingestion, so new sensor families enter the maintenance quality
checks with the ingestion mapping without another database read per family.

Maintenance notifications expose a `MaintenanceNotificationTransport` input
port, an API job-store port for enqueueing and lookup, and a separate worker
port for claiming, completing, and retrying jobs. The application service
builds the stable payload, applies idempotency, and queues the job from domain
issues; HTTP maps idempotency conflicts at the route boundary. The worker
receives its worker port, transport, destination, and retry configuration from
the runtime composition root.

Both worker handlers obtain the shared retry schedule through
`application/shared/job_retry.py`; its pure calculation lives in
`domain/shared/retry.py`. Worker handlers depend on application contracts and
do not import domain modules directly.

Maintenance issue classification is split into application services for sensor
health, reading quality, redundant battery health, and operational state in the
domain. The maintenance evaluation use case coordinates repository reads,
publishes metrics through its output port, and returns domain issues for the
route to map to HTTP.

`evaluate_maintenance_buoy` coordinates those services for one buoy and
returns both the issue contracts and the values needed by the metrics adapter.
This keeps maintenance orchestration independent from FastAPI and SQLAlchemy.

The ambient-light ingestion use case checks buoy existence, persists the
domain snapshot, and publishes heartbeat and sensor metrics through ports.
IMU ingestion follows the same boundary and also publishes each acceleration
and angular-velocity axis through the telemetry metrics port.
Water-temperature ingestion now uses the same application boundary for buoy
validation, persistence, heartbeat updates, and sensor metrics.
Water-pressure ingestion follows that boundary for its validation, persistence,
heartbeat, and sensor metrics as well.
Salinity ingestion follows the same application boundary and telemetry ports.
Turbidity ingestion also coordinates buoy validation, persistence, heartbeat,
and sensor metrics through the application layer.
Dissolved-oxygen ingestion now follows this same application boundary.
pH ingestion also delegates buoy validation, persistence, heartbeat, and
sensor metrics to its application use case.
Conductivity ingestion follows this boundary as well.
Chlorophyll-a ingestion uses the same application orchestration pattern.
Rainfall ingestion also delegates persistence and telemetry metrics through
its application use case.
Humidity ingestion uses the same application boundary.
Air-temperature ingestion follows the same pattern through the weather port.
Atmospheric-pressure ingestion also uses its weather application gateway.
Wind ingestion now coordinates buoy validation, persistence, heartbeat, and
both wind metrics through its application use case.
Marine-current ingestion follows the same boundary and publishes its speed
and direction metrics through the metrics port.
Acoustic-altimeter ingestion now uses its application gateway for persistence
and depth metrics.
Underwater-acoustic ingestion follows the same application boundary and
publishes echo-intensity metrics through the telemetry port.
Battery ingestion coordinates buoy and physical-device validation, persistence,
device heartbeat, and battery metrics through its application ports.

Device-health summaries load device snapshots through `DeviceHealthReader` and
delegate heartbeat freshness and health mapping to the domain service.

Channel-filtered sensor-reading queries check buoy existence before calling the
sensor-specific read port. The HTTP adapter maps a missing buoy to 404.

Buoy-scoped analysis queries also check existence in application before
running pressure, movement, wave, or temperature analysis; HTTP maps a missing
target to 404.

Battery-health evaluation validates buoy existence, reads both battery
channels, and publishes the health metrics through application ports. HTTP only
maps an unknown buoy to 404 and serializes the result.

Latest-battery and battery-history queries validate buoy existence and
physical-device ownership in application before reading telemetry. HTTP maps
missing buoys and foreign devices to their established 404 responses.
Historical battery analysis also checks buoy existence through the shared
application query before loading samples.

Wave analysis validates buoy existence, loads IMU/location data, computes the
result, and publishes its metrics through application ports in one use case.

Queue-observability refreshes read the queue snapshot and publish it through
application ports; unavailable reads increment the collection-failure metric
before the HTTP adapter renders Prometheus output.

Telemetry-job status lookups also go through an application query before HTTP
maps the snapshot or missing result to its response.

Fleet-wide buoy-summary snapshots are queried through the application layer;
HTTP maps those snapshots into the public summary schema.

The system readiness use case checks database availability through
`DatabaseHealthReader`; the HTTP route only maps a successful check to its
status response.

Fleet-wide and per-buoy location-history queries share application validation
for time ranges; HTTP maps invalid ranges to 422 while rendering CSV exports.

Persisted sensor-health history checks buoy existence in application before
loading checks; HTTP retains the missing-buoy 404 mapping.

Wave analysis loads IMU and location snapshots through its read port, then
delegates synchronization, estimation, and snapshot construction to the domain.
