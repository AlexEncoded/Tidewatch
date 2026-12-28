# Tidewatch buoy simulator

[English](README.md) | [Español](README.es.md)

A buoy simulator that periodically sends synchronized A/B readings for all 18
sensor families: temperature, pressure, salinity, IMU, ambient light, wind,
marine current, turbidity, dissolved oxygen, pH, conductivity, chlorophyll-a,
rainfall, humidity, air temperature, atmospheric pressure, acoustic altimeter,
and underwater acoustics. Each batch also includes A/B battery readings and a
GNSS location. It is a reproducible telemetry source for local development and
end-to-end testing; its values are synthetic and are not sensor calibration
data.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `API_URL` | `http://localhost:8000` | API URL |
| `BUOY_NAME` | `Mediterranean Sentinel` | Simulated buoy name |
| `INTERVAL_SECONDS` | `10` | Reading frequency; must be finite and greater than zero |
| `BASE_TEMPERATURE_CELSIUS` | `19.5` | Initial temperature |
| `BASE_PRESSURE_KPA` | `101.3` | Initial marine pressure |
| `BASE_SALINITY_PSU` | `35.2` | Initial salinity |
| `BASE_AMBIENT_LIGHT_LUX` | `1200` | Initial ambient light |
| `BASE_WIND_SPEED_MPS` | `4` | Initial wind speed |
| `BASE_WIND_DIRECTION_DEGREES` | `180` | Initial wind direction |
| `BASE_CURRENT_SPEED_MPS` | `0.8` | Initial marine current speed |
| `BASE_CURRENT_DIRECTION_DEGREES` | `90` | Initial marine current direction |
| `BASE_TURBIDITY_NTU` | `3` | Initial turbidity |
| `BASE_DISSOLVED_OXYGEN_MG_L` | `7.5` | Initial dissolved oxygen |
| `BASE_PH` | `8.1` | Initial pH |
| `BASE_CONDUCTIVITY_US_CM` | `51000` | Initial conductivity |
| `BASE_CHLOROPHYLL_A_UG_L` | `4.2` | Initial chlorophyll-a |
| `BASE_RAINFALL_MM_H` | `0` | Initial rainfall intensity |
| `BASE_HUMIDITY_PERCENT` | `75` | Initial relative humidity |
| `BASE_AIR_TEMPERATURE_CELSIUS` | `24` | Initial air temperature |
| `BASE_ATMOSPHERIC_PRESSURE_KPA` | `101.3` | Initial atmospheric pressure |
| `BASE_ACOUSTIC_ALTIMETER_DEPTH_METERS` | `12` | Initial acoustic depth |
| `BASE_UNDERWATER_ACOUSTIC_ECHO_INTENSITY_DB` | `-42` | Initial underwater echo intensity |
| `BASE_BATTERY_PERCENT` | `100` | Initial battery level for each unit |
| `BASE_LATITUDE` | `36.7` | Initial latitude |
| `BASE_LONGITUDE` | `3.1` | Initial longitude |
| `TELEMETRY_RETRIES` | `3` | Non-negative integer retries for network or `5xx` errors |
| `RETRY_BACKOFF_SECONDS` | `1` | Finite, non-negative initial retry delay; exponential delays are capped at 60 seconds |
| `SENSOR_FIRMWARE_VERSION` | `2.4.1` | Firmware version reported by simulated sensors |

The simulator creates the buoy automatically if it does not already exist.
Validation errors (`4xx`) are not retried; temporary network or server errors
use exponential backoff. The location shifts slightly during each cycle to
simulate movement. Sensor readings use synchronized timestamps, stable
`sensor_id` values per family and channel, and the configured firmware version.
The simulator does not wait after its final failed attempt.

Worker tests run with `pytest` in GitHub Actions.
