# Grafana dashboards

[English](README.md) | [Español](README.es.md)

Dashboards versioned as JSON for Azure Managed Grafana or a self-hosted
installation.

The `tidewatch-overview.json` dashboard shows:

- Total accepted readings.
- Accepted reading rate for every sensor family, split by buoy and redundant
  channel.
- Time since the latest ingested reading by sensor family and redundant
  channel, for observing real sampling cadence before setting alert thresholds.
- API HTTP 5xx error rate.
- Availability for each buoy over the last five minutes.
- Availability for each physical unit over the last five minutes.
- Current temperature per buoy.
- Silent buoys.
- Time since the latest reading.
- Reading rate by quality (`good`, `suspect`, and `invalid`).
- Battery level per buoy.
- IMU acceleration and angular-velocity vectors per buoy, channel, and axis.
- Ambient illuminance in lux per buoy and redundant channel.
- Wind speed and direction per buoy and redundant channel.
- Marine-current speed and direction per buoy and redundant channel.
- Turbidity in NTU per buoy and redundant channel.
- Dissolved oxygen in mg/L per buoy and redundant channel.
- pH per buoy and redundant channel.
- Conductivity in µS/cm per buoy and redundant channel.
- Chlorophyll-a in µg/L per buoy and redundant channel.
- Rainfall intensity in mm/h per buoy and redundant channel.
- Relative air humidity as a percentage per buoy and redundant channel.
- Air temperature in °C per buoy and redundant channel.
- Atmospheric pressure in kPa per buoy and redundant channel.
- Acoustic-altimeter depth in meters per buoy and redundant channel.
- Current GNSS/IMU period agreement per buoy.
- Age of the latest experimental wave-analysis run.
- Maintenance notification queue depth, oldest pending job, terminal failures,
  expired worker leases, retries, collection health, and lifecycle states.

Provisioning expects the dashboard at
`/var/lib/grafana/dashboards/tidewatch`. Configure the Prometheus datasource
with the name used by the Grafana installation.
