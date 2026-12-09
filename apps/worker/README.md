# Tidewatch buoy simulator

[English](README.md) | [Español](README.es.md)

A buoy simulator that generates small variations in temperature, pressure,
salinity, and battery level and sends them to the API periodically. Each cycle
uses batch ingestion to transmit A/B sensor readings in a single request. It is
the first reproducible telemetry source for local development and end-to-end
testing.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `API_URL` | `http://localhost:8000` | API URL |
| `BUOY_NAME` | `Mediterranean Sentinel` | Simulated buoy name |
| `INTERVAL_SECONDS` | `10` | Reading frequency |
| `BASE_TEMPERATURE_CELSIUS` | `19.5` | Initial temperature |
| `BASE_LATITUDE` | `36.7` | Initial latitude |
| `BASE_LONGITUDE` | `3.1` | Initial longitude |
| `TELEMETRY_RETRIES` | `3` | Retries for network or `5xx` errors |
| `RETRY_BACKOFF_SECONDS` | `1` | Initial delay between retries |
| `SENSOR_FIRMWARE_VERSION` | `2.4.1` | Firmware version reported by simulated sensors |

The simulator creates the buoy automatically if it does not already exist.
Validation errors (`4xx`) are not retried; temporary network or server errors
use exponential backoff. The location shifts slightly during each cycle to
simulate movement. Each environmental reading includes a stable `sensor_id`
for its family and channel, along with the configured firmware version.

Worker tests run with `pytest` in GitHub Actions.
