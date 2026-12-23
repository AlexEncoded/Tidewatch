const test = require("node:test");
const assert = require("node:assert/strict");

const {
  escapeHtml,
  formatReading,
  formatReadingAge,
  formatRedundantPair,
  updateReadingAgeLabels,
  formatSensorMeasurement,
  SENSOR_MEASUREMENTS,
  formatSensorIssues,
  formatChannelDecision,
} = require("../sensor-format.js");

test("formats a sensor value with its precision and unit", () => {
  assert.equal(
    formatReading({ dissolved_oxygen_mg_l: 8.126 }, "dissolved_oxygen_mg_l", 2, "mg/L"),
    "8.13 mg/L",
  );
});

test("preserves valid zero values", () => {
  assert.equal(formatReading({ ph: 0 }, "ph", 1, "pH"), "0.0 pH");
});

test("formats wind and current directions in degrees", () => {
  assert.equal(formatReading({ direction: 128.56 }, "direction", 1, "°"), "128.6 °");
});

test("dashboard measurement catalog covers every sensor family and battery", () => {
  const expectedFamilies = new Set([
    "imu", "wind", "ambient_light", "temperature", "pressure", "salinity",
    "marine_current", "turbidity", "dissolved_oxygen", "ph", "conductivity",
    "chlorophyll_a", "rainfall", "humidity", "air_temperature",
    "atmospheric_pressure", "acoustic_altimeter", "underwater_acoustic", "battery",
  ]);
  const configuredFamilies = new Set(SENSOR_MEASUREMENTS.map(({ family }) => family));
  assert.deepEqual(configuredFamilies, expectedFamilies);
  assert.ok(SENSOR_MEASUREMENTS.every(({ label, a, b }) => label && a && b));
  assert.equal(new Set(SENSOR_MEASUREMENTS.map(({ a, b, property, kind }) => `${a}|${b}|${property ?? kind}`)).size, SENSOR_MEASUREMENTS.length);
});

test("formats vector measurements from the catalogued IMU family", () => {
  const imu = SENSOR_MEASUREMENTS.find(({ family }) => family === "imu");
  assert.equal(
    formatSensorMeasurement({ acceleration_x_mps2: 1, acceleration_y_mps2: -2, acceleration_z_mps2: 9.81 }, imu),
    "1.00 m/s² · -2.00 m/s² · 9.81 m/s²",
  );
  assert.equal(formatSensorMeasurement({ acceleration_x_mps2: Infinity }, imu), "No reading");
});

test("explains degraded sensors and missing redundant channels", () => {
  assert.equal(
    formatSensorIssues({
      degraded_sensors: ["temperature"],
      missing_sensors: ["wind:B", "ph:A"],
    }),
    "degraded: temperature · missing channels: wind:B, ph:A",
  );
  assert.equal(formatSensorIssues({ degraded_sensors: [], missing_sensors: [] }), "");
  assert.equal(formatSensorIssues(null), "");
});

test("formats every redundant-channel decision and skips absent decisions", () => {
  assert.equal(formatChannelDecision("average"), "A/B averaged");
  assert.equal(formatChannelDecision("fallback_a"), "using A");
  assert.equal(formatChannelDecision("fallback_b"), "using B");
  assert.equal(formatChannelDecision("invalid"), "pair invalid");
  assert.equal(formatChannelDecision("unexpected"), "unknown");
  assert.equal(formatChannelDecision(null), null);
});

test("shows a stable placeholder for missing sensor data", () => {
  assert.equal(formatReading(null, "turbidity_ntu", 1, "NTU"), "No reading");
  assert.equal(formatReading({}, "turbidity_ntu", 1, "NTU"), "No reading");
});

test("formats both redundant channels independently", () => {
  assert.equal(
    formatRedundantPair(
      { ph: 7.126, quality: "good", measured_at: "2026-12-23T11:59:50Z" },
      { ph: 8.2, quality: "invalid", measured_at: "2026-12-23T11:57:00Z" },
      (reading) => formatReading(reading, "ph", 2, "pH"),
      Date.parse("2026-12-23T12:00:00Z"),
    ),
    'A: 7.13 pH (good) · <span class="reading-age" data-measured-at="2026-12-23T11:59:50Z">10s ago</span> · B: 8.20 pH (invalid) · <span class="reading-age" data-measured-at="2026-12-23T11:57:00Z">3m ago</span>',
  );
});

test("keeps missing channel quality empty and normalizes unknown labels", () => {
  assert.equal(
    formatRedundantPair(
      null,
      { ph: 7.4, quality: "unexpected", measured_at: "2026-12-23T12:00:00Z" },
      (reading) => formatReading(reading, "ph", 1, "pH"),
      Date.parse("2026-12-23T12:00:00Z"),
    ),
    'A: No reading · B: 7.4 pH (unknown) · <span class="reading-age" data-measured-at="2026-12-23T12:00:00Z">just now</span>',
  );
});

test("formats per-channel age across seconds, minutes, hours, and days", () => {
  const now = Date.parse("2026-12-23T12:00:00Z");
  assert.equal(formatReadingAge({ measured_at: "2026-12-23T11:59:50Z" }, now), "10s ago");
  assert.equal(formatReadingAge({ measured_at: "2026-12-23T11:57:00Z" }, now), "3m ago");
  assert.equal(formatReadingAge({ measured_at: "2026-12-23T09:00:00Z" }, now), "3h ago");
  assert.equal(formatReadingAge({ measured_at: "2026-12-20T12:00:00Z" }, now), "3d ago");
  assert.equal(formatReadingAge({ measured_at: "2026-12-23T12:00:00Z" }, now), "just now");
});

test("handles missing, invalid, and future reading timestamps", () => {
  const now = Date.parse("2026-12-23T12:00:00Z");
  assert.equal(formatReadingAge(null, now), "time unknown");
  assert.equal(formatReadingAge({ measured_at: "not-a-date" }, now), "time unknown");
  assert.equal(formatReadingAge({ measured_at: "2026-12-23T12:00:01Z" }, now), "clock ahead");
});

test("refreshes displayed ages without changing reading timestamps", () => {
  const elements = [
    { dataset: { measuredAt: "2026-12-23T11:59:50Z" }, textContent: "just now" },
    { dataset: { measuredAt: "invalid" }, textContent: "old label" },
  ];
  updateReadingAgeLabels(elements, Date.parse("2026-12-23T12:00:00Z"));
  assert.deepEqual(elements.map(({ textContent }) => textContent), ["10s ago", "time unknown"]);
  assert.equal(elements[0].dataset.measuredAt, "2026-12-23T11:59:50Z");
});

test("does not render non-finite telemetry values", () => {
  assert.equal(formatReading({ depth_meters: Infinity }, "depth_meters", 2, "m"), "No reading");
});

test("escapes markup and quotes in buoy-controlled text", () => {
  assert.equal(
    escapeHtml(`<img src=x onerror='alert("x")'>&`),
    "&lt;img src=x onerror=&#39;alert(&quot;x&quot;)&#39;&gt;&amp;",
  );
});
