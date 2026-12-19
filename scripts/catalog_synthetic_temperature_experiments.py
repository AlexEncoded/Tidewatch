"""List verified synthetic temperature experiments beneath a directory."""

import argparse
from collections.abc import Sequence
import json
from pathlib import Path

from verify_synthetic_temperature_manifest import (
    verify_synthetic_temperature_manifest,
)


MANIFEST_NAME = "temperature-manifest.json"


def catalog_synthetic_temperature_experiments(root: Path) -> dict[str, object]:
    """Return a stable catalog of every valid experiment manifest under root."""
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"catalog root is not a directory: {root}")

    experiments = []
    for manifest_path in sorted(root.rglob(MANIFEST_NAME)):
        relative_path = manifest_path.relative_to(root).as_posix()
        try:
            verified = verify_synthetic_temperature_manifest(manifest_path)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            report_path = manifest_path.parent / manifest["artifacts"]["report"]["path"]
            report = json.loads(report_path.read_text(encoding="utf-8"))
            dataset_seed = int(report["dataset_seed"])
            dataset_version = report["dataset_version"]
            window_artifact = report["window_artifact"]
            window_version = window_artifact["window_schema_version"]
            report_version = report["experiment_report_schema_version"]
            model_version = report["model"]["version"]
            if not isinstance(dataset_version, (str, int)) or not isinstance(
                model_version, str
            ):
                raise ValueError("dataset or model version has an invalid type")
            if not isinstance(window_version, int) or not isinstance(report_version, int):
                raise ValueError("window or report schema version has an invalid type")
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

    return {"catalog_schema_version": 2, "experiments": experiments}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        catalog = catalog_synthetic_temperature_experiments(args.root)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(catalog, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
