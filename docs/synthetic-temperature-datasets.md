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

Generation streams rows directly to a temporary CSV and atomically replaces the
destination when complete, so memory use does not grow with the number of
samples and an invalid configuration does not destroy an earlier dataset.

## Run the complete local experiment

Generate the CSV, stream it into forecast windows, fit the CPU model, and write
the metrics report with one command:

```bash
python scripts/run_synthetic_temperature_experiment.py \
  --output-dir datasets/generated/temperature-experiment \
  --seed 42 \
  --buoys 3 \
  --samples 672 \
  --interval-seconds 900 \
  --window-size 24 \
  --horizon 1
```

The directory contains the synthetic CSV, JSON Lines windows, evaluation JSON,
and `temperature-manifest.json`. Repeating the command with the same options
reproduces all four files.
The report records the source CSV SHA-256 as well as the window artifact hash;
the end-to-end experiment ID includes both artifacts and the fitted model. The
source hash is computed in bounded chunks and checked around window generation
to detect concurrent changes. The pipeline stages all four outputs in a
temporary directory and publishes them only after generation and evaluation
succeed. The staged manifest is verified before publication. If validation or
publishing any file fails, the previous artifact set is restored.
The report also stores the full generation and window configuration, with the
start time normalized to UTC; the experiment ID includes these parameters.
The manifest lists the dataset, windows, report, and model fingerprint with
their formats and SHA-256 hashes, so copied artifacts can be checked against
one reproducible experiment ID.

Verify a copied experiment before using it:

```bash
python scripts/verify_synthetic_temperature_manifest.py \
  --manifest datasets/generated/temperature-experiment/temperature-manifest.json
```

The verifier checks each file hash, recalculates the experiment ID from the
dataset, configuration, windows, and model, confirms the model fingerprint, and
checks that the configured cadence, window size, and horizon match the window
artifact, and rejects manifests or artifact paths that resolve outside the
manifest directory.

List all verified experiments beneath a local archive:

```bash
python scripts/catalog_synthetic_temperature_experiments.py \
  --root datasets/generated
```

The catalog emits stable JSON entries with manifest paths and experiment IDs,
the full experiment configuration, and formats, schema versions, and SHA-256
hashes for the dataset, windows, evaluation report, and model. Catalog schema
version 3 identifies this layout. An invalid manifest stops catalog generation
with its relative path in the error. Save a reusable snapshot with `--output`;
it is written through a
temporary file and atomically replaces the target after serialization completes:

```bash
python scripts/catalog_synthetic_temperature_experiments.py \
  --root datasets/generated \
  --output datasets/generated/temperature-catalog.json
```

Check later that the snapshot still matches the verified experiment bundles:

```bash
python scripts/catalog_synthetic_temperature_experiments.py \
  --root datasets/generated \
  --verify-output datasets/generated/temperature-catalog.json
```

Register verified experiment bundles in a local SQLite index:

```bash
python scripts/register_synthetic_temperature_experiments.py \
  --root datasets/generated \
  --database datasets/generated/temperature-registry.sqlite
```

The registry stores experiment IDs, configuration, manifest fingerprints, and
the format, version, path, and SHA-256 of each dataset, window, report, and
model artifact. Registering the same bundle again is a no-op. A manifest that
reuses an existing experiment ID with different content is rejected, and the
whole registration run rolls back if any bundle conflicts. Keep this SQLite
file in the ignored `datasets/generated/` directory; it is a local index, not
the future shared registry service.

Read the registered snapshot as stable JSON without scanning the experiment
archive again:

```bash
python scripts/register_synthetic_temperature_experiments.py \
  --list \
  --database datasets/generated/temperature-registry.sqlite
```

Verify every registered manifest and artifact against the local archive and
the hashes stored in SQLite:

```bash
python scripts/register_synthetic_temperature_experiments.py \
  --root datasets/generated \
  --verify \
  --database datasets/generated/temperature-registry.sqlite
```

Verification fails if a registered file is missing, changed, or no longer
matches its experiment ID or registry metadata. It also compares the archive
and registry experiment ID sets, so an unregistered experiment or stale registry
entry makes verification fail.

Evaluation reports carry `experiment_report_schema_version` so downstream
tools can distinguish report-format changes from model and window versions.

## Build forecast windows

Create sliding windows without crossing buoy or sensor-channel boundaries:

```bash
python scripts/build_synthetic_temperature_windows.py \
  --input datasets/generated/temperature.csv \
  --output datasets/generated/temperature-windows.jsonl \
  --window-size 24 \
  --horizon 1
```

The split is assigned from each target row. Validation windows may use earlier
training observations as history, but every input timestamp precedes its target.
The CSV is consumed as a stream with bounded per-buoy/channel history, so the
builder does not need to hold the full dataset in memory. Timestamps must arrive
in increasing order within each series. The JSON Lines output remains explicitly
marked synthetic and replaces an existing output only after successful
completion. Dataset version 2 records `sampling_interval_seconds`; a missing or
irregular sample resets that series' history so no window crosses the gap.
Window schema version 2 carries the interval alongside window size and horizon,
which are measured in samples.
The window builder reports rows, series, cadence gaps, and windows emitted; the
end-to-end evaluation report preserves those counts under `window_generation`.

## Fit and evaluate a simple CPU model

The evaluator fits a one-lag ordinary least-squares model using only train
targets. It compares that model with persistence (the last input value) and the
input-window mean, reporting MAE and RMSE separately for train and validation:

```bash
python scripts/evaluate_synthetic_temperature_baselines.py \
  --input datasets/generated/temperature-windows.jsonl \
  --output datasets/generated/temperature-baselines.json
```

This is a small synthetic-data experiment, not an operational forecast. The
report records the model coefficients and training sample count, plus the
synthetic dataset version and seed.

Report schema version 2 includes `model_artifact.sha256`, a fingerprint of the
canonical JSON model definition and fitted coefficients. Both standalone and
end-to-end evaluation reports identify the model independently from the dataset
while remaining reproducible for identical training output.

Each window row includes a schema version, window size, and forecast horizon.
The evaluation report hashes the exact JSON Lines artifact and derives a stable
experiment ID from that hash and the fitted model definition. Re-running the
same artifact produces the same report; this provides local experiment
traceability, not a model registry.

Metrics are also grouped by each target's synthetic anomaly label, separately
for train and validation. This helps expose how injected spikes affect error;
the label is used for reporting only, never as a model input.
The report includes a validation-only summary naming the lowest-MAE and
lowest-RMSE predictor, plus the linear model's MAE skill relative to persistence
(1 means zero error; a negative value means worse MAE than persistence). Ties
follow the fixed predictor order, and skill is omitted when persistence has zero
MAE. This summary does not use training metrics to select the validation winner.

Evaluation reads the JSON Lines file twice with online fit statistics and
constant-size metric accumulators instead of loading all windows into memory. It
checks the artifact hash before and after both passes and rejects a file that
changes during evaluation. It also checks that input timestamps span exactly
`window_size - 1` sample intervals and that the forecast timestamp is exactly
`horizon` intervals after the last input, rejecting malformed or leaking windows.
