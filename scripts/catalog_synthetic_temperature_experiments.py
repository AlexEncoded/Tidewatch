"""List verified synthetic temperature experiments beneath a directory."""

import argparse
from collections.abc import Sequence
import json
import os
from pathlib import Path
import tempfile

from verify_synthetic_temperature_manifest import (
    load_verified_synthetic_temperature_manifest,
)


MANIFEST_NAME = "temperature-manifest.json"


def write_catalog_atomically(path: Path, catalog: dict[str, object]) -> None:
    """Write a complete catalog snapshot without exposing a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as destination:
            temporary_path = Path(destination.name)
            destination.write(json.dumps(catalog, indent=2, sort_keys=True) + "\n")
            destination.flush()
            os.fsync(destination.fileno())
        temporary_path.replace(path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def verify_catalog_snapshot(path: Path, catalog: dict[str, object]) -> None:
    """Require a saved JSON snapshot to equal the current verified catalog."""
    try:
        snapshot = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read catalog snapshot {path}: {exc}") from exc
    if snapshot != catalog:
        raise ValueError(f"catalog snapshot does not match current experiments: {path}")


def catalog_synthetic_temperature_experiments(root: Path) -> dict[str, object]:
    """Return a stable catalog of every valid experiment manifest under root."""
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"catalog root is not a directory: {root}")

    experiments = []
    for manifest_path in sorted(root.rglob(MANIFEST_NAME)):
        relative_path = manifest_path.relative_to(root).as_posix()
        try:
            verified = load_verified_synthetic_temperature_manifest(manifest_path)
            manifest = verified["manifest"]
            report = verified["report"]
            if not isinstance(manifest, dict) or not isinstance(report, dict):
                raise ValueError("verified manifest snapshots are missing")
            dataset_seed = int(report["dataset_seed"])
            dataset_version = report["dataset_version"]
            window_artifact = report["window_artifact"]
            window_version = window_artifact["window_schema_version"]
            report_version = report["experiment_report_schema_version"]
            model_version = report["model"]["version"]
            configuration = report["experiment_configuration"]
            if not isinstance(dataset_version, (str, int)) or not isinstance(
                model_version, str
            ):
                raise ValueError("dataset or model version has an invalid type")
            if not isinstance(window_version, int) or not isinstance(report_version, int):
                raise ValueError("window or report schema version has an invalid type")
            if not isinstance(configuration, dict):
                raise ValueError("experiment configuration must be an object")
        except ValueError as exc:
            raise ValueError(f"invalid manifest {relative_path}: {exc}") from exc
        except (KeyError, OSError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(
                f"invalid manifest {relative_path}: missing or unreadable catalog metadata ({exc})"
            ) from exc
        experiments.append(
            {
                "manifest": manifest_path.relative_to(root).as_posix(),
                "experiment_id": verified["experiment_id"],
                "configuration": configuration,
                "dataset": {
                    "format": manifest["artifacts"]["dataset"]["format"],
                    "version": dataset_version,
                    "seed": dataset_seed,
                    "sha256": manifest["artifacts"]["dataset"]["sha256"],
                },
                "windows": {
                    "format": manifest["artifacts"]["windows"]["format"],
                    "version": window_version,
                    "sha256": manifest["artifacts"]["windows"]["sha256"],
                },
                "report": {
                    "format": manifest["artifacts"]["report"]["format"],
                    "version": report_version,
                    "sha256": manifest["artifacts"]["report"]["sha256"],
                },
                "model": {
                    "format": manifest["model_artifact"]["format"],
                    "version": model_version,
                    "sha256": verified["model_sha256"],
                },
            }
        )

    return {"catalog_schema_version": 3, "experiments": experiments}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    snapshot_group = parser.add_mutually_exclusive_group()
    snapshot_group.add_argument(
        "--output", type=Path, help="atomically write a catalog JSON snapshot"
    )
    snapshot_group.add_argument(
        "--verify-output",
        type=Path,
        help="check that a saved catalog snapshot matches current experiments",
    )
    args = parser.parse_args(argv)
    try:
        catalog = catalog_synthetic_temperature_experiments(args.root)
        if args.output is not None:
            write_catalog_atomically(args.output, catalog)
        elif args.verify_output is not None:
            verify_catalog_snapshot(args.verify_output, catalog)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.output is None and args.verify_output is None:
        print(json.dumps(catalog, indent=2, sort_keys=True))
    elif args.output is not None:
        print(f"Catalog: {args.output}")
    else:
        print(f"Catalog snapshot is current: {args.verify_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
