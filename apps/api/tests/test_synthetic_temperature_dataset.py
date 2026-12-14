import csv
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT_PATH = (
    Path(__file__).resolve().parents[3]
    / "scripts"
    / "generate_synthetic_temperature_dataset.py"
)
SPEC = importlib.util.spec_from_file_location("synthetic_temperature_dataset", SCRIPT_PATH)
DATASET = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DATASET)
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _rows(seed: int = 17) -> list[dict[str, str]]:
    return DATASET.build_synthetic_temperature_rows(
        seed=seed,
        buoy_count=2,
        samples_per_buoy=10,
        interval_seconds=900,
        start=START,
    )


def test_synthetic_dataset_is_reproducible_and_seeded() -> None:
    assert _rows() == _rows()
    assert _rows() != _rows(seed=18)


def test_streaming_rows_match_in_memory_builder_and_yield_lazily() -> None:
    stream = DATASET.iter_synthetic_temperature_rows(
        seed=17,
        buoy_count=2,
        samples_per_buoy=10,
        interval_seconds=900,
        start=START,
    )

    first_two = [next(stream), next(stream)]

    assert first_two == _rows()[:2]
    assert first_two + list(stream) == _rows()


def test_synthetic_dataset_has_chronological_splits_and_explicit_origin() -> None:
    rows = _rows()
    timestamps = [datetime.fromisoformat(row["measured_at"]) for row in rows]
    split_timestamps = {
        split: [
            datetime.fromisoformat(row["measured_at"])
            for row in rows
            if row["split"] == split
        ]
        for split in ("train", "validation")
    }

    assert timestamps == sorted(timestamps)
    assert max(split_timestamps["train"]) < min(split_timestamps["validation"])
    assert {row["data_origin"] for row in rows} == {"synthetic"}
    assert {row["dataset_version"] for row in rows} == {DATASET.DATASET_VERSION}
    assert {row["sensor_channel"] for row in rows} == {"A", "B"}
    assert {row["sampling_interval_seconds"] for row in rows} == {"900"}


def test_synthetic_anomalies_are_labelled_in_both_chronological_splits() -> None:
    anomalies = [row for row in _rows() if row["anomaly"] == "1"]

    assert {row["split"] for row in anomalies} == {"train", "validation"}
    assert all(row["data_origin"] == "synthetic" for row in anomalies)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    (
        ({"buoy_count": 0}, "buoy_count must be at least one"),
        ({"samples_per_buoy": 1}, "samples_per_buoy must be at least two"),
        ({"interval_seconds": 0}, "interval_seconds must be positive"),
        ({"start": datetime(2026, 1, 1)}, "start must include a timezone"),
    ),
)
def test_synthetic_dataset_rejects_invalid_configuration(kwargs, message) -> None:
    arguments = {
        "seed": 1,
        "buoy_count": 1,
        "samples_per_buoy": 10,
        "interval_seconds": 60,
        "start": START,
        **kwargs,
    }

    with pytest.raises(ValueError, match=message):
        DATASET.build_synthetic_temperature_rows(**arguments)


def test_dataset_cli_writes_repeatable_csv_outside_operational_api(tmp_path: Path) -> None:
    output = tmp_path / "datasets" / "temperature.csv"
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--output",
            str(output),
            "--seed",
            "42",
            "--buoys",
            "2",
            "--samples",
            "10",
            "--interval-seconds",
            "60",
            "--start",
            "2026-01-01T00:00:00Z",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "explicitly synthetic" in result.stdout
    first_output = output.read_bytes()
    repeated = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--output",
            str(output),
            "--seed",
            "42",
            "--buoys",
            "2",
            "--samples",
            "10",
            "--interval-seconds",
            "60",
            "--start",
            "2026-01-01T00:00:00Z",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert repeated.returncode == 0, repeated.stderr
    assert output.read_bytes() == first_output
    with output.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 40
    assert {row["dataset_seed"] for row in rows} == {"42"}


def test_streaming_writer_does_not_use_in_memory_builder(tmp_path: Path, monkeypatch) -> None:
    output = tmp_path / "temperature.csv"

    def fail_if_called(**kwargs):
        raise AssertionError("writer should stream rows, not build a list")

    monkeypatch.setattr(DATASET, "build_synthetic_temperature_rows", fail_if_called)
    written = DATASET.write_synthetic_temperature_dataset(
        output,
        seed=17,
        buoy_count=2,
        samples_per_buoy=10,
        interval_seconds=900,
        start=START,
    )

    assert written == 40
    with output.open(newline="", encoding="utf-8") as source:
        assert len(list(csv.DictReader(source))) == written


def test_streaming_writer_preserves_existing_file_on_invalid_configuration(
    tmp_path: Path,
) -> None:
    output = tmp_path / "temperature.csv"
    output.write_text("previous dataset\n", encoding="utf-8")

    with pytest.raises(ValueError, match="buoy_count must be at least one"):
        DATASET.write_synthetic_temperature_dataset(
            output,
            seed=1,
            buoy_count=0,
            samples_per_buoy=10,
            interval_seconds=60,
            start=START,
        )

    assert output.read_text(encoding="utf-8") == "previous dataset\n"
    assert list(tmp_path.glob(".temperature.csv.*.tmp")) == []
