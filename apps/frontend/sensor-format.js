(function exposeSensorFormatting(root, factory) {
  const formatting = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = formatting;
  } else {
    root.TidewatchSensorFormatting = formatting;
  }
})(globalThis, function createSensorFormatting() {
  const SENSOR_MEASUREMENTS = [
    { family: "temperature", label: "Temperature", a: "latest_temperature_a", b: "latest_temperature_b", property: "temperature_celsius", digits: 1, unit: "°C" },
    { family: "pressure", label: "Pressure", a: "latest_pressure_a", b: "latest_pressure_b", property: "pressure_kpa", digits: 2, unit: "kPa" },
    { family: "salinity", label: "Salinity", a: "latest_salinity_a", b: "latest_salinity_b", property: "salinity_psu", digits: 2, unit: "PSU" },
    { family: "air_temperature", label: "Air temperature", a: "latest_air_temperature_a", b: "latest_air_temperature_b", property: "air_temperature_celsius", digits: 1, unit: "°C" },
    { family: "atmospheric_pressure", label: "Air pressure", a: "latest_atmospheric_pressure_a", b: "latest_atmospheric_pressure_b", property: "atmospheric_pressure_kpa", digits: 2, unit: "kPa" },
    { family: "humidity", label: "Humidity", a: "latest_humidity_a", b: "latest_humidity_b", property: "humidity_percent", digits: 1, unit: "%" },
    { family: "ambient_light", label: "Ambient light", a: "latest_ambient_light_a", b: "latest_ambient_light_b", property: "illuminance_lux", digits: 1, unit: "lux" },
    { family: "wind", label: "Wind speed", a: "latest_wind_a", b: "latest_wind_b", property: "wind_speed_mps", digits: 2, unit: "m/s" },
    { family: "wind", label: "Wind direction", a: "latest_wind_a", b: "latest_wind_b", property: "wind_direction_degrees", digits: 1, unit: "°" },
    { family: "marine_current", label: "Current speed", a: "latest_marine_current_a", b: "latest_marine_current_b", property: "current_speed_mps", digits: 2, unit: "m/s" },
    { family: "marine_current", label: "Current direction", a: "latest_marine_current_a", b: "latest_marine_current_b", property: "current_direction_degrees", digits: 1, unit: "°" },
    { family: "rainfall", label: "Rainfall", a: "latest_rainfall_a", b: "latest_rainfall_b", property: "rainfall_mm_h", digits: 2, unit: "mm/h" },
    { family: "imu", label: "IMU acceleration", a: "latest_imu_a", b: "latest_imu_b", kind: "imu" },
    { family: "dissolved_oxygen", label: "Dissolved oxygen", a: "latest_dissolved_oxygen_a", b: "latest_dissolved_oxygen_b", property: "dissolved_oxygen_mg_l", digits: 2, unit: "mg/L" },
    { family: "ph", label: "pH", a: "latest_ph_a", b: "latest_ph_b", property: "ph", digits: 2, unit: "pH" },
    { family: "turbidity", label: "Turbidity", a: "latest_turbidity_a", b: "latest_turbidity_b", property: "turbidity_ntu", digits: 2, unit: "NTU" },
    { family: "conductivity", label: "Conductivity", a: "latest_conductivity_a", b: "latest_conductivity_b", property: "conductivity_us_cm", digits: 1, unit: "µS/cm" },
    { family: "chlorophyll_a", label: "Chlorophyll-a", a: "latest_chlorophyll_a_a", b: "latest_chlorophyll_a_b", property: "chlorophyll_a_ug_l", digits: 2, unit: "µg/L" },
    { family: "acoustic_altimeter", label: "Acoustic depth", a: "latest_acoustic_altimeter_a", b: "latest_acoustic_altimeter_b", property: "depth_meters", digits: 2, unit: "m" },
    { family: "underwater_acoustic", label: "Underwater echo", a: "latest_underwater_acoustic_a", b: "latest_underwater_acoustic_b", property: "echo_intensity_db", digits: 1, unit: "dB" },
    { family: "battery", label: "Battery", a: "latest_battery_a", b: "latest_battery_b", property: "battery_percent", digits: 1, unit: "%" },
  ];

  function formatReading(reading, property, digits, unit) {
    const value = reading?.[property];
    if (typeof value !== "number" || !Number.isFinite(value)) {
      return "No reading";
    }
    return `${value.toFixed(digits)} ${unit}`;
  }

  function formatSensorMeasurement(reading, measurement) {
    if (measurement.kind === "imu") {
      const axes = [
        reading?.acceleration_x_mps2,
        reading?.acceleration_y_mps2,
        reading?.acceleration_z_mps2,
      ];
      if (!axes.every((value) => typeof value === "number" && Number.isFinite(value))) {
        return "No reading";
      }
      return axes.map((value) => `${value.toFixed(2)} m/s²`).join(" · ");
    }
    return formatReading(reading, measurement.property, measurement.digits, measurement.unit);
  }

  function formatReadingAge(reading, now = Date.now()) {
    const measuredAt = Date.parse(reading?.measured_at);
    if (!Number.isFinite(measuredAt)) return "time unknown";

    const ageSeconds = Math.floor((now - measuredAt) / 1000);
    if (ageSeconds < 0) return "clock ahead";
    if (ageSeconds < 5) return "just now";
    if (ageSeconds < 60) return `${ageSeconds}s ago`;
    if (ageSeconds < 3600) return `${Math.floor(ageSeconds / 60)}m ago`;
    if (ageSeconds < 86400) return `${Math.floor(ageSeconds / 3600)}h ago`;
    return `${Math.floor(ageSeconds / 86400)}d ago`;
  }

  function formatRedundantPair(readingA, readingB, formatter, now = Date.now()) {
    function formatChannel(channel, reading) {
      const quality = reading?.quality;
      const qualityLabel = quality == null
        ? ""
        : ` (${["good", "suspect", "invalid"].includes(quality) ? quality : "unknown"})`;
      const ageLabel = reading == null
        ? ""
        : ` · <span class="reading-age" data-measured-at="${escapeHtml(reading.measured_at ?? "")}">${formatReadingAge(reading, now)}</span>`;
      return `${channel}: ${formatter(reading)}${qualityLabel}${ageLabel}`;
    }

    return `${formatChannel("A", readingA)} · ${formatChannel("B", readingB)}`;
  }

  function updateReadingAgeLabels(elements, now = Date.now()) {
    elements.forEach((element) => {
      element.textContent = formatReadingAge(
        { measured_at: element.dataset.measuredAt },
        now,
      );
    });
  }

  function formatSensorIssues(health) {
    const details = [];
    if (health?.degraded_sensors?.length) {
      details.push(`degraded: ${health.degraded_sensors.join(", ")}`);
    }
    if (health?.missing_sensors?.length) {
      details.push(`missing channels: ${health.missing_sensors.join(", ")}`);
    }
    return details.join(" · ");
  }

  function formatChannelDecision(decision) {
    if (decision == null) return null;
    return ({
      average: "A/B averaged",
      fallback_a: "using A",
      fallback_b: "using B",
      invalid: "pair invalid",
    })[decision] ?? "unknown";
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>\'"]/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      "'": "&#39;",
      '"': "&quot;",
    })[character]);
  }

  return {
    escapeHtml,
    formatReading,
    formatReadingAge,
    formatRedundantPair,
    formatSensorMeasurement,
    formatSensorIssues,
    formatChannelDecision,
    SENSOR_MEASUREMENTS,
    updateReadingAgeLabels,
  };
});
