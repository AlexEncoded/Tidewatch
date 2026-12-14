"""Build leakage-safe time windows from synthetic temperature CSV data."""

import argparse
import csv
from collections import deque
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import tempfile
from dataclasses import dataclass


REQUIRED_FIELDS = {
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
}


@dataclass
class WindowBuildStats:
    """Counts observed while constructing bounded-memory windows."""

    input_rows: int = 0
    series_count: int = 0
    cadence_gaps: int = 0
    windows_emitted: int = 0


def load_synthetic_temperature_csv(input_path: Path) -> list[dict[str, str]]:
    """Load a CSV while ensuring its required columns are present."""
    with input_path.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        missing_fields = REQUIRED_FIELDS - set(reader.fieldnames or ())
        if missing_fields:
            missing = ", ".join(sorted(missing_fields))
            raise ValueError(f"Input CSV is missing required fields: {missing}")
        return list(reader)


def iter_synthetic_temperature_csv(input_path: Path) -> Iterator[dict[str, str]]:
    """Yield CSV rows without materializing the full dataset in memory."""
    with input_path.open(newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        missing_fields = REQUIRED_FIELDS - set(reader.fieldnames or ())
        if missing_fields:
            missing = ", ".join(sorted(missing_fields))
            raise ValueError(f"Input CSV is missing required fields: {missing}")
        yield from reader


def iter_synthetic_temperature_windows(
    rows: Iterable[dict[str, str]],
    *,
    window_size: int,
    horizon: int = 1,
    stats: WindowBuildStats | None = None,
) -> Iterator[dict[str, object]]:
    """Yield windows as ordered synthetic CSV readings arrive, using bounded history."""
    if window_size < 1:
        raise ValueError("window_size must be positive")
    if horizon < 1:
        raise ValueError("horizon must be positive")

    history_size = window_size + horizon - 1
    histories: dict[tuple[str, str], deque[dict[str, object]]] = {}
    last_timestamps: dict[tuple[str, str], datetime] = {}
    seen_validation: set[tuple[str, str]] = set()
    dataset_versions: set[str] = set()
    dataset_seeds: set[str] = set()
    dataset_intervals: set[int] = set()
    row_count = 0
    build_stats = stats if stats is not None else WindowBuildStats()

    for row_number, row in enumerate(rows, start=2):
        row_count += 1
        build_stats.input_rows += 1
        if row.get("data_origin") != "synthetic":
            raise ValueError(f"Line {row_number}: only synthetic data is accepted")
        dataset_version = row.get("dataset_version", "")
        dataset_seed = row.get("dataset_seed", "")
        if not dataset_version or not dataset_seed:
            raise ValueError(f"Line {row_number}: dataset version and seed are required")
        dataset_versions.add(dataset_version)
        dataset_seeds.add(dataset_seed)
        if len(dataset_versions) > 1 or len(dataset_seeds) > 1:
            raise ValueError("Input rows must share one dataset version and seed")
        try:
            sampling_interval = int(row["sampling_interval_seconds"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Line {row_number}: invalid sampling interval"
            ) from exc
        if sampling_interval < 1:
            raise ValueError(f"Line {row_number}: sampling interval must be positive")
        dataset_intervals.add(sampling_interval)
        if len(dataset_intervals) > 1:
            raise ValueError("Input rows must share one sampling interval")
        if row.get("sensor_channel") not in {"A", "B"}:
            raise ValueError(f"Line {row_number}: sensor_channel must be A or B")
        split = row.get("split")
        if split not in {"train", "validation"}:
            raise ValueError(f"Line {row_number}: split must be train or validation")
        if row.get("anomaly") not in {"0", "1"}:
            raise ValueError(f"Line {row_number}: anomaly must be 0 or 1")
        try:
            measured_at = datetime.fromisoformat(
                row["measured_at"].replace("Z", "+00:00")
            )
            temperature = float(row["temperature_celsius"])
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Line {row_number}: invalid timestamp or temperature") from exc
        if measured_at.tzinfo is None or measured_at.utcoffset() is None:
            raise ValueError(f"Line {row_number}: measured_at must include a timezone")
        measured_at = measured_at.astimezone(timezone.utc)
        if not math.isfinite(temperature):
            raise ValueError(f"Line {row_number}: temperature must be finite")

        buoy_id = row.get("buoy_id", "")
        channel = row["sensor_channel"]
        if not buoy_id:
            raise ValueError(f"Line {row_number}: buoy_id cannot be empty")
        key = (buoy_id, channel)
        if key not in histories:
            histories[key] = deque(maxlen=history_size)
            build_stats.series_count += 1
        history = histories[key]
        previous_at = last_timestamps.get(key)
        if previous_at is not None and measured_at <= previous_at:
            raise ValueError(f"Series {buoy_id}/{channel} timestamps must be strictly increasing")
        if (
            previous_at is not None
            and measured_at - previous_at != timedelta(seconds=sampling_interval)
        ):
            history.clear()
            build_stats.cadence_gaps += 1
        if split == "train" and key in seen_validation:
            raise ValueError(f"Series {buoy_id}/{channel} returns to train after validation")
        if split == "validation":
            seen_validation.add(key)

        if len(history) == history_size:
            past_readings = list(history)
            input_end = len(past_readings) - horizon + 1
            input_start = input_end - window_size
            input_readings = past_readings[input_start:input_end]
            build_stats.windows_emitted += 1
            yield {
                "data_origin": "synthetic",
                "window_schema_version": 2,
                "dataset_version": dataset_version,
                "dataset_seed": dataset_seed,
                "sampling_interval_seconds": sampling_interval,
                "window_size": window_size,
                "horizon": horizon,
                "buoy_id": buoy_id,
                "sensor_channel": channel,
                "split": split,
                "window_start": input_readings[0]["measured_at"].isoformat(),
                "window_end": input_readings[-1]["measured_at"].isoformat(),
                "forecast_at": measured_at.isoformat(),
                "input_temperatures_celsius": [
                    reading["temperature_celsius"] for reading in input_readings
                ],
                "target_temperature_celsius": temperature,
                "target_anomaly": int(row["anomaly"]),
            }
        history.append(
            {"measured_at": measured_at, "temperature_celsius": temperature}
        )
        last_timestamps[key] = measured_at

    if row_count == 0:
        raise ValueError("Input CSV contains no synthetic temperature rows")
    if not dataset_versions or not dataset_seeds:
        raise ValueError("Input rows must share one non-empty dataset version and seed")


def build_synthetic_temperature_windows(
    rows: Iterable[dict[str, str]], *, window_size: int, horizon: int = 1
) -> list[dict[str, object]]:
    """Create per-buoy/channel windows whose targets define train or validation."""
    if window_size < 1:
        raise ValueError("window_size must be positive")
    if horizon < 1:
        raise ValueError("horizon must be positive")

    series: dict[tuple[str, str], list[dict[str, object]]] = {}
    dataset_versions: set[str] = set()
    dataset_seeds: set[str] = set()
    dataset_intervals: set[int] = set()
    for row_number, row in enumerate(rows, start=2):
        if row.get("data_origin") != "synthetic":
            raise ValueError(f"Line {row_number}: only synthetic data is accepted")
        dataset_version = row.get("dataset_version", "")
        dataset_seed = row.get("dataset_seed", "")
        if not dataset_version or not dataset_seed:
            raise ValueError(f"Line {row_number}: dataset version and seed are required")
        dataset_versions.add(dataset_version)
        dataset_seeds.add(dataset_seed)
        if len(dataset_versions) > 1 or len(dataset_seeds) > 1:
            raise ValueError("Input rows must share one dataset version and seed")
        try:
            sampling_interval = int(row["sampling_interval_seconds"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Line {row_number}: invalid sampling interval"
            ) from exc
        if sampling_interval < 1:
            raise ValueError(f"Line {row_number}: sampling interval must be positive")
        dataset_intervals.add(sampling_interval)
        if len(dataset_intervals) > 1:
            raise ValueError("Input rows must share one sampling interval")
        if row.get("sensor_channel") not in {"A", "B"}:
            raise ValueError(f"Line {row_number}: sensor_channel must be A or B")
        if row.get("split") not in {"train", "validation"}:
            raise ValueError(f"Line {row_number}: split must be train or validation")
        if row.get("anomaly") not in {"0", "1"}:
            raise ValueError(f"Line {row_number}: anomaly must be 0 or 1")
        try:
            measured_at = datetime.fromisoformat(
                row["measured_at"].replace("Z", "+00:00")
            )
            temperature = float(row["temperature_celsius"])
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Line {row_number}: invalid timestamp or temperature") from exc
        if measured_at.tzinfo is None or measured_at.utcoffset() is None:
            raise ValueError(f"Line {row_number}: measured_at must include a timezone")
        measured_at = measured_at.astimezone(timezone.utc)
        if not math.isfinite(temperature):
            raise ValueError(f"Line {row_number}: temperature must be finite")

        buoy_id = row.get("buoy_id", "")
        channel = row["sensor_channel"]
        if not buoy_id:
            raise ValueError(f"Line {row_number}: buoy_id cannot be empty")
        series.setdefault((buoy_id, channel), []).append(
            {
                "measured_at": measured_at,
                "sampling_interval_seconds": sampling_interval,
                "temperature_celsius": temperature,
                "anomaly": row["anomaly"],
                "split": row["split"],
            }
        )

    if not series:
        raise ValueError("Input CSV contains no synthetic temperature rows")
    if len(dataset_versions) != 1 or "" in dataset_versions:
        raise ValueError("Input rows must share one non-empty dataset version")
    if len(dataset_seeds) != 1 or "" in dataset_seeds:
        raise ValueError("Input rows must share one non-empty dataset seed")
    if len(dataset_intervals) != 1:
        raise ValueError("Input rows must share one sampling interval")

    windows: list[dict[str, object]] = []
    for (buoy_id, channel), readings in sorted(series.items()):
        readings.sort(key=lambda reading: reading["measured_at"])
        timestamps = [reading["measured_at"] for reading in readings]
        if len(timestamps) != len(set(timestamps)):
            raise ValueError(f"Series {buoy_id}/{channel} contains duplicate timestamps")
        seen_validation = False
        for reading in readings:
            if reading["split"] == "validation":
                seen_validation = True
            elif seen_validation:
                raise ValueError(
                    f"Series {buoy_id}/{channel} returns to train after validation"
                )

        segments: list[list[dict[str, object]]] = [[]]
        expected_interval = next(iter(dataset_intervals))
        for reading in readings:
            if segments[-1] and (
                reading["measured_at"] - segments[-1][-1]["measured_at"]
                != timedelta(seconds=expected_interval)
            ):
                segments.append([])
            segments[-1].append(reading)

        first_target_index = window_size + horizon - 1
        for segment in segments:
            for target_index in range(first_target_index, len(segment)):
                input_end = target_index - horizon + 1
                input_start = input_end - window_size
                input_readings = segment[input_start:input_end]
                target = segment[target_index]
                windows.append(
                    {
                        "data_origin": "synthetic",
                        "window_schema_version": 2,
                        "dataset_version": next(iter(dataset_versions)),
                        "dataset_seed": next(iter(dataset_seeds)),
                        "sampling_interval_seconds": expected_interval,
                        "window_size": window_size,
                        "horizon": horizon,
                        "buoy_id": buoy_id,
                        "sensor_channel": channel,
                        "split": target["split"],
                        "window_start": input_readings[0]["measured_at"].isoformat(),
                        "window_end": input_readings[-1]["measured_at"].isoformat(),
                        "forecast_at": target["measured_at"].isoformat(),
                        "input_temperatures_celsius": [
                            reading["temperature_celsius"] for reading in input_readings
                        ],
                        "target_temperature_celsius": target["temperature_celsius"],
                        "target_anomaly": int(target["anomaly"]),
                    }
                )

    if not windows:
        raise ValueError("No windows fit the selected window size and horizon")
    return windows


def write_synthetic_temperature_windows(
    input_path: Path,
    output_path: Path,
    *,
    window_size: int,
    horizon: int = 1,
    stats: WindowBuildStats | None = None,
) -> int:
    """Stream stable JSON Lines windows to disk and return their count."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    window_count = 0
    build_stats = stats if stats is not None else WindowBuildStats()
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as destination:
            temporary_path = Path(destination.name)
            for window in iter_synthetic_temperature_windows(
                iter_synthetic_temperature_csv(input_path),
                window_size=window_size,
                horizon=horizon,
                stats=build_stats,
            ):
                destination.write(
                    json.dumps(window, sort_keys=True, separators=(",", ":")) + "\n"
                )
                window_count += 1
        if window_count == 0:
            raise ValueError("No windows fit the selected window size and horizon")
        temporary_path.replace(output_path)
        temporary_path = None
        return window_count
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--window-size", type=int, default=24)
    parser.add_argument("--horizon", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        build_stats = WindowBuildStats()
        window_count = write_synthetic_temperature_windows(
            args.input,
            args.output,
            window_size=args.window_size,
            horizon=args.horizon,
            stats=build_stats,
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(
        f"Read {build_stats.input_rows} rows across {build_stats.series_count} series; "
        f"found {build_stats.cadence_gaps} cadence gaps and wrote "
        f"{window_count} windows to {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
