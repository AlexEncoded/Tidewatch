# Azure observability

[English](README.md) | [Español](README.es.md)

## Platform signals

The observability stack combines:

- Azure Monitor and Container Insights for the AKS cluster.
- Managed Prometheus for Prometheus metrics.
- Azure Managed Grafana for dashboards.
- Log Analytics and Loki for logs as needed.
- Azure Monitor alerts and Prometheus alerts.

Keep dashboards, rules, and alerts as code wherever possible.

## API requests and sensor health

The API writes one stdout line per request with `method`, `path`,
`status_code`, and `duration_ms`. The environment collector should collect
container stdout and attach pod, namespace, and environment labels; the
application does not write logs to disk.

The API also exposes `tidewatch_http_requests_total` and
`tidewatch_http_request_duration_seconds` with low-cardinality method and HTTP
status labels for rate and latency panels. Fallback decisions remain available
in sensor-health history for auditing and do not replace the original readings.
`tidewatch_sensor_health_decision` publishes the current decision per family
and buoy, with value `1` only for the active decision.
`TidewatchSensorDecisionInvalid` raises a critical alert when an `invalid`
decision remains active for five minutes. `TidewatchSensorFallbackActive`
raises a warning when a family operates with `fallback_a` or `fallback_b` for
ten minutes, allowing maintenance to be planned before both channels are lost.
The IMU publishes acceleration and angular-velocity components per axis; A/B
diagnostics compare acceleration-delta magnitude in
`imu_acceleration_delta_mps2`.

The API exposes `/metrics`. An initial configuration is available in
`prometheus/prometheus.yml`, with rules in `alerts/tidewatch.rules.yml` for
silent buoys, degraded redundant sensors, and recent invalid readings.
`tidewatch_reading_quality_total` separates reading quality by buoy, sensor
family, and channel. `tidewatch_sensor_last_reading_ingested_timestamp_seconds`
tracks the most recently ingested reading by family and channel; Grafana shows
its age without imposing a common freshness threshold. Set per-family alert
windows only after observing or specifying the deployed sensor cadences.
To enable `TidewatchSensorFamilyStale`, set the API environment variable
`SENSOR_STALENESS_THRESHOLDS_SECONDS` to a JSON object such as
`{"temperature": 300, "ph": 1800}`. Each listed family gets its own maximum
age in seconds; omitted families have no stale alert. The alert requires the
buoy to remain active and the limit to be exceeded for two minutes. In queued
ingestion mode, the API records freshness when it accepts the batch. Registered
buoy channels receive a monitoring baseline at API startup, and newly created
buoys receive one when registered. This allows a configured family that has
never sent a reading to alert; after an API restart, startup baselines begin
again until the first reading is accepted.
When a previously observed reading disappears briefly during an API restart,
the alert reuses Prometheus' most recent sample from a 30-day query window.
Configured families with no reading yet use the API monitoring baseline instead;
that no-reading baseline starts again when the API restarts.
`TidewatchSensorFreshnessApproachingLimit` warns after a sensor reaches 80% of
its configured age limit for one minute, while the buoy remains active. This
early warning threshold is an initial operational value and should be tuned
against observed sensor cadence.
Grafana's **Sensor freshness limit usage** panel shows the reading age as a
percentage of the configured maximum; values above 100% exceed that family’s
limit. The shared `tidewatch:sensor_freshness_limit_ratio` recording rule powers
the panel and both freshness alerts.
The **Sensor families without freshness limits** table lists families observed
in readings that have no configured threshold; families appear after their
first reading.
`tidewatch_buoy_movement_speed_mps` tracks drift and
supports alerts above the configured experimental threshold. Dual energy
health is exposed through `tidewatch_battery_device_percent` and
`tidewatch_battery_delta_percent`.

## Availability and device health

Availability rules maintain a monthly 99.99% SLO and evaluate fast burn rate.
A buoy or device triggers a warning when availability stays below 99.85% over
both five-minute and one-hour windows for two minutes. This early warning
complements the monthly target alert; tune thresholds with operational data.
Missing units are published as `tidewatch_redundant_device_missing` and trigger
a critical alert after five minutes.

`tidewatch_device_clock_offset_seconds` compares a unit's latest measurement
timestamp with the API receipt time. `TidewatchDeviceClockSkew` warns when the
absolute difference exceeds two minutes for five minutes. Delayed delivery can
also contribute, so check connectivity along with clock synchronization.

Each batch may include `device_runtime` with CPU and memory percentages per
unit. The `tidewatch_device_cpu_usage_percent` and
`tidewatch_device_memory_usage_percent` metrics feed the dashboard and the
`TidewatchDeviceHighCpu` and `TidewatchDeviceHighMemory` warnings when usage
exceeds 90% for five minutes.

Optional communication fields publish packet loss and round-trip latency per
unit. `TidewatchDevicePacketLoss` alerts above 5%, and
`TidewatchDeviceHighNetworkLatency` above 2,000 ms, each for five minutes.
These are initial thresholds and should be tuned to the deployed link. RSSI
(`tidewatch_device_signal_strength_dbm`) and signal-to-noise ratio
(`tidewatch_device_signal_to_noise_ratio_db`) are also accepted per physical
unit and published for diagnosis; thresholds depend on the technology and
deployed link.

The durable queue exposes jobs by status,
`tidewatch_telemetry_ingestion_oldest_pending_seconds`, expired leases,
retried jobs, and total attempts at `/metrics`. Values refresh from PostgreSQL
on every scrape and do not use job IDs as labels. The alerts
`TidewatchTelemetryQueueBacklog`, `TidewatchTelemetryQueueOldestJob`,
`TidewatchTelemetryQueueExpiredLease`,
`TidewatchTelemetryQueueRetryingJobs`, and
`TidewatchTelemetryQueueTerminalFailures` detect congestion and failures. The
dashboard includes queue-depth and queue-age panels.

Missing environmental channels are published as
`tidewatch_sensor_channel_missing` with family and channel labels and trigger a
maintenance alert after five minutes. This detects a missing channel while its
paired channel is available. If neither channel has a usable reading, the
sensor-health decision becomes `invalid` and triggers
`TidewatchSensorDecisionInvalid`. Both alerts depend on sensor-health
evaluation through `/sensor-health` or `/sensor-health/check`; they are not a
continuous per-family sampling monitor. `TidewatchBuoySilent` means the buoy
has reported no telemetry of any kind for more than 30 minutes.

API availability is published as the recording rule
`tidewatch:api_availability_ratio5m`, calculated from
`tidewatch_http_requests_total` and protected against division by zero.
`TidewatchApiServerErrors` warns when availability falls below 99% for five
minutes. The 5xx error panel reuses the same series to keep one operational
definition. `TidewatchApiTargetUnavailable` separately detects when Prometheus
cannot scrape `/metrics`, when request-based metrics are unavailable.

The 99.99% availability target per buoy and physical unit still needs full
validation in a deployed environment. The recording rules
`tidewatch:buoy_availability_ratio5m` and
`tidewatch:device_availability_ratio5m` help investigate recent outages; their
`*_ratio30d` counterparts measure the target over the previous 30 days (or
since Prometheus first observed the series, if it is newer). The 30-day window
is evaluated at one-minute resolution. A unit is considered available when
its last heartbeat is less than 30 seconds old (three expected 10-second
telemetry intervals).

Series are restored from registered units when the API starts, and new units
are published after registration. A unit with no heartbeat starts at timestamp
zero and counts as unavailable. `TidewatchBuoyAvailabilityBelowTarget` and
`TidewatchDeviceAvailabilityBelowTarget` alert when the 30-day ratio falls
below 99.99%. The dashboard keeps both the 5-minute and 30-day windows. A
99.99% objective allows 4.32 minutes of downtime over 30 days; error-budget
panels show how much remains. Correlation with RPO/RTO still needs deployment
testing.

## Sensor family metrics

- Air humidity uses `tidewatch_current_humidity_percent`; its A/B delta is
  stored as `humidity_delta_percent`.
- Air temperature uses `tidewatch_current_air_temperature_celsius`; its A/B
  delta is stored as `air_temperature_delta_celsius`.
- Atmospheric pressure uses `tidewatch_current_atmospheric_pressure_kpa`; its
  A/B delta is stored as `atmospheric_pressure_delta_kpa`.
- The acoustic altimeter uses
  `tidewatch_current_acoustic_altimeter_depth_meters`; its A/B delta is stored
  as `acoustic_altimeter_delta_meters`.
- The first GNSS phase exposes `tidewatch_current_gnss_altitude_meters`,
  `tidewatch_current_gnss_speed_mps`, `tidewatch_current_gnss_hdop`, and
  `tidewatch_current_gnss_satellites` per buoy.
- Underwater acoustic readings use
  `tidewatch_current_underwater_acoustic_echo_intensity_db` per buoy and
  channel. A/B diagnostics calculate `underwater_acoustic_delta_db` and mark
  the family degraded when the difference exceeds 5 dB.

Experimental wave height is exposed as
`tidewatch_current_estimated_wave_height_m` per buoy. It combines the vertical
GNSS range with vertical IMU acceleration variability. The same flow exposes
`tidewatch_current_estimated_wave_period_seconds` per buoy for experimental
period estimation; validate it against calibrated field data before making
operational decisions. `TidewatchExperimentalWaveHigh` raises a warning above
2 m for ten minutes, for review and calibration validation only.

The recording rule `tidewatch:wave_gnss_rejection_ratio` calculates, per buoy,
the share of GNSS fixes rejected for satellite count or HDOP out of all
evaluated fixes. Its value ranges from 0 to 1, and Grafana displays it as a
percentage. `TidewatchWaveGnssQualityDegraded` warns when it exceeds 50% for
ten minutes and the analysis is recent. This initial operational threshold
needs calibration with campaign data. `promtool` covers valid samples, no
rejections, total rejection, and the alert.

The initial Grafana dashboard is in `grafana/dashboards/` and is provisioned
with the configuration in `grafana/provisioning/`.

Prometheus rules are validated in CI with `promtool` using the pinned official
Prometheus image `quay.io/prometheus/prometheus:v2.55.1`.

- Rainfall uses `tidewatch_current_rainfall_mm_h`; its A/B delta is stored as
  `rainfall_delta_mm_h` in sensor-health history.
- Dissolved oxygen uses `tidewatch_current_dissolved_oxygen_mg_l` per buoy and
  channel. Its redundant-sensor consistency is stored in
  `dissolved_oxygen_delta_mg_l`.
- pH uses `tidewatch_current_ph` and stores its A/B delta as `ph_delta`.
  Conductivity uses `tidewatch_current_conductivity_us_cm` and
  `conductivity_delta_us_cm` for redundant history.
- Chlorophyll-a uses `tidewatch_current_chlorophyll_a_ug_l`; its A/B delta is
  stored as `chlorophyll_a_delta_ug_l`.

pH is published per buoy and channel; its A/B delta is stored as `ph_delta` in
sensor-health history.
