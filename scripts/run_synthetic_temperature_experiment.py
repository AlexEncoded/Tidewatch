"""Run the reproducible synthetic temperature pipeline end to end."""

import argparse
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile

from build_synthetic_temperature_windows import (
    WindowBuildStats,
    write_synthetic_temperature_windows,
)
from evaluate_synthetic_temperature_baselines import (
    evaluate_synthetic_temperature_window_file,
)
from generate_synthetic_temperature_dataset import write_synthetic_temperature_dataset
from verify_synthetic_temperature_manifest import (
    verify_synthetic_temperature_manifest,
)


def _parse_start(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("start must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("start must include a timezone")
    return parsed


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _publish_artifacts(staging_dir: Path, final_paths: dict[str, Path]) -> None:
    """Publish the complete artifact set or restore the previously published set."""
    backup_dir = staging_dir / ".previous-artifacts"
    backups: dict[Path, Path] = {}
    published: list[Path] = []
    try:
        for final_path in final_paths.values():
            if final_path.exists():
                backup_dir.mkdir(exist_ok=True)
                backup_path = backup_dir / final_path.name
                final_path.replace(backup_path)
                backups[final_path] = backup_path
        for key, final_path in final_paths.items():
            (staging_dir / final_path.name).replace(final_path)
            published.append(final_path)
    except Exception:
        for final_path in reversed(published):
            final_path.unlink(missing_ok=True)
        for final_path, backup_path in reversed(tuple(backups.items())):
            if backup_path.exists():
                backup_path.replace(final_path)
        raise


def run_synthetic_temperature_experiment(
    output_dir: Path,
    *,
    seed: int,
    buoy_count: int,
    samples_per_buoy: int,
    interval_seconds: int,
    start: datetime,
    window_size: int,
    horizon: int,
) -> dict[str, object]:
    """Generate synthetic readings, stream windows, and evaluate a CPU model."""
    output_dir.mkdir(parents=True, exist_ok=True)
    final_paths = {
        "dataset_path": output_dir / "temperature.csv",
        "windows_path": output_dir / "temperature-windows.jsonl",
        "report_path": output_dir / "temperature-evaluation.json",
        "manifest_path": output_dir / "temperature-manifest.json",
    }
    with tempfile.TemporaryDirectory(
        prefix=".temperature-experiment-", dir=output_dir
    ) as temporary_dir:
        staging_dir = Path(temporary_dir)
        dataset_path = staging_dir / final_paths["dataset_path"].name
        windows_path = staging_dir / final_paths["windows_path"].name
        report_path = staging_dir / final_paths["report_path"].name
        manifest_path = staging_dir / final_paths["manifest_path"].name

        row_count = write_synthetic_temperature_dataset(
            dataset_path,
            seed=seed,
            buoy_count=buoy_count,
            samples_per_buoy=samples_per_buoy,
            interval_seconds=interval_seconds,
            start=start,
        )
        initial_dataset_sha256 = _sha256_file(dataset_path)
        window_stats = WindowBuildStats()
        window_count = write_synthetic_temperature_windows(
            dataset_path,
            windows_path,
            window_size=window_size,
            horizon=horizon,
            stats=window_stats,
        )
        dataset_sha256 = _sha256_file(dataset_path)
        if initial_dataset_sha256 != dataset_sha256:
            raise ValueError("Source dataset changed during window generation")
        report = evaluate_synthetic_temperature_window_file(windows_path)
        configuration = {
            "seed": seed,
            "buoy_count": buoy_count,
            "samples_per_buoy": samples_per_buoy,
            "sampling_interval_seconds": interval_seconds,
            "start": start.astimezone(timezone.utc).isoformat(timespec="seconds"),
            "window_size": window_size,
            "horizon": horizon,
        }
        report["dataset_artifact"] = {
            "format": "synthetic-temperature-csv-v2",
            "sha256": dataset_sha256,
        }
        report["experiment_configuration"] = configuration
        model_sha256 = report["model_artifact"]["sha256"]
        report["experiment_id"] = hashlib.sha256(
            json.dumps(
                {
                    "dataset_sha256": dataset_sha256,
                    "configuration": configuration,
                    "window_experiment_id": report["experiment_id"],
                    "model_sha256": model_sha256,
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        report["window_generation"] = asdict(window_stats)
        with report_path.open("w", encoding="utf-8", newline="\n") as destination:
            destination.write(json.dumps(report, indent=2, sort_keys=True) + "\n")
        manifest = {
            "artifact_manifest_schema_version": 1,
            "experiment_id": report["experiment_id"],
            "artifacts": {
                "dataset": {
                    "path": final_paths["dataset_path"].name,
                    **report["dataset_artifact"],
                },
                "windows": {
                    "path": final_paths["windows_path"].name,
                    **report["window_artifact"],
                },
                "report": {
                    "path": final_paths["report_path"].name,
                    "format": (
                        "temperature-evaluation-json-v"
                        f"{report['experiment_report_schema_version']}"
                    ),
                    "sha256": _sha256_file(report_path),
                },
            },
            "model_artifact": report["model_artifact"],
        }
        with manifest_path.open("w", encoding="utf-8", newline="\n") as destination:
            destination.write(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        verify_synthetic_temperature_manifest(manifest_path)

        # Publish only after every artifact has been generated and validated.
        _publish_artifacts(staging_dir, final_paths)

    return {
        "data_origin": "synthetic",
        "rows": row_count,
        "windows": window_count,
        "window_generation": asdict(window_stats),
        **{key: str(path) for key, path in final_paths.items()},
        "experiment_id": report["experiment_id"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("datasets/generated/temperature-experiment"),
    )
    parser.add_argument("--seed", type=int, default=20261213)
    parser.add_argument("--buoys", type=int, default=3)
    parser.add_argument("--samples", type=int, default=672)
    parser.add_argument("--interval-seconds", type=int, default=900)
    parser.add_argument(
        "--start",
        type=_parse_start,
        default=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    parser.add_argument("--window-size", type=int, default=24)
    parser.add_argument("--horizon", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        result = run_synthetic_temperature_experiment(
            args.output_dir,
            seed=args.seed,
            buoy_count=args.buoys,
            samples_per_buoy=args.samples,
            interval_seconds=args.interval_seconds,
            start=args.start,
            window_size=args.window_size,
            horizon=args.horizon,
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(
        f"Generated {result['rows']} synthetic rows and {result['windows']} windows; "
        f"experiment_id={result['experiment_id']}"
    )
    print(f"Report: {result['report_path']}")
    print(f"Manifest: {result['manifest_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
