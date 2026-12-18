"""Evaluate simple CPU-only reference predictors on synthetic windows."""

import argparse
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import tempfile


PREDICTORS = ("persistence", "window_mean", "linear_last_value")


def _validate_window(
    value: object, *, line_number: int | None = None
) -> dict[str, object]:
    """Validate and normalize one JSONL window."""

    def error(message: str) -> ValueError:
        prefix = f"Line {line_number}: " if line_number is not None else ""
        return ValueError(prefix + message)

    if not isinstance(value, dict):
        raise error("each window must be an object")
    window = value
    if window.get("data_origin") != "synthetic":
        raise error("only synthetic data is accepted")
    if window.get("split") not in {"train", "validation"}:
        raise error("invalid split")
    anomaly = window.get("target_anomaly")
    if (
        not isinstance(anomaly, int)
        or isinstance(anomaly, bool)
        or anomaly not in (0, 1)
    ):
        raise error("target anomaly must be 0 or 1")
    if window.get("window_schema_version") != 2:
        raise error("unsupported window schema version")
    inputs = window.get("input_temperatures_celsius")
    if not isinstance(inputs, list) or not inputs:
        raise error("input window cannot be empty")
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
        raise error("invalid window size or horizon")
    version = window.get("dataset_version")
    seed = window.get("dataset_seed")
    if not isinstance(version, str) or not version:
        raise error("dataset version is required")
    if not isinstance(seed, (str, int)) or isinstance(seed, bool) or not str(seed):
        raise error("dataset seed is required")
    if len(inputs) != window_size:
        raise error("input window length does not match window_size")
    sampling_interval = window.get("sampling_interval_seconds")
    if (
        not isinstance(sampling_interval, int)
        or isinstance(sampling_interval, bool)
        or sampling_interval < 1
    ):
        raise error("sampling interval must be a positive integer")
    timestamps: list[datetime] = []
    for field in ("window_start", "window_end", "forecast_at"):
        value_at = window.get(field)
        if not isinstance(value_at, str):
            raise error(f"{field} must be a timezone-aware timestamp")
        try:
            parsed_at = datetime.fromisoformat(value_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise error(f"{field} must be a valid ISO-8601 timestamp") from exc
        if parsed_at.tzinfo is None or parsed_at.utcoffset() is None:
            raise error(f"{field} must be a timezone-aware timestamp")
        timestamps.append(parsed_at.astimezone(timezone.utc))
    window_start, window_end, forecast_at = timestamps
    expected_input_duration = timedelta(
        seconds=sampling_interval * (window_size - 1)
    )
    expected_forecast_delay = timedelta(seconds=sampling_interval * horizon)
    if window_end - window_start != expected_input_duration:
        raise error("input timestamps do not match window size and sampling interval")
    if forecast_at - window_end != expected_forecast_delay:
        raise error("forecast timestamp does not match horizon and sampling interval")
    try:
        if any(isinstance(item, bool) for item in inputs):
            raise ValueError
        temperatures = [float(item) for item in inputs]
        target_value = window["target_temperature_celsius"]
        if isinstance(target_value, bool):
            raise ValueError
        target = float(target_value)
    except (KeyError, TypeError, ValueError) as exc:
        raise error("invalid temperature value") from exc
    if not all(math.isfinite(item) for item in [*temperatures, target]):
        raise error("temperatures must be finite")
    window["input_temperatures_celsius"] = temperatures
    window["target_temperature_celsius"] = target
    return window


def iter_synthetic_temperature_windows(
    input_path: Path,
) -> Iterator[dict[str, object]]:
    """Yield validated windows one line at a time with bounded memory."""
    first_version: str | None = None
    first_seed: str | None = None
    first_configuration: tuple[int, int, int, int] | None = None
    row_count = 0
    with input_path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Line {line_number}: invalid JSON") from exc
            window = _validate_window(value, line_number=line_number)
            version = str(window["dataset_version"])
            seed = str(window["dataset_seed"])
            configuration = (
                int(window["window_schema_version"]),
                int(window["sampling_interval_seconds"]),
                int(window["window_size"]),
                int(window["horizon"]),
            )
            if first_version is None:
                first_version = version
                first_seed = seed
                first_configuration = configuration
            elif version != first_version or seed != first_seed:
                raise ValueError("Input windows must share one dataset version and seed")
            elif configuration != first_configuration:
                raise ValueError(
                    "Input windows must share one schema, sampling interval, window size, and horizon"
                )
            row_count += 1
            yield window
    if row_count == 0:
        raise ValueError("Input contains no synthetic windows")


def load_synthetic_temperature_windows(input_path: Path) -> list[dict[str, object]]:
    """Load a small JSONL fixture; the CLI uses the streaming evaluator."""
    return list(iter_synthetic_temperature_windows(input_path))


def _fit_linear_model(windows: Iterable[dict[str, object]]) -> tuple[int, float, float]:
    """Fit one-lag ordinary least squares using online covariance statistics."""
    count = 0
    mean_input = 0.0
    mean_target = 0.0
    input_m2 = 0.0
    input_target_covariance = 0.0
    for raw_window in windows:
        window = _validate_window(raw_window)
        if window["split"] != "train":
            continue
        inputs = window["input_temperatures_celsius"]
        last_input = inputs[-1]
        target = window["target_temperature_celsius"]
        count += 1
        input_delta = last_input - mean_input
        mean_input += input_delta / count
        target_delta = target - mean_target
        mean_target += target_delta / count
        input_m2 += input_delta * (last_input - mean_input)
        input_target_covariance += input_delta * (target - mean_target)

    if count < 2:
        raise ValueError("at least two training windows are required to fit the model")
    slope = input_target_covariance / input_m2 if input_m2 > 0 else 0.0
    intercept = mean_target - slope * mean_input
    if not math.isfinite(slope) or not math.isfinite(intercept):
        raise ValueError("fitted model coefficients must be finite")
    return count, intercept, slope


def _new_aggregate() -> dict[str, object]:
    return {
        "samples": 0,
        "predictors": {
            name: {"absolute_error": 0.0, "squared_error": 0.0}
            for name in PREDICTORS
        },
    }


def _add_residuals(
    aggregate: dict[str, object], residuals: dict[str, float]
) -> None:
    aggregate["samples"] += 1
    for predictor, residual in residuals.items():
        totals = aggregate["predictors"][predictor]
        totals["absolute_error"] += abs(residual)
        totals["squared_error"] += residual * residual


def _summarize(aggregate: dict[str, object]) -> dict[str, object]:
    count = aggregate["samples"]
    result: dict[str, object] = {"samples": count}
    for predictor, totals in aggregate["predictors"].items():
        result[predictor] = {
            "mae_celsius": totals["absolute_error"] / count,
            "rmse_celsius": math.sqrt(totals["squared_error"] / count),
        }
    return result


def _aggregate_metrics(
    windows: Iterable[dict[str, object]], intercept: float, slope: float
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """Accumulate train/validation and anomaly-group metrics in constant space."""
    splits: dict[str, dict[str, object]] = {}
    by_anomaly: dict[str, dict[int, dict[str, object]]] = {}
    first: dict[str, object] | None = None
    for raw_window in windows:
        window = _validate_window(raw_window)
        if first is None:
            first = window
        split = str(window["split"])
        anomaly = int(window["target_anomaly"])
        values = window["input_temperatures_celsius"]
        target = window["target_temperature_celsius"]
        residuals = {
            "persistence": values[-1] - target,
            "window_mean": sum(values) / len(values) - target,
            "linear_last_value": intercept + slope * values[-1] - target,
        }
        split_aggregate = splits.setdefault(split, _new_aggregate())
        anomaly_aggregate = by_anomaly.setdefault(split, {}).setdefault(
            anomaly, _new_aggregate()
        )
        _add_residuals(split_aggregate, residuals)
        _add_residuals(anomaly_aggregate, residuals)

    if first is None:
        raise ValueError("Input contains no synthetic windows")
    metrics = {split: _summarize(value) for split, value in sorted(splits.items())}
    anomaly_metrics = {
        split: {
            "anomaly" if label else "normal": _summarize(value)
            for label, value in sorted(groups.items())
        }
        for split, groups in sorted(by_anomaly.items())
    }
    return metrics, anomaly_metrics, first


def _create_report(
    first: dict[str, object],
    training_samples: int,
    intercept: float,
    slope: float,
    metrics: dict[str, object],
    anomaly_metrics: dict[str, object],
) -> dict[str, object]:
    validation = metrics.get("validation")
    validation_summary: dict[str, object] | None = None
    if validation is not None:
        mae_winner = min(
            PREDICTORS,
            key=lambda name: validation[name]["mae_celsius"],
        )
        rmse_winner = min(
            PREDICTORS,
            key=lambda name: validation[name]["rmse_celsius"],
        )
        persistence_mae = validation["persistence"]["mae_celsius"]
        linear_mae = validation["linear_last_value"]["mae_celsius"]
        validation_summary = {
            "samples": validation["samples"],
            "lowest_mae_predictor": mae_winner,
            "lowest_rmse_predictor": rmse_winner,
            "linear_mae_skill_vs_persistence": (
                None
                if persistence_mae == 0
                else 1 - linear_mae / persistence_mae
            ),
        }
    model = {
        "version": "linear-last-value-ols-v1",
        "algorithm": "ordinary_least_squares_one_lag",
        "feature": "last_input_temperature_celsius",
        "training_samples": training_samples,
        "intercept_celsius": intercept,
        "slope": slope,
    }
    model_sha256 = hashlib.sha256(
        json.dumps(model, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "data_origin": "synthetic",
        "experiment_report_schema_version": 2,
        "dataset_version": first["dataset_version"],
        "dataset_seed": first["dataset_seed"],
        "window_artifact": {
            "format": "synthetic-temperature-windows-jsonl-v2",
            "window_schema_version": first["window_schema_version"],
            "sampling_interval_seconds": first["sampling_interval_seconds"],
            "window_size": first["window_size"],
            "horizon": first["horizon"],
        },
        "predictors": list(PREDICTORS),
        "model": model,
        "model_artifact": {
            "format": "tidewatch-linear-model-json-v1",
            "sha256": model_sha256,
        },
        "metrics": metrics,
        "metrics_by_target_anomaly": anomaly_metrics,
        "validation_summary": validation_summary,
    }


def evaluate_synthetic_temperature_baselines(
    windows: Sequence[dict[str, object]],
) -> dict[str, object]:
    """Evaluate an in-memory fixture using the same model and metric logic."""
    training_samples, intercept, slope = _fit_linear_model(windows)
    metrics, anomaly_metrics, first = _aggregate_metrics(windows, intercept, slope)
    return _create_report(
        first, training_samples, intercept, slope, metrics, anomaly_metrics
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evaluate_synthetic_temperature_window_file(input_path: Path) -> dict[str, object]:
    """Evaluate a JSONL file in two bounded-memory passes and fingerprint it."""
    initial_sha256 = _sha256_file(input_path)
    training_samples, intercept, slope = _fit_linear_model(
        iter_synthetic_temperature_windows(input_path)
    )
    metrics, anomaly_metrics, first = _aggregate_metrics(
        iter_synthetic_temperature_windows(input_path), intercept, slope
    )
    report = _create_report(
        first, training_samples, intercept, slope, metrics, anomaly_metrics
    )
    final_sha256 = _sha256_file(input_path)
    if initial_sha256 != final_sha256:
        raise ValueError("Input window artifact changed during evaluation")
    report["window_artifact"]["sha256"] = final_sha256
    experiment_definition = {
        "dataset_sha256": final_sha256,
        "dataset_version": report["dataset_version"],
        "dataset_seed": report["dataset_seed"],
        "window_artifact": report["window_artifact"],
        "model": report["model"],
        "model_sha256": report["model_artifact"]["sha256"],
    }
    report["experiment_id"] = hashlib.sha256(
        json.dumps(experiment_definition, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = evaluate_synthetic_temperature_window_file(args.input)
    except ValueError as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=args.output.parent,
            prefix=f".{args.output.name}.",
            suffix=".tmp",
            delete=False,
        ) as destination:
            temporary_path = Path(destination.name)
            destination.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
        temporary_path.replace(args.output)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    print(f"Wrote synthetic baseline metrics to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
