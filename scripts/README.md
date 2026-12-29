# Azure scripts

[English](README.md) | [Español](README.es.md)

Helper scripts for authentication, bootstrapping, validation, and operations.

Scripts should be idempotent and always verify the subscription and
environment before changing resources.

Expected context example:

```bash
az account show
az aks get-credentials --resource-group <RESOURCE_GROUP> --name <AKS_NAME>
```

## Telemetry simulator

With the local API running, the simulator creates a test buoy and sends A/B
temperature, pressure, salinity, and battery readings every 10 seconds:

```bash
python scripts/telemetry_simulator.py
```

To send a single batch or reuse an existing buoy:

```bash
python scripts/telemetry_simulator.py --once
python scripts/telemetry_simulator.py --buoy-id TW-XXXXXXXX --interval 5
python scripts/telemetry_simulator.py --buoy-id TW-XXXXXXXX --device-b-clock-offset-seconds 125
python scripts/telemetry_simulator.py --buoy-id TW-XXXXXXXX --once --offline-device B
```

The simulator keeps each batch internally synchronized and applies a 1.5
second clock offset to unit B by default. Use the option to explore larger
offsets and validate clock metrics and alerts without real hardware. Use
`--offline-device A` or `--offline-device B` to simulate a failed unit and
check that its redundant counterpart keeps reporting.

## Recent temperature windows from the API

With the API running and a buoy already sending temperature telemetry, stream
recent A/B windows into JSON Lines:

```bash
python scripts/stream_recent_temperature_windows.py \
  --buoy-id TW-XXXXXXXX \
  --output datasets/generated/recent-temperature-windows.jsonl \
  --window-size 24 \
  --sampling-interval-seconds 10 \
  --poll-interval-seconds 5
```

Use `--once` to poll once and exit. The script orders overlapping API results,
keeps bounded history per channel, and resumes without rewriting forecast
timestamps already present in the output file. Repeat `--buoy-id` to stream
several buoys into the same output; each buoy/channel has separate history, and
IDs must be unique. It requests up to the API's 500
most recent readings per channel to catch up after a delayed poll. A cadence
gap or a `suspect` or `invalid` reading resets that channel's history. Output
windows have `data_origin=api`; they are not accepted by the synthetic training
pipeline. On startup, an incomplete trailing JSONL record is discarded;
malformed complete records stop the process. If more than 500 readings arrive
between polls, older readings are no longer available from this endpoint. The
API may be receiving simulated readings, so this output is not evidence of
field calibration. Transient network failures and HTTP `408`, `429`, or `5xx`
responses retry up to three times. The script honors a valid `Retry-After`
header up to 30 seconds, and otherwise uses exponential backoff. Other `4xx`
responses fail immediately. The script holds an exclusive lock for its output
while running. A second instance targeting the same path exits with an error.
The persistent `.lock` sidecar stores the OS lock, which is released
automatically when the process exits.

## Experimental wave evaluation

To compare the GNSS/IMU estimator with independently measured reference wave
heights, use the offline evaluator. It requires separate calibration and
validation windows and does not change the API configuration:

```bash
python scripts/evaluate-wave-calibration.py data/labeled-waves.csv
```

The CSV format and cautions for interpreting results are in
[`docs/wave-calibration.md`](../docs/wave-calibration.md).

## Documentation checks

Run the local Markdown link and language-selector checks with:

```bash
python scripts/check_markdown_docs.py
```
