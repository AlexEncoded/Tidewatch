import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import runpy

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"


def _create_experiment(output_dir: Path, monkeypatch) -> Path:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    run_experiment = runpy.run_path(
        str(SCRIPTS / "run_synthetic_temperature_experiment.py")
    )["run_synthetic_temperature_experiment"]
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
    return output_dir / "temperature-manifest.json"


def _verify(manifest_path: Path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    verify = runpy.run_path(
        str(SCRIPTS / "verify_synthetic_temperature_manifest.py")
    )["verify_synthetic_temperature_manifest"]
    return verify(manifest_path)


def _write_report_with_matching_hashes(
    manifest_path: Path, manifest: dict[str, object], report: dict[str, object]
) -> None:
    report_path = manifest_path.parent / "temperature-evaluation.json"
    model = report["model"]
    assert isinstance(model, dict)
    model_hash = hashlib.sha256(
        json.dumps(model, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    model_artifact = report["model_artifact"]
    assert isinstance(model_artifact, dict)
    model_artifact["sha256"] = model_hash
    manifest["model_artifact"] = model_artifact
    report_path.write_text(json.dumps(report), encoding="utf-8")
    artifacts = manifest["artifacts"]
    assert isinstance(artifacts, dict)
    report_artifact = artifacts["report"]
    assert isinstance(report_artifact, dict)
    report_artifact["sha256"] = hashlib.sha256(report_path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def test_manifest_verifier_accepts_reproducible_artifacts(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)

    result = _verify(manifest_path, monkeypatch)

    assert result["verified_artifacts"] == 3
    assert result["experiment_id"]
    assert len(result["model_sha256"]) == 64
    assert set(result) == {"experiment_id", "verified_artifacts", "model_sha256"}


def test_manifest_verifier_rejects_boolean_manifest_schema_version(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifact_manifest_schema_version"] = True
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported artifact manifest schema version"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_boolean_report_schema_version(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["experiment_report_schema_version"] = True
    report_path.write_text(json.dumps(report), encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["report"]["sha256"] = hashlib.sha256(
        report_path.read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="report schema version is unsupported"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_unknown_report_schema_version(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report["experiment_report_schema_version"] = 3
    manifest["artifacts"]["report"]["format"] = "temperature-evaluation-json-v3"
    _write_report_with_matching_hashes(manifest_path, manifest, report)

    with pytest.raises(ValueError, match="report schema version is unsupported"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_unknown_window_schema_version(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report["window_artifact"]["window_schema_version"] = 3
    report["window_artifact"]["format"] = "synthetic-temperature-windows-jsonl-v3"
    manifest["artifacts"]["windows"]["format"] = (
        "synthetic-temperature-windows-jsonl-v3"
    )
    _write_report_with_matching_hashes(manifest_path, manifest, report)

    with pytest.raises(ValueError, match="report window schema version is unsupported"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_boolean_model_training_sample_count(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report["model"]["training_samples"] = True
    _write_report_with_matching_hashes(manifest_path, manifest, report)

    with pytest.raises(ValueError, match="training sample count is invalid"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_non_finite_model_coefficients(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report["model"]["slope"] = float("nan")
    _write_report_with_matching_hashes(manifest_path, manifest, report)

    with pytest.raises(ValueError, match="report model slope is invalid"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_non_finite_evaluation_metrics(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report["metrics"]["validation"]["persistence"]["mae_celsius"] = float("nan")
    _write_report_with_matching_hashes(manifest_path, manifest, report)

    with pytest.raises(
        ValueError, match="report validation persistence mae_celsius is invalid"
    ):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_boolean_evaluation_sample_count(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report["metrics"]["train"]["samples"] = True
    _write_report_with_matching_hashes(manifest_path, manifest, report)

    with pytest.raises(ValueError, match="report train sample count is invalid"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_rmse_below_mae(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report["metrics"]["validation"]["persistence"]["mae_celsius"] = 5.0
    report["metrics"]["validation"]["persistence"]["rmse_celsius"] = 1.0
    _write_report_with_matching_hashes(manifest_path, manifest, report)

    with pytest.raises(ValueError, match="RMSE is below MAE"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_split_metrics_inconsistent_with_anomaly_groups(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report["metrics"]["train"]["persistence"]["mae_celsius"] += 1.0
    report["metrics"]["train"]["persistence"]["rmse_celsius"] += 1.0
    _write_report_with_matching_hashes(manifest_path, manifest, report)

    with pytest.raises(
        ValueError, match="aggregate metrics do not match anomaly groups"
    ):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_cli_accepts_manifest(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    main = runpy.run_path(
        str(SCRIPTS / "verify_synthetic_temperature_manifest.py")
    )["main"]

    assert main(["--manifest", str(manifest_path)]) == 0
    assert "Verified 3 artifacts" in capsys.readouterr().out


def test_manifest_verifier_rejects_changed_artifact(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    with (manifest_path.parent / "temperature.csv").open("a", encoding="utf-8") as file:
        file.write("tampered\n")

    with pytest.raises(ValueError, match="dataset SHA-256 does not match"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_paths_outside_manifest_directory(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["dataset"]["path"] = "../temperature.csv"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="plain file name"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_symlink_outside_manifest_directory(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    outside_path = tmp_path / "outside.csv"
    outside_path.write_text("outside artifact", encoding="utf-8")
    link_path = manifest_path.parent / "linked-dataset.csv"
    try:
        link_path.symlink_to(outside_path)
    except OSError as exc:
        pytest.skip(f"symbolic links are unavailable: {exc}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["dataset"]["path"] = link_path.name
    manifest["artifacts"]["dataset"]["sha256"] = hashlib.sha256(
        outside_path.read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="must stay in the manifest directory"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_manifest_symlink_outside_its_directory(
    tmp_path: Path, monkeypatch
) -> None:
    actual_manifest = _create_experiment(tmp_path / "experiment", monkeypatch)
    link_path = tmp_path / "linked-manifest.json"
    try:
        link_path.symlink_to(actual_manifest)
    except OSError as exc:
        pytest.skip(f"symbolic links are unavailable: {exc}")

    with pytest.raises(ValueError, match="manifest path must stay in its directory"):
        _verify(link_path, monkeypatch)


def test_manifest_verifier_rejects_duplicate_artifact_paths(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["windows"]["path"] = manifest["artifacts"]["dataset"]["path"]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="artifact paths must be unique"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_unknown_artifacts(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["extra"] = {}
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="exactly dataset, windows, and report"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_invalid_experiment_id(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["experiment_id"] = "not-a-sha256"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="experiment ID must be a SHA-256 hash"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_report_format_mismatch(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["report"]["format"] = "temperature-evaluation-json-v1"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="report format does not match"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_checks_model_fingerprint(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["model"]["slope"] += 1
    report_path.write_text(json.dumps(report), encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["report"]["sha256"] = hashlib.sha256(
        report_path.read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="model fingerprint does not match"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_recalculates_experiment_lineage(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["experiment_configuration"]["buoy_count"] = 3
    report_path.write_text(json.dumps(report), encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["report"]["sha256"] = hashlib.sha256(
        report_path.read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match="experiment ID does not match calculated lineage"):
        _verify(manifest_path, monkeypatch)


def test_manifest_verifier_rejects_configuration_window_mismatch(
    tmp_path: Path, monkeypatch
) -> None:
    manifest_path = _create_experiment(tmp_path / "experiment", monkeypatch)
    report_path = manifest_path.parent / "temperature-evaluation.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["experiment_configuration"]["horizon"] = 99
    report_path.write_text(json.dumps(report), encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts"]["report"]["sha256"] = hashlib.sha256(
        report_path.read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(
        ValueError,
        match="experiment configuration horizon does not match window metadata",
    ):
        _verify(manifest_path, monkeypatch)
