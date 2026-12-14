"""Generate deterministic synthetic temperature data for prediction experiments."""

import argparse
import csv
from collections.abc import Iterator, Sequence
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import random
import tempfile


DATASET_VERSION = "2"
FIELDNAMES = (
    "data_origin",
    "dataset_version",
    "dataset_seed",
    "buoy_id",
    "sensor_channel",
    "measured_at",
    "sampling_interval_seconds",
    "temperature_celsius",
    "anomaly",
    "split",
)


def build_synthetic_temperature_rows(
    *,
    seed: int,
    buoy_count: int,
    samples_per_buoy: int,
    interval_seconds: int,
    start: datetime,
) -> list[dict[str, str]]:
    """Build a reproducible dataset in memory for small tests and experiments."""
    return list(
        iter_synthetic_temperature_rows(
            seed=seed,
            buoy_count=buoy_count,
            samples_per_buoy=samples_per_buoy,
            interval_seconds=interval_seconds,
            start=start,
        )
    )


def iter_synthetic_temperature_rows(
    *,
    seed: int,
    buoy_count: int,
    samples_per_buoy: int,
    interval_seconds: int,
    start: datetime,
) -> Iterator[dict[str, str]]:
    """Yield reproducible A/B readings one at a time in timestamp order."""
    if buoy_count < 1:
        raise ValueError("buoy_count must be at least one")
    if samples_per_buoy < 2:
        raise ValueError("samples_per_buoy must be at least two")
    if interval_seconds < 1:
        raise ValueError("interval_seconds must be positive")
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("start must include a timezone")

    start_utc = start.astimezone(timezone.utc)
    split_index = max(1, int(samples_per_buoy * 0.8))
    split_index = min(split_index, samples_per_buoy - 1)
    anomaly_indices = {
        max(0, int(samples_per_buoy * 0.6)),
        min(samples_per_buoy - 1, int(samples_per_buoy * 0.9)),
    }
    rng = random.Random(seed)
    buoy_profiles = [
        (
            16.0 + buoy_index * 0.75 + rng.uniform(-0.3, 0.3),
            rng.uniform(0, math.tau),
            rng.uniform(-0.002, 0.002),
        )
        for buoy_index in range(buoy_count)
    ]
    for sample_index in range(samples_per_buoy):
        measured_at = start_utc + timedelta(seconds=sample_index * interval_seconds)
        daily_phase = math.tau * (measured_at.timestamp() % 86400) / 86400
        split = "train" if sample_index < split_index else "validation"
        for buoy_index, (baseline, phase, trend_per_sample) in enumerate(buoy_profiles):
            temperature = (
                baseline
                + 2.5 * math.sin(daily_phase + phase)
                + sample_index * trend_per_sample
            )
            anomaly = int(sample_index in anomaly_indices)
            if anomaly:
                temperature += rng.choice((-1, 1)) * rng.uniform(4.0, 6.0)
            for channel in ("A", "B"):
                sensor_temperature = temperature + rng.gauss(0, 0.12)
                yield {
                    "data_origin": "synthetic",
                    "dataset_version": DATASET_VERSION,
                    "dataset_seed": str(seed),
                    "buoy_id": f"synthetic-buoy-{buoy_index + 1:03d}",
                    "sensor_channel": channel,
                    "measured_at": measured_at.isoformat(timespec="seconds"),
                    "sampling_interval_seconds": str(interval_seconds),
                    "temperature_celsius": f"{sensor_temperature:.4f}",
                    "anomaly": str(anomaly),
                    "split": split,
                }


def write_synthetic_temperature_dataset(
    output: Path,
    *,
    seed: int,
    buoy_count: int,
    samples_per_buoy: int,
    interval_seconds: int,
    start: datetime,
) -> int:
    """Stream stable UTF-8 CSV to disk and return the row count."""
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    row_count = 0
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            newline="",
            encoding="utf-8",
            dir=output.parent,
            prefix=f".{output.name}.",
            suffix=".tmp",
            delete=False,
        ) as destination:
            temporary_path = Path(destination.name)
            writer = csv.DictWriter(
                destination, fieldnames=FIELDNAMES, lineterminator="\n"
            )
            writer.writeheader()
            for row in iter_synthetic_temperature_rows(
                seed=seed,
                buoy_count=buoy_count,
                samples_per_buoy=samples_per_buoy,
                interval_seconds=interval_seconds,
                start=start,
            ):
                writer.writerow(row)
                row_count += 1
        temporary_path.replace(output)
        temporary_path = None
        return row_count
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _parse_start(value: str) -> datetime:
    """Parse an ISO-8601 timestamp and require an explicit timezone."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("start must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("start must include a timezone")
    return parsed


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261213)
    parser.add_argument("--buoys", type=int, default=3)
    parser.add_argument("--samples", type=int, default=672)
    parser.add_argument("--interval-seconds", type=int, default=900)
    parser.add_argument(
        "--start",
        type=_parse_start,
        default=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    args = parser.parse_args(argv)
    try:
        row_count = write_synthetic_temperature_dataset(
            args.output,
            seed=args.seed,
            buoy_count=args.buoys,
            samples_per_buoy=args.samples,
            interval_seconds=args.interval_seconds,
            start=args.start,
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(f"Wrote {row_count} explicitly synthetic rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
