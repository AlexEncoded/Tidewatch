# ADR-0002: Requirements for estimating wave direction

[English](0002-directional-wave-estimation.md) | [Español](0002-directional-wave-estimation.es.md)

- Status: accepted
- Date: 2026-11-18

## Context

The current experimental analysis combines the vertical GNSS range and
vertical IMU acceleration to estimate wave height and period. Its response
does not include direction. Available positions store latitude, longitude,
and altitude, and the IMU stores acceleration and angular velocity; there is
no contract guaranteeing calibrated heading/azimuth, pitch/roll attitude,
sufficient sampling frequency, or synchronization precise enough for a
directional estimate.

NDBC/NOAA documentation describes directional measurements that use vertical
motion together with azimuth, pitch, and roll, and derive direction from
spectral relationships between buoy motion and its horizontal/vertical axes
([NDBC FAQ](https://www.ndbc.noaa.gov/faq/wave.shtml),
[analysis procedures](https://www.ndbc.noaa.gov/wavemeas.pdf)).

The current configuration is also not a valid source for validating this
capability: by default, the simulator sends one sample every 10 seconds for a
synthetic 30-second wave and generates horizontal coordinates with random
offsets up to 0.00002° (about 2.2 m north/south and 1.8 m east/west at the
simulated latitude). This variation does not represent horizontal buoy
displacement caused by waves.

The simulator now offers an opt-in mode (`--wave-direction-degrees`) that
generates propagation toward a known heading, synchronizes horizontal
velocity with elevation, and requires a maximum interval of 3 seconds. It
prepares and tests inputs for a future calculation; it does not add a
directional estimate to the API or count as scientific validation.

## Decision

Do not publish wave direction derived from the current signals. Keep the
result limited to height and period, identified as experimental. Before
enabling direction, define and implement one of these observable, synchronized
inputs:

- High-frequency GNSS with instantaneous east, north, and up velocity
  (preferably receiver Doppler output), with documented cadence and quality; or
- Heave and horizontal displacement/acceleration with pitch, roll, and heading
  referenced to a known coordinate frame.

The API and persistence now accept the three velocity components as optional
fields, and the directional simulator derives them from its synthetic
trajectory. This prepares the contract and allows data transport to be tested;
it does not demonstrate that real GNSS velocity has the resolution, frequency,
or quality required.

An offline prototype, `wave_direction_experiment.py`, was added based on
spectra of elevation and horizontal GNSS velocities (`eta/u/v`). It calculates
the mean first-moment direction at the frequency with maximum elevation
energy, using Welch's method without interpolating gaps. It does not
reconstruct the full directional spectrum, is not connected to the API, and
has only been tested with synthetic waves. Its concentration threshold is
heuristic and is not a validated quality criterion.

The estimate must specify orientation (coming from/toward and north
reference), gap and quality handling, and spectral method. A mean direction of
buoy motion alone is not sufficient to claim wave direction.

## Validation criteria

- Deterministic tests for orientation, synchronization, gaps, quality, and
  signals without sufficient directional energy.
- Synthetic cases to check the calculation and its limits; these do not count
  as physical validation.
- Directional simulation must generate synchronized series with sufficient
  temporal resolution and horizontal displacement derived from defined
  propagation, without reusing random position jitter as a signal.
- Field comparison with a reference directional buoy under representative
  conditions before labeling the result operational.
- API responses and metrics distinguish missing data from disagreement between
  sources without inventing an angle.

## Consequences

The API contract does not promise wave direction until these requirements are
met. The existing height and period estimate remains independent and continues
to be marked experimental.
