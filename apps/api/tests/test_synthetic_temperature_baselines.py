import importlib.util
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "evaluate_synthetic_temperature_baselines.py"
spec = importlib.util.spec_from_file_location("synthetic_temperature_baselines", SCRIPT)
BASELINES = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(SCRIPT.parent))
try:
    spec.loader.exec_module(BASELINES)
finally:
    sys.path.remove(str(SCRIPT.parent))


def _window(
    split: str,
    inputs: list[float],
    target: float,
    *,
    horizon: int = 1,
) -> dict[str, object]:
    window_start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    window_end = window_start + timedelta(seconds=60 * max(0, len(inputs) - 1))
    forecast_at = window_end + timedelta(seconds=60 * horizon)
    return {
        "data_origin": "synthetic",
        "window_schema_version": 2,
        "dataset_version": "temperature-v1",
        "dataset_seed": 42,
        "split": split,
        "window_size": len(inputs),
        "horizon": horizon,
        "sampling_interval_seconds": 60,
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "forecast_at": forecast_at.isoformat(),
        "input_temperatures_celsius": inputs,
        "target_temperature_celsius": target,
        "target_anomaly": 0,
    }


def test_baselines_report_split_metrics_and_provenance() -> None:
    report = BASELINES.evaluate_synthetic_temperature_baselines(
        [
            _window("train", [1.0, 3.0], 5.0),
            _window("train", [3.0, 4.0], 7.0),
            _window("validation", [2.0, 6.0], 4.0),
        ]
    )

    assert report["data_origin"] == "synthetic"
    assert report["experiment_report_schema_version"] == 2
    assert report["dataset_version"] == "temperature-v1"
    assert report["dataset_seed"] == 42
    assert report["metrics"]["train"]["samples"] == 2
    assert report["metrics"]["train"]["persistence"] == {
        "mae_celsius": 2.5,
        "rmse_celsius": pytest.approx((6.5) ** 0.5),
    }
    assert report["metrics"]["train"]["window_mean"]["mae_celsius"] == 3.25
    assert report["metrics"]["validation"]["persistence"]["mae_celsius"] == 2.0
    assert report["metrics"]["validation"]["window_mean"]["mae_celsius"] == 0.0
    assert report["model"]["algorithm"] == "ordinary_least_squares_one_lag"
    assert report["model"]["version"] == "linear-last-value-ols-v1"
    assert report["model"]["training_samples"] == 2
    assert report["model_artifact"] == {
        "format": "tidewatch-linear-model-json-v1",
        "sha256": hashlib.sha256(
            json.dumps(
                report["model"], sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest(),
    }
    assert report["validation_summary"]["lowest_mae_predictor"] == "window_mean"
    assert report["validation_summary"]["samples"] == 1


def test_cpu_model_fits_training_rows_only() -> None:
    train = [_window("train", [0.0, 1.0], 3.0), _window("train", [1.0, 2.0], 5.0)]
    validation = _window("validation", [9.0, 10.0], 21.0)
    report = BASELINES.evaluate_synthetic_temperature_baselines([*train, validation])
    changed_validation = {
        **validation,
        "target_temperature_celsius": -100.0,
    }
    changed_report = BASELINES.evaluate_synthetic_temperature_baselines(
        [*train, changed_validation]
    )

    assert report["model"]["slope"] == pytest.approx(2.0)
    assert report["model"]["intercept_celsius"] == pytest.approx(1.0)
    assert report["metrics"]["validation"]["linear_last_value"]["mae_celsius"] == 0.0
    assert changed_report["model"] == report["model"]
    assert report["validation_summary"]["lowest_mae_predictor"] == "linear_last_value"
    assert report["validation_summary"]["linear_mae_skill_vs_persistence"] == 1.0


def test_validation_summary_handles_zero_error_ties_and_missing_validation() -> None:
    tied_report = BASELINES.evaluate_synthetic_temperature_baselines(
        [
            _window("train", [1.0], 1.0),
            _window("train", [1.0], 1.0),
            _window("validation", [1.0], 1.0),
        ]
    )
    no_validation_report = BASELINES.evaluate_synthetic_temperature_baselines(
        [_window("train", [1.0], 1.0), _window("train", [1.0], 1.0)]
    )

    assert tied_report["validation_summary"]["lowest_mae_predictor"] == "persistence"
    assert tied_report["validation_summary"]["lowest_rmse_predictor"] == "persistence"
    assert tied_report["validation_summary"]["linear_mae_skill_vs_persistence"] is None
    assert no_validation_report["validation_summary"] is None


@pytest.mark.parametrize(
    ("window", "message"),
    (
        (_window("train", [], 1.0), "cannot be empty"),
        (_window("train", [float("nan")], 1.0), "must be finite"),
        ({**_window("train", [1.0], 2.0), "data_origin": "field"}, "only synthetic"),
        ({**_window("other", [1.0], 2.0)}, "invalid split"),
        ({**_window("train", [1.0], 2.0), "target_anomaly": 2}, "target anomaly"),
        (
            {**_window("train", [1.0], 2.0), "forecast_at": "2026-01-01T00:02:00Z"},
            "forecast timestamp does not match horizon",
        ),
        (
            {**_window("train", [1.0, 2.0], 3.0), "window_end": "2026-01-01T00:02:00Z"},
            "input timestamps do not match window size",
        ),
    ),
)
def test_baseline_evaluator_rejects_invalid_windows(window, message) -> None:
    with pytest.raises(ValueError, match=message):
        BASELINES.evaluate_synthetic_temperature_baselines([window])


def test_loader_rejects_mixed_dataset_provenance(tmp_path: Path) -> None:
    source = tmp_path / "windows.jsonl"
    source.write_text(
        "\n".join(
            json.dumps(window)
            for window in (
                _window("train", [1.0], 2.0),
                {**_window("validation", [2.0], 3.0), "dataset_seed": 7},
            )
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="share one dataset version and seed"):
        BASELINES.load_synthetic_temperature_windows(source)


def test_loader_rejects_mixed_window_configurations(tmp_path: Path) -> None:
    source = tmp_path / "windows.jsonl"
    source.write_text(
        "\n".join(
            json.dumps(window)
            for window in (
                _window("train", [1.0, 2.0], 3.0),
                _window("validation", [2.0, 3.0], 4.0, horizon=2),
            )
        ),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="share one schema, sampling interval, window size, and horizon",
    ):
        BASELINES.load_synthetic_temperature_windows(source)


def test_file_evaluator_uses_two_streaming_passes_without_materializing(
    tmp_path: Path, monkeypatch
) -> None:
    source = tmp_path / "windows.jsonl"
    source.write_text(
        "\n".join(
            json.dumps(window)
            for window in (
                _window("train", [1.0, 2.0], 3.0),
                _window("train", [2.0, 3.0], 5.0),
                _window("validation", [3.0, 4.0], 7.0),
            )
        )
        + "\n",
        encoding="utf-8",
    )
    original_iterator = BASELINES.iter_synthetic_temperature_windows
    passes: list[Path] = []

    def tracked_iterator(path: Path):
        passes.append(path)
        yield from original_iterator(path)

    def fail_if_materialized(path: Path):
        pytest.fail("file evaluation must not load all windows into memory")

    monkeypatch.setattr(BASELINES, "iter_synthetic_temperature_windows", tracked_iterator)
    monkeypatch.setattr(BASELINES, "load_synthetic_temperature_windows", fail_if_materialized)

    report = BASELINES.evaluate_synthetic_temperature_window_file(source)

    assert len(passes) == 2
    assert report["metrics"]["validation"]["samples"] == 1
    assert len(report["experiment_id"]) == 64


def test_cpu_model_requires_two_training_windows() -> None:
    with pytest.raises(ValueError, match="at least two training windows"):
        BASELINES.evaluate_synthetic_temperature_baselines(
            [_window("train", [1.0], 2.0)]
        )


def test_metrics_are_also_grouped_by_target_anomaly() -> None:
    report = BASELINES.evaluate_synthetic_temperature_baselines(
        [
            _window("train", [0.0, 1.0], 2.0),
            _window("train", [1.0, 2.0], 4.0),
            _window("validation", [2.0, 3.0], 6.0),
            {**_window("validation", [3.0, 4.0], 10.0), "target_anomaly": 1},
        ]
    )

    anomaly_metrics = report["metrics_by_target_anomaly"]["validation"]
    assert anomaly_metrics["normal"]["samples"] == 1
    assert anomaly_metrics["normal"]["linear_last_value"]["mae_celsius"] == 0.0
    assert anomaly_metrics["anomaly"]["samples"] == 1
    assert anomaly_metrics["anomaly"]["linear_last_value"]["mae_celsius"] == 2.0


def test_baseline_cli_writes_a_machine_readable_report(tmp_path: Path) -> None:
    source = tmp_path / "windows.jsonl"
    destination = tmp_path / "nested" / "report.json"
    source.write_text(
        "\n".join(
            json.dumps(window)
            for window in (
                _window("train", [1.0, 2.0], 3.0),
                _window("train", [2.0, 3.0], 5.0),
                _window("validation", [3.0, 4.0], 7.0),
            )
        )
        + "\n",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--input",
            str(source),
            "--output",
            str(destination),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    first_report_bytes = destination.read_bytes()
    report = json.loads(first_report_bytes)
    assert report["metrics"]["validation"]["samples"] == 1
    assert report["data_origin"] == "synthetic"
    assert report["experiment_report_schema_version"] == 2
    assert report["window_artifact"]["window_size"] == 2
    assert report["window_artifact"]["horizon"] == 1
    assert report["window_artifact"]["sampling_interval_seconds"] == 60
    assert len(report["window_artifact"]["sha256"]) == 64
    assert len(report["model_artifact"]["sha256"]) == 64
    assert len(report["experiment_id"]) == 64

    repeated = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--input",
            str(source),
            "--output",
            str(destination),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert repeated.returncode == 0, repeated.stderr
    assert destination.read_bytes() == first_report_bytes
