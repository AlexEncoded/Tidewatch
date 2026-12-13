"""Evaluate simple CPU-only reference predictors on synthetic windows."""

import argparse
from collections import defaultdict
from collections.abc import Sequence
import hashlib
import json
import math
from pathlib import Path


def load_synthetic_temperature_windows(input_path: Path) -> list[dict[str, object]]:
    """Load JSONL windows and reject malformed or non-synthetic inputs."""
    windows: list[dict[str, object]] = []
    versions: set[str] = set()
    seeds: set[str] = set()
    with input_path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            try:
                window = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Line {line_number}: invalid JSON") from exc
            if not isinstance(window, dict):
                raise ValueError(f"Line {line_number}: each window must be an object")
            if window.get("data_origin") != "synthetic":
                raise ValueError(f"Line {line_number}: only synthetic data is accepted")
            if window.get("split") not in {"train", "validation"}:
                raise ValueError(f"Line {line_number}: invalid split")
            if window.get("window_schema_version") != 1:
                raise ValueError(f"Line {line_number}: unsupported window schema version")
            window_size = window.get("window_size")
            horizon = window.get("horizon")
            if (
                not isinstance(window_size, int)
                or isinstance(window_size, bool)
                or window_size < 1
                or not isinstance(horizon, int)
                or isinstance(horizon, bool)
                or horizon < 1
            ):
                raise ValueError(f"Line {line_number}: invalid window size or horizon")
            version = window.get("dataset_version")
            seed = window.get("dataset_seed")
            if not isinstance(version, str) or not version:
                raise ValueError(f"Line {line_number}: dataset version is required")
            if not isinstance(seed, (str, int)) or not str(seed):
                raise ValueError(f"Line {line_number}: dataset seed is required")
            inputs = window.get("input_temperatures_celsius")
            if not isinstance(inputs, list) or not inputs:
                raise ValueError(f"Line {line_number}: input window cannot be empty")
            try:
                temperatures = [float(value) for value in inputs]
                target = float(window["target_temperature_celsius"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Line {line_number}: invalid temperature value") from exc
            if not all(math.isfinite(value) for value in [*temperatures, target]):
                raise ValueError(f"Line {line_number}: temperatures must be finite")
            window["input_temperatures_celsius"] = temperatures
            window["target_temperature_celsius"] = target
            windows.append(window)
            versions.add(version)
            seeds.add(str(seed))

    if not windows:
        raise ValueError("Input contains no synthetic windows")
    if len(versions) != 1 or len(seeds) != 1:
        raise ValueError("Input windows must share one dataset version and seed")
    configurations = {
        (window["window_schema_version"], window["window_size"], window["horizon"])
        for window in windows
    }
    if len(configurations) != 1:
        raise ValueError("Input windows must share one schema, window size, and horizon")
    return windows


def evaluate_synthetic_temperature_baselines(
    windows: Sequence[dict[str, object]],
) -> dict[str, object]:
    """Fit a one-lag CPU model on train and compare it with simple baselines."""
    training_pairs: list[tuple[float, float]] = []
    for window in windows:
        if window.get("data_origin") != "synthetic":
            raise ValueError("only synthetic data is accepted")
        if window.get("split") not in {"train", "validation"}:
            raise ValueError("invalid split")
        if window.get("split") != "train":
            continue
        inputs = window.get("input_temperatures_celsius")
        if not isinstance(inputs, list) or not inputs:
            raise ValueError("input window cannot be empty")
        try:
            last_input = float(inputs[-1])
            target = float(window["target_temperature_celsius"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("invalid temperature value") from exc
        if not math.isfinite(last_input) or not math.isfinite(target):
            raise ValueError("temperatures must be finite")
        training_pairs.append((last_input, target))

    if len(training_pairs) < 2:
        raise ValueError("at least two training windows are required to fit the model")
    mean_input = sum(value for value, _ in training_pairs) / len(training_pairs)
    mean_target = sum(target for _, target in training_pairs) / len(training_pairs)
    variance = sum((value - mean_input) ** 2 for value, _ in training_pairs)
    covariance = sum(
        (value - mean_input) * (target - mean_target)
        for value, target in training_pairs
    )
    slope = covariance / variance if variance > 0 else 0.0
    intercept = mean_target - slope * mean_input

    errors: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: {"persistence": [], "window_mean": [], "linear_last_value": []}
    )
    for window in windows:
        if window.get("data_origin") != "synthetic":
            raise ValueError("only synthetic data is accepted")
        split = window.get("split")
        if split not in {"train", "validation"}:
            raise ValueError("invalid split")
        inputs = window.get("input_temperatures_celsius")
        if not isinstance(inputs, list) or not inputs:
            raise ValueError("input window cannot be empty")
        try:
            values = [float(value) for value in inputs]
            target = float(window["target_temperature_celsius"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("invalid temperature value") from exc
        if not all(math.isfinite(value) for value in [*values, target]):
            raise ValueError("temperatures must be finite")
        errors[str(split)]["persistence"].append(values[-1] - target)
        errors[str(split)]["window_mean"].append(sum(values) / len(values) - target)
        model_prediction = intercept + slope * values[-1]
        errors[str(split)]["linear_last_value"].append(model_prediction - target)

    if not errors:
        raise ValueError("Input contains no windows")
    metrics: dict[str, object] = {}
    for split, methods in sorted(errors.items()):
        count = len(methods["persistence"])
        metrics[split] = {
            "samples": count,
            "persistence": {
                "mae_celsius": sum(abs(error) for error in methods["persistence"]) / count,
                "rmse_celsius": math.sqrt(
                    sum(error * error for error in methods["persistence"]) / count
                ),
            },
            "window_mean": {
                "mae_celsius": sum(abs(error) for error in methods["window_mean"]) / count,
                "rmse_celsius": math.sqrt(
                    sum(error * error for error in methods["window_mean"]) / count
                ),
            },
            "linear_last_value": {
                "mae_celsius": sum(
                    abs(error) for error in methods["linear_last_value"]
                )
                / count,
                "rmse_celsius": math.sqrt(
                    sum(error * error for error in methods["linear_last_value"])
                    / count
                ),
            },
        }
    first = windows[0]
    return {
        "data_origin": "synthetic",
        "dataset_version": first["dataset_version"],
        "dataset_seed": first["dataset_seed"],
        "window_artifact": {
            "format": "synthetic-temperature-windows-jsonl-v1",
            "window_schema_version": first.get("window_schema_version", 1),
            "window_size": first.get(
                "window_size", len(first["input_temperatures_celsius"])
            ),
            "horizon": first.get("horizon", 1),
        },
        "predictors": ["persistence", "window_mean", "linear_last_value"],
        "model": {
            "version": "linear-last-value-ols-v1",
            "algorithm": "ordinary_least_squares_one_lag",
            "feature": "last_input_temperature_celsius",
            "training_samples": len(training_pairs),
            "intercept_celsius": intercept,
            "slope": slope,
        },
        "metrics": metrics,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        windows = load_synthetic_temperature_windows(args.input)
        report = evaluate_synthetic_temperature_baselines(windows)
    except ValueError as exc:
        parser.error(str(exc))
    dataset_sha256 = hashlib.sha256(args.input.read_bytes()).hexdigest()
    report["window_artifact"]["sha256"] = dataset_sha256
    experiment_definition = {
        "dataset_sha256": dataset_sha256,
        "dataset_version": report["dataset_version"],
        "dataset_seed": report["dataset_seed"],
        "window_artifact": report["window_artifact"],
        "model": report["model"],
    }
    report["experiment_id"] = hashlib.sha256(
        json.dumps(experiment_definition, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"Wrote synthetic baseline metrics to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
