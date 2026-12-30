"""Register verified synthetic temperature experiments in a local SQLite index."""

import argparse
from collections.abc import Sequence
import hashlib
import json
from pathlib import Path
import sqlite3

from catalog_synthetic_temperature_experiments import (
    catalog_synthetic_temperature_experiments,
)


REGISTRY_SCHEMA_VERSION = 1


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _initialize_registry(connection: sqlite3.Connection) -> None:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version not in (0, REGISTRY_SCHEMA_VERSION):
        raise ValueError(f"unsupported registry schema version: {version}")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS experiments (
            experiment_id TEXT PRIMARY KEY,
            manifest_path TEXT NOT NULL,
            manifest_sha256 TEXT NOT NULL,
            configuration_json TEXT NOT NULL,
            registered_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS experiment_artifacts (
            experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id),
            role TEXT NOT NULL,
            format TEXT NOT NULL,
            version TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            artifact_path TEXT NOT NULL,
            PRIMARY KEY (experiment_id, role)
        )
        """
    )
    connection.execute(f"PRAGMA user_version = {REGISTRY_SCHEMA_VERSION}")


def register_synthetic_temperature_experiments(
    root: Path, database_path: Path
) -> dict[str, int]:
    """Atomically register all verified experiments beneath root."""
    root = root.resolve()
    catalog = catalog_synthetic_temperature_experiments(root)
    database_path = database_path.resolve()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    registered = 0
    unchanged = 0

    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        _initialize_registry(connection)
        for entry in catalog["experiments"]:
            manifest_relative = entry["manifest"]
            manifest_path = root / manifest_relative
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_sha256 = _sha256_file(manifest_path)
            existing = connection.execute(
                "SELECT manifest_sha256 FROM experiments WHERE experiment_id = ?",
                (entry["experiment_id"],),
            ).fetchone()
            if existing is not None:
                if existing[0] != manifest_sha256:
                    raise ValueError(
                        "registered experiment ID has different manifest content: "
                        f"{entry['experiment_id']}"
                    )
                unchanged += 1
                continue

            connection.execute(
                """
                INSERT INTO experiments (
                    experiment_id, manifest_path, manifest_sha256, configuration_json
                ) VALUES (?, ?, ?, ?)
                """,
                (
                    entry["experiment_id"],
                    manifest_relative,
                    manifest_sha256,
                    json.dumps(entry["configuration"], sort_keys=True),
                ),
            )
            artifact_records = []
            for role in ("dataset", "windows", "report"):
                metadata = entry[role]
                manifest_metadata = manifest["artifacts"][role]
                artifact_records.append(
                    (
                        entry["experiment_id"],
                        role,
                        metadata["format"],
                        str(metadata["version"]),
                        metadata["sha256"],
                        (Path(manifest_relative).parent / manifest_metadata["path"]).as_posix(),
                    )
                )
            model = entry["model"]
            artifact_records.append(
                (
                    entry["experiment_id"],
                    "model",
                    model["format"],
                    model["version"],
                    model["sha256"],
                    (
                        Path(manifest_relative).parent
                        / manifest["artifacts"]["report"]["path"]
                    ).as_posix(),
                )
            )
            connection.executemany(
                """
                INSERT INTO experiment_artifacts (
                    experiment_id, role, format, version, sha256, artifact_path
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                artifact_records,
            )
            registered += 1

    return {"registered": registered, "unchanged": unchanged}


def list_registered_synthetic_temperature_experiments(
    database_path: Path,
) -> dict[str, object]:
    """Return a stable JSON-ready snapshot of the local registry."""
    database_path = database_path.resolve()
    if not database_path.is_file():
        raise ValueError(f"registry database does not exist: {database_path}")
    with sqlite3.connect(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != REGISTRY_SCHEMA_VERSION:
            raise ValueError(f"unsupported registry schema version: {version}")
        experiments = []
        rows = connection.execute(
            "SELECT experiment_id, manifest_path, manifest_sha256, "
            "configuration_json, registered_at FROM experiments "
            "ORDER BY experiment_id"
        ).fetchall()
        for experiment_id, manifest_path, manifest_sha256, config_json, registered_at in rows:
            artifacts = connection.execute(
                "SELECT role, format, version, sha256, artifact_path "
                "FROM experiment_artifacts WHERE experiment_id = ? ORDER BY role",
                (experiment_id,),
            ).fetchall()
            experiments.append(
                {
                    "experiment_id": experiment_id,
                    "manifest_path": manifest_path,
                    "manifest_sha256": manifest_sha256,
                    "configuration": json.loads(config_json),
                    "registered_at": registered_at,
                    "artifacts": [
                        {
                            "role": role,
                            "format": artifact_format,
                            "version": artifact_version,
                            "sha256": artifact_sha256,
                            "path": artifact_path,
                        }
                        for (
                            role,
                            artifact_format,
                            artifact_version,
                            artifact_sha256,
                            artifact_path,
                        ) in artifacts
                    ],
                }
            )
    return {"registry_schema_version": version, "experiments": experiments}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--root", type=Path)
    mode.add_argument("--list", action="store_true", dest="list_registry")
    parser.add_argument("--database", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.list_registry:
            result = list_registered_synthetic_temperature_experiments(args.database)
        else:
            result = register_synthetic_temperature_experiments(args.root, args.database)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))
    if args.list_registry:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(
            f"Registered {result['registered']} experiment(s); "
            f"{result['unchanged']} already registered."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
