import csv
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[3]
DATASET_SCRIPT = ROOT / "scripts" / "generate_synthetic_temperature_dataset.py"
WINDOW_SCRIPT = ROOT / "scripts" / "build_synthetic_temperature_windows.py"


def _load_module(module_name: str, script_path: Path):
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DATASET = _load_module("synthetic_temperature_dataset", DATASET_SCRIPT)
WINDOWS = _load_module("synthetic_temperature_windows", WINDOW_SCRIPT)


def _rows() -> list[dict[str, str]]:
    return DATASET.build_synthetic_temperature_rows(
        seed=7,
        buoy_count=2,
        samples_per_buoy=12,
        interval_seconds=60,
        start=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def test_windows_are_per_channel_and_keep_validation_inputs_in_the_past() -> None:
    windows = WINDOWS.build_synthetic_temperature_windows(
        _rows(), window_size=3, horizon=2
    )

    assert len(windows) == 32
    assert sum(window["split"] == "train" for window in windows) == 20
    assert sum(window["split"] == "validation" for window in windows) == 12
    assert {window["sensor_channel"] for window in windows} == {"A", "B"}
    assert {window["buoy_id"] for window in windows} == {
        "synthetic-buoy-001",
        "synthetic-buoy-002",
    }
    for window in windows:
        assert window["window_schema_version"] == 2
        assert window["sampling_interval_seconds"] == 60
        assert window["window_size"] == 3
        assert window["horizon"] == 2
        assert len(window["input_temperatures_celsius"]) == 3
        assert window["target_anomaly"] in {0, 1}
        assert window["window_start"] <= window["window_end"] < window["forecast_at"]
        assert window["data_origin"] == "synthetic"


def test_validation_windows_can_use_training_history_but_never_future_rows() -> None:
    windows = WINDOWS.build_synthetic_temperature_windows(
        _rows(), window_size=3, horizon=1
    )
    first_validation = next(window for window in windows if window["split"] == "validation")

    assert first_validation["window_end"] < first_validation["forecast_at"]
    assert first_validation["window_end"].startswith("2026-01-01T00:08:")
    assert first_validation["forecast_at"].startswith("2026-01-01T00:09:")


def test_streaming_windows_match_batch_and_yield_before_consuming_all_rows() -> None:
    rows = _rows()
    consumed: list[dict[str, str]] = []

    def source():
        for row in rows:
            consumed.append(row)
            yield row

    stream = WINDOWS.iter_synthetic_temperature_windows(
        source(), window_size=3, horizon=2
    )
    assert consumed == []
    first_window = next(stream)
    assert len(consumed) < len(rows)
    streamed = [first_window, *stream]
    batched = WINDOWS.build_synthetic_temperature_windows(
        rows, window_size=3, horizon=2
    )
    sort_key = lambda window: (
        window["buoy_id"],
        window["sensor_channel"],
        window["forecast_at"],
    )

    assert sorted(streamed, key=sort_key) == sorted(batched, key=sort_key)


def test_streaming_windows_reject_out_of_order_series() -> None:
    rows = _rows()
    rows[4]["measured_at"] = rows[0]["measured_at"]

    with pytest.raises(ValueError, match="timestamps must be strictly increasing"):
        list(WINDOWS.iter_synthetic_temperature_windows(rows, window_size=3))


def test_streaming_windows_reject_mixed_sampling_intervals() -> None:
    rows = _rows()
    rows[-1]["sampling_interval_seconds"] = "120"

    with pytest.raises(ValueError, match="share one sampling interval"):
        list(WINDOWS.iter_synthetic_temperature_windows(rows, window_size=3))


def test_windows_do_not_cross_a_missing_sample_and_match_batch_builder() -> None:
    all_rows = _rows()
    gap_at = "2026-01-01T00:04:00+00:00"
    rows = [
        row
        for row in all_rows
        if not (
            row["buoy_id"] == "synthetic-buoy-001"
            and row["sensor_channel"] == "A"
            and row["measured_at"] == gap_at
        )
    ]

    stats = WINDOWS.WindowBuildStats()
    streamed = list(
        WINDOWS.iter_synthetic_temperature_windows(rows, window_size=3, stats=stats)
    )
    batched = WINDOWS.build_synthetic_temperature_windows(rows, window_size=3)
    affected_windows = [
        window
        for window in streamed
        if window["buoy_id"] == "synthetic-buoy-001"
        and window["sensor_channel"] == "A"
        and window["forecast_at"] >= "2026-01-01T00:05:00+00:00"
    ]

    assert affected_windows
    assert all(window["window_start"] >= "2026-01-01T00:05:00+00:00" for window in affected_windows)
    assert stats.input_rows == len(rows)
    assert stats.series_count == 4
    assert stats.cadence_gaps == 1
    assert stats.windows_emitted == len(streamed)
    sort_key = lambda window: (
        window["buoy_id"],
        window["sensor_channel"],
        window["forecast_at"],
    )
    assert sorted(streamed, key=sort_key) == sorted(batched, key=sort_key)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    (
        ({"window_size": 0}, "window_size must be positive"),
        ({"horizon": 0}, "horizon must be positive"),
        ({"window_size": 20}, "No windows fit"),
    ),
)
def test_window_builder_rejects_invalid_size(kwargs, message) -> None:
    arguments = {"window_size": 3, "horizon": 1, **kwargs}
    with pytest.raises(ValueError, match=message):
        WINDOWS.build_synthetic_temperature_windows(_rows(), **arguments)


def test_window_builder_rejects_non_synthetic_data_and_split_reversal() -> None:
    rows = _rows()
    observed_rows = [dict(row) for row in rows]
    observed_rows[0]["data_origin"] = "field"
    with pytest.raises(ValueError, match="only synthetic data is accepted"):
        WINDOWS.build_synthetic_temperature_windows(observed_rows, window_size=3)

    reversed_rows = [dict(row) for row in rows]
    row = next(
        item
        for item in reversed_rows
        if item["buoy_id"] == "synthetic-buoy-001"
        and item["sensor_channel"] == "A"
        and item["measured_at"].startswith("2026-01-01T00:10:")
    )
    row["split"] = "train"
    with pytest.raises(ValueError, match="returns to train after validation"):
        WINDOWS.build_synthetic_temperature_windows(reversed_rows, window_size=3)


def test_window_cli_writes_repeatable_jsonl(tmp_path: Path) -> None:
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "nested" / "windows.jsonl"
    with input_path.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=DATASET.FIELDNAMES, lineterminator="\n")
        writer.writeheader()
        writer.writerows(_rows())

    command = [
        sys.executable,
        str(WINDOW_SCRIPT),
        "--input",
        str(input_path),
        "--output",
        str(output_path),
        "--window-size",
        "3",
        "--horizon",
        "2",
    ]
    first = subprocess.run(command, capture_output=True, text=True, check=False)
    assert first.returncode == 0, first.stderr
    first_bytes = output_path.read_bytes()
    second = subprocess.run(command, capture_output=True, text=True, check=False)

    assert second.returncode == 0, second.stderr
    assert output_path.read_bytes() == first_bytes
    windows = [json.loads(line) for line in output_path.read_text(encoding="utf-8").splitlines()]
    assert len(windows) == 32


def test_streaming_writer_keeps_previous_output_if_input_is_invalid(tmp_path: Path) -> None:
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "windows.jsonl"
    rows = _rows()
    rows[-1]["data_origin"] = "field"
    with input_path.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(
            destination, fieldnames=DATASET.FIELDNAMES, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
    output_path.write_text("previous artifact\n", encoding="utf-8")

    with pytest.raises(ValueError, match="only synthetic data is accepted"):
        WINDOWS.write_synthetic_temperature_windows(
            input_path, output_path, window_size=3, horizon=2
        )

    assert output_path.read_text(encoding="utf-8") == "previous artifact\n"
    assert list(tmp_path.glob(".windows.jsonl.*.tmp")) == []
