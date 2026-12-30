from datetime import datetime, timezone
import json
from pathlib import Path
import runpy
import sqlite3

import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"


def _register_function(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    return runpy.run_path(
        str(SCRIPTS / "register_synthetic_temperature_experiments.py")
    )["register_synthetic_temperature_experiments"]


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


def test_registry_records_verified_experiment_and_artifact_versions(
    tmp_path: Path, monkeypatch
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "one-run", 42, monkeypatch)

    result = _register_function(monkeypatch)(experiment_root, database_path)

    assert result == {"registered": 1, "unchanged": 0}
    with sqlite3.connect(database_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        experiment = connection.execute(
            "SELECT manifest_path, configuration_json FROM experiments"
        ).fetchone()
        artifacts = connection.execute(
            "SELECT role, format, version, sha256, artifact_path "
            "FROM experiment_artifacts ORDER BY role"
        ).fetchall()

    assert experiment[0] == "one-run/temperature-manifest.json"
    assert '"seed": 42' in experiment[1]
    assert [artifact[0] for artifact in artifacts] == [
        "dataset",
        "model",
        "report",
        "windows",
    ]
    assert all(len(artifact[3]) == 64 for artifact in artifacts)
    model_path = next(artifact[4] for artifact in artifacts if artifact[0] == "model")
    report_path = next(artifact[4] for artifact in artifacts if artifact[0] == "report")
    assert model_path == report_path


def test_registry_registration_is_idempotent(
    tmp_path: Path, monkeypatch
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "one-run", 42, monkeypatch)
    register = _register_function(monkeypatch)

    assert register(experiment_root, database_path) == {"registered": 1, "unchanged": 0}
    assert register(experiment_root, database_path) == {"registered": 0, "unchanged": 1}


def test_registry_cli_reports_registration_counts(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "one-run", 42, monkeypatch)
    monkeypatch.syspath_prepend(str(SCRIPTS))
    main = runpy.run_path(
        str(SCRIPTS / "register_synthetic_temperature_experiments.py")
    )["main"]

    assert main(["--root", str(experiment_root), "--database", str(database_path)]) == 0
    assert capsys.readouterr().out == "Registered 1 experiment(s); 0 already registered.\n"


def test_registry_cli_lists_registered_artifacts_as_json(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "one-run", 42, monkeypatch)
    module = runpy.run_path(
        str(SCRIPTS / "register_synthetic_temperature_experiments.py")
    )
    module["register_synthetic_temperature_experiments"](experiment_root, database_path)
    database_before_list = database_path.read_bytes()

    assert module["main"](["--list", "--database", str(database_path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert database_path.read_bytes() == database_before_list

    assert result["registry_schema_version"] == 1
    assert len(result["experiments"]) == 1
    assert result["experiments"][0]["experiment_id"]
    assert {artifact["role"] for artifact in result["experiments"][0]["artifacts"]} == {
        "dataset",
        "model",
        "report",
        "windows",
    }


def test_registry_verification_accepts_unchanged_registered_artifacts(
    tmp_path: Path, monkeypatch
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "one-run", 42, monkeypatch)
    module = runpy.run_path(
        str(SCRIPTS / "register_synthetic_temperature_experiments.py")
    )
    module["register_synthetic_temperature_experiments"](experiment_root, database_path)

    result = module["verify_registered_synthetic_temperature_experiments"](
        experiment_root, database_path
    )

    assert result == {"verified_experiments": 1, "verified_artifacts": 4}


def test_registry_verification_rejects_changed_artifact_file(
    tmp_path: Path, monkeypatch
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "one-run", 42, monkeypatch)
    module = runpy.run_path(
        str(SCRIPTS / "register_synthetic_temperature_experiments.py")
    )
    module["register_synthetic_temperature_experiments"](experiment_root, database_path)
    dataset_path = experiment_root / "one-run" / "temperature.csv"
    dataset_path.write_text("changed data\n", encoding="utf-8")

    with pytest.raises(ValueError, match="SHA-256 does not match"):
        module["verify_registered_synthetic_temperature_experiments"](
            experiment_root, database_path
        )


def test_registry_verification_rejects_unregistered_archive_experiment(
    tmp_path: Path, monkeypatch
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "one-run", 42, monkeypatch)
    module = runpy.run_path(
        str(SCRIPTS / "register_synthetic_temperature_experiments.py")
    )
    module["register_synthetic_temperature_experiments"](experiment_root, database_path)
    _create_experiment(experiment_root, "new-run", 43, monkeypatch)

    with pytest.raises(ValueError, match=r"unregistered: \["):
        module["verify_registered_synthetic_temperature_experiments"](
            experiment_root, database_path
        )


def test_registry_rejects_conflicting_id_without_partial_registration(
    tmp_path: Path, monkeypatch
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "z-run", 42, monkeypatch)
    register = _register_function(monkeypatch)
    register(experiment_root, database_path)
    _create_experiment(experiment_root, "a-run", 43, monkeypatch)

    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "UPDATE experiments SET manifest_sha256 = ?",
            ("0" * 64,),
        )

    with pytest.raises(ValueError, match="different manifest content"):
        register(experiment_root, database_path)

    with sqlite3.connect(database_path) as connection:
        paths = connection.execute(
            "SELECT manifest_path FROM experiments ORDER BY manifest_path"
        ).fetchall()
    assert paths == [("z-run/temperature-manifest.json",)]


def test_registry_rejects_unsupported_schema_version(
    tmp_path: Path, monkeypatch
) -> None:
    experiment_root = tmp_path / "experiments"
    database_path = tmp_path / "registry.sqlite"
    _create_experiment(experiment_root, "one-run", 42, monkeypatch)
    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA user_version = 99")

    with pytest.raises(ValueError, match="unsupported registry schema version: 99"):
        _register_function(monkeypatch)(experiment_root, database_path)
