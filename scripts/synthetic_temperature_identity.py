"""Canonical identifiers for reproducible synthetic temperature experiments."""

import hashlib
import json


def canonical_json_sha256(value: object) -> str:
    """Hash a JSON value using the experiment pipeline's canonical encoding."""
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def window_experiment_id(
    *,
    dataset_sha256: str,
    dataset_version: object,
    dataset_seed: object,
    window_artifact: dict[str, object],
    model: dict[str, object],
    model_sha256: str,
) -> str:
    return canonical_json_sha256(
        {
            "dataset_sha256": dataset_sha256,
            "dataset_version": dataset_version,
            "dataset_seed": dataset_seed,
            "window_artifact": window_artifact,
            "model": model,
            "model_sha256": model_sha256,
        }
    )


def synthetic_temperature_experiment_id(
    *,
    dataset_sha256: str,
    configuration: dict[str, object],
    window_experiment_id: str,
    model_sha256: str,
) -> str:
    return canonical_json_sha256(
        {
            "dataset_sha256": dataset_sha256,
            "configuration": configuration,
            "window_experiment_id": window_experiment_id,
            "model_sha256": model_sha256,
        }
    )
