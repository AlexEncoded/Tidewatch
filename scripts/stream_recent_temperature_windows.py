"""Stream recent temperature windows from the Tidewatch HTTP API."""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import math
import os
from pathlib import Path
import threading
import time
from typing import BinaryIO, TextIO

import httpx


API_HISTORY_LIMIT = 500
_ACTIVE_OUTPUT_LOCKS: set[Path] = set()
_ACTIVE_OUTPUT_LOCKS_GUARD = threading.Lock()


class RecentTemperatureWindowBuilder:
    """Build incremental per-channel windows with bounded in-memory history."""

    def __init__(self, *, window_size: int, sampling_interval_seconds: int) -> None:
        if not 1 <= window_size <= 499:
            raise ValueError("window_size must be between 1 and 499")
        if sampling_interval_seconds < 1:
            raise ValueError("sampling_interval_seconds must be positive")
        self.window_size = window_size
        self.sampling_interval_seconds = sampling_interval_seconds
        self._history: dict[tuple[str, str], deque[tuple[datetime, float]]] = {}
        self._latest_at: dict[tuple[str, str], datetime] = {}
        self.cadence_gaps = 0

    def consume(self, readings: Iterable[dict[str, object]]) -> list[dict[str, object]]:
        """Consume an overlapping API batch and emit windows for new readings."""
        normalized: list[tuple[str, datetime, float, str, str]] = []
        for reading in readings:
            channel = reading.get("sensor_channel")
            if channel not in ("A", "B"):
                raise ValueError("sensor_channel must be A or B")
            measured_at = _parse_timestamp(reading.get("measured_at"))
            try:
                temperature = float(reading["temperature_celsius"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("temperature_celsius must be numeric") from exc
            if not math.isfinite(temperature):
                raise ValueError("temperature_celsius must be finite")
            buoy_id = reading.get("buoy_id")
            if not isinstance(buoy_id, str) or not buoy_id:
                raise ValueError("buoy_id must be a non-empty string")
            quality = reading.get("quality", "good")
            if quality not in ("good", "suspect", "invalid"):
                raise ValueError("quality must be good, suspect, or invalid")
            normalized.append((channel, measured_at, temperature, buoy_id, quality))

        normalized.sort(key=lambda item: (item[3], item[0], item[1]))
        windows: list[dict[str, object]] = []
        cadence = timedelta(seconds=self.sampling_interval_seconds)
        tolerance = timedelta(
            seconds=min(1, self.sampling_interval_seconds * 0.1)
        )
        for channel, measured_at, temperature, buoy_id, quality in normalized:
            series_key = (buoy_id, channel)
            previous_at = self._latest_at.get(series_key)
            if previous_at is not None and measured_at <= previous_at:
                continue
            history = self._history.setdefault(
                series_key, deque(maxlen=self.window_size)
            )
            if previous_at is not None and abs((measured_at - previous_at) - cadence) > tolerance:
                history.clear()
                self.cadence_gaps += 1
            if quality != "good":
                history.clear()
                self._latest_at[series_key] = measured_at
                continue
            if len(history) == self.window_size:
                windows.append(
                    {
                        "data_origin": "api",
                        "window_schema_version": 1,
                        "sampling_interval_seconds": self.sampling_interval_seconds,
                        "window_size": self.window_size,
                        "buoy_id": buoy_id,
                        "sensor_channel": channel,
                        "window_start": history[0][0].isoformat(),
                        "window_end": history[-1][0].isoformat(),
                        "forecast_at": measured_at.isoformat(),
                        "input_temperatures_celsius": [value for _, value in history],
                        "target_temperature_celsius": temperature,
                    }
                )
            history.append((measured_at, temperature))
            self._latest_at[series_key] = measured_at
        return windows


def _parse_timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("measured_at must be a timezone-aware ISO timestamp")
    try:
        measured_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("measured_at must be a timezone-aware ISO timestamp") from exc
    if measured_at.tzinfo is None or measured_at.utcoffset() is None:
        raise ValueError("measured_at must be a timezone-aware ISO timestamp")
    return measured_at.astimezone(timezone.utc)


def fetch_recent_temperatures(
    client: httpx.Client,
    api_url: str,
    buoy_id: str,
    channel: str,
    limit: int,
    *,
    retries: int = 3,
) -> list[dict[str, object]]:
    """Fetch one channel, retrying transient network and server failures."""
    if retries < 0:
        raise ValueError("retries must be non-negative")
    for attempt in range(retries + 1):
        try:
            response = client.get(
                f"{api_url.rstrip('/')}/api/v1/buoys/{buoy_id}/temperatures",
                params={"limit": limit, "sensor_channel": channel},
            )
            response.raise_for_status()
            break
        except httpx.RequestError:
            if attempt >= retries:
                raise
            delay = min(2**attempt, 30)
        except httpx.HTTPStatusError as exc:
            if (
                exc.response.status_code not in (408, 429)
                and exc.response.status_code < 500
            ) or attempt >= retries:
                raise
            delay = _retry_after_seconds(exc.response, attempt)
        time.sleep(delay)
    payload = response.json()
    if not isinstance(payload, list):
        raise ValueError("temperature history response must be a JSON array")
    return payload


def _retry_after_seconds(response: httpx.Response, attempt: int) -> float:
    """Use a valid Retry-After header, otherwise exponential backoff."""
    retry_after = response.headers.get("Retry-After")
    if retry_after is not None:
        try:
            delay = float(retry_after)
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(retry_after)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                delay = (retry_at - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                delay = float("nan")
        if math.isfinite(delay):
            return min(max(delay, 0), 30)
    return min(2**attempt, 30)


def _existing_forecast_timestamps(
    output_path: Path,
) -> dict[tuple[str, str], datetime]:
    """Load the latest emitted timestamp per buoy and channel."""
    latest: dict[tuple[str, str], datetime] = {}
    if not output_path.exists():
        return latest
    with output_path.open("r+b") as source:
        line_number = 0
        while True:
            line_start = source.tell()
            line = source.readline()
            if not line:
                break
            line_number += 1
            if not line.strip():
                continue
            line_terminated = line.endswith(b"\n")
            try:
                window = json.loads(line)
                channel = window["sensor_channel"]
                buoy_id = window["buoy_id"]
                forecast_at = _parse_timestamp(window["forecast_at"])
            except (KeyError, TypeError, json.JSONDecodeError, ValueError) as exc:
                if not line_terminated:
                    source.seek(line_start)
                    source.truncate()
                    break
                raise ValueError(
                    f"Invalid existing window output at line {line_number}"
                ) from exc
            if channel not in ("A", "B"):
                raise ValueError(
                    f"Invalid sensor channel in existing output at line {line_number}"
                )
            if not isinstance(buoy_id, str) or not buoy_id:
                raise ValueError(
                    f"Invalid buoy ID in existing output at line {line_number}"
                )
            series_key = (buoy_id, channel)
            if series_key not in latest or forecast_at > latest[series_key]:
                latest[series_key] = forecast_at
            if not line_terminated:
                source.seek(0, os.SEEK_END)
                source.write(b"\n")
    return latest


def write_new_windows(
    output: TextIO,
    builder: RecentTemperatureWindowBuilder,
    latest_written: dict[tuple[str, str], datetime],
    readings: Iterable[dict[str, object]],
) -> int:
    """Append newly generated windows and update per-channel restart markers."""
    written = 0
    for window in builder.consume(readings):
        channel = str(window["sensor_channel"])
        buoy_id = str(window["buoy_id"])
        series_key = (buoy_id, channel)
        forecast_at = _parse_timestamp(window["forecast_at"])
        if series_key in latest_written and forecast_at <= latest_written[series_key]:
            continue
        output.write(json.dumps(window, sort_keys=True) + "\n")
        latest_written[series_key] = forecast_at
        written += 1
    output.flush()
    return written


@contextmanager
def exclusive_output_lock(output_path: Path) -> Iterator[None]:
    """Prevent concurrent stream processes from writing one JSONL output."""
    canonical_path = output_path.resolve()
    with _ACTIVE_OUTPUT_LOCKS_GUARD:
        if canonical_path in _ACTIVE_OUTPUT_LOCKS:
            raise ValueError(f"Another stream already owns output {output_path}")
        _ACTIVE_OUTPUT_LOCKS.add(canonical_path)

    lock_file: BinaryIO | None = None
    lock_kind: str | None = None
    try:
        lock_path = canonical_path.with_name(f"{canonical_path.name}.lock")
        lock_file = lock_path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt

                lock_file.seek(0, os.SEEK_END)
                if lock_file.tell() == 0:
                    lock_file.write(b"\0")
                    lock_file.flush()
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                lock_kind = "windows"
            else:
                import fcntl

                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                lock_kind = "posix"
        except OSError as exc:
            raise ValueError(
                f"Another stream already owns output {output_path}"
            ) from exc
        yield
    finally:
        try:
            if lock_file is not None and lock_kind == "windows":
                import msvcrt

                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            elif lock_file is not None and lock_kind == "posix":
                import fcntl

                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        finally:
            if lock_file is not None:
                lock_file.close()
            with _ACTIVE_OUTPUT_LOCKS_GUARD:
                _ACTIVE_OUTPUT_LOCKS.discard(canonical_path)


def stream_recent_windows(
    *,
    api_url: str,
    buoy_ids: Sequence[str],
    output_path: Path,
    window_size: int,
    sampling_interval_seconds: int,
    poll_interval_seconds: float,
    once: bool = False,
) -> None:
    """Poll the API and append each newly available window as JSON Lines."""
    if not buoy_ids or any(
        not isinstance(buoy_id, str) or not buoy_id for buoy_id in buoy_ids
    ):
        raise ValueError("at least one non-empty buoy ID is required")
    if len(set(buoy_ids)) != len(buoy_ids):
        raise ValueError("buoy IDs must be unique")
    if not math.isfinite(poll_interval_seconds) or poll_interval_seconds <= 0:
        raise ValueError("poll_interval_seconds must be finite and positive")
    builder = RecentTemperatureWindowBuilder(
        window_size=window_size,
        sampling_interval_seconds=sampling_interval_seconds,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with exclusive_output_lock(output_path):
        latest_written = _existing_forecast_timestamps(output_path)
        with output_path.open("a", encoding="utf-8", newline="\n") as output:
            with httpx.Client(timeout=10) as client:
                while True:
                    readings: list[dict[str, object]] = []
                    for buoy_id in buoy_ids:
                        for channel in ("A", "B"):
                            readings.extend(
                                fetch_recent_temperatures(
                                    client,
                                    api_url,
                                    buoy_id,
                                    channel,
                                    API_HISTORY_LIMIT,
                                )
                            )
                    written = write_new_windows(
                        output, builder, latest_written, readings
                    )
                    print(
                        f"Emitted {written} windows; cadence gaps: "
                        f"{builder.cadence_gaps}"
                    )
                    if once:
                        return
                    time.sleep(poll_interval_seconds)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default="http://localhost:8000")
    parser.add_argument(
        "--buoy-id",
        action="append",
        required=True,
        help="Buoy ID to stream; repeat this option to include more buoys",
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--window-size", type=int, default=24)
    parser.add_argument("--sampling-interval-seconds", type=int, default=10)
    parser.add_argument("--poll-interval-seconds", type=float, default=5)
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    args = parser.parse_args(argv)
    try:
        stream_recent_windows(
            api_url=args.api_url,
            buoy_ids=args.buoy_id,
            output_path=args.output,
            window_size=args.window_size,
            sampling_interval_seconds=args.sampling_interval_seconds,
            poll_interval_seconds=args.poll_interval_seconds,
            once=args.once,
        )
    except (OSError, ValueError, httpx.HTTPError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
