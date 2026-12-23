const grid = document.querySelector("#buoy-grid");
const errorMessage = document.querySelector("#error");
const refreshButton = document.querySelector("#refresh");
const {
  escapeHtml,
  formatReading,
  formatRedundantPair,
  updateReadingAgeLabels,
} = window.TidewatchSensorFormatting;
let fleetMap;
let buoyMarkers;
let buoyTracks;

function formatTemperature(reading) {
  return formatReading(reading, "temperature_celsius", 1, "°C");
}

function formatPressure(reading) {
  return formatReading(reading, "pressure_kpa", 2, "kPa");
}

function formatSalinity(reading) {
  return formatReading(reading, "salinity_psu", 2, "PSU");
}

function formatBattery(reading) {
  return formatReading(reading, "battery_percent", 1, "%");
}

function formatImu(reading) {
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

function formatBatteryHealth(health) {
  if (!health || health.status === "insufficient_data") {
    return '<span class="battery-health battery-health-unknown">Insufficient data</span>';
  }
  const delta = health.delta_percent.toFixed(1);
  const details = `A ${health.device_a_percent.toFixed(1)}% · B ${health.device_b_percent.toFixed(1)}% · Δ ${delta}%`;
  return `<span class="battery-health battery-health-${escapeHtml(health.status)}">${details}</span>`;
}

function formatBatteryAutonomy(analysis) {
  if (!analysis || analysis.estimated_hours_remaining == null) {
    return "Insufficient data";
  }
  return `${analysis.estimated_hours_remaining.toFixed(1)} h`;
}

function formatDeviceHealth(devices) {
  if (!devices?.length) {
    return '<span class="device-health device-health-unknown">No units registered</span>';
  }
  return devices.map((device) => {
    const state = device.is_stale ? "stale" : device.status;
    const age = device.age_seconds == null
      ? "no heartbeat"
      : `${Math.round(device.age_seconds)}s ago`;
    const safeState = escapeHtml(state);
    return `<span class="device-health device-health-${safeState}">${escapeHtml(device.sensor_channel)} · ${escapeHtml(device.device_id)} · ${safeState} · ${age}</span>`;
  }).join(" ");
}

function formatWave(analysis) {
  return analysis?.estimated_wave_height_m == null
    ? "Insufficient data"
    : `${analysis.estimated_wave_height_m.toFixed(2)} m`;
}

function formatMovement(analysis) {
  if (!analysis || analysis.average_speed_mps == null) return "Insufficient data";
  return `${analysis.average_speed_mps.toFixed(3)} m/s`;
}

function formatQuality(summary) {
  if (!summary || summary.total_readings === 0) {
    return '<span class="quality quality-unknown">No data</span>';
  }

  return `
    <span class="quality-summary">
      <span class="quality quality-good">${summary.good_readings} good</span>
      <span class="quality quality-suspect">${summary.suspect_readings} suspect</span>
      <span class="quality quality-invalid">${summary.invalid_readings} invalid</span>
    </span>`;
}

function renderMap(buoys, locationHistory) {
  if (typeof L === "undefined") return;

  const locatedBuoys = buoys.filter(
    ({ buoy }) => buoy.latitude != null && buoy.longitude != null,
  );

  if (!fleetMap) {
    fleetMap = L.map("fleet-map").setView([38.5, 1.5], 5);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 18,
    }).addTo(fleetMap);
    buoyMarkers = L.layerGroup().addTo(fleetMap);
    buoyTracks = L.layerGroup().addTo(fleetMap);
  }

  buoyMarkers.clearLayers();
  buoyTracks.clearLayers();
  locatedBuoys.forEach(({ buoy }) => {
    const marker = L.marker([buoy.latitude, buoy.longitude]);
    marker.bindPopup(
      `<strong>${escapeHtml(buoy.name)}</strong><br>Status: ${escapeHtml(buoy.status)}<br>${escapeHtml(buoy.id)}`,
    );
    marker.addTo(buoyMarkers);
    const history = locationHistory[buoy.id] ?? [];
    if (history.length > 1) {
      L.polyline(
        history.slice().reverse().map(({ latitude, longitude }) => [latitude, longitude]),
        { color: "#66d9ef", weight: 2, opacity: 0.75, dashArray: "6 8" },
      ).addTo(buoyTracks);
    }
  });

  if (locatedBuoys.length) {
    fleetMap.fitBounds(
      locatedBuoys.map(({ buoy }) => [buoy.latitude, buoy.longitude]),
      { padding: [24, 24], maxZoom: 9 },
    );
  }
}

function formatDate(value) {
  return value ? new Date(value).toLocaleString() : "Never";
}

function renderBuoys(
  buoys,
  analyses,
  sensorHealth,
  qualitySummaries,
  movements,
  batteryHealth,
  batteryAnalyses,
  deviceHealth,
  locationHistory,
) {
  document.querySelector("#total-buoys").textContent = buoys.length;
  document.querySelector("#active-buoys").textContent = buoys.filter(
    ({ buoy }) => buoy.status === "active",
  ).length;
  document.querySelector("#last-refresh").textContent = new Date().toLocaleTimeString();
  renderMap(buoys, locationHistory);

  if (!buoys.length) {
    grid.innerHTML = '<p class="empty">No buoys registered yet.</p>';
    return;
  }

  grid.innerHTML = buoys
    .map(({
      buoy,
      latest_temperature,
      latest_temperature_a,
      latest_temperature_b,
      latest_pressure_a,
      latest_pressure_b,
      latest_salinity_a,
      latest_salinity_b,
      latest_battery_a,
      latest_battery_b,
      latest_dissolved_oxygen_a,
      latest_dissolved_oxygen_b,
      latest_imu_a,
      latest_imu_b,
      latest_ambient_light_a,
      latest_ambient_light_b,
      latest_ph_a,
      latest_ph_b,
      latest_turbidity_a,
      latest_turbidity_b,
      latest_conductivity_a,
      latest_conductivity_b,
      latest_chlorophyll_a_a,
      latest_chlorophyll_a_b,
      latest_wind_a,
      latest_wind_b,
      latest_marine_current_a,
      latest_marine_current_b,
      latest_rainfall_a,
      latest_rainfall_b,
      latest_humidity_a,
      latest_humidity_b,
      latest_air_temperature_a,
      latest_air_temperature_b,
      latest_atmospheric_pressure_a,
      latest_atmospheric_pressure_b,
      latest_acoustic_altimeter_a,
      latest_acoustic_altimeter_b,
      latest_underwater_acoustic_a,
      latest_underwater_acoustic_b,
    }, index) => {
      const status = escapeHtml(buoy.status.toLowerCase());
      const analysis = analyses[index];
      const health = sensorHealth[index];
      const quality = qualitySummaries[index];
      const movement = movements[index];
      const batteryStatus = batteryHealth[index];
      const batteryAnalysis = batteryAnalyses[index];
      const devices = deviceHealth[index];
      const seaState = escapeHtml(analysis?.sea_state ?? "unknown");
      const sensorStatus = escapeHtml(health?.status ?? "unknown");
      const movementSpeed = movement?.average_speed_mps;
      const movementStatus = movementSpeed == null
        ? "unknown"
        : movementSpeed > 1 ? "drifting" : "stable";
      const degradedSensors = health?.degraded_sensors?.length
        ? ` (${health.degraded_sensors.map(escapeHtml).join(", ")})`
        : "";
      return `
        <article class="card">
          <div class="card-top">
            <span class="status status-${status}">${status}</span>
            <span class="buoy-id">${escapeHtml(buoy.id)}</span>
          </div>
          <h3>${escapeHtml(buoy.name)}</h3>
          <p class="sensor-health sensor-health-${sensorStatus}">Sensors A/B: ${sensorStatus}${degradedSensors}</p>
          <p class="temperature">${formatTemperature(latest_temperature)}</p>
          <dl>
            <div><dt>Temperature A/B</dt><dd>${formatRedundantPair(latest_temperature_a, latest_temperature_b, formatTemperature)}</dd></div>
            <div><dt>Pressure</dt><dd>${formatRedundantPair(latest_pressure_a, latest_pressure_b, formatPressure)}</dd></div>
            <div><dt>Salinity</dt><dd>${formatRedundantPair(latest_salinity_a, latest_salinity_b, formatSalinity)}</dd></div>
            <div><dt>Air temperature</dt><dd>${formatRedundantPair(latest_air_temperature_a, latest_air_temperature_b, (reading) => formatReading(reading, "air_temperature_celsius", 1, "°C"))}</dd></div>
            <div><dt>Air pressure</dt><dd>${formatRedundantPair(latest_atmospheric_pressure_a, latest_atmospheric_pressure_b, (reading) => formatReading(reading, "atmospheric_pressure_kpa", 2, "kPa"))}</dd></div>
            <div><dt>Humidity</dt><dd>${formatRedundantPair(latest_humidity_a, latest_humidity_b, (reading) => formatReading(reading, "humidity_percent", 1, "%"))}</dd></div>
            <div><dt>Ambient light</dt><dd>${formatRedundantPair(latest_ambient_light_a, latest_ambient_light_b, (reading) => formatReading(reading, "illuminance_lux", 1, "lux"))}</dd></div>
            <div><dt>Wind speed</dt><dd>${formatRedundantPair(latest_wind_a, latest_wind_b, (reading) => formatReading(reading, "wind_speed_mps", 2, "m/s"))}</dd></div>
            <div><dt>Wind direction</dt><dd>${formatRedundantPair(latest_wind_a, latest_wind_b, (reading) => formatReading(reading, "wind_direction_degrees", 1, "°"))}</dd></div>
            <div><dt>Current speed</dt><dd>${formatRedundantPair(latest_marine_current_a, latest_marine_current_b, (reading) => formatReading(reading, "current_speed_mps", 2, "m/s"))}</dd></div>
            <div><dt>Current direction</dt><dd>${formatRedundantPair(latest_marine_current_a, latest_marine_current_b, (reading) => formatReading(reading, "current_direction_degrees", 1, "°"))}</dd></div>
            <div><dt>Rainfall</dt><dd>${formatRedundantPair(latest_rainfall_a, latest_rainfall_b, (reading) => formatReading(reading, "rainfall_mm_h", 2, "mm/h"))}</dd></div>
            <div><dt>IMU acceleration</dt><dd>${formatRedundantPair(latest_imu_a, latest_imu_b, formatImu)}</dd></div>
            <div><dt>Dissolved oxygen</dt><dd>${formatRedundantPair(latest_dissolved_oxygen_a, latest_dissolved_oxygen_b, (reading) => formatReading(reading, "dissolved_oxygen_mg_l", 2, "mg/L"))}</dd></div>
            <div><dt>pH</dt><dd>${formatRedundantPair(latest_ph_a, latest_ph_b, (reading) => formatReading(reading, "ph", 2, "pH"))}</dd></div>
            <div><dt>Turbidity</dt><dd>${formatRedundantPair(latest_turbidity_a, latest_turbidity_b, (reading) => formatReading(reading, "turbidity_ntu", 2, "NTU"))}</dd></div>
            <div><dt>Conductivity</dt><dd>${formatRedundantPair(latest_conductivity_a, latest_conductivity_b, (reading) => formatReading(reading, "conductivity_us_cm", 1, "µS/cm"))}</dd></div>
            <div><dt>Chlorophyll-a</dt><dd>${formatRedundantPair(latest_chlorophyll_a_a, latest_chlorophyll_a_b, (reading) => formatReading(reading, "chlorophyll_a_ug_l", 2, "µg/L"))}</dd></div>
            <div><dt>Acoustic depth</dt><dd>${formatRedundantPair(latest_acoustic_altimeter_a, latest_acoustic_altimeter_b, (reading) => formatReading(reading, "depth_meters", 2, "m"))}</dd></div>
            <div><dt>Underwater echo</dt><dd>${formatRedundantPair(latest_underwater_acoustic_a, latest_underwater_acoustic_b, (reading) => formatReading(reading, "echo_intensity_db", 1, "dB"))}</dd></div>
            <div><dt>Battery</dt><dd>${formatRedundantPair(latest_battery_a, latest_battery_b, formatBattery)}</dd></div>
            <div><dt>Battery A/B</dt><dd>${formatBatteryHealth(batteryStatus)}</dd></div>
            <div><dt>Autonomy A/B</dt><dd>${formatBatteryAutonomy(batteryAnalysis.A)} / ${formatBatteryAutonomy(batteryAnalysis.B)}</dd></div>
            <div><dt>Physical units</dt><dd class="device-health-list">${formatDeviceHealth(devices)}</dd></div>
            <div><dt>Wave estimate</dt><dd>${formatWave(analysis)}</dd></div>
            <div><dt>Sea state</dt><dd><span class="sea-state sea-state-${seaState}">${seaState}</span></dd></div>
            <div><dt>Movement</dt><dd><span class="movement movement-${movementStatus}">${formatMovement(movement)}</span></dd></div>
            <div><dt>Distance tracked</dt><dd>${movement?.distance_travelled_m == null ? "Insufficient data" : `${movement.distance_travelled_m.toFixed(0)} m`}</dd></div>
            <div><dt>Data quality</dt><dd>${formatQuality(quality)}</dd></div>
            <div><dt>Last reading</dt><dd>${formatDate(buoy.last_seen_at)}</dd></div>
            <div><dt>Coordinates</dt><dd>${buoy.latitude ?? "—"}, ${buoy.longitude ?? "—"}</dd></div>
          </dl>
        </article>`;
    })
    .join("");
}

function renderMaintenanceIssues(issues) {
  const panel = document.querySelector("#maintenance-panel");
  const list = document.querySelector("#maintenance-list");
  panel.hidden = !issues.length;
  list.innerHTML = issues
    .map(
      (issue) => `
        <article class="maintenance-item">
          <div>
            <strong>${escapeHtml(issue.buoy_name)}</strong>
            <span class="buoy-id">${escapeHtml(issue.buoy_id)}</span>
          </div>
          <span class="severity severity-${escapeHtml(issue.severity)}">${escapeHtml(issue.severity)}</span>
          <p>${escapeHtml(issue.message)}</p>
        </article>`,
    )
    .join("");
}

async function loadBuoys() {
  errorMessage.hidden = true;
  try {
    const response = await fetch("/api/v1/buoys");
    if (!response.ok) throw new Error(`API returned ${response.status}`);
    const buoys = await response.json();
    const maintenanceResponse = await fetch("/api/v1/maintenance/issues");
    const maintenanceIssues = maintenanceResponse.ok
      ? await maintenanceResponse.json()
      : [];
    document.querySelector("#maintenance-issues").textContent = maintenanceIssues.length;
    renderMaintenanceIssues(maintenanceIssues);
    const analyses = await Promise.all(
      buoys.map(async ({ buoy }) => {
        const analysisResponse = await fetch(
          `/api/v1/buoys/${buoy.id}/pressure-analysis`,
        );
        return analysisResponse.ok ? analysisResponse.json() : null;
      }),
    );
    const sensorHealth = await Promise.all(
      buoys.map(async ({ buoy }) => {
        const healthResponse = await fetch(
          `/api/v1/buoys/${buoy.id}/sensor-health`,
        );
        return healthResponse.ok ? healthResponse.json() : null;
      }),
    );
    const qualitySummaries = await Promise.all(
      buoys.map(async ({ buoy }) => {
        const qualityResponse = await fetch(
          `/api/v1/buoys/${buoy.id}/quality-summary`,
        );
        return qualityResponse.ok ? qualityResponse.json() : null;
      }),
    );
    const movements = await Promise.all(
      buoys.map(async ({ buoy }) => {
        const movementResponse = await fetch(
          `/api/v1/buoys/${buoy.id}/movement-analysis`,
        );
        return movementResponse.ok ? movementResponse.json() : null;
      }),
    );
    const locationHistoryEntries = await Promise.all(
      buoys.map(async ({ buoy }) => {
        const locationsResponse = await fetch(
          `/api/v1/buoys/${buoy.id}/locations?limit=50`,
        );
        return [
          buoy.id,
          locationsResponse.ok ? await locationsResponse.json() : [],
        ];
      }),
    );
    const batteryHealth = await Promise.all(
      buoys.map(async ({ buoy }) => {
        const healthResponse = await fetch(
          `/api/v1/buoys/${buoy.id}/battery-health`,
        );
        return healthResponse.ok ? healthResponse.json() : null;
      }),
    );
    const batteryAnalyses = await Promise.all(
      buoys.map(async ({ buoy }) => {
        const [analysisA, analysisB] = await Promise.all(
          ["A", "B"].map(async (deviceId) => {
            const analysisResponse = await fetch(
              `/api/v1/buoys/${buoy.id}/battery-analysis?device_id=${deviceId}`,
            );
            return analysisResponse.ok ? analysisResponse.json() : null;
          }),
        );
        return { A: analysisA, B: analysisB };
      }),
    );
    const deviceHealth = await Promise.all(
      buoys.map(async ({ buoy }) => {
        const healthResponse = await fetch(
          `/api/v1/buoys/${buoy.id}/devices/health`,
        );
        return healthResponse.ok ? healthResponse.json() : [];
      }),
    );
    renderBuoys(
      buoys,
      analyses,
      sensorHealth,
      qualitySummaries,
      movements,
      batteryHealth,
      batteryAnalyses,
      deviceHealth,
      Object.fromEntries(locationHistoryEntries),
    );
  } catch (error) {
    errorMessage.textContent = `Unable to load fleet data: ${error.message}`;
    errorMessage.hidden = false;
  }
}

refreshButton.addEventListener("click", loadBuoys);
loadBuoys();
setInterval(loadBuoys, 15000);
setInterval(() => {
  updateReadingAgeLabels(document.querySelectorAll(".reading-age"));
}, 1000);
