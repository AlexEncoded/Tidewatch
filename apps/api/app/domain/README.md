# Domain layer

[English](README.md) | [Español](README.es.md)

The domain package contains Tidewatch business rules that do not require a
database, HTTP framework, metrics client, or persistence entity. Its services
operate on simple values or small domain inputs and return immutable estimates
or decisions.
Business contexts are independent of one another; cross-context primitives and
contracts belong in `shared/`. An architecture test checks this boundary.

Current rules include:

- redundant sensor channel decisions and completeness;
- fleet summaries and persisted health decisions prefer the channel with better
  reading quality and retain A as the tie-breaker;
- missing-channel evaluation handles omitted A/B keys and rejects unknown
  physical channels;
- sensor health delta calculations, thresholds, and aggregate status. The
  `SENSOR_DEGRADATION_THRESHOLDS` map is the explicit margin contract for each
  domain delta; deltas must be finite, non-negative, and use a registered
  sensor name;
- device heartbeat freshness and operational health summaries;
- physical-device ownership and telemetry-channel consistency;
- redundant battery health with finite, non-negative thresholds and bounded
  battery percentages; health snapshots are immutable and validate the status,
  delta, and lower-charge device together;
- battery percentage bounds and finite-value validation are owned by `battery.py`;
- battery telemetry snapshots validate the A/B owner channel, optional physical
  device identity, and battery percentage in the battery domain module;
- GNSS position snapshots own coordinate and fix metadata validation in the
  fleet location domain module;
- IMU samples validate acceleration and angular velocity in their dedicated
  domain module while sharing channel and quality invariants;
- ambient-light samples enforce the lux range in their dedicated sensor module;
- wind samples enforce speed and direction bounds in their dedicated sensor module;
- marine-current samples enforce speed and direction bounds in their dedicated sensor module;
- salinity samples enforce PSU bounds in their dedicated sensor module;
- turbidity samples enforce NTU bounds in their dedicated sensor module;
- dissolved-oxygen samples enforce mg/L bounds in their dedicated sensor module;
- pH samples enforce the domain range in their dedicated sensor module;
- conductivity samples enforce µS/cm bounds in their dedicated sensor module;
- chlorophyll-a samples enforce µg/L bounds in their dedicated sensor module;
- rainfall samples enforce mm/h bounds in their dedicated sensor module;
- humidity samples enforce percentage bounds in their dedicated sensor module;
- air-temperature samples enforce Celsius bounds in their dedicated sensor module;
- atmospheric-pressure samples enforce kPa bounds in their dedicated sensor module;
- acoustic-altimeter samples enforce depth bounds in their dedicated sensor module;
- underwater-acoustic samples enforce echo-intensity bounds in their dedicated sensor module;
- shared A/B channel, quality, device ID, sensor ID and firmware invariants live in `sensor_telemetry.py`;
- historical battery discharge estimation orders samples by measurement time
  and rejects percentages outside the physical range;
- usable telemetry selection and reading quality classification live together in `reading_quality.py`;
- pure retry backoff timing and bounds in `shared/retry.py`; telemetry keeps a
  compatibility alias in `telemetry/job_retry.py`;
- maintenance issue classification from buoy, sensor and device snapshots;
- buoy silence and drift classification with finite, positive thresholds and
  physically valid speed inputs;
- scalar, vector, and circular direction differences;
- movement, pressure, temperature, battery, and wave estimates; temperature
  analyses exclude invalid-quality readings and enforce the physical range;
- an offline GNSS eta/u/v directional-wave prototype that evaluates the mean
  direction at peak elevation frequency without being wired to an API route;
- temperature-anomaly classification builds alert snapshots only from complete
  anomalous results;
- GNSS/IMU synchronization filters quality and restricts fused estimates to
  the shared timestamp window, then the domain service assembles the final wave
  snapshot.

Adapters in the application layer map these results to API response models.
Domain code should remain deterministic and independently testable.


Cross-context primitives are grouped under `shared/`: analysis confidence and
sea-state types, scalar/vector/circular differences, and shared time rules.
