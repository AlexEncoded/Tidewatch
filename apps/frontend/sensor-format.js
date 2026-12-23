(function exposeSensorFormatting(root, factory) {
  const formatting = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = formatting;
  } else {
    root.TidewatchSensorFormatting = formatting;
  }
})(globalThis, function createSensorFormatting() {
  function formatReading(reading, property, digits, unit) {
    const value = reading?.[property];
    if (typeof value !== "number" || !Number.isFinite(value)) {
      return "No reading";
    }
    return `${value.toFixed(digits)} ${unit}`;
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
    updateReadingAgeLabels,
  };
});
