# Local operations guide

[English](operations.md) | [Español](operations.es.md)

## Start

From the repository root:

```bash
docker compose up --build
```

Local endpoints:

- Frontend: <http://localhost:8080>
- API: <http://localhost:8000>
- Swagger: <http://localhost:8000/docs>
- Metrics: <http://localhost:8000/metrics>

The simulator creates the configured buoy, registers one physical unit for
each channel A/B, then sends synchronized water and air temperature, water and atmospheric
pressure, acoustic-altimeter depth, underwater acoustic echo intensity, salinity,
ambient-light, wind, marine-current, turbidity, dissolved-oxygen, pH,
conductivity, chlorophyll-a, rainfall, humidity, IMU and GNSS position,
altitude, speed, HDOP and satellite count, plus battery, CPU, memory,
packet-loss, latency, RSSI and SNR
measurements for each unit every ten seconds. Ambient light follows a simple
UTC day/night curve; wind and current direction and speed vary slightly between
redundant units. New simulator buoys start near latitude 36, longitude -5;
GNSS fixes add independent random offsets up to 0.00002° per axis (about 2.2 m
north/south and 1.8 m east/west at the simulated latitude). This jitter is not
buoy wave displacement and must not be used to infer wave direction. GNSS
altitude and vertical IMU acceleration share a reproducible 30-second wave
component for exercising the experimental wave-analysis endpoint. With the
default 10-second simulator interval, that component has only three nominal
samples per period; use denser synthetic test windows to exercise signal
processing. Neither simulated output is field calibration evidence. The
simulator uses the batch telemetry endpoint and works with both synchronous
and queued ingestion; in queued mode it prints each returned job ID.

To generate an opt-in horizontal test signal, run for example
`python scripts/telemetry_simulator.py --wave-direction-degrees 120 --interval 1`.
The bearing is the synthetic propagation direction **towards**, measured
clockwise from north. The simulator synchronizes horizontal velocity with the
vertical elevation signal and suppresses
the usual random GNSS position jitter. It also emits east, north and up GNSS
velocity components derived from the synthetic path. This is input for future
directional processing only: the API does not estimate wave direction from it,
and the generated velocities are not a substitute for receiver-derived GNSS
velocity or a directional reference buoy. Directional-mode coordinates retain
eight decimal places so one-second position differences are not hidden by GNSS
coordinate rounding; the default random mode keeps its existing precision.

Compose also starts `telemetry-queue-worker` from the API image. It polls the
durable PostgreSQL queue and can be disabled in Helm with
`telemetryQueueWorker.enabled=false`. The batch endpoint remains synchronous
when `TELEMETRY_INGESTION_MODE=sync`; Compose and Helm enable queued mode, which
returns `202 Accepted` with a `Location` header. Poll that URL for job status;
the response never includes the stored telemetry payload. To roll back to
synchronous ingestion, set `api.telemetryIngestionMode=sync` in Helm or the
equivalent environment variable in Compose. Worker timing and retry settings
default to a 300-second lease, five attempts and a two-second poll interval;
configure them with `TELEMETRY_JOB_LEASE_SECONDS`,
`TELEMETRY_JOB_MAX_ATTEMPTS` and `TELEMETRY_JOB_POLL_SECONDS`.
In Helm, scale queue processing with `--set telemetryQueueWorker.replicas=3`;
PostgreSQL row locks let concurrent replicas claim different jobs. The API test
suite exercises simultaneous claims against PostgreSQL in CI.

The same worker delivers queued maintenance webhooks from PostgreSQL. Failed
deliveries retry with exponential backoff; after five attempts the job becomes
`failed` (override with `MAINTENANCE_NOTIFICATION_MAX_ATTEMPTS`). Each job has a
lease of 30 seconds by default (override with
`MAINTENANCE_NOTIFICATION_LEASE_SECONDS`, minimum 10 seconds) so another worker
can recover it after a crash. Webhook receivers should
deduplicate using `notification_idempotency_key`, since a crash after the remote
service accepts a request can cause that request to be delivered again. The
API stores the webhook payload and delivery state, but never stores the webhook
URL; the worker reads `MAINTENANCE_WEBHOOK_URL` from its environment.

Run it from the repository root with:

```bash
python scripts/telemetry_simulator.py
```

Use `--once` for a smoke test or `--buoy-id` to send data to an existing buoy.

## Availability monitoring

Prometheus scrapes the API's `/metrics` endpoint. The
`TidewatchApiTargetUnavailable` alert fires if the `tidewatch-api` scrape target
is down for one minute; investigate API/container health and the Prometheus
target page before interpreting request-based availability rules. The
`tidewatch_buoy_last_seen_timestamp_seconds` and
`tidewatch_device_last_seen_timestamp_seconds` gauges contain Unix timestamps
for the most recently received telemetry, not the device-provided measurement
time. This keeps delayed or replayed readings from making a silent unit appear
available. On API startup, the gauges are restored from the latest timestamps
persisted in the database; a registered unit with no telemetry starts at `0`.

The `tidewatch:buoy_availability_ratio5m` and
`tidewatch:device_availability_ratio5m` recording rules show recent liveness.
Their `*_ratio30d` counterparts measure the 99.99% availability objective over
the trailing 30 days, or over the observed period if Prometheus has collected
the series for less than 30 days. A unit counts as available while its last
receipt is less than 30 seconds old; the 30-day query samples availability at
one-minute resolution. The
`TidewatchBuoyAvailabilityBelowTarget` and
`TidewatchDeviceAvailabilityBelowTarget` alerts fire when the 30-day ratio is
below 99.99% for five minutes. The separate `TidewatchBuoySilent` alert uses a
30-minute silence threshold. Inspect the API `/metrics` output and Prometheus
rule evaluations when investigating these alerts. The dashboard also displays
remaining error budget; a 99.99% objective allows approximately 4.32 minutes of
unavailability in a 30-day window.

For device clock diagnostics, `tidewatch_device_clock_offset_seconds` reports
the newest measurement timestamp minus its API receipt time. The
`TidewatchDeviceClockSkew` alert fires when the absolute offset exceeds two
minutes for five minutes. Delivery delay can contribute to the offset, so check
network and queue behavior before changing the device clock.

Each physical device can report `device_runtime` in its telemetry batch. The
CPU and memory gauges are keyed by buoy, device, and redundant channel.
`TidewatchDeviceHighCpu` and `TidewatchDeviceHighMemory` warn when either
resource stays above 90% for five minutes; inspect the per-device panels before
degrading or restarting a unit.

Communication health reports may include packet loss and round-trip latency.
`TidewatchDevicePacketLoss` warns above 5% packet loss and
`TidewatchDeviceHighNetworkLatency` warns above 2 seconds, each sustained for
five minutes. These starting thresholds should be tuned to the deployed link.

## Useful checks

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/v1/buoys
curl http://localhost:8000/api/v1/maintenance/issues
```

Run the API tests from the repository root with:

```bash
pytest apps/api/tests
```

## Shutdown and reset

```bash
docker compose down
```

To remove only the local development database volume, verify the target first
and then run `docker compose down -v`. Never use this against a production
environment.
