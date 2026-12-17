# API reference

[English](api.md) | [Español](api.es.md)

The full specification is available in Swagger when the API is running:
<http://localhost:8000/docs>.

## Telemetry

Environmental temperature, pressure, and salinity readings include
`measured_at`, `sensor_channel` (`A` or `B`), `sensor_id`,
`firmware_version`, and `quality` (`good`, `suspect`, or `invalid`).
`sensor_id` and `firmware_version` are optional for compatibility with older
devices. Measurement timestamps without a UTC offset are interpreted as UTC
for sensor, battery, device-health, communication, and location readings.
Battery readings use `device_id` (`A` or `B`), and locations use `measured_at`.

`invalid` readings are retained for auditing but are excluded from trend and
wave analysis and alert generation. Experimental wave analysis uses only
`good` readings; `suspect` readings remain available for auditing and review,
but do not contribute to height or period estimates.
`GET /api/v1/buoys/{id}/wave-analysis` returns experimental height and period
estimates based on vertical GNSS and IMU movement. It does not estimate or
publish wave direction: that calculation requires directional signals and
validation that the current telemetry contract does not guarantee. The
requirements for enabling it are recorded in
[ADR-0002](decisions/0002-directional-wave-estimation.md).
Invalid readings are also excluded from A/B channel health comparisons, which
use the latest non-invalid reading. This rule applies to environmental
families with `sensor_channel`, not to battery data, which has its own
comparison by `device_id`.
The latest invalid reading for a sensor family also creates an
`invalid_reading` issue in the maintenance queue. The latest suspect reading
creates a `suspect_reading` issue with `warning` severity for preventive
review. If an environmental family receives data from only one channel, health
reports `missing_sensors` in `family:channel` format and maintenance creates a
`missing_sensor_channel` issue.

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/api/v1/buoys` | Register a buoy |
| `GET` | `/api/v1/buoys` | Fleet summary |
| `POST` | `/api/v1/buoys/{id}/temperatures` | Record temperature |
| `GET` | `/api/v1/buoys/{id}/temperatures` | Read temperature by channel |
| `POST` | `/api/v1/buoys/{id}/pressures` | Record pressure |
| `GET` | `/api/v1/buoys/{id}/pressures` | Read pressure by channel |
| `GET` | `/api/v1/buoys/{id}/pressure-analysis` | Estimate waves and sea state |
| `POST` | `/api/v1/buoys/{id}/salinity` | Record salinity |
| `GET` | `/api/v1/buoys/{id}/salinity` | Read salinity by channel |
| `POST` | `/api/v1/buoys/{id}/battery` | Record battery level |
| `POST` | `/api/v1/buoys/{id}/telemetry` | Ingest a non-empty telemetry batch |
| `GET` | `/api/v1/telemetry/jobs/{job_id}` | Get the status of a queued batch |
| `GET` | `/api/v1/buoys/{id}/battery` | Read the latest battery level (`device_id` optional) |
| `GET` | `/api/v1/buoys/{id}/battery/history` | Read battery history by unit |
| `GET` | `/api/v1/buoys/{id}/battery-analysis` | Estimate discharge and runtime by unit |
| `GET` | `/api/v1/buoys/{id}/battery-health` | Compare batteries A/B |
| `GET` | `/api/v1/buoys/{id}/sensor-health` | Compare channels A/B |
| `GET` | `/api/v1/buoys/{id}/devices/health` | Physical unit status and heartbeat |
| `POST` | `/api/v1/buoys/{id}/sensor-health/check` | Evaluate and persist A/B health |
| `GET` | `/api/v1/buoys/{id}/sensor-health/history` | Read sensor health history |
| `GET` | `/api/v1/buoys/{id}/quality-summary` | Summarize accumulated quality |
| `GET` | `/api/v1/maintenance/issues` | Read issues, including drift |
| `POST` | `/api/v1/maintenance/notifications` | Queue issues for the configured webhook |
| `GET` | `/api/v1/maintenance/notifications/{job_id}` | Get notification status |
| `GET` | `/api/v1/alerts/temperature` | Read temperature anomalies |
| `POST` | `/api/v1/alerts/temperature/evaluate` | Persist current anomalies |
| `GET` | `/api/v1/alerts/temperature/stored` | Read persisted alerts |
| `POST` | `/api/v1/alerts/temperature/{id}/resolve` | Resolve an alert |

## Operations

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/health` | Health check including database access |
| `GET` | `/metrics` | Prometheus metrics |
| `GET` | `/api/v1/buoys/stale` | Active buoys that have stopped communicating |
| `PATCH` | `/api/v1/buoys/{id}/status` | Change operational status |
| `PATCH` | `/api/v1/buoys/{id}/location` | Update coordinates |
| `GET` | `/api/v1/buoys/{id}/locations` | Read location history (`limit`, `since`, `until`) |
| `GET` | `/api/v1/buoys/{id}/locations/export` | Export locations to CSV |
| `GET` | `/api/v1/locations/export` | Export locations for the whole fleet to CSV |
| `GET` | `/api/v1/buoys/{id}/movement-analysis` | Estimate distance and drift |

With `TELEMETRY_INGESTION_MODE=sync`, the ingestion response includes
`accepted_readings` and the `accepted_by_family` breakdown to show how many
readings were processed for each sensor. `accepted_by_family` always includes
all supported telemetry families, even when a count is `0`; an update that
contains only `location` does not increment any family. The batch may include
an optional `location` to update the buoy coordinates in the same operation.
It may also include up to two `battery` objects, one for each `device_id` A/B;
the legacy single-object format remains supported. A batch cannot repeat a
`device_id` or a `sensor_channel` within an environmental family. Each location
is retained with its timestamp to reconstruct movement. `location` also
accepts the optional fields `velocity_east_mps`, `velocity_north_mps`, and
`velocity_up_mps` to retain instantaneous GNSS velocity on all three axes.
These values appear in location history and as
`tidewatch_current_gnss_velocity_*_mps` gauges; older clients can omit them.
Both location CSV exports include altitude, speed, east/north/up components,
HDOP, satellite count, and device identifier when available.

Registered units may also include `device_runtime` in a batch, with
`cpu_usage_percent` and `memory_usage_percent` between 0 and 100. This report
requires `device_id`; its values are exposed as Prometheus metrics per physical
unit for operational dashboards and alerts. The optional
`device_communications` object accepts packet loss as a percentage, round-trip
latency in milliseconds, RSSI in dBm, and signal-to-noise ratio in dB. It is
associated with the batch `device_id` and must include at least one measure.
RSSI accepts −150 to 0 dBm and SNR accepts −30 to 100 dB; all four measures
are published as Prometheus metrics per buoy and physical unit.

In `queued` mode, the same `POST` returns `202 Accepted` with a `job_id`, an
initial `pending` status, and a `status_url`; the `Location` header contains
that URL. Poll the status endpoint until the job reaches `completed` or
`failed`. For security, the status response does not include the submitted
payload.

Maintenance notifications also return `202 Accepted` and are stored in
PostgreSQL before the response is sent. They can be deduplicated by sending
`Idempotency-Key` (1–64 characters); reusing the same key with different
content returns `409 Conflict`. Without this header, requests with identical
content are grouped into 15-minute windows. The webhook receives
`notification_idempotency_key` so consumers can recognize a redelivery if a
worker is interrupted after delivering the message. Check `status_url` for
`pending`, `processing`, `sent`, or `failed` and the attempt count.
Clients should send `Idempotency-Key` (up to 64 characters) and reuse it when
retrying the same batch. The key is scoped to each buoy and returns the
original job when the request is repeated. Reusing it with a different batch
returns `409 Conflict`. Default-generated `measured_at` values do not cause a
retry of the same body to be treated as different.

`/api/v1/maintenance/issues` accepts `drift_speed_mps` to configure the
average-speed threshold that triggers the `drift_detected` issue.

`/api/v1/maintenance/notifications` uses `MAINTENANCE_WEBHOOK_URL` to send the
current list of issues as JSON. It returns `503` if no webhook is configured
and `502` if the destination rejects or does not receive the request.

Energy health is available at `battery-health?threshold=10`. When both units
are available, the response includes A/B percentages, their difference, and
the suspected unit when the threshold is exceeded. The battery endpoint
accepts `device_id=A|B`; for compatibility, older records are treated as unit
A. Low-battery issues explicitly identify the affected physical unit. If only
one unit reports data, maintenance creates a `missing_redundant_device` issue
for the missing unit.

Sensor health is available at `/sensor-health`. The
`tidewatch_sensor_channel_missing` metric identifies the family and channel
without a recent usable reading; a missing channel is kept distinct from a divergence
between readings that are both available. The `max_age_minutes` parameter
(default 30) defines how old a reading can be before it is considered missing.
Request persistent evaluation with `POST /sensor-health/check`; read history
with `GET /sensor-health/history?limit=50`. Each evaluation also stores the
decision by family: `average`, `fallback_a`, `fallback_b`, or `invalid`.
When both channels are available but one has better `quality`, that channel is
used as the fallback. If quality is equal, the system averages when the delta
is within the threshold and marks the result `invalid` when it exceeds it.
The Prometheus metric `tidewatch_sensor_health_decision` exposes the current
decision for dashboards and alerts. An `invalid` decision that remains active
for five minutes triggers the critical `TidewatchSensorDecisionInvalid` alert.
`degraded_sensor` issues include the A/B delta, its unit, the configured
tolerance, and the channel decision when available. If readings diverge but
have the same quality, the issue states that no channel was selected; the
system does not attribute the failure to A or B without sufficient evidence.
When available, the issue also includes the latest `good` reading from each
channel, with its value and timestamp, even if it is outside the window used to
evaluate current health.

Each buoy summary also includes the latest redundant readings as
`latest_temperature_a`/`latest_temperature_b`,
`latest_pressure_a`/`latest_pressure_b`, and
`latest_salinity_a`/`latest_salinity_b`. Fields without a reading are `null`.
For `latest_temperature`, `latest_pressure`, and their equivalents, the
summary selects the channel with the best quality (`good`, then `suspect`,
then `invalid`) and prefers A in a tie. This makes a valid B reading visible
as the primary value when A is missing or has lower quality; both per-channel
readings remain available for inspection. Batteries do not have `quality`:
the summary prefers A when present and uses B when A is missing.
