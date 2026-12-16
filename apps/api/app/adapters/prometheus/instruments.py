from prometheus_client import Counter, Gauge, Histogram


http_requests_total = Counter(
    "tidewatch_http_requests_total",
    "Total HTTP requests handled by method and response status.",
    ["method", "status_code"],
)

http_request_duration_seconds = Histogram(
    "tidewatch_http_request_duration_seconds",
    "HTTP request duration in seconds by method.",
    ["method"],
)

sensor_health_decision = Gauge(
    "tidewatch_sensor_health_decision",
    "Current sensor family decision: average, fallback_a, fallback_b or invalid.",
    ["buoy_id", "sensor", "decision"],
)


temperature_readings_total = Counter(
    "tidewatch_temperature_readings_total",
    "Total number of temperature readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_temperature_celsius = Gauge(
    "tidewatch_current_temperature_celsius",
    "Most recent temperature received for each buoy.",
    ["buoy_id", "sensor_channel"],
)

pressure_readings_total = Counter(
    "tidewatch_pressure_readings_total",
    "Total number of pressure readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_pressure_kpa = Gauge(
    "tidewatch_current_pressure_kpa",
    "Most recent pressure received for each buoy and sensor channel.",
    ["buoy_id", "sensor_channel"],
)

salinity_readings_total = Counter(
    "tidewatch_salinity_readings_total",
    "Total number of salinity readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_salinity_psu = Gauge(
    "tidewatch_current_salinity_psu",
    "Most recent salinity received for each buoy and sensor channel.",
    ["buoy_id", "sensor_channel"],
)

imu_readings_total = Counter(
    "tidewatch_imu_readings_total",
    "Total number of IMU readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_imu_acceleration_mps2 = Gauge(
    "tidewatch_current_imu_acceleration_mps2",
    "Most recent IMU acceleration vector component by buoy and channel.",
    ["buoy_id", "sensor_channel", "axis"],
)

current_imu_angular_velocity_dps = Gauge(
    "tidewatch_current_imu_angular_velocity_dps",
    "Most recent IMU angular velocity vector component by buoy and channel.",
    ["buoy_id", "sensor_channel", "axis"],
)

ambient_light_readings_total = Counter(
    "tidewatch_ambient_light_readings_total",
    "Total number of ambient light readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_ambient_light_lux = Gauge(
    "tidewatch_current_ambient_light_lux",
    "Most recent ambient light illuminance by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

wind_readings_total = Counter(
    "tidewatch_wind_readings_total",
    "Total number of wind readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_wind_speed_mps = Gauge(
    "tidewatch_current_wind_speed_mps",
    "Most recent wind speed by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

current_wind_direction_degrees = Gauge(
    "tidewatch_current_wind_direction_degrees",
    "Most recent wind direction by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

marine_current_readings_total = Counter(
    "tidewatch_marine_current_readings_total",
    "Total number of marine current readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_marine_current_speed_mps = Gauge(
    "tidewatch_current_marine_current_speed_mps",
    "Most recent marine current speed by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

current_marine_current_direction_degrees = Gauge(
    "tidewatch_current_marine_current_direction_degrees",
    "Most recent marine current direction by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

turbidity_readings_total = Counter(
    "tidewatch_turbidity_readings_total",
    "Total number of turbidity readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_turbidity_ntu = Gauge(
    "tidewatch_current_turbidity_ntu",
    "Most recent turbidity in NTU by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

dissolved_oxygen_readings_total = Counter(
    "tidewatch_dissolved_oxygen_readings_total",
    "Total number of dissolved oxygen readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_dissolved_oxygen_mg_l = Gauge(
    "tidewatch_current_dissolved_oxygen_mg_l",
    "Most recent dissolved oxygen concentration in mg/L by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

ph_readings_total = Counter(
    "tidewatch_ph_readings_total",
    "Total number of pH readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_ph = Gauge(
    "tidewatch_current_ph",
    "Most recent pH value by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

conductivity_readings_total = Counter(
    "tidewatch_conductivity_readings_total",
    "Total number of conductivity readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_conductivity_us_cm = Gauge(
    "tidewatch_current_conductivity_us_cm",
    "Most recent conductivity in microsiemens per centimeter by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

chlorophyll_a_readings_total = Counter(
    "tidewatch_chlorophyll_a_readings_total",
    "Total number of chlorophyll-a readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_chlorophyll_a_ug_l = Gauge(
    "tidewatch_current_chlorophyll_a_ug_l",
    "Most recent chlorophyll-a concentration in micrograms per liter by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

rainfall_readings_total = Counter(
    "tidewatch_rainfall_readings_total",
    "Total number of rainfall readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_rainfall_mm_h = Gauge(
    "tidewatch_current_rainfall_mm_h",
    "Most recent rainfall intensity in mm/h by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

humidity_readings_total = Counter(
    "tidewatch_humidity_readings_total",
    "Total number of air humidity readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_humidity_percent = Gauge(
    "tidewatch_current_humidity_percent",
    "Most recent relative humidity by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

air_temperature_readings_total = Counter(
    "tidewatch_air_temperature_readings_total",
    "Total number of air temperature readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_air_temperature_celsius = Gauge(
    "tidewatch_current_air_temperature_celsius",
    "Most recent air temperature in Celsius by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

atmospheric_pressure_readings_total = Counter(
    "tidewatch_atmospheric_pressure_readings_total",
    "Total number of atmospheric pressure readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_atmospheric_pressure_kpa = Gauge(
    "tidewatch_current_atmospheric_pressure_kpa",
    "Most recent atmospheric pressure in kPa by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

acoustic_altimeter_readings_total = Counter(
    "tidewatch_acoustic_altimeter_readings_total",
    "Total number of acoustic altimeter readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_acoustic_altimeter_depth_meters = Gauge(
    "tidewatch_current_acoustic_altimeter_depth_meters",
    "Most recent acoustic altimeter depth in meters by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

underwater_acoustic_readings_total = Counter(
    "tidewatch_underwater_acoustic_readings_total",
    "Total number of underwater acoustic readings accepted by the API.",
    ["buoy_id", "sensor_channel"],
)

current_underwater_acoustic_echo_intensity_db = Gauge(
    "tidewatch_current_underwater_acoustic_echo_intensity_db",
    "Most recent underwater acoustic echo intensity in dB by buoy and channel.",
    ["buoy_id", "sensor_channel"],
)

current_gnss_altitude_meters = Gauge(
    "tidewatch_current_gnss_altitude_meters",
    "Most recent GNSS altitude in meters by buoy.",
    ["buoy_id"],
)

current_gnss_speed_mps = Gauge(
    "tidewatch_current_gnss_speed_mps",
    "Most recent GNSS speed in meters per second by buoy.",
    ["buoy_id"],
)

current_gnss_velocity_east_mps = Gauge(
    "tidewatch_current_gnss_velocity_east_mps",
    "Most recent eastward GNSS velocity in meters per second by buoy.",
    ["buoy_id"],
)

current_gnss_velocity_north_mps = Gauge(
    "tidewatch_current_gnss_velocity_north_mps",
    "Most recent northward GNSS velocity in meters per second by buoy.",
    ["buoy_id"],
)

current_gnss_velocity_up_mps = Gauge(
    "tidewatch_current_gnss_velocity_up_mps",
    "Most recent upward GNSS velocity in meters per second by buoy.",
    ["buoy_id"],
)

current_gnss_hdop = Gauge(
    "tidewatch_current_gnss_hdop",
    "Most recent GNSS horizontal dilution of precision by buoy.",
    ["buoy_id"],
)

current_gnss_satellites = Gauge(
    "tidewatch_current_gnss_satellites",
    "Most recent GNSS satellite count by buoy.",
    ["buoy_id"],
)

current_estimated_wave_height_m = Gauge(
    "tidewatch_current_estimated_wave_height_m",
    "Experimental GNSS/IMU estimated wave height in meters by buoy.",
    ["buoy_id"],
)

current_estimated_wave_period_seconds = Gauge(
    "tidewatch_current_estimated_wave_period_seconds",
    "Experimental GNSS/IMU estimated wave period in seconds by buoy.",
    ["buoy_id"],
)

wave_period_sensor_disagreement = Gauge(
    "tidewatch_wave_period_sensor_disagreement",
    "Whether the latest wave period analysis found GNSS and IMU estimates in disagreement.",
    ["buoy_id"],
)

wave_analysis_last_run_timestamp_seconds = Gauge(
    "tidewatch_wave_analysis_last_run_timestamp_seconds",
    "Unix timestamp of the latest completed wave analysis by buoy.",
    ["buoy_id"],
)

wave_analysis_rejected_gnss_samples = Gauge(
    "tidewatch_wave_analysis_rejected_gnss_samples",
    "GNSS samples rejected from the latest wave analysis, labeled by reason and buoy.",
    ["buoy_id", "reason"],
)

wave_analysis_gnss_quality_eligible_samples = Gauge(
    "tidewatch_wave_analysis_gnss_quality_eligible_samples",
    "Good-quality GNSS samples considered by the latest wave analysis, by buoy.",
    ["buoy_id"],
)

sensor_degraded = Gauge(
    "tidewatch_sensor_degraded",
    "Whether a sensor family is currently degraded (1) or healthy (0).",
    ["buoy_id", "sensor"],
)

sensor_channel_missing = Gauge(
    "tidewatch_sensor_channel_missing",
    "Whether a redundant sensor channel has no recent usable reading.",
    ["buoy_id", "sensor", "sensor_channel"],
)

buoy_last_seen_timestamp_seconds = Gauge(
    "tidewatch_buoy_last_seen_timestamp_seconds",
    "Unix timestamp of the most recent reading for each buoy.",
    ["buoy_id"],
)

device_last_seen_timestamp_seconds = Gauge(
    "tidewatch_device_last_seen_timestamp_seconds",
    "Unix timestamp of the most recent batch received from each physical device.",
    ["buoy_id", "device_id", "sensor_channel"],
)

device_clock_offset_seconds = Gauge(
    "tidewatch_device_clock_offset_seconds",
    "Latest device measurement timestamp minus API receipt time in seconds.",
    ["buoy_id", "device_id", "sensor_channel"],
)

device_cpu_usage_percent = Gauge(
    "tidewatch_device_cpu_usage_percent",
    "Latest reported CPU utilization for each physical buoy device.",
    ["buoy_id", "device_id", "sensor_channel"],
)

device_memory_usage_percent = Gauge(
    "tidewatch_device_memory_usage_percent",
    "Latest reported memory utilization for each physical buoy device.",
    ["buoy_id", "device_id", "sensor_channel"],
)

device_packet_loss_percent = Gauge(
    "tidewatch_device_packet_loss_percent",
    "Latest reported outbound packet loss for each physical buoy device.",
    ["buoy_id", "device_id", "sensor_channel"],
)

device_round_trip_latency_ms = Gauge(
    "tidewatch_device_round_trip_latency_ms",
    "Latest reported round-trip network latency for each physical buoy device.",
    ["buoy_id", "device_id", "sensor_channel"],
)

device_signal_strength_dbm = Gauge(
    "tidewatch_device_signal_strength_dbm",
    "Latest radio signal strength indicator for each physical buoy device.",
    ["buoy_id", "device_id", "sensor_channel"],
)

device_signal_to_noise_ratio_db = Gauge(
    "tidewatch_device_signal_to_noise_ratio_db",
    "Latest radio signal-to-noise ratio for each physical buoy device.",
    ["buoy_id", "device_id", "sensor_channel"],
)

battery_percent = Gauge(
    "tidewatch_battery_percent",
    "Most recent battery percentage for each buoy.",
    ["buoy_id"],
)

battery_device_percent = Gauge(
    "tidewatch_battery_device_percent",
    "Most recent battery percentage for each redundant buoy device.",
    ["buoy_id", "device_id"],
)

battery_delta_percent = Gauge(
    "tidewatch_battery_delta_percent",
    "Absolute battery percentage difference between redundant devices.",
    ["buoy_id"],
)

redundant_device_missing = Gauge(
    "tidewatch_redundant_device_missing",
    "Whether a redundant buoy device is missing battery telemetry.",
    ["buoy_id", "device_id"],
)

buoy_movement_speed_mps = Gauge(
    "tidewatch_buoy_movement_speed_mps",
    "Experimental average movement speed calculated from recent buoy positions.",
    ["buoy_id"],
)

reading_quality_total = Counter(
    "tidewatch_reading_quality_total",
    "Total sensor readings accepted by quality, family and channel.",
    ["buoy_id", "sensor_family", "sensor_channel", "quality"],
)

sensor_last_reading_ingested_timestamp_seconds = Gauge(
    "tidewatch_sensor_last_reading_ingested_timestamp_seconds",
    "Unix timestamp when the latest reading was persisted and published by family and channel.",
    ["buoy_id", "sensor_family", "sensor_channel"],
)

sensor_staleness_threshold_seconds = Gauge(
    "tidewatch_sensor_staleness_threshold_seconds",
    "Configured maximum age for readings by sensor family; absent when no limit is configured.",
    ["sensor_family"],
)

sensor_freshness_monitoring_started_timestamp_seconds = Gauge(
    "tidewatch_sensor_freshness_monitoring_started_timestamp_seconds",
    "Unix timestamp when freshness monitoring began for a buoy sensor family and channel.",
    ["buoy_id", "sensor_family", "sensor_channel"],
)

telemetry_ingestion_jobs = Gauge(
    "tidewatch_telemetry_ingestion_jobs",
    "Current durable telemetry jobs by lifecycle status.",
    ["status"],
)

telemetry_ingestion_attempts = Gauge(
    "tidewatch_telemetry_ingestion_attempts",
    "Sum of processing attempts by durable telemetry job status.",
    ["status"],
)

telemetry_ingestion_retried_jobs = Gauge(
    "tidewatch_telemetry_ingestion_retried_jobs",
    "Number of telemetry jobs that have been attempted more than once.",
)

telemetry_ingestion_oldest_pending_seconds = Gauge(
    "tidewatch_telemetry_ingestion_oldest_pending_seconds",
    "Age in seconds of the oldest pending telemetry job.",
)

telemetry_ingestion_expired_leases = Gauge(
    "tidewatch_telemetry_ingestion_expired_leases",
    "Number of processing telemetry jobs whose worker lease has expired.",
)

telemetry_ingestion_metrics_collection_success = Gauge(
    "tidewatch_telemetry_ingestion_metrics_collection_success",
    "Whether queue metrics were successfully refreshed from PostgreSQL.",
)

maintenance_notification_jobs = Gauge(
    "tidewatch_maintenance_notification_jobs",
    "Current durable maintenance notification jobs by lifecycle status.",
    ["status"],
)

maintenance_notification_retried_jobs = Gauge(
    "tidewatch_maintenance_notification_retried_jobs",
    "Number of maintenance notification jobs that have been attempted more than once.",
)

maintenance_notification_oldest_pending_seconds = Gauge(
    "tidewatch_maintenance_notification_oldest_pending_seconds",
    "Age in seconds of the oldest pending maintenance notification job.",
)

maintenance_notification_expired_leases = Gauge(
    "tidewatch_maintenance_notification_expired_leases",
    "Number of processing maintenance notification jobs whose worker lease has expired.",
)

maintenance_notification_metrics_collection_success = Gauge(
    "tidewatch_maintenance_notification_metrics_collection_success",
    "Whether maintenance notification queue metrics were refreshed from PostgreSQL.",
)
