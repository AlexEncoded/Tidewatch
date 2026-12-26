"""Verify the files and lineage recorded by a synthetic experiment manifest."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from collections.abc import Sequence
from pathlib import Path

from synthetic_temperature_identity import (
    canonical_json_sha256,
    synthetic_temperature_experiment_id,
    window_experiment_id,
)


ARTIFACT_KEYS = ("dataset", "windows", "report")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
PREDICTOR_NAMES = ("persistence", "window_mean", "linear_last_value")
SUPPORTED_REPORT_SCHEMA_VERSION = 2
SUPPORTED_WINDOW_SCHEMA_VERSION = 2


def _validate_metric_summary(value: object, label: str) -> int:
    """Validate one split or anomaly group's aggregate metrics."""
    if not isinstance(value, dict) or set(value) != {"samples", *PREDICTOR_NAMES}:
        raise ValueError(f"{label} metric fields are invalid")
    samples = value["samples"]
    if type(samples) is not int or samples < 1:
        raise ValueError(f"{label} sample count is invalid")
    for predictor in PREDICTOR_NAMES:
        metrics = value[predictor]
        if not isinstance(metrics, dict) or set(metrics) != {
            "mae_celsius",
            "rmse_celsius",
        }:
            raise ValueError(f"{label} {predictor} metric fields are invalid")
        for field in ("mae_celsius", "rmse_celsius"):
            metric = metrics[field]
            if (
                type(metric) not in (int, float)
                or not math.isfinite(metric)
                or metric < 0
            ):
                raise ValueError(f"{label} {predictor} {field} is invalid")
        mae = metrics["mae_celsius"]
        rmse = metrics["rmse_celsius"]
        if rmse < mae and not math.isclose(
            rmse, mae, rel_tol=1e-12, abs_tol=1e-12
        ):
            raise ValueError(f"{label} {predictor} RMSE is below MAE")
    return samples


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_json(path: Path) -> dict[str, object]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON file {path} must contain an object")
    return value


def load_verified_synthetic_temperature_manifest(
    manifest_path: Path,
) -> dict[str, object]:
    """Verify artifact hashes and return the validated in-memory snapshots."""
    manifest_directory = manifest_path.parent.resolve()
    try:
        resolved_manifest_path = manifest_path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError("manifest file does not exist or cannot be resolved") from exc
    if resolved_manifest_path.parent != manifest_directory:
        raise ValueError("manifest path must stay in its directory")
    if not resolved_manifest_path.is_file():
        raise ValueError("manifest path is not a file")
    manifest = _load_json(resolved_manifest_path)
    manifest_schema_version = manifest.get("artifact_manifest_schema_version")
    if type(manifest_schema_version) is not int or manifest_schema_version != 1:
        raise ValueError("unsupported artifact manifest schema version")

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict):
        raise ValueError("manifest artifacts must be an object")
    if set(artifacts) != set(ARTIFACT_KEYS):
        raise ValueError(
            "manifest must contain exactly dataset, windows, and report artifacts"
        )

    verified_paths: dict[str, Path] = {}
    artifact_names: set[str] = set()
    for key in ARTIFACT_KEYS:
        artifact = artifacts.get(key)
        if not isinstance(artifact, dict):
            raise ValueError(f"manifest is missing the {key} artifact")
        relative_path = artifact.get("path")
        if (
            not isinstance(relative_path, str)
            or not relative_path
            or relative_path in {".", ".."}
            or "/" in relative_path
            or "\\" in relative_path
        ):
            raise ValueError(f"manifest {key} path must be a plain file name")
        if relative_path in artifact_names:
            raise ValueError("manifest artifact paths must be unique")
        artifact_names.add(relative_path)
        expected_hash = artifact.get("sha256")
        if not isinstance(expected_hash, str) or not SHA256_PATTERN.fullmatch(expected_hash):
            raise ValueError(f"manifest {key} SHA-256 is invalid")
        artifact_path = manifest_directory / relative_path
        try:
            artifact_path = artifact_path.resolve(strict=True)
        except (OSError, RuntimeError):
            raise ValueError(f"manifest {key} artifact does not exist: {relative_path}")
        if artifact_path.parent != manifest_directory:
            raise ValueError(f"manifest {key} path must stay in the manifest directory")
        if not artifact_path.is_file():
            raise ValueError(f"manifest {key} artifact is not a file: {relative_path}")
        if _sha256_file(artifact_path) != expected_hash:
            raise ValueError(f"manifest {key} SHA-256 does not match: {relative_path}")
        verified_paths[key] = artifact_path

    report = _load_json(verified_paths["report"])
    if report.get("data_origin") != "synthetic":
        raise ValueError("report is not marked as synthetic data")
    report_schema_version = report.get("experiment_report_schema_version")
    if (
        type(report_schema_version) is not int
        or report_schema_version != SUPPORTED_REPORT_SCHEMA_VERSION
    ):
        raise ValueError("report schema version is unsupported")
    expected_report_format = f"temperature-evaluation-json-v{report_schema_version}"
    if artifacts["report"].get("format") != expected_report_format:
        raise ValueError("manifest report format does not match the report schema")
    experiment_id = manifest.get("experiment_id")
    if not isinstance(experiment_id, str) or not SHA256_PATTERN.fullmatch(experiment_id):
        raise ValueError("manifest experiment ID must be a SHA-256 hash")
    if report.get("experiment_id") != experiment_id:
        raise ValueError("manifest experiment ID does not match the report")

    report_dataset = report.get("dataset_artifact")
    manifest_dataset = artifacts["dataset"]
    if not isinstance(report_dataset, dict) or any(
        report_dataset.get(field) != manifest_dataset.get(field)
        for field in ("format", "sha256")
    ):
        raise ValueError("manifest dataset metadata does not match the report")
    dataset_version = report.get("dataset_version")
    dataset_seed = report.get("dataset_seed")
    if not isinstance(dataset_version, (str, int)) or isinstance(dataset_version, bool):
        raise ValueError("report dataset version is invalid")
    if not isinstance(dataset_seed, (str, int)) or isinstance(dataset_seed, bool):
        raise ValueError("report dataset seed is invalid")
    try:
        normalized_dataset_seed = int(dataset_seed)
    except ValueError as exc:
        raise ValueError("report dataset seed is invalid") from exc
    if report_dataset.get("format") != f"synthetic-temperature-csv-v{dataset_version}":
        raise ValueError("manifest dataset format does not match the dataset version")

    report_windows = report.get("window_artifact")
    manifest_windows = artifacts["windows"]
    if not isinstance(report_windows, dict) or any(
        report_windows.get(field) != manifest_windows.get(field)
        for field in ("format", "sha256")
    ):
        raise ValueError("manifest window metadata does not match the report")
    window_schema_version = report_windows.get("window_schema_version")
    if (
        type(window_schema_version) is not int
        or window_schema_version != SUPPORTED_WINDOW_SCHEMA_VERSION
    ):
        raise ValueError("report window schema version is unsupported")
    if report_windows.get("format") != (
        f"synthetic-temperature-windows-jsonl-v{window_schema_version}"
    ):
        raise ValueError("manifest window format does not match the window schema")

    report_model = report.get("model")
    report_model_artifact = report.get("model_artifact")
    manifest_model_artifact = manifest.get("model_artifact")
    if not isinstance(report_model, dict) or not isinstance(report_model_artifact, dict):
        raise ValueError("report is missing model artifact metadata")
    expected_model_fields = {
        "version",
        "algorithm",
        "feature",
        "training_samples",
        "intercept_celsius",
        "slope",
    }
    if set(report_model) != expected_model_fields:
        raise ValueError("report model fields are invalid")
    if (
        report_model["version"] != "linear-last-value-ols-v1"
        or report_model["algorithm"] != "ordinary_least_squares_one_lag"
        or report_model["feature"] != "last_input_temperature_celsius"
    ):
        raise ValueError("report model definition is unsupported")
    training_samples = report_model["training_samples"]
    if type(training_samples) is not int or training_samples < 1:
        raise ValueError("report model training sample count is invalid")
    for field in ("intercept_celsius", "slope"):
        value = report_model[field]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"report model {field} is invalid")
    metrics = report.get("metrics")
    if (
        not isinstance(metrics, dict)
        or "train" not in metrics
        or not set(metrics).issubset({"train", "validation"})
    ):
        raise ValueError("report split metrics are invalid")
    split_sample_counts = {
        split: _validate_metric_summary(summary, f"report {split}")
        for split, summary in metrics.items()
    }
    if report_model["training_samples"] != split_sample_counts["train"]:
        raise ValueError("report model training sample count does not match train metrics")

    anomaly_metrics = report.get("metrics_by_target_anomaly")
    if not isinstance(anomaly_metrics, dict) or set(anomaly_metrics) != set(metrics):
        raise ValueError("report anomaly metric splits are invalid")
    for split, groups in anomaly_metrics.items():
        if not isinstance(groups, dict) or not groups or not set(groups).issubset(
            {"normal", "anomaly"}
        ):
            raise ValueError(f"report {split} anomaly groups are invalid")
        group_sample_count = sum(
            _validate_metric_summary(summary, f"report {split} {group}")
            for group, summary in groups.items()
        )
        if group_sample_count != split_sample_counts[split]:
            raise ValueError(f"report {split} anomaly sample counts do not match metrics")
        split_summary = metrics[split]
        sample_count = split_sample_counts[split]
        for predictor in PREDICTOR_NAMES:
            weighted_mae = sum(
                groups[group][predictor]["mae_celsius"]
                * groups[group]["samples"]
                for group in groups
            ) / sample_count
            weighted_rmse = math.sqrt(
                sum(
                    groups[group][predictor]["rmse_celsius"] ** 2
                    * groups[group]["samples"]
                    for group in groups
                )
                / sample_count
            )
            if not math.isclose(
                split_summary[predictor]["mae_celsius"],
                weighted_mae,
                rel_tol=1e-12,
                abs_tol=1e-12,
            ) or not math.isclose(
                split_summary[predictor]["rmse_celsius"],
                weighted_rmse,
                rel_tol=1e-12,
                abs_tol=1e-12,
            ):
                raise ValueError(
                    f"report {split} aggregate metrics do not match anomaly groups"
                )

    validation = metrics.get("validation")
    validation_summary = report.get("validation_summary")
    if validation is None:
        if validation_summary is not None:
            raise ValueError("report validation summary exists without validation metrics")
    else:
        expected_summary_fields = {
            "samples",
            "lowest_mae_predictor",
            "lowest_rmse_predictor",
            "linear_mae_skill_vs_persistence",
        }
        if not isinstance(validation_summary, dict) or set(validation_summary) != expected_summary_fields:
            raise ValueError("report validation summary fields are invalid")
        if (
            type(validation_summary["samples"]) is not int
            or validation_summary["samples"] != split_sample_counts["validation"]
        ):
            raise ValueError("report validation summary sample count is invalid")
        for metric_field, summary_field in (
            ("mae_celsius", "lowest_mae_predictor"),
            ("rmse_celsius", "lowest_rmse_predictor"),
        ):
            winner = min(
                PREDICTOR_NAMES,
                key=lambda predictor: validation[predictor][metric_field],
            )
            if validation_summary[summary_field] != winner:
                raise ValueError(f"report validation {summary_field} is invalid")
        persistence_mae = validation["persistence"]["mae_celsius"]
        linear_mae = validation["linear_last_value"]["mae_celsius"]
        expected_skill = (
            None if persistence_mae == 0 else 1 - linear_mae / persistence_mae
        )
        actual_skill = validation_summary["linear_mae_skill_vs_persistence"]
        if expected_skill is None:
            if actual_skill is not None:
                raise ValueError("report validation model skill is invalid")
        elif (
            type(actual_skill) not in (int, float)
            or not math.isfinite(actual_skill)
            or not math.isclose(actual_skill, expected_skill, rel_tol=1e-12, abs_tol=1e-12)
        ):
            raise ValueError("report validation model skill is invalid")
    if report_model_artifact.get("format") != "tidewatch-linear-model-json-v1":
        raise ValueError("report model artifact format is unsupported")
    calculated_model_hash = canonical_json_sha256(report_model)
    if (
        report_model_artifact.get("sha256") != calculated_model_hash
        or report_model_artifact != manifest_model_artifact
    ):
        raise ValueError("manifest model fingerprint does not match the report model")

    configuration = report.get("experiment_configuration")
    if not isinstance(configuration, dict):
        raise ValueError("report experiment configuration is missing")
    expected_configuration_keys = {
        "seed",
        "buoy_count",
        "samples_per_buoy",
        "sampling_interval_seconds",
        "start",
        "window_size",
        "horizon",
    }
    if set(configuration) != expected_configuration_keys:
        raise ValueError("experiment configuration fields are invalid")
    if type(configuration["seed"]) is not int or configuration["seed"] != normalized_dataset_seed:
        raise ValueError("experiment configuration seed does not match the dataset")
    for field, minimum in (
        ("buoy_count", 1),
        ("samples_per_buoy", 2),
        ("sampling_interval_seconds", 1),
        ("window_size", 1),
        ("horizon", 1),
    ):
        value = configuration[field]
        if type(value) is not int or value < minimum:
            raise ValueError(f"experiment configuration {field} is invalid")
    try:
        configured_start = datetime.fromisoformat(
            configuration["start"].replace("Z", "+00:00")
        )
    except (AttributeError, ValueError) as exc:
        raise ValueError("experiment configuration start is invalid") from exc
    if (
        configured_start.tzinfo is None
        or configured_start.utcoffset() is None
        or configured_start.astimezone(timezone.utc).isoformat(timespec="seconds")
        != configuration["start"]
    ):
        raise ValueError("experiment configuration start is not normalized UTC")
    for field in ("sampling_interval_seconds", "window_size", "horizon"):
        if configuration[field] != report_windows.get(field):
            raise ValueError(
                f"experiment configuration {field} does not match window metadata"
            )
    calculated_window_experiment_id = window_experiment_id(
        dataset_sha256=report_windows["sha256"],
        dataset_version=dataset_version,
        dataset_seed=dataset_seed,
        window_artifact=report_windows,
        model=report_model,
        model_sha256=calculated_model_hash,
    )
    calculated_experiment_id = synthetic_temperature_experiment_id(
        dataset_sha256=report_dataset["sha256"],
        configuration=configuration,
        window_experiment_id=calculated_window_experiment_id,
        model_sha256=calculated_model_hash,
    )
    if calculated_experiment_id != experiment_id:
        raise ValueError("experiment ID does not match calculated lineage")

    return {
        "experiment_id": experiment_id,
        "verified_artifacts": len(verified_paths),
        "model_sha256": calculated_model_hash,
        "manifest": manifest,
        "report": report,
    }


def verify_synthetic_temperature_manifest(manifest_path: Path) -> dict[str, object]:
    """Verify a manifest and return its stable public verification summary."""
    verified = load_verified_synthetic_temperature_manifest(manifest_path)
    return {
        "experiment_id": verified["experiment_id"],
        "verified_artifacts": verified["verified_artifacts"],
        "model_sha256": verified["model_sha256"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = verify_synthetic_temperature_manifest(args.manifest)
    except ValueError as exc:
        parser.error(str(exc))
    print(
        f"Verified {result['verified_artifacts']} artifacts; "
        f"experiment_id={result['experiment_id']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
