import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "evaluate_synthetic_temperature_baselines.py"
spec = importlib.util.spec_from_file_location("synthetic_temperature_baselines", SCRIPT)
BASELINES = importlib.util.module_from_spec(spec)
spec.loader.exec_module(BASELINES)


def _window(split: str, inputs: list[float], target: float) -> dict[str, object]:
    return {
        "data_origin": "synthetic",
        "dataset_version": "temperature-v1",
        "dataset_seed": 42,
        "split": split,
        "input_temperatures_celsius": inputs,
        "target_temperature_celsius": target,
    }


def test_baselines_report_split_metrics_and_provenance() -> None:
    report = BASELINES.evaluate_synthetic_temperature_baselines(
        [
            _window("train", [1.0, 3.0], 5.0),
            _window("validation", [2.0, 6.0], 4.0),
        ]
    )

    assert report["data_origin"] == "synthetic"
    assert report["dataset_version"] == "temperature-v1"
    assert report["dataset_seed"] == 42
    assert report["metrics"]["train"]["samples"] == 1
    assert report["metrics"]["train"]["persistence"] == {
        "mae_celsius": 2.0,
        "rmse_celsius": 2.0,
    }
    assert report["metrics"]["train"]["window_mean"]["mae_celsius"] == 3.0
    assert report["metrics"]["validation"]["persistence"]["mae_celsius"] == 2.0
    assert report["metrics"]["validation"]["window_mean"]["mae_celsius"] == 0.0


@pytest.mark.parametrize(
    ("window", "message"),
    (
        (_window("train", [], 1.0), "cannot be empty"),
        (_window("train", [float("nan")], 1.0), "must be finite"),
        ({**_window("train", [1.0], 2.0), "data_origin": "field"}, "only synthetic"),
        ({**_window("other", [1.0], 2.0)}, "invalid split"),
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


def test_baseline_cli_writes_a_machine_readable_report(tmp_path: Path) -> None:
    source = tmp_path / "windows.jsonl"
    destination = tmp_path / "nested" / "report.json"
    source.write_text(
        json.dumps(_window("validation", [1.0, 3.0], 5.0)) + "\n",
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
    report = json.loads(destination.read_text(encoding="utf-8"))
    assert report["metrics"]["validation"]["samples"] == 1
    assert report["data_origin"] == "synthetic"
