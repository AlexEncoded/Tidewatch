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

  function formatRedundantPair(readingA, readingB, formatter) {
    function formatChannel(channel, reading) {
      const quality = reading?.quality;
      const qualityLabel = quality == null
        ? ""
        : ` (${["good", "suspect", "invalid"].includes(quality) ? quality : "unknown"})`;
      return `${channel}: ${formatter(reading)}${qualityLabel}`;
    }

    return `${formatChannel("A", readingA)} · ${formatChannel("B", readingB)}`;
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

  return { escapeHtml, formatReading, formatRedundantPair };
});
