# Synthetic temperature datasets

[English](synthetic-temperature-datasets.md) | [Español](synthetic-temperature-datasets.es.md)

Generate a deterministic CSV for local prediction-pipeline experiments:

```bash
python scripts/generate_synthetic_temperature_dataset.py \
  --output datasets/generated/temperature.csv \
  --seed 42 \
  --buoys 3 \
  --samples 672 \
  --interval-seconds 900 \
  --start 2026-01-01T00:00:00Z
```

The output contains two correlated A/B readings per buoy and timestamp, a
smooth daily cycle, a small drift, measurement noise, and labelled temperature
spikes. Timestamps are split chronologically: the first 80% of each buoy's
series is `train`, and the remainder is `validation`, so future observations do
not leak into training.

Every row is marked `data_origin=synthetic` and carries a dataset version and
seed. Generated files under `datasets/generated/` are ignored by Git. These
values are for exercising data tooling only; they are not field measurements,
calibration evidence, or predictions used by Tidewatch.
