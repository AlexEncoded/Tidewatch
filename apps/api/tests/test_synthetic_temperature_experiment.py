import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import runpy
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "run_synthetic_temperature_experiment.py"


def test_source_dataset_hash_uses_streaming_reads(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    sha256_file = runpy.run_path(str(SCRIPT))["_sha256_file"]
    source = tmp_path / "dataset.csv"
    source.write_bytes(b"synthetic dataset")

    def reject_read_bytes(_path: Path) -> bytes:
        raise AssertionError("file hashing must not load the complete artifact")

    monkeypatch.setattr(Path, "read_bytes", reject_read_bytes)
    assert sha256_file(source) == hashlib.sha256(b"synthetic dataset").hexdigest()


def test_failed_experiment_preserves_published_artifacts(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    run_experiment = runpy.run_path(str(SCRIPT))[
        "run_synthetic_temperature_experiment"
    ]
    output_dir = tmp_path / "experiment"
    output_dir.mkdir()
    artifact_names = (
        "temperature.csv",
        "temperature-windows.jsonl",
        "temperature-evaluation.json",
        "temperature-manifest.json",
    )
    for artifact_name in artifact_names:
        (output_dir / artifact_name).write_text(
            f"existing {artifact_name}", encoding="utf-8"
        )

    def fail_window_generation(*_args, **_kwargs):
        raise ValueError("simulated window generation failure")

    run_experiment.__globals__["write_synthetic_temperature_windows"] = (
        fail_window_generation
    )
    with pytest.raises(ValueError, match="simulated window generation failure"):
        run_experiment(
            output_dir,
            seed=42,
            buoy_count=2,
            samples_per_buoy=20,
            interval_seconds=60,
            start=datetime(2026, 1, 1, tzinfo=timezone.utc),
            window_size=4,
            horizon=2,
        )

    assert [
        (output_dir / artifact_name).read_text(encoding="utf-8")
        for artifact_name in artifact_names
    ] == [f"existing {artifact_name}" for artifact_name in artifact_names]
    assert list(output_dir.glob(".temperature-experiment-*")) == []


def test_failed_publication_restores_the_complete_previous_artifact_set(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    module = runpy.run_path(str(SCRIPT))
    run_experiment = module["run_synthetic_temperature_experiment"]
    output_dir = tmp_path / "experiment"
    output_dir.mkdir()
    artifact_names = (
        "temperature.csv",
        "temperature-windows.jsonl",
        "temperature-evaluation.json",
        "temperature-manifest.json",
    )
    previous_contents = {
        name: f"previous {name}" for name in artifact_names
    }
    for name, contents in previous_contents.items():
        (output_dir / name).write_text(contents, encoding="utf-8")

    path_replace = Path.replace
    publication_failed = False

    def fail_while_publishing_windows(path: Path, target: Path) -> Path:
        nonlocal publication_failed
        if (
            not publication_failed
            and path.name == "temperature-windows.jsonl"
            and path.parent != output_dir
            and Path(target).parent == output_dir
        ):
            publication_failed = True
            raise OSError("simulated publication failure")
        return path_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_while_publishing_windows)
    with pytest.raises(OSError, match="simulated publication failure"):
        run_experiment(
            output_dir,
            seed=42,
            buoy_count=2,
            samples_per_buoy=20,
            interval_seconds=60,
            start=datetime(2026, 1, 1, tzinfo=timezone.utc),
            window_size=4,
            horizon=2,
        )

    assert {
        name: (output_dir / name).read_text(encoding="utf-8")
        for name in artifact_names
    } == previous_contents
    assert list(output_dir.glob(".temperature-experiment-*")) == []


def test_invalid_staged_manifest_preserves_published_artifacts(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    module = runpy.run_path(str(SCRIPT))
    run_experiment = module["run_synthetic_temperature_experiment"]
    output_dir = tmp_path / "experiment"
    output_dir.mkdir()
    artifact_names = (
        "temperature.csv",
        "temperature-windows.jsonl",
        "temperature-evaluation.json",
        "temperature-manifest.json",
    )
    previous_contents = {name: f"previous {name}" for name in artifact_names}
    for name, contents in previous_contents.items():
        (output_dir / name).write_text(contents, encoding="utf-8")

    def reject_staged_manifest(_manifest_path: Path) -> dict[str, object]:
        raise ValueError("simulated manifest validation failure")

    run_experiment.__globals__["verify_synthetic_temperature_manifest"] = (
        reject_staged_manifest
    )
    with pytest.raises(ValueError, match="simulated manifest validation failure"):
        run_experiment(
            output_dir,
            seed=42,
            buoy_count=2,
            samples_per_buoy=20,
            interval_seconds=60,
            start=datetime(2026, 1, 1, tzinfo=timezone.utc),
            window_size=4,
            horizon=2,
        )

    assert {
        name: (output_dir / name).read_text(encoding="utf-8")
        for name in artifact_names
    } == previous_contents
    assert list(output_dir.glob(".temperature-experiment-*")) == []


def test_end_to_end_experiment_is_reproducible(tmp_path: Path) -> None:
    output_dirs = [tmp_path / "first", tmp_path / "second"]
    reports = []
    for output_dir in output_dirs:
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--output-dir",
                str(output_dir),
                "--seed",
                "42",
                "--buoys",
                "2",
                "--samples",
                "20",
                "--interval-seconds",
                "60",
                "--start",
                "2026-01-01T00:00:00Z",
                "--window-size",
                "4",
                "--horizon",
                "2",
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        dataset = output_dir / "temperature.csv"
        windows = output_dir / "temperature-windows.jsonl"
        report_path = output_dir / "temperature-evaluation.json"
        manifest_path = output_dir / "temperature-manifest.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert report["data_origin"] == "synthetic"
        assert report["experiment_configuration"] == {
            "seed": 42,
            "buoy_count": 2,
            "samples_per_buoy": 20,
            "sampling_interval_seconds": 60,
            "start": "2026-01-01T00:00:00+00:00",
            "window_size": 4,
            "horizon": 2,
        }
        assert report["dataset_artifact"] == {
            "format": "synthetic-temperature-csv-v2",
            "sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        }
        model_sha256 = hashlib.sha256(
            json.dumps(
                report["model"], sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest()
        assert report["model_artifact"] == {
            "format": "tidewatch-linear-model-json-v1",
            "sha256": model_sha256,
        }
        assert manifest["artifact_manifest_schema_version"] == 1
        assert manifest["experiment_id"] == report["experiment_id"]
        assert manifest["model_artifact"] == report["model_artifact"]
        assert manifest["artifacts"]["dataset"]["sha256"] == hashlib.sha256(
            dataset.read_bytes()
        ).hexdigest()
        assert manifest["artifacts"]["windows"]["sha256"] == hashlib.sha256(
            windows.read_bytes()
        ).hexdigest()
        assert manifest["artifacts"]["report"]["sha256"] == hashlib.sha256(
            report_path.read_bytes()
        ).hexdigest()
        assert report["window_artifact"]["window_size"] == 4
        assert report["window_artifact"]["horizon"] == 2
        assert report["metrics"]["train"]["samples"] == 44
        assert report["metrics"]["validation"]["samples"] == 16
        assert report["window_generation"] == {
            "input_rows": 80,
            "series_count": 4,
            "cadence_gaps": 0,
            "windows_emitted": 60,
        }
        assert len(windows.read_text(encoding="utf-8").splitlines()) == 60
        reports.append(
            (
                dataset.read_bytes(),
                windows.read_bytes(),
                report_path.read_bytes(),
                manifest_path.read_bytes(),
            )
        )

    assert reports[0] == reports[1]
