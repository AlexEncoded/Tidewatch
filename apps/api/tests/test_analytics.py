from datetime import datetime, timedelta, timezone, tzinfo
from math import pi, sin
from random import Random
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.domain.fleet.movement import distance_between_points, estimate_movement
from app.domain.sensors.battery_health import estimate_battery_health
from app.domain.analytics.battery import (
    BatteryAnalysisSnapshot,
    BatterySample,
    estimate_battery_discharge,
)
from app.domain.analytics.temperature import estimate_temperature
from app.domain.analytics.pressure import estimate_pressure
from app.domain.analytics.wave import (
    estimate_fused_wave_period,
    estimate_wave,
    estimate_wave_period,
)
from app.domain.analytics.wave_calibration import (
    WaveCalibrationWindow,
    evaluate_factor,
    select_factor,
)
from app.application.analytics.wave_analysis import (
    analyze_and_publish_wave_for_buoy,
    analyze_wave_for_buoy,
)
from app.domain.analytics.wave import WaveAnalysisSnapshot
from app.application.fleet.movement_analysis import (
    analyze_movement_for_buoy,
    analyze_movement_if_buoy_exists,
)
from app.domain.fleet.movement import MovementAnalysisSnapshot
from app.application.analytics.pressure_analysis import analyze_pressure_for_buoy
from app.domain.analytics.pressure import PressureAnalysisSnapshot
from app.application.analytics.battery_analysis import analyze_battery_for_buoy
from app.application.analytics.temperature_analysis import (
    analyze_temperature_for_buoy,
    analyze_temperature_readings,
    list_valid_temperature_readings,
)
from app.domain.analytics.temperature import TemperatureAnalysisSnapshot
from app.application.sensors.battery_health import (
    analyze_battery_health_for_buoy,
    evaluate_battery_health_for_buoy,
)
from app.domain.sensors.battery_health import BatteryHealthSnapshot
from app.domain.sensors.sensor_health import decide_channel, evaluate_sensor_health
from app.domain.maintenance import is_buoy_silent
from app.domain.sensors.reading_quality import classify_latest_readings
from app.domain.shared.reading_selection import select_summary_reading
from app.domain.sensors.sensor_completeness import missing_sensor_channels
from app.domain.sensors.reading_quality import latest_usable_reading
from app.domain.shared.directions import circular_difference_degrees
from app.domain.shared.vectors import euclidean_difference
from app.domain.shared.deltas import absolute_difference
from app.domain.sensors.sensor_health_rules import degraded_sensor_names
from app.domain.sensors.sensor_status import sensor_health_status


def test_distance_between_points_is_zero_for_same_coordinates() -> None:
    assert distance_between_points(36.7, 3.1, 36.7, 3.1) == 0


def test_movement_domain_service_is_independent_from_persistence_models() -> None:
    locations = [
        SimpleNamespace(latitude=36.71, longitude=3.11, measured_at=datetime(2024, 1, 1, 0, 1)),
        SimpleNamespace(latitude=36.7, longitude=3.1, measured_at=datetime(2024, 1, 1, 0, 0)),
    ]

    estimate = estimate_movement(locations)

    assert estimate.sample_count == 2
    assert estimate.distance_travelled_m is not None
    assert estimate.confidence == "experimental"


def test_movement_estimator_exposes_a_structural_location_contract() -> None:
    from collections.abc import Sequence
    from typing import get_type_hints

    from app.domain.fleet.movement import MovementLocation

    assert (
        get_type_hints(estimate_movement)["locations"]
        == Sequence[MovementLocation]
    )
    assert MovementLocation.__annotations__ == {
        "latitude": float,
        "longitude": float,
        "measured_at": datetime,
    }


def test_movement_domain_normalizes_mixed_datetime_awareness() -> None:
    class NoOffsetTimezone(tzinfo):
        def utcoffset(self, dt):
            return None

        def dst(self, dt):
            return None

        def tzname(self, dt):
            return "no-offset"

    locations = [
        SimpleNamespace(
            latitude=36.71,
            longitude=3.11,
            measured_at=datetime(2024, 1, 1, 0, 1, tzinfo=timezone.utc),
        ),
        SimpleNamespace(
            latitude=36.7,
            longitude=3.1,
            measured_at=datetime(2024, 1, 1, 0, 0, tzinfo=NoOffsetTimezone()),
        ),
    ]

    estimate = estimate_movement(locations)

    assert estimate.average_speed_mps is not None


def test_movement_application_service_uses_a_telemetry_port() -> None:
    class FakeReader:
        def buoy_exists(self, buoy_id):
            return buoy_id != "missing"

        def list_locations(self, buoy_id, limit):
            return [
                SimpleNamespace(latitude=36.71, longitude=3.11, measured_at=datetime(2024, 1, 1, 0, 1)),
                SimpleNamespace(latitude=36.7, longitude=3.1, measured_at=datetime(2024, 1, 1, 0, 0)),
            ]

    analysis = analyze_movement_for_buoy(FakeReader(), "TW-PORT", 10)

    assert isinstance(analysis, MovementAnalysisSnapshot)
    assert analysis.buoy_id == "TW-PORT"
    assert analysis.sample_count == 2
    assert analysis.confidence == "experimental"


def test_movement_application_query_returns_none_for_unknown_buoy() -> None:
    class MissingBuoyReader:
        def buoy_exists(self, buoy_id):
            return False

        def list_locations(self, buoy_id, limit):
            raise AssertionError("unknown buoy should not load locations")

    assert analyze_movement_if_buoy_exists(MissingBuoyReader(), "missing", 10) is None



def test_pressure_domain_service_estimates_wave_height_and_sea_state() -> None:
    estimate = estimate_pressure([101.3, 102.0, 101.5])

    assert estimate.pressure_range_kpa == 0.7
    assert estimate.estimated_wave_height_m == 0.071
    assert estimate.sea_state == "calm"
    assert estimate.confidence == "experimental"


def test_pressure_estimator_accepts_immutable_sequences() -> None:
    estimate = estimate_pressure((101.3, 102.0, 101.5))

    assert estimate.sample_count == 3
    assert estimate.latest_pressure_kpa == 101.3


def test_pressure_application_service_filters_invalid_readings() -> None:
    class FakeReader:
        def list_pressures(self, buoy_id, limit, sensor_channel="A"):
            return [
                SimpleNamespace(pressure_kpa=101.3, quality="good"),
                SimpleNamespace(pressure_kpa=102.0, quality="good"),
                SimpleNamespace(pressure_kpa=110.0, quality="invalid"),
            ]

    analysis = analyze_pressure_for_buoy(FakeReader(), "TW-PRESS", 10)

    assert isinstance(analysis, PressureAnalysisSnapshot)
    assert analysis.sample_count == 2
    assert analysis.estimated_wave_height_m is None
    assert analysis.confidence == "insufficient_data"


def test_wave_analysis_returns_insufficient_data_without_vertical_samples() -> None:
    class EmptyReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return []

        def list_locations(self, buoy_id, limit):
            return [SimpleNamespace(altitude_meters=None)]

    analysis = analyze_wave_for_buoy(EmptyReader(), "TW-TEST", 10, 0.1)

    assert analysis.sample_count == 1
    assert analysis.estimated_wave_height_m is None
    assert analysis.confidence == "insufficient_data"


def test_wave_domain_service_is_independent_from_persistence_models() -> None:
    estimate = estimate_wave((2.0, 2.4), (9.7, 10.2))

    assert estimate.gnss_vertical_range_m == 0.4
    assert estimate.imu_vertical_acceleration_range_mps2 == 0.5
    assert estimate.estimated_wave_height_m == 0.225
    assert estimate.confidence == "experimental"


def test_wave_domain_service_accepts_calibration_factor() -> None:
    estimate = estimate_wave((2.0, 2.4), (9.7, 10.2), imu_wave_height_factor=0.2)

    assert estimate.estimated_wave_height_m == 0.25


def test_wave_calibration_selects_factor_from_reproducible_synthetic_windows() -> None:
    windows = (
        WaveCalibrationWindow((0.0, 1.0), (0.0, 10.0), 1.0),
        WaveCalibrationWindow((2.0, 2.5), (9.0, 14.0), 0.5),
    )

    factor, metrics = select_factor(windows, (0.2, 0.1, float("nan"), 11.0))

    assert factor == 0.1
    assert metrics == {"mae_m": 0.0, "rmse_m": 0.0, "bias_m": 0.0}


@pytest.mark.parametrize("factor", (-0.1, 10.1, float("nan"), float("inf")))
def test_wave_calibration_rejects_factors_outside_supported_range(factor: float) -> None:
    windows = (WaveCalibrationWindow((0.0, 1.0), (0.0, 10.0), 1.0),)

    with pytest.raises(ValueError, match="calibration factor must be finite"):
        evaluate_factor(windows, factor)


def test_wave_domain_service_estimates_period_from_upward_crossings() -> None:
    samples = [
        (datetime(2024, 1, 1, 0, 0), -1.0),
        (datetime(2024, 1, 1, 0, 1), 1.0),
        (datetime(2024, 1, 1, 0, 2), -1.0),
        (datetime(2024, 1, 1, 0, 3), 1.0),
    ]

    assert estimate_wave_period(samples) == 120.0


def test_wave_period_ignores_an_isolated_transient_crossing() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    samples = []
    for index in range(257):
        seconds = index * 0.25
        value = sin(2 * pi * seconds / 8)
        if seconds == 14.0:
            value += 2.0
        samples.append((start + timedelta(seconds=seconds), value))

    assert estimate_wave_period(samples) == 8.0


def test_wave_period_detrends_slow_vertical_drift() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    samples = []
    for index in range(257):
        seconds = index * 0.25
        value = sin(2 * pi * seconds / 8) + 0.03 * seconds
        samples.append((start + timedelta(seconds=seconds), value))

    assert estimate_wave_period(samples) == pytest.approx(8.0, abs=0.05)


def test_wave_period_does_not_bridge_a_long_sampling_gap() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    sample_times = [
        *(4.0 + index * 0.25 for index in range(33)),
        *(100.0 + index * 0.25 for index in range(33)),
    ]
    samples = [
        (start + timedelta(seconds=seconds), sin(2 * pi * seconds / 8))
        for seconds in sample_times
    ]

    assert estimate_wave_period(samples) is None


def test_wave_period_domain_normalizes_mixed_datetime_awareness() -> None:
    samples = [
        (datetime(2024, 1, 1, 0, 0), -1.0),
        (datetime(2024, 1, 1, 0, 1, tzinfo=timezone.utc), 1.0),
        (datetime(2024, 1, 1, 0, 2), -1.0),
        (datetime(2024, 1, 1, 0, 3, tzinfo=timezone.utc), 1.0),
    ]

    assert estimate_wave_period(samples) == 120.0


def test_wave_period_domain_interpolates_between_samples() -> None:
    samples = [
        (datetime(2024, 1, 1, 0, 0), -3.0),
        (datetime(2024, 1, 1, 0, 1), 1.0),
        (datetime(2024, 1, 1, 0, 2), -1.0),
        (datetime(2024, 1, 1, 0, 3), 3.0),
    ]

    assert estimate_wave_period(samples) == 90.0


def test_wave_period_domain_orders_samples_by_timestamp() -> None:
    samples = [
        (datetime(2024, 1, 1, 0, 3), 1.0),
        (datetime(2024, 1, 1, 0, 1), 1.0),
        (datetime(2024, 1, 1, 0, 2), -1.0),
        (datetime(2024, 1, 1, 0, 0), -1.0),
    ]

    assert estimate_wave_period(samples) == 120.0


def test_fused_wave_period_averages_agreeing_gnss_and_imu_estimates() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    gnss = [
        (start + timedelta(seconds=seconds), sin(2 * pi * seconds / 8))
        for seconds in range(33)
    ]
    imu = [
        (start + timedelta(seconds=seconds), 9.81 + 0.5 * sin(2 * pi * seconds / 8))
        for seconds in range(33)
    ]

    estimate = estimate_fused_wave_period(gnss, imu)
    assert estimate.estimated_period_seconds == 8.0
    assert estimate.confidence == "experimental"


def test_fused_wave_period_recovers_noisy_signals_across_gaps() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    gnss_random = Random(501)
    imu_random = Random(502)
    gnss = []
    imu = []
    for fragment_start in (0, 3600):
        for index in range(320):
            elapsed = fragment_start + index * 0.25
            imu_value = 9.81 + 0.5 * sin(2 * pi * elapsed / 8)
            imu.append(
                (
                    start + timedelta(seconds=elapsed),
                    imu_value + imu_random.gauss(0, 0.2),
                )
            )
        for index in range(160):
            elapsed = fragment_start + index * 0.5
            gnss_value = sin(2 * pi * elapsed / 8)
            gnss.append(
                (
                    start + timedelta(seconds=elapsed),
                    gnss_value + gnss_random.gauss(0, 0.3),
                )
            )

    estimate = estimate_fused_wave_period(gnss, imu)

    assert estimate.estimated_period_seconds == pytest.approx(8.0, abs=0.5)
    assert estimate.confidence == "experimental"


def test_fused_wave_period_withholds_disagreeing_sensor_estimates() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    timestamps = range(0, 601, 10)
    gnss = [
        (start + timedelta(seconds=seconds), sin(2 * pi * seconds / 60))
        for seconds in timestamps
    ]
    imu = [
        (start + timedelta(seconds=seconds), sin(2 * pi * seconds / 120))
        for seconds in range(0, 601, 10)
    ]

    estimate = estimate_fused_wave_period(gnss, imu)
    assert estimate.estimated_period_seconds is None
    assert estimate.confidence == "sensor_disagreement"


def test_fused_wave_period_uses_the_only_available_modality() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    imu = [
        (start + timedelta(seconds=seconds), sin(2 * pi * seconds / 12))
        for seconds in range(49)
    ]

    estimate = estimate_fused_wave_period([], imu)
    assert estimate.estimated_period_seconds == 12.0
    assert estimate.confidence == "partial"


def test_fused_wave_period_falls_back_to_imu_when_gnss_has_only_gapped_fragments() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    gnss_times = [
        *(4.0 + index * 0.25 for index in range(33)),
        *(100.0 + index * 0.25 for index in range(33)),
    ]
    gnss = [
        (start + timedelta(seconds=seconds), sin(2 * pi * seconds / 8))
        for seconds in gnss_times
    ]
    imu = [
        (
            start + timedelta(seconds=index * 0.25),
            9.81 + 0.5 * sin(2 * pi * index * 0.25 / 8),
        )
        for index in range(129)
    ]

    estimate = estimate_fused_wave_period(gnss, imu)

    assert estimate.estimated_period_seconds == 8.0
    assert estimate.confidence == "partial"


def test_wave_application_service_uses_a_telemetry_port() -> None:
    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return [
                SimpleNamespace(
                    acceleration_z_mps2=value,
                    measured_at=datetime(2026, 1, 1, 0, index, tzinfo=timezone.utc),
                )
                for index, value in enumerate((9.7, 10.2))
            ]

        def list_locations(self, buoy_id, limit):
            return [
                SimpleNamespace(
                    altitude_meters=value,
                    measured_at=datetime(2026, 1, 1, 0, index, tzinfo=timezone.utc),
                )
                for index, value in enumerate((2.0, 2.4))
            ]

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-PORT", 10, 0.1)

    assert isinstance(analysis, WaveAnalysisSnapshot)
    assert analysis.buoy_id == "TW-PORT"
    assert analysis.estimated_wave_height_m == 0.225


def test_wave_application_service_forwards_calibration_factor() -> None:
    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return [
                SimpleNamespace(
                    acceleration_z_mps2=value,
                    measured_at=datetime(2026, 1, 1, 0, index, tzinfo=timezone.utc),
                )
                for index, value in enumerate((9.7, 10.2))
            ]

        def list_locations(self, buoy_id, limit):
            return [
                SimpleNamespace(
                    altitude_meters=value,
                    measured_at=datetime(2026, 1, 1, 0, index, tzinfo=timezone.utc),
                )
                for index, value in enumerate((2.0, 2.1))
            ]

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-CAL", 10, 0.2)

    assert analysis.gnss_vertical_range_m == 0.1
    assert analysis.estimated_wave_height_m == 0.1


def test_wave_application_service_filters_invalid_telemetry() -> None:
    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return [
                SimpleNamespace(
                    acceleration_z_mps2=9.7,
                    quality="good",
                    measured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                ),
                SimpleNamespace(
                    acceleration_z_mps2=100.0,
                    quality="invalid",
                    measured_at=datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc),
                ),
            ]

        def list_locations(self, buoy_id, limit):
            return [
                SimpleNamespace(
                    altitude_meters=2.0,
                    quality="good",
                    measured_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                ),
                SimpleNamespace(
                    altitude_meters=20.0,
                    quality="invalid",
                    measured_at=datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc),
                ),
            ]

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-WAVE", 10, 0.1)

    assert analysis.sample_count == 1
    assert analysis.confidence == "insufficient_data"


def test_wave_application_service_fuses_only_the_shared_time_range() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return [
                SimpleNamespace(
                    measured_at=start + timedelta(seconds=offset),
                    acceleration_z_mps2=value,
                )
                for offset, value in ((0, 0.0), (10, 1.0), (20, 100.0))
            ]

        def list_locations(self, buoy_id, limit):
            return [
                SimpleNamespace(
                    measured_at=start + timedelta(seconds=offset), altitude_meters=value
                )
                for offset, value in ((10, 2.0), (20, 2.2), (30, 200.0))
            ]

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-SYNC", 10, 0.1)

    assert analysis.imu_vertical_acceleration_range_mps2 == 99.0
    assert analysis.gnss_vertical_range_m == 0.2


def test_wave_application_service_does_not_fuse_disjoint_time_ranges() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return [
                SimpleNamespace(
                    measured_at=start + timedelta(seconds=offset),
                    acceleration_z_mps2=float(offset),
                )
                for offset in (0, 10)
            ]

        def list_locations(self, buoy_id, limit):
            return [
                SimpleNamespace(
                    measured_at=start + timedelta(seconds=offset),
                    altitude_meters=float(offset),
                )
                for offset in (20, 30)
            ]

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-DISJOINT", 10, 0.1)

    assert analysis.estimated_wave_height_m is None
    assert analysis.confidence == "insufficient_data"
    assert analysis.period_confidence == "insufficient_data"


def test_wave_application_service_does_not_report_period_outside_shared_window() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    locations = [
        SimpleNamespace(
            measured_at=start + timedelta(seconds=seconds),
            altitude_meters=sin(2 * pi * seconds / 8),
        )
        for seconds in range(33)
    ]
    imu_readings = [
        SimpleNamespace(
            measured_at=start + timedelta(seconds=100 + seconds),
            acceleration_z_mps2=9.81 + 0.5 * sin(2 * pi * seconds / 8),
        )
        for seconds in range(33)
    ]

    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return imu_readings

        def list_locations(self, buoy_id, limit):
            return locations

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-NO-OVERLAP", 40, 0.1)

    assert analysis.estimated_period_seconds is None
    assert analysis.estimated_wave_height_m is None


def test_wave_application_service_excludes_suspect_readings() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return [
                SimpleNamespace(
                    measured_at=start + timedelta(seconds=offset),
                    acceleration_z_mps2=value,
                    quality=quality,
                )
                for offset, value, quality in (
                    (0, 0.0, "good"),
                    (1, 0.5, "good"),
                    (2, 100.0, "suspect"),
                )
            ]

        def list_locations(self, buoy_id, limit):
            return [
                SimpleNamespace(
                    measured_at=start + timedelta(seconds=offset),
                    altitude_meters=value,
                    quality=quality,
                )
                for offset, value, quality in (
                    (0, 2.0, "good"),
                    (1, 2.4, "good"),
                    (2, 200.0, "suspect"),
                )
            ]

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-SUSPECT", 10, 0.1)

    assert analysis.gnss_vertical_range_m == 0.4
    assert analysis.imu_vertical_acceleration_range_mps2 == 0.5
    assert analysis.estimated_wave_height_m == 0.225


def test_wave_application_service_keeps_single_modality_estimate_partial() -> None:
    class FakeReader:
        def list_imu(self, buoy_id, limit, sensor_channel):
            return []

        def list_locations(self, buoy_id, limit):
            return [
                SimpleNamespace(
                    altitude_meters=value,
                    measured_at=datetime(
                        2026, 1, 1, 0, index, tzinfo=timezone.utc
                    ),
                )
                for index, value in enumerate((2.0, 2.4))
            ]

    analysis = analyze_wave_for_buoy(FakeReader(), "TW-GNSS-ONLY", 10, 0.1)

    assert analysis.estimated_wave_height_m == 0.4
    assert analysis.confidence == "partial"
    assert analysis.imu_vertical_acceleration_range_mps2 is None


def test_sensor_health_averages_consistent_redundant_channels() -> None:
    assert decide_channel(True, True) == "average"


def test_sensor_health_invalidates_degraded_redundant_channels() -> None:
    assert decide_channel(True, True, degraded=True) == "invalid"


def test_sensor_health_falls_back_to_better_quality_channel() -> None:
    evaluation = evaluate_sensor_health(
        {"temperature": 0.6},
        {
            "temperature": {
                "A": SimpleNamespace(quality="suspect"),
                "B": SimpleNamespace(quality="good"),
            }
        },
    )

    assert evaluation.degraded_sensors == ["temperature"]
    assert evaluation.decisions == {"temperature": "fallback_b"}


def test_sensor_health_falls_back_to_available_channel() -> None:
    assert decide_channel(True, False) == "fallback_a"
    assert decide_channel(False, True) == "fallback_b"


def test_sensor_health_invalidates_missing_channels() -> None:
    assert decide_channel(False, False) == "invalid"


def test_sensor_health_evaluation_composes_domain_rules() -> None:
    evaluation = evaluate_sensor_health(
        {"temperature": 0.6},
        {"temperature": {"A": SimpleNamespace(quality="good"), "B": None}},
    )

    assert evaluation.status == "degraded"
    assert evaluation.degraded_sensors == ["temperature"]
    assert evaluation.missing_sensors == ["temperature:B"]
    assert evaluation.decisions == {"temperature": "fallback_a"}


def test_maintenance_domain_detects_stale_active_buoy() -> None:
    now = datetime(2024, 1, 1, 1, 0)

    assert is_buoy_silent("active", datetime(2024, 1, 1, 0, 0), now, 3000) is True


def test_maintenance_domain_ignores_inactive_or_recent_buoys() -> None:
    now = datetime(2024, 1, 1, 1, 0)

    assert is_buoy_silent("inactive", datetime(2024, 1, 1, 0, 0), now, 3000) is False
    assert is_buoy_silent("active", datetime(2024, 1, 1, 0, 59), now, 3000) is False


def test_reading_quality_domain_classifies_latest_sensor_states() -> None:
    invalid, suspect = classify_latest_readings(
        {
            "temperature": [
                SimpleNamespace(quality="invalid", measured_at=datetime(2024, 1, 1))
            ],
            "pressure": [
                SimpleNamespace(quality="suspect", measured_at=datetime(2024, 1, 1))
            ],
            "salinity": [
                SimpleNamespace(quality="good", measured_at=datetime(2024, 1, 1))
            ],
            "wind": [],
        }
    )

    assert invalid == ["temperature"]
    assert suspect == ["pressure"]


def test_reading_quality_classifies_by_timestamp_not_input_order() -> None:
    invalid, suspect = classify_latest_readings(
        {
            "temperature": [
                SimpleNamespace(
                    quality="invalid", measured_at=datetime(2024, 1, 1, 0, 59)
                ),
                SimpleNamespace(
                    quality="good", measured_at=datetime(2024, 1, 1, 1)
                ),
            ]
        }
    )

    assert invalid == []
    assert suspect == []


@pytest.mark.parametrize(
    ("quality_a", "quality_b", "selected_channel"),
    [
        ("suspect", "good", "B"),
        ("good", "suspect", "A"),
        ("good", "good", "A"),
        ("invalid", "suspect", "B"),
        ("invalid", "invalid", "A"),
    ],
)
def test_summary_selection_prefers_quality_and_keeps_a_ties(
    quality_a: str, quality_b: str, selected_channel: str
) -> None:
    reading_a = SimpleNamespace(sensor_channel="A", quality=quality_a)
    reading_b = SimpleNamespace(sensor_channel="B", quality=quality_b)

    selected = select_summary_reading(reading_a, reading_b)

    assert selected is not None
    assert selected.sensor_channel == selected_channel


def test_summary_selection_falls_back_when_a_is_missing() -> None:
    reading_b = SimpleNamespace(sensor_channel="B", quality="invalid")

    assert select_summary_reading(None, reading_b) is reading_b


def test_sensor_selection_compatibility_export_is_shared_rule() -> None:
    from app.domain.sensors.sensor_selection import (
        select_summary_reading as legacy_select_summary_reading,
    )

    assert legacy_select_summary_reading is select_summary_reading


def test_sensor_completeness_domain_lists_partial_redundancy() -> None:
    missing = missing_sensor_channels(
        {
            "temperature": {"A": object(), "B": None},
            "pressure": {"A": None, "B": None},
            "salinity": {"A": object(), "B": object()},
        }
    )

    assert missing == ["temperature:B"]


def test_sensor_completeness_treats_an_omitted_channel_as_missing() -> None:
    assert missing_sensor_channels({"temperature": {"A": object()}}) == [
        "temperature:B"
    ]


def test_sensor_health_evaluation_accepts_an_omitted_redundant_channel() -> None:
    evaluation = evaluate_sensor_health(
        {"temperature": None},
        {"temperature": {"A": SimpleNamespace(quality="good")}}
    )

    assert evaluation.status == "degraded"
    assert evaluation.missing_sensors == ["temperature:B"]
    assert evaluation.decisions == {"temperature": "fallback_a"}


def test_sensor_completeness_rejects_unknown_channels() -> None:
    with pytest.raises(ValueError, match="Unsupported sensor channels for temperature: C"):
        missing_sensor_channels({"temperature": {"C": object()}})


def test_telemetry_domain_skips_invalid_and_stale_readings() -> None:
    now = datetime(2024, 1, 1, 1, 0)
    readings = [
        SimpleNamespace(quality="invalid", measured_at=datetime(2024, 1, 1, 0, 59)),
        SimpleNamespace(quality="good", measured_at=datetime(2024, 1, 1, 0, 0)),
        SimpleNamespace(quality="good", measured_at=datetime(2024, 1, 1, 0, 59)),
    ]

    usable = latest_usable_reading(readings, max_age_seconds=300, now=now)

    assert usable == [readings[2]]


def test_latest_usable_reading_does_not_require_newest_first_order() -> None:
    newest = SimpleNamespace(
        quality="good", measured_at=datetime(2024, 1, 1, 0, 59)
    )
    readings = [
        SimpleNamespace(quality="good", measured_at=datetime(2024, 1, 1, 0, 58)),
        newest,
        SimpleNamespace(quality="invalid", measured_at=datetime(2024, 1, 1, 1, 0)),
    ]

    assert latest_usable_reading(
        readings, max_age_seconds=300, now=datetime(2024, 1, 1, 1)
    ) == [newest]


def test_latest_usable_reading_orders_repeated_local_times_by_utc() -> None:
    madrid = ZoneInfo("Europe/Madrid")
    first_occurrence = SimpleNamespace(
        quality="good",
        measured_at=datetime(2024, 10, 27, 2, 30, tzinfo=madrid, fold=0),
    )
    second_occurrence = SimpleNamespace(
        quality="good",
        measured_at=datetime(2024, 10, 27, 2, 15, tzinfo=madrid, fold=1),
    )

    assert latest_usable_reading(
        [first_occurrence, second_occurrence],
        now=datetime(2024, 10, 27, 2, 30, tzinfo=madrid, fold=1),
    ) == [second_occurrence]


def test_direction_domain_uses_smallest_circular_difference() -> None:
    assert circular_difference_degrees(359, 1) == 2
    assert circular_difference_degrees(10, 190) == 180


def test_vector_domain_calculates_euclidean_difference() -> None:
    assert euclidean_difference((1, 2, 3), (4, 6, 3)) == 5


def test_vector_domain_rejects_different_dimensions() -> None:
    with pytest.raises(ValueError, match="same dimension"):
        euclidean_difference((1, 2), (1, 2, 3))


def test_delta_domain_calculates_absolute_scalar_difference() -> None:
    assert absolute_difference(2.5, 7.0) == 4.5


def test_sensor_health_rules_include_aggregate_degraded_families() -> None:
    degraded = degraded_sensor_names(
        {
            "temperature": 0.6,
            "wind_speed": 0.6,
            "wind_direction": None,
            "marine_current_speed": 0.3,
        }
    )

    assert degraded == ["temperature", "wind_speed", "marine_current_speed", "wind", "marine_current"]


def test_sensor_status_domain_distinguishes_available_health_states() -> None:
    assert sensor_health_status(False, False, False) == "insufficient_data"
    assert sensor_health_status(False, False, True) == "degraded"
    assert sensor_health_status(True, False, False) == "consistent"
    assert sensor_health_status(True, True, False) == "degraded"
    assert sensor_health_status(True, False, True) == "degraded"


def test_battery_health_domain_service_detects_lower_degraded_device() -> None:
    estimate = estimate_battery_health(72.0, 85.0, threshold=5.0)

    assert estimate.status == "degraded"
    assert estimate.delta_percent == 13.0
    assert estimate.degraded_devices == ("A",)


def test_battery_health_domain_service_accepts_exact_threshold() -> None:
    estimate = estimate_battery_health(80.0, 85.0, threshold=5.0)

    assert estimate.status == "consistent"
    assert estimate.delta_percent == 5.0
    assert estimate.degraded_devices == ()


def test_battery_health_domain_service_requires_both_devices() -> None:
    estimate = estimate_battery_health(72.0, None, threshold=5.0)

    assert estimate.status == "insufficient_data"
    assert estimate.delta_percent is None


@pytest.mark.parametrize("threshold", [-1.0, float("nan"), float("inf")])
def test_battery_health_domain_service_rejects_invalid_threshold(
    threshold: float,
) -> None:
    with pytest.raises(ValueError, match="non-negative finite number"):
        estimate_battery_health(72.0, 85.0, threshold)


@pytest.mark.parametrize(
    "percentage", [-0.1, 100.1, float("nan"), float("inf")]
)
def test_battery_health_domain_service_rejects_invalid_battery_percentages(
    percentage: float,
) -> None:
    with pytest.raises(ValueError, match="battery percentage must be between 0 and 100"):
        estimate_battery_health(percentage, 85.0, threshold=5.0)


def test_battery_health_snapshot_freezes_degraded_devices() -> None:
    snapshot = BatteryHealthSnapshot(
        buoy_id="buoy-1",
        status="degraded",
        device_a_percent=70.0,
        device_b_percent=85.0,
        checked_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
        delta_percent=15.0,
        degraded_devices=["A"],
    )

    assert snapshot.degraded_devices == ("A",)
    assert not hasattr(snapshot.degraded_devices, "append")


@pytest.mark.parametrize(
    "snapshot_values",
    [
        {"status": "degraded", "device_a_percent": 70.0, "device_b_percent": 85.0,
         "delta_percent": 15.0, "degraded_devices": ()},
        {"status": "consistent", "device_a_percent": 70.0, "device_b_percent": 85.0,
         "delta_percent": 15.0, "degraded_devices": ("A",)},
        {"status": "degraded", "device_a_percent": 70.0, "device_b_percent": 85.0,
         "delta_percent": 15.0, "degraded_devices": ("B",)},
        {"status": "insufficient_data", "device_a_percent": 70.0, "device_b_percent": None,
         "delta_percent": 0.0, "degraded_devices": ()},
    ],
)
def test_battery_health_snapshot_rejects_inconsistent_results(snapshot_values) -> None:
    with pytest.raises(ValueError):
        BatteryHealthSnapshot(
            buoy_id="buoy-1",
            checked_at=datetime(2024, 1, 1, tzinfo=timezone.utc),
            **snapshot_values,
        )


def test_battery_analysis_domain_service_estimates_discharge() -> None:
    readings = [
        BatterySample(80.0, datetime(2024, 1, 1, 2, 0)),
        BatterySample(90.0, datetime(2024, 1, 1, 0, 0)),
    ]

    estimate = estimate_battery_discharge(readings)

    assert estimate.change_percent == -10.0
    assert estimate.discharge_rate_percent_per_hour == 5.0
    assert estimate.estimated_hours_remaining == 16.0
    assert estimate.confidence == "experimental"


def test_battery_analysis_orders_samples_by_measurement_time() -> None:
    readings = [
        BatterySample(90.0, datetime(2024, 1, 1, 0, 0)),
        BatterySample(80.0, datetime(2024, 1, 1, 2, 0, tzinfo=timezone.utc)),
    ]

    estimate = estimate_battery_discharge(readings)

    assert estimate.latest_percent == 80.0
    assert estimate.oldest_percent == 90.0
    assert estimate.discharge_rate_percent_per_hour == 5.0


@pytest.mark.parametrize("percentage", [-0.1, 100.1, float("nan"), float("inf")])
def test_battery_sample_rejects_out_of_range_percentage(percentage: float) -> None:
    with pytest.raises(ValueError, match="Battery percentage must be between 0 and 100"):
        BatterySample(percentage, datetime(2024, 1, 1))


def test_battery_application_service_uses_device_port() -> None:
    class FakeReader:
        def list_batteries(self, buoy_id, limit, device_id=None):
            assert device_id == "B"
            return [
                SimpleNamespace(battery_percent=80.0, measured_at=datetime(2024, 1, 1, 2, 0)),
                SimpleNamespace(battery_percent=90.0, measured_at=datetime(2024, 1, 1, 0, 0)),
            ]

    analysis = analyze_battery_for_buoy(FakeReader(), "TW-BAT", "B", 10)

    assert isinstance(analysis, BatteryAnalysisSnapshot)
    assert analysis.device_id == "B"
    assert analysis.discharge_rate_percent_per_hour == 5.0


def test_battery_health_application_service_reads_both_devices() -> None:
    class FakeReader:
        def latest_battery(self, buoy_id, device_id=None):
            if device_id == "A":
                return SimpleNamespace(battery_percent=72.0)
            return SimpleNamespace(battery_percent=85.0)

    health = analyze_battery_health_for_buoy(FakeReader(), "TW-HEALTH", 5.0)

    assert isinstance(health, BatteryHealthSnapshot)
    assert health.status == "degraded"
    assert health.degraded_devices == ("A",)


def test_battery_health_use_case_publishes_metrics_after_reading_both_devices() -> None:
    calls = []

    class FakeReader:
        def buoy_exists(self, buoy_id):
            calls.append(("exists", buoy_id))
            return True

        def latest_battery(self, buoy_id, device_id=None):
            calls.append(("read", device_id))
            return SimpleNamespace(battery_percent=70.0 if device_id == "A" else 80.0)

    class FakeMetrics:
        def record_health(self, buoy_id, device_a, device_b, delta):
            calls.append(("metrics", buoy_id, device_a, device_b, delta))

    health = evaluate_battery_health_for_buoy(
        FakeReader(), FakeMetrics(), "TW-HEALTH", 5.0
    )

    assert isinstance(health, BatteryHealthSnapshot)
    assert calls == [
        ("exists", "TW-HEALTH"),
        ("read", "A"),
        ("read", "B"),
        ("metrics", "TW-HEALTH", 70.0, 80.0, 10.0),
    ]


def test_battery_health_use_case_skips_metrics_for_unknown_buoy() -> None:
    class FakeReader:
        def buoy_exists(self, buoy_id):
            return False

    class FakeMetrics:
        def record_health(self, *args):
            raise AssertionError("unknown buoy must not publish metrics")

    assert (
        evaluate_battery_health_for_buoy(
            FakeReader(), FakeMetrics(), "missing", 5.0
        )
        is None
    )


def test_temperature_domain_service_detects_rising_anomaly() -> None:
    estimate = estimate_temperature([30.0, 20.0, 20.0], threshold=2.0)

    assert estimate.trend == "rising"
    assert estimate.average_temperature == 23.33
    assert estimate.is_anomaly is True
    assert estimate.anomaly_reason is not None


def test_temperature_estimator_accepts_immutable_sequences() -> None:
    estimate = estimate_temperature((30.0, 20.0, 20.0), threshold=2.0)

    assert estimate.sample_count == 3
    assert estimate.latest_temperature == 30.0


def test_temperature_application_service_filters_invalid_readings() -> None:
    class FakeReader:
        def list_temperatures(self, buoy_id, limit, sensor_channel="A"):
            return [
                SimpleNamespace(temperature_celsius=30.0, quality="good"),
                SimpleNamespace(temperature_celsius=20.0, quality="good"),
                SimpleNamespace(temperature_celsius=100.0, quality="invalid"),
            ]

    analysis = analyze_temperature_for_buoy(FakeReader(), "TW-TEMP", 10, 2.0)

    assert isinstance(analysis, TemperatureAnalysisSnapshot)
    assert analysis.sample_count == 2
    assert analysis.latest_temperature == 30.0
    assert analysis.trend == "rising"


def test_temperature_application_helpers_share_filtered_readings() -> None:
    class FakeReader:
        def list_temperatures(self, buoy_id, limit, sensor_channel="A"):
            return [
                SimpleNamespace(temperature_celsius=30.0, quality="good"),
                SimpleNamespace(temperature_celsius=100.0, quality="invalid"),
            ]

    readings = list_valid_temperature_readings(FakeReader(), "TW-TEMP", 10)
    analysis = analyze_temperature_readings("TW-TEMP", readings, 2.0)

    assert len(readings) == 1
    assert analysis.sample_count == 1


def test_wave_fusion_recovers_known_period_from_synthetic_gnss_and_imu() -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    period_seconds = 8.0
    timestamps = [index * 0.25 for index in range(97)]
    locations = [
        SimpleNamespace(
            measured_at=start + timedelta(seconds=seconds),
            altitude_meters=4.2 + 0.75 * sin(2 * pi * seconds / period_seconds),
            quality="good",
        )
        for seconds in timestamps
    ]
    imu_readings = [
        SimpleNamespace(
            measured_at=start + timedelta(seconds=seconds),
            acceleration_z_mps2=9.81 + 0.4 * sin(2 * pi * seconds / period_seconds),
            quality="good",
        )
        for seconds in timestamps
    ]

    class SyntheticReader:
        def list_locations(self, buoy_id, limit):
            return locations

        def list_imu(self, buoy_id, limit, sensor_channel):
            return imu_readings

    analysis = analyze_wave_for_buoy(
        SyntheticReader(), "TW-SYNTHETIC-WAVE", len(timestamps), 0.1
    )

    assert analysis.sample_count == len(timestamps)
    assert analysis.gnss_vertical_range_m == pytest.approx(1.5)
    assert analysis.imu_vertical_acceleration_range_mps2 == pytest.approx(0.8)
    assert analysis.estimated_wave_height_m == pytest.approx(0.79)
    assert analysis.estimated_period_seconds == pytest.approx(period_seconds)
    assert analysis.period_confidence == "experimental"
    assert analysis.confidence == "experimental"


def test_wave_use_case_publishes_metrics_after_existing_buoy_analysis() -> None:
    events = []

    class Reader:
        def buoy_exists(self, buoy_id):
            events.append(("exists", buoy_id))
            return True

        def list_imu(self, buoy_id, limit, sensor_channel):
            events.append(("imu", buoy_id, limit, sensor_channel))
            return []

        def list_locations(self, buoy_id, limit):
            events.append(("locations", buoy_id, limit))
            return []

    class Metrics:
        def record_analysis(self, result):
            events.append(("metrics", result.buoy_id))

    result = analyze_and_publish_wave_for_buoy(
        Reader(), Metrics(), "buoy-1", 10, 0.1
    )

    assert result is not None
    assert events == [
        ("exists", "buoy-1"),
        ("imu", "buoy-1", 10, None),
        ("locations", "buoy-1", 10),
        ("metrics", "buoy-1"),
    ]


def test_wave_use_case_skips_analysis_and_metrics_for_unknown_buoy() -> None:
    class Reader:
        def buoy_exists(self, buoy_id):
            return False

        def list_imu(self, *args):
            raise AssertionError("unknown buoy must not query IMU")

        def list_locations(self, *args):
            raise AssertionError("unknown buoy must not query locations")

    class Metrics:
        def record_analysis(self, result):
            raise AssertionError("unknown buoy must not publish metrics")

    assert (
        analyze_and_publish_wave_for_buoy(
            Reader(), Metrics(), "missing", 10, 0.1
        )
        is None
    )
