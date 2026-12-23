# Tidewatch frontend

[English](README.md) | [Español](README.es.md)

Operational dashboard for the buoy fleet, environmental conditions, status,
redundant battery levels, movement, and last communication. Each card also
shows the status, channel, and heartbeat age of physical units A/B, plus the
latest reading from each redundant A/B sensor channel.
The dashboard's sensor measurement catalog covers all 18 sensor families and
battery; wind and current each show speed and direction.
Sensor health also identifies which channels are missing, alongside degraded
families. Each redundant sensor row shows the API's channel decision: average,
fallback to A or B, or invalid pair.
Each channel reading includes its own `good`, `suspect`, or `invalid` quality
label where the sensor contract provides one, plus its age from `measured_at`.
Missing or invalid timestamps are shown as unknown; future timestamps are
flagged as clock-ahead readings. Reading ages advance in the browser every
second without sending additional API requests.

## Run with Docker Compose

```bash
docker compose up --build
```

Open <http://localhost:8080>.

Nginx proxies `/api/` to the internal API service. The dashboard refreshes
automatically every 15 seconds.

Each card also shows the buoy's accumulated data quality summary: `good`,
`suspect`, and `invalid` readings. Invalid readings remain visible in history
but are excluded from analysis. Cards also show average speed and distance
traveled when enough positions are available to calculate movement. The map
draws each buoy's recent track from its location history.

The `Export positions` button downloads a CSV snapshot of locations for the
entire fleet for offline analysis. Each card compares the physical units' A/B
battery levels and flags divergences. It also shows the estimated runtime for
each unit when enough battery history is available.
