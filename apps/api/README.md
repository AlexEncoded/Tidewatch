# Tidewatch API

[English](README.md) | [Español](README.es.md)

Tidewatch's FastAPI service. It registers buoys, ingests environmental
telemetry, stores histories, and exposes experimental analysis, redundant
sensor health, and maintenance operations.

## Run locally with PostgreSQL

From the repository root:

```bash
docker compose up --build
```

The API is available at <http://localhost:8000>, and PostgreSQL listens on
port `5432`.

## Run the API only

```bash
cd apps/api
python -m venv .venv
.venv\Scripts\Activate.ps1       # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Local runs use SQLite (`tidewatch.db`) by default. To connect to PostgreSQL,
define `DATABASE_URL` using the format in `.env.example`. In deployments that
use Secrets Store CSI, the API also accepts `DATABASE_URL_FILE` and reads the
URL from the mounted secret file.

Run schema migrations with:

```bash
alembic upgrade head
```

The API container runs this command automatically before startup.

CI runs migrations against PostgreSQL before starting the API tests.

Interactive documentation: <http://localhost:8000/docs>

Prometheus metrics: <http://localhost:8000/metrics>

The metrics endpoint refreshes durable telemetry and maintenance-notification
queue depth, retry, oldest-job, expired-lease, and collection-health gauges.
Prometheus alerts on sustained backlog, delayed jobs, exhausted retries, and
unavailable queue metrics.

OpenTelemetry tracing is disabled by default. To enable it, set
`OTEL_ENABLED=true` and configure `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` with
your collector's OTLP HTTP endpoint. The API traces inbound HTTP requests; the
background worker traces claimed telemetry and maintenance-notification jobs.
Queued telemetry and maintenance-notification jobs preserve W3C `traceparent`
and `tracestate` separately from their payloads so worker spans continue the
originating request trace.
`OTEL_SERVICE_NAME` overrides the default service names `tidewatch-api` and
`tidewatch-worker`. Docker Compose passes the tracing settings to both
processes; use `API_OTEL_SERVICE_NAME` and
`TELEMETRY_QUEUE_WORKER_OTEL_SERVICE_NAME` for separate service-name overrides.

## Initial endpoints

| Method | Route | Usage |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/v1/buoys` | Register a buoy and its location |
| `GET` | `/api/v1/buoys` | List buoys and latest telemetry summary |
| `GET` | `/api/v1/buoys/stale` | Find buoys that stopped communicating |
| `GET` | `/api/v1/buoys/{id}/devices/health` | Physical unit status and heartbeat |
| `PATCH` | `/api/v1/buoys/{id}/status` | Change operational status |
| `PATCH` | `/api/v1/buoys/{id}/location` | Update location |
| `POST` | `/api/v1/buoys/{id}/telemetry` | Ingest a telemetry batch |
| `POST` | `/api/v1/buoys/{id}/temperatures` | Record temperature |
| `GET` | `/api/v1/buoys/{id}/temperatures` | Read temperature history |
| `POST` | `/api/v1/buoys/{id}/pressures` | Record pressure |
| `GET` | `/api/v1/buoys/{id}/pressures` | Read pressure |
| `GET` | `/api/v1/buoys/{id}/pressure-analysis` | Estimate experimental waves |
| `POST` | `/api/v1/buoys/{id}/salinity` | Record salinity |
| `GET` | `/api/v1/buoys/{id}/salinity` | Read salinity |
| `POST` | `/api/v1/buoys/{id}/imu` | Record IMU movement |
| `GET` | `/api/v1/buoys/{id}/imu` | Read IMU movement |
| `POST` | `/api/v1/buoys/{id}/ambient-light` | Record ambient light |
| `GET` | `/api/v1/buoys/{id}/ambient-light` | Read ambient light |
| `POST` | `/api/v1/buoys/{id}/wind` | Record wind |
| `GET` | `/api/v1/buoys/{id}/wind` | Read wind |
| `POST` | `/api/v1/buoys/{id}/marine-current` | Record marine current |
| `GET` | `/api/v1/buoys/{id}/marine-current` | Read marine current |
| `POST` | `/api/v1/buoys/{id}/turbidity` | Record turbidity |
| `GET` | `/api/v1/buoys/{id}/turbidity` | Read turbidity |
| `POST` | `/api/v1/buoys/{id}/dissolved-oxygen` | Record dissolved oxygen |
| `GET` | `/api/v1/buoys/{id}/dissolved-oxygen` | Read dissolved oxygen |
| `POST` | `/api/v1/buoys/{id}/ph` | Record pH |
| `GET` | `/api/v1/buoys/{id}/ph` | Read pH |
| `POST` | `/api/v1/buoys/{id}/conductivity` | Record conductivity |
| `GET` | `/api/v1/buoys/{id}/conductivity` | Read conductivity |
| `POST` | `/api/v1/buoys/{id}/chlorophyll-a` | Record chlorophyll-a |
| `GET` | `/api/v1/buoys/{id}/chlorophyll-a` | Read chlorophyll-a |
| `POST` | `/api/v1/buoys/{id}/rainfall` | Record rainfall |
| `GET` | `/api/v1/buoys/{id}/rainfall` | Read rainfall |
| `POST` | `/api/v1/buoys/{id}/humidity` | Record humidity |
| `GET` | `/api/v1/buoys/{id}/humidity` | Read humidity |
| `POST` | `/api/v1/buoys/{id}/air-temperature` | Record air temperature |
| `GET` | `/api/v1/buoys/{id}/air-temperature` | Read air temperature |
| `POST` | `/api/v1/buoys/{id}/atmospheric-pressure` | Record atmospheric pressure |
| `GET` | `/api/v1/buoys/{id}/atmospheric-pressure` | Read atmospheric pressure |
| `POST` | `/api/v1/buoys/{id}/acoustic-altimeter` | Record acoustic altimeter data |
| `GET` | `/api/v1/buoys/{id}/acoustic-altimeter` | Read acoustic altimeter data |
| `POST` | `/api/v1/buoys/{id}/battery` | Record A/B battery level |
| `GET` | `/api/v1/buoys/{id}/battery` | Read battery, optionally by unit |
| `GET` | `/api/v1/buoys/{id}/battery/history` | Read battery history by unit |
| `GET` | `/api/v1/buoys/{id}/battery-health` | Compare A/B batteries |
| `GET` | `/api/v1/buoys/{id}/locations` | Read location history |
| `GET` | `/api/v1/buoys/{id}/locations/export` | Export a buoy's locations |
| `GET` | `/api/v1/buoys/{id}/movement-analysis` | Analyze experimental movement |
| `GET` | `/api/v1/buoys/{id}/wave-analysis` | Combine GNSS/IMU for experimental wave analysis |
| `POST` | `/api/v1/buoys/{id}/underwater-acoustic` | Record underwater echo intensity |
| `GET` | `/api/v1/buoys/{id}/underwater-acoustic` | Read underwater echo |
| `GET` | `/api/v1/locations/export` | Export locations for the whole fleet |
| `GET` | `/api/v1/buoys/{id}/sensor-health` | Compare A/B sensors |
| `POST` | `/api/v1/buoys/{id}/sensor-health/check` | Save a health evaluation |
| `GET` | `/api/v1/buoys/{id}/sensor-health/history` | Read health history |
| `GET` | `/api/v1/maintenance/issues` | Read maintenance issues |
| `GET` | `/api/v1/buoys/{id}/temperature-analysis` | Analyze anomalies |
| `GET` | `/api/v1/alerts/temperature` | List temperature alerts |
| `POST` | `/api/v1/alerts/temperature/evaluate` | Persist current anomalies |
| `GET` | `/api/v1/alerts/temperature/stored` | Read persisted alerts |
| `POST` | `/api/v1/alerts/temperature/{id}/resolve` | Resolve an alert |

Readings accept temperatures from `-5 °C` to `45 °C`. Buoys and readings are
stored in PostgreSQL when running through Docker Compose.

Environmental readings may include `sensor_id` and `firmware_version` to
preserve the physical and software provenance of each channel. Both fields are
optional to accept telemetry from older devices.

Location is optional at this stage. When provided, `latitude` must be between
`-90` and `90`, and `longitude` between `-180` and `180`.

Each reading updates `last_seen_at`. Operational status can be `active`,
`maintenance`, or `inactive`.

`/api/v1/buoys/stale` returns active buoys whose latest reading is older than
the specified `max_age_minutes`. Buoys in maintenance or inactive status are
not considered silent.

Analysis compares the latest reading with the mean over the requested window,
calculates the change between the first and last readings, and identifies the
trend as `rising`, `falling`, or `stable`. At least three readings are needed
to flag anomalies. The default threshold is `2 °C` and can be adjusted with
`threshold`.

The API exposes Prometheus metrics for accepted readings, current temperature,
last communication, movement, and A/B energy health.
Sensor-family stale-reading alerts are optional. Set
`SENSOR_STALENESS_THRESHOLDS_SECONDS` to a JSON object of maximum ages in
seconds, for example `{"temperature":300,"ph":1800}`. Omitted families are
not checked. Docker Compose passes this variable through to the API; for a
local Compose run, export it before `docker compose up`.

`/api/v1/buoys/{id}/wave-analysis` combines a window of GNSS positions with
IMU readings and returns an experimental estimate. `window` controls the
maximum number of samples. The IMU factor can be adjusted with
`WAVE_IMU_WAVE_HEIGHT_FACTOR` (default `0.1`, limited to `0`–`10`); calibration
with real data remains pending. If the GNSS receiver provides HDOP,
`WAVE_MAX_GNSS_HDOP` can exclude fixes above that value. By default, this filter
is disabled and fixes without HDOP are retained. The response reports total
rejected fixes and those rejected for insufficient satellites or high HDOP.
Prometheus exposes the latest count per buoy and reason, and Grafana shows its
percentage of valid-quality GNSS fixes. When timestamps are available, the
response also includes the experimental `estimated_period_seconds`, derived
from consecutive upward GNSS crossings.

Underwater acoustics accepts echo intensities from `-200` to `100 dB`, with
redundant A/B channels and PostgreSQL persistence.

Each HTTP request produces a one-line stdout log with method, route, status
code, and duration in milliseconds, ready for centralized collection in
Kubernetes. The same activity is measured by the Prometheus metrics
`tidewatch_http_requests_total` and
`tidewatch_http_request_duration_seconds`.

`/api/v1/buoys/{id}/sensor-health` accepts `max_age_minutes` to distinguish a
channel without recent telemetry from one that is still operational. The same
threshold applies to the `/api/v1/maintenance/issues` queue.

`/api/v1/buoys/{id}/devices/health` returns the administrative status and
heartbeat for each physical unit. Active units without a recent heartbeat are
marked `is_stale=true` and appear in the maintenance queue as `stale_device`
issues.

`POST /api/v1/buoys/{id}/sensor-health/check` saves an evaluation with its
divergences and missing channels. `GET /api/v1/buoys/{id}/sensor-health/history`
lets you review evaluations without recalculating them. The `decisions` field
explains each environmental family's decision: average A/B, fall back to an
available channel, or mark the data invalid.

To notify an external system about issues, configure
`MAINTENANCE_WEBHOOK_URL` and call `POST /api/v1/maintenance/notifications`.
The API sends a JSON payload with `source` and `issues` and does not expose the
configured URL in its response.

On-demand alerts can be explicitly persisted through `evaluate`. The same
reading does not create duplicates because of the unique constraint on buoy
and measurement time. Persisted alerts start in the `open` state and can move
to `resolved`.

## Tests

```bash
pytest
```

## Architecture direction

The API is being incrementally migrated toward hexagonal architecture with
lightweight DDD boundaries while remaining a modular monolith. Domain rules
live in `app/domain` and are independent of infrastructure. Application
services in `app/application` coordinate use cases through telemetry input
ports and map domain results to API contracts. SQLAlchemy repositories remain
edge adapters.
