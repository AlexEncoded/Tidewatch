from datetime import datetime, timedelta, timezone
import importlib.util
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import time

import httpx
import pytest


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "stream_recent_temperature_windows.py"
spec = importlib.util.spec_from_file_location("stream_recent_temperature_windows", SCRIPT)
STREAM = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(SCRIPT.parent))
try:
    spec.loader.exec_module(STREAM)
finally:
    sys.path.remove(str(SCRIPT.parent))


START = datetime(2026, 12, 1, tzinfo=timezone.utc)


def _reading(
    second: int, channel: str = "A", value: float | None = None, quality: str = "good"
) -> dict[str, object]:
    return {
        "buoy_id": "buoy-1",
        "sensor_channel": channel,
        "temperature_celsius": float(second if value is None else value),
        "measured_at": (START + timedelta(seconds=second)).isoformat(),
        "quality": quality,
    }


def test_consume_sorts_api_results_and_emits_channel_separated_windows() -> None:
    builder = STREAM.RecentTemperatureWindowBuilder(
        window_size=2, sampling_interval_seconds=10
    )

    windows = builder.consume(
        [
            _reading(20, "A"),
            _reading(10, "A"),
            _reading(20, "B", 120),
            _reading(10, "B", 110),
            _reading(0, "A"),
            _reading(0, "B", 100),
        ]
    )

    assert len(windows) == 2
    assert windows[0]["data_origin"] == "api"
    assert windows[0]["sensor_channel"] == "A"
    assert windows[0]["input_temperatures_celsius"] == [0.0, 10.0]
    assert windows[0]["target_temperature_celsius"] == 20.0
    assert windows[1]["sensor_channel"] == "B"
    assert windows[1]["input_temperatures_celsius"] == [100.0, 110.0]


def test_consume_keeps_buoy_histories_separate() -> None:
    builder = STREAM.RecentTemperatureWindowBuilder(
        window_size=2, sampling_interval_seconds=10
    )
    readings = []
    for buoy_id, offset in (("buoy-1", 0), ("buoy-2", 100)):
        readings.extend(
            {
                **_reading(second, "A", value=second + offset),
                "buoy_id": buoy_id,
            }
            for second in (0, 10, 20)
        )

    windows = builder.consume(readings)

    assert len(windows) == 2
    assert windows[0]["buoy_id"] == "buoy-1"
    assert windows[0]["input_temperatures_celsius"] == [0.0, 10.0]
    assert windows[1]["buoy_id"] == "buoy-2"
    assert windows[1]["input_temperatures_celsius"] == [100.0, 110.0]


def test_consume_ignores_overlapping_readings_from_polling() -> None:
    builder = STREAM.RecentTemperatureWindowBuilder(
        window_size=2, sampling_interval_seconds=10
    )
    builder.consume([_reading(0), _reading(10)])

    windows = builder.consume([_reading(10), _reading(20)])

    assert len(windows) == 1
    assert windows[0]["target_temperature_celsius"] == 20.0


def test_consume_resets_channel_history_when_cadence_has_a_gap() -> None:
    builder = STREAM.RecentTemperatureWindowBuilder(
        window_size=2, sampling_interval_seconds=10
    )
    builder.consume([_reading(0), _reading(10)])

    assert builder.consume([_reading(30)]) == []
    assert builder.cadence_gaps == 1
    assert builder.consume([_reading(40)]) == []
    windows = builder.consume([_reading(50)])

    assert len(windows) == 1
    assert windows[0]["input_temperatures_celsius"] == [30.0, 40.0]


def test_short_sampling_intervals_do_not_hide_missing_samples() -> None:
    builder = STREAM.RecentTemperatureWindowBuilder(
        window_size=2, sampling_interval_seconds=1
    )
    builder.consume([_reading(0), _reading(1)])

    assert builder.consume([_reading(3)]) == []
    assert builder.cadence_gaps == 1


def test_non_good_reading_resets_history_without_emitting_window() -> None:
    builder = STREAM.RecentTemperatureWindowBuilder(
        window_size=2, sampling_interval_seconds=10
    )
    builder.consume([_reading(0), _reading(10)])

    assert builder.consume([_reading(20, quality="suspect")]) == []
    assert builder.consume([_reading(30)]) == []
    assert builder.consume([_reading(40)]) == []
    windows = builder.consume([_reading(50)])

    assert len(windows) == 1
    assert windows[0]["input_temperatures_celsius"] == [30.0, 40.0]


@pytest.mark.parametrize("window_size", [0, 500])
def test_builder_rejects_window_sizes_outside_api_history_limit(window_size: int) -> None:
    with pytest.raises(ValueError, match="between 1 and 499"):
        STREAM.RecentTemperatureWindowBuilder(
            window_size=window_size, sampling_interval_seconds=10
        )


def test_fetch_recent_temperatures_passes_buoy_channel_and_limit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/buoys/buoy-1/temperatures"
        assert request.url.params["sensor_channel"] == "B"
        assert request.url.params["limit"] == str(STREAM.API_HISTORY_LIMIT)
        return httpx.Response(200, json=[_reading(0, "B")])

    client = httpx.Client(transport=httpx.MockTransport(handler))

    result = STREAM.fetch_recent_temperatures(
        client,
        "http://api.test/",
        "buoy-1",
        "B",
        STREAM.API_HISTORY_LIMIT,
    )

    assert result == [_reading(0, "B")]
    client.close()


@pytest.mark.parametrize("first_failure", ["network", "server"])
def test_fetch_recent_temperatures_retries_transient_failures(
    first_failure: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1 and first_failure == "network":
            raise httpx.ConnectError("temporary outage", request=request)
        if calls == 1:
            return httpx.Response(503)
        return httpx.Response(200, json=[_reading(0, "B")])

    monkeypatch.setattr(STREAM.time, "sleep", delays.append)
    client = httpx.Client(transport=httpx.MockTransport(handler))

    result = STREAM.fetch_recent_temperatures(
        client, "http://api.test", "buoy-1", "B", 3, retries=1
    )

    assert result == [_reading(0, "B")]
    assert calls == 2
    assert delays == [1]
    client.close()


@pytest.mark.parametrize(
    ("status_code", "headers", "expected_delay"),
    [(408, {}, 1), (429, {"Retry-After": "5"}, 5)],
)
def test_fetch_recent_temperatures_retries_timeouts_and_rate_limits(
    status_code: int,
    headers: dict[str, str],
    expected_delay: float,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0
    delays: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(status_code, headers=headers)
        return httpx.Response(200, json=[_reading(0)])

    monkeypatch.setattr(STREAM.time, "sleep", delays.append)
    client = httpx.Client(transport=httpx.MockTransport(handler))

    result = STREAM.fetch_recent_temperatures(
        client, "http://api.test", "buoy-1", "A", 3, retries=1
    )

    assert result == [_reading(0)]
    assert calls == 2
    assert delays == [expected_delay]
    client.close()


@pytest.mark.parametrize(
    ("retry_after", "attempt", "expected_delay"),
    [("Wed, 21 Oct 2099 07:28:00 GMT", 0, 30), ("invalid", 2, 4)],
)
def test_retry_after_parses_http_dates_and_falls_back_when_invalid(
    retry_after: str, attempt: int, expected_delay: float
) -> None:
    response = httpx.Response(429, headers={"Retry-After": retry_after})

    assert STREAM._retry_after_seconds(response, attempt) == expected_delay


def test_fetch_recent_temperatures_does_not_retry_client_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(404)

    monkeypatch.setattr(STREAM.time, "sleep", lambda _delay: None)
    client = httpx.Client(transport=httpx.MockTransport(handler))

    with pytest.raises(httpx.HTTPStatusError):
        STREAM.fetch_recent_temperatures(
            client, "http://api.test", "missing", "A", 3, retries=3
        )

    assert calls == 1
    client.close()


@pytest.mark.parametrize("failure", ["network", "server"])
def test_fetch_recent_temperatures_raises_after_retry_budget_is_exhausted(
    failure: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if failure == "network":
            raise httpx.ConnectError("API unavailable", request=request)
        return httpx.Response(503)

    monkeypatch.setattr(STREAM.time, "sleep", delays.append)
    client = httpx.Client(transport=httpx.MockTransport(handler))

    with pytest.raises(httpx.HTTPError):
        STREAM.fetch_recent_temperatures(
            client, "http://api.test", "buoy-1", "A", 3, retries=1
        )

    assert calls == 2
    assert delays == [1]
    client.close()


def test_fetch_recent_temperatures_rejects_negative_retry_budget() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(200, json=[])
        )
    )

    with pytest.raises(ValueError, match="retries must be non-negative"):
        STREAM.fetch_recent_temperatures(
            client, "http://api.test", "buoy-1", "A", 3, retries=-1
        )

    client.close()


def test_existing_forecast_timestamps_loads_latest_timestamp_per_channel(
    tmp_path: Path,
) -> None:
    output = tmp_path / "windows.jsonl"
    output.write_text(
        '{"buoy_id":"buoy-1","sensor_channel":"A",'
        '"forecast_at":"2026-12-01T00:00:10Z"}\n'
        '{"buoy_id":"buoy-1","sensor_channel":"B",'
        '"forecast_at":"2026-12-01T00:00:20Z"}\n'
        '{"buoy_id":"buoy-1","sensor_channel":"A",'
        '"forecast_at":"2026-12-01T00:00:30Z"}\n',
        encoding="utf-8",
    )

    latest = STREAM._existing_forecast_timestamps(output)

    assert latest == {
        ("buoy-1", "A"): START + timedelta(seconds=30),
        ("buoy-1", "B"): START + timedelta(seconds=20),
    }


def test_existing_forecast_timestamps_rejects_malformed_output(tmp_path: Path) -> None:
    output = tmp_path / "windows.jsonl"
    output.write_text("not-json\n", encoding="utf-8")

    with pytest.raises(ValueError, match="line 1"):
        STREAM._existing_forecast_timestamps(output)


def test_existing_forecast_timestamps_discards_incomplete_final_record(
    tmp_path: Path,
) -> None:
    output = tmp_path / "windows.jsonl"
    valid_line = (
        b'{"buoy_id":"buoy-1","sensor_channel":"A",'
        b'"forecast_at":"2026-12-01T00:00:10Z"}\n'
    )
    output.write_bytes(valid_line + b'{"buoy_id":"buoy-1","sensor_channel":')

    latest = STREAM._existing_forecast_timestamps(output)

    assert latest == {("buoy-1", "A"): START + timedelta(seconds=10)}
    assert output.read_bytes() == valid_line


def test_existing_forecast_timestamps_terminates_valid_final_record(
    tmp_path: Path,
) -> None:
    output = tmp_path / "windows.jsonl"
    output.write_bytes(
        b'{"buoy_id":"buoy-1","sensor_channel":"A",'
        b'"forecast_at":"2026-12-01T00:00:10Z"}'
    )

    latest = STREAM._existing_forecast_timestamps(output)

    assert latest == {("buoy-1", "A"): START + timedelta(seconds=10)}
    assert output.read_bytes().endswith(b"\n")


def test_write_new_windows_skips_restart_overlap_and_writes_new_forecasts() -> None:
    builder = STREAM.RecentTemperatureWindowBuilder(
        window_size=2, sampling_interval_seconds=10
    )
    latest_written = {
        ("buoy-1", "A"): START + timedelta(seconds=20),
        ("buoy-1", "B"): START + timedelta(seconds=20),
    }
    output = StringIO()
    initial_readings = [
        _reading(second, channel)
        for channel in ("A", "B")
        for second in (0, 10, 20)
    ]

    assert (
        STREAM.write_new_windows(output, builder, latest_written, initial_readings)
        == 0
    )
    assert output.getvalue() == ""
    new_readings = [_reading(30, "A"), _reading(30, "B")]

    assert STREAM.write_new_windows(output, builder, latest_written, new_readings) == 2
    lines = [json.loads(line) for line in output.getvalue().splitlines()]
    assert [line["sensor_channel"] for line in lines] == ["A", "B"]
    assert all(
        line["forecast_at"] == (START + timedelta(seconds=30)).isoformat()
        for line in lines
    )


def test_write_new_windows_does_not_deduplicate_another_buoy() -> None:
    builder = STREAM.RecentTemperatureWindowBuilder(
        window_size=2, sampling_interval_seconds=10
    )
    latest_written = {("buoy-1", "A"): START + timedelta(seconds=20)}
    readings = [
        {**_reading(second, "A"), "buoy_id": "buoy-2"}
        for second in (0, 10, 20)
    ]
    output = StringIO()

    assert STREAM.write_new_windows(output, builder, latest_written, readings) == 1
    assert json.loads(output.getvalue())["buoy_id"] == "buoy-2"


def test_exclusive_output_lock_rejects_a_second_writer(tmp_path: Path) -> None:
    output = tmp_path / "recent-windows.jsonl"

    with STREAM.exclusive_output_lock(output):
        with pytest.raises(ValueError, match="already owns output"):
            with STREAM.exclusive_output_lock(output):
                pass

    with STREAM.exclusive_output_lock(output):
        pass


@pytest.mark.parametrize("buoy_ids", [(), ("",), ("buoy-1", "buoy-1")])
def test_stream_recent_windows_rejects_empty_or_duplicate_buoy_ids(
    tmp_path: Path, buoy_ids: tuple[str, ...]
) -> None:
    with pytest.raises(ValueError, match="buoy ID"):
        STREAM.stream_recent_windows(
            api_url="http://api.test",
            buoy_ids=buoy_ids,
            output_path=tmp_path / "windows.jsonl",
            window_size=2,
            sampling_interval_seconds=10,
            poll_interval_seconds=5,
            once=True,
        )


def test_stream_recent_windows_writes_isolated_windows_for_multiple_buoys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        buoy_id = request.url.path.split("/")[4]
        channel = request.url.params["sensor_channel"]
        return httpx.Response(
            200,
            json=[
                {**_reading(second, channel, value=second), "buoy_id": buoy_id}
                for second in (0, 10, 20)
            ],
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(STREAM.httpx, "Client", lambda timeout: client)
    output = tmp_path / "windows.jsonl"

    STREAM.stream_recent_windows(
        api_url="http://api.test",
        buoy_ids=("buoy-1", "buoy-2"),
        output_path=output,
        window_size=2,
        sampling_interval_seconds=10,
        poll_interval_seconds=5,
        once=True,
    )

    windows = [json.loads(line) for line in output.read_text().splitlines()]
    assert len(requests) == 4
    assert {
        (request.url.path.split("/")[4], request.url.params["sensor_channel"])
        for request in requests
    } == {
        ("buoy-1", "A"),
        ("buoy-1", "B"),
        ("buoy-2", "A"),
        ("buoy-2", "B"),
    }
    assert [(window["buoy_id"], window["sensor_channel"]) for window in windows] == [
        ("buoy-1", "A"),
        ("buoy-1", "B"),
        ("buoy-2", "A"),
        ("buoy-2", "B"),
    ]


def test_stream_cli_accepts_repeated_buoy_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    options: dict[str, object] = {}

    def capture_options(**kwargs: object) -> None:
        options.update(kwargs)

    monkeypatch.setattr(STREAM, "stream_recent_windows", capture_options)

    assert STREAM.main(
        [
            "--buoy-id",
            "buoy-1",
            "--buoy-id",
            "buoy-2",
            "--output",
            "windows.jsonl",
            "--once",
        ]
    ) == 0
    assert options["buoy_ids"] == ["buoy-1", "buoy-2"]


def test_exclusive_output_lock_rejects_a_writer_in_another_process(
    tmp_path: Path,
) -> None:
    output = tmp_path / "recent-windows.jsonl"
    child_script = """
import sys
import time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from stream_recent_temperature_windows import exclusive_output_lock
with exclusive_output_lock(Path(sys.argv[2])):
    print("locked", flush=True)
    time.sleep(10)
"""
    process = subprocess.Popen(
        [sys.executable, "-c", child_script, str(SCRIPT.parent), str(output)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        assert process.stdout.readline().strip() == "locked"
        with pytest.raises(ValueError, match="already owns output"):
            with STREAM.exclusive_output_lock(output):
                pass
    finally:
        process.terminate()
        process.wait(timeout=5)
    deadline = time.monotonic() + 5
    while True:
        try:
            with STREAM.exclusive_output_lock(output):
                pass
            break
        except ValueError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)
