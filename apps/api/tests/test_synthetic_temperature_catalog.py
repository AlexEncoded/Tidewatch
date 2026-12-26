import hashlib
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import runpy

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"


def _catalog_function(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return runpy.run_path(
        str(SCRIPTS / "catalog_synthetic_temperature_experiments.py")
    )["catalog_synthetic_temperature_experiments"]


def _create_experiment(root: Path, name: str, seed: int, monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(SCRIPTS))
    run_experiment = runpy.run_path(
        str(SCRIPTS / "run_synthetic_temperature_experiment.py")
    )["run_synthetic_temperature_experiment"]
    run_experiment(
        root / name,
        seed=seed,
        buoy_count=2,
        samples_per_buoy=20,
        interval_seconds=60,
        start=datetime(2026, 1, 1, tzinfo=timezone.utc),
        window_size=4,
        horizon=2,
    )


def test_catalog_lists_verified_experiments_in_stable_order(
    tmp_path: Path, monkeypatch
) -> None:
    _create_experiment(tmp_path, "z-run", 43, monkeypatch)
    _create_experiment(tmp_path, "a-run", 42, monkeypatch)

    catalog = _catalog_function(monkeypatch)(tmp_path)

    assert catalog["catalog_schema_version"] == 3
    assert [entry["manifest"] for entry in catalog["experiments"]] == [
        "a-run/temperature-manifest.json",
        "z-run/temperature-manifest.json",
    ]
    assert catalog["experiments"][0]["dataset"]["seed"] == 42
    assert catalog["experiments"][0]["configuration"] == {
        "seed": 42,
        "buoy_count": 2,
        "samples_per_buoy": 20,
        "sampling_interval_seconds": 60,
        "start": "2026-01-01T00:00:00+00:00",
        "window_size": 4,
        "horizon": 2,
    }
    assert catalog["experiments"][0]["windows"] == {
        "format": "synthetic-temperature-windows-jsonl-v2",
        "version": 2,
        "sha256": hashlib.sha256(
            (tmp_path / "a-run" / "temperature-windows.jsonl").read_bytes()
        ).hexdigest(),
    }
    assert catalog["experiments"][0]["report"] == {
        "format": "temperature-evaluation-json-v2",
        "version": 2,
        "sha256": hashlib.sha256(
            (tmp_path / "a-run" / "temperature-evaluation.json").read_bytes()
        ).hexdigest(),
    }
    assert catalog["experiments"][0]["model"]["version"] == "linear-last-value-ols-v1"


def test_catalog_uses_the_manifest_snapshot_that_was_verified(
    tmp_path: Path, monkeypatch
) -> None:
    _create_experiment(tmp_path, "one-run", 42, monkeypatch)
    monkeypatch.syspath_prepend(str(SCRIPTS))
    module = runpy.run_path(
        str(SCRIPTS / "catalog_synthetic_temperature_experiments.py")
    )
    verify = module["load_verified_synthetic_temperature_manifest"]

    def mutate_report_after_verification(manifest_path: Path) -> dict[str, object]:
        verified = verify(manifest_path)
        report_path = manifest_path.parent / "temperature-evaluation.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["dataset_version"] = "tampered-after-verification"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        return verified

    module["load_verified_synthetic_temperature_manifest"] = (
        mutate_report_after_verification
    )

    catalog = module["catalog_synthetic_temperature_experiments"](tmp_path)

    assert catalog["experiments"][0]["dataset"]["version"] == "2"


def test_catalog_rejects_an_invalid_experiment_bundle(
    tmp_path: Path, monkeypatch
) -> None:
    _create_experiment(tmp_path, "broken-run", 42, monkeypatch)
    dataset_path = tmp_path / "broken-run" / "temperature.csv"
    dataset_path.write_text("tampered\n", encoding="utf-8")

    with pytest.raises(ValueError, match="invalid manifest broken-run/temperature-manifest.json"):
        _catalog_function(monkeypatch)(tmp_path)


def test_catalog_reports_missing_metadata_with_manifest_path(
    tmp_path: Path, monkeypatch
) -> None:
    _create_experiment(tmp_path, "incomplete-run", 42, monkeypatch)
    experiment_dir = tmp_path / "incomplete-run"
    manifest_path = experiment_dir / "temperature-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report_path = experiment_dir / manifest["artifacts"]["report"]["path"]
    report = json.loads(report_path.read_text(encoding="utf-8"))
    del report["dataset_version"]
    report_path.write_text(json.dumps(report), encoding="utf-8")
    manifest["artifacts"]["report"]["sha256"] = hashlib.sha256(
        report_path.read_bytes()
    ).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(
        ValueError,
        match="invalid manifest incomplete-run/temperature-manifest.json: report dataset version is invalid",
    ):
        _catalog_function(monkeypatch)(tmp_path)


def test_catalog_returns_empty_list_when_root_has_no_manifests(
    tmp_path: Path, monkeypatch
) -> None:
    assert _catalog_function(monkeypatch)(tmp_path) == {
        "catalog_schema_version": 3,
        "experiments": [],
    }


def test_catalog_cli_emits_json(tmp_path: Path, monkeypatch, capsys) -> None:
    _create_experiment(tmp_path, "one-run", 42, monkeypatch)
    main = runpy.run_path(
        str(SCRIPTS / "catalog_synthetic_temperature_experiments.py")
    )["main"]

    assert main(["--root", str(tmp_path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert len(result["experiments"]) == 1
    assert result["experiments"][0]["dataset"]["version"] == "2"


def test_catalog_cli_writes_snapshot_to_output_path(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _create_experiment(tmp_path, "one-run", 42, monkeypatch)
    output_path = tmp_path / "archive" / "catalog.json"
    main = runpy.run_path(
        str(SCRIPTS / "catalog_synthetic_temperature_experiments.py")
    )["main"]

    assert main(["--root", str(tmp_path), "--output", str(output_path)]) == 0

    assert "Catalog:" in capsys.readouterr().out
    snapshot = json.loads(output_path.read_text(encoding="utf-8"))
    assert snapshot["catalog_schema_version"] == 3
    assert len(snapshot["experiments"]) == 1
    assert list(output_path.parent.glob("*.tmp")) == []


def test_catalog_cli_verifies_saved_snapshot_and_rejects_stale_snapshot(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    _create_experiment(tmp_path, "one-run", 42, monkeypatch)
    output_path = tmp_path / "catalog.json"
    main = runpy.run_path(
        str(SCRIPTS / "catalog_synthetic_temperature_experiments.py")
    )["main"]
    assert main(["--root", str(tmp_path), "--output", str(output_path)]) == 0

    assert main(["--root", str(tmp_path), "--verify-output", str(output_path)]) == 0
    assert "snapshot is current" in capsys.readouterr().out

    output_path.write_text("{}\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc_info:
        main(["--root", str(tmp_path), "--verify-output", str(output_path)])

    assert exc_info.value.code == 2
    assert "does not match current experiments" in capsys.readouterr().err


def test_catalog_snapshot_failure_preserves_previous_file(
    tmp_path: Path, monkeypatch
) -> None:
    module = runpy.run_path(
        str(SCRIPTS / "catalog_synthetic_temperature_experiments.py")
    )
    write_catalog = module["write_catalog_atomically"]
    output_path = tmp_path / "catalog.json"
    output_path.write_text("previous snapshot\n", encoding="utf-8")
    original_replace = Path.replace

    def fail_snapshot_replace(path: Path, target: Path) -> Path:
        if path.name.startswith(".catalog.json.") and Path(target) == output_path:
            raise OSError("simulated snapshot publication failure")
        return original_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_snapshot_replace)

    with pytest.raises(OSError, match="simulated snapshot publication failure"):
        write_catalog(output_path, {"catalog_schema_version": 3, "experiments": []})

    assert output_path.read_text(encoding="utf-8") == "previous snapshot\n"
    assert list(tmp_path.glob(".catalog.json.*.tmp")) == []
