"""Processing steps that gave a plausible wrong number on realistic input.

Found in the whole-program review of 2026-11-14 (Codex, GPT-6-Astra).
"""
from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import pytest

from app.io_.drone_loader import _fill_over_time
from magcore import statistical_leveling as sl
from magcore.diurnal import BASE_SUPPORT_WINDOW_SECONDS, apply_diurnal_correction
from magcore.filters import filter_by_record, lowpass_filter
from magcore.repeat_passes import find_repeat_passes, solve_offsets


# ------------------------------------------------------------------ loader

def test_a_sparse_gps_field_is_filled_along_time_not_along_the_row_number():
    t = pd.to_datetime("2026-11-10") + pd.to_timedelta([0.0, 1.0, 10.0, 10.5, 11.0], unit="s")
    altitude = pd.Series([100.0, np.nan, 120.0, np.nan, 122.0])
    filled = _fill_over_time(altitude, pd.Series(t))
    assert filled[1] == pytest.approx(102.0)            # 1 s of the way through a 10 s gap; by row it was 110
    assert filled[3] == pytest.approx(121.0)
    # before the first and after the last reading: held
    assert _fill_over_time(pd.Series([np.nan, 5.0, np.nan]), pd.Series(t[:3])).tolist() == [5.0, 5.0, 5.0]


# ------------------------------------------------------------------ filters

def _record(start, seconds, rate_hz, level, seed):
    n = int(seconds * rate_hz)
    t = pd.Timestamp(start) + pd.to_timedelta(np.arange(n) / rate_hz, unit="s")
    rng = np.random.default_rng(seed)
    return pd.Series(t), level + 3.0 * np.sin(2 * np.pi * 0.05 * np.arange(n) / rate_hz) + rng.normal(0, 0.5, n)


def test_flights_uploaded_together_are_each_filtered_as_their_own_record():
    t1, v1 = _record("2026-11-10 01:00:00", 120, 10.0, 50000.0, 1)
    t2, v2 = _record("2026-11-10 03:00:00", 120, 100.0, 50400.0, 2)      # two hours later, another rate, another level
    t, v = pd.concat([t1, t2], ignore_index=True), np.concatenate([v1, v2])

    together = filter_by_record(v, t, lowpass_filter, cutoff_hz=1.0)
    alone1, alone2 = lowpass_filter(v1, t1, cutoff_hz=1.0), lowpass_filter(v2, t2, cutoff_hz=1.0)
    assert np.allclose(together[: len(v1)], alone1) and np.allclose(together[len(v1):], alone2)

    # as one series the 400 nT between the flights is smeared into both ends,
    # and the 10 Hz flight is filtered as if it were 100 Hz
    as_one = lowpass_filter(v, t, cutoff_hz=1.0)
    assert abs(as_one[len(v1) - 1] - alone1[-1]) > 50.0
    assert np.std(as_one[200:1000] - alone1[200:1000]) > 0.1     # everything between 0.1 and 1 Hz was taken out as well


def test_a_single_flight_is_filtered_exactly_as_before_and_a_tiny_record_is_left_alone():
    t, v = _record("2026-11-10 01:00:00", 60, 10.0, 50000.0, 3)
    assert np.array_equal(filter_by_record(v, t, lowpass_filter, cutoff_hz=1.0), lowpass_filter(v, t, cutoff_hz=1.0))
    # 13 to 15 samples used to raise inside filtfilt
    for n in (2, 13, 14, 15):
        short_t, short_v = t.iloc[:n], v[:n]
        assert np.array_equal(lowpass_filter(short_v, short_t, cutoff_hz=1.0), short_v)
    # a dropout of about a second does not split a flight
    gappy_t = pd.concat([t.iloc[:300], t.iloc[300:] + pd.Timedelta(seconds=1.2)], ignore_index=True)
    assert np.array_equal(filter_by_record(v, gappy_t, lowpass_filter, cutoff_hz=1.0), lowpass_filter(v, gappy_t, cutoff_hz=1.0))


# ------------------------------------------------------------------ diurnal

def _base(*spans):
    parts = []
    for start, end in spans:
        t = pd.date_range(start, end, freq="1s")
        parts.append(pd.DataFrame({"timestamp": t, "mag": 50000.0 + np.arange(len(t)) * 0.001}))
    return pd.concat(parts, ignore_index=True)


def test_a_flight_inside_a_hole_of_the_base_record_is_not_called_covered():
    base = _base(("2026-11-10 09:00", "2026-11-10 10:00"), ("2026-11-10 12:00", "2026-11-10 13:00"))
    in_hole = pd.Series(pd.date_range("2026-11-10 11:00", "2026-11-10 11:20", freq="1s"))
    result = apply_diurnal_correction(in_hole, np.full(len(in_hole), 50100.0), base)
    assert result.coverage_pct == 0.0 and result.has_overlap is False
    assert result.extrapolated_mask.all()

    covered = pd.Series(pd.date_range("2026-11-10 09:20", "2026-11-10 09:40", freq="1s"))
    result = apply_diurnal_correction(covered, np.full(len(covered), 50100.0), base)
    assert result.coverage_pct == 100.0 and not result.extrapolated_mask.any()

    # a flight that runs from the record into the hole: covered up to the window past its last reading
    partly = pd.Series(pd.date_range("2026-11-10 09:50", "2026-11-10 10:30", freq="1s"))
    result = apply_diurnal_correction(partly, np.full(len(partly), 50100.0), base)
    supported_until = pd.Timestamp("2026-11-10 10:00")
    assert not result.extrapolated_mask[(partly <= supported_until).to_numpy()].any()
    assert result.extrapolated_mask[(partly > supported_until).to_numpy()].all()


def test_a_missing_minute_or_two_in_an_observatory_record_is_not_a_hole():
    t = pd.date_range("2026-11-10 00:00", "2026-11-10 08:00", freq="1min")
    base = pd.DataFrame({"timestamp": t, "mag": 50000.0 + np.sin(np.arange(len(t)) / 50.0)})
    base = base[(base["timestamp"] < "2026-11-10 03:00") | (base["timestamp"] > "2026-11-10 03:05")]   # five minutes missing
    assert 5 * 60 < BASE_SUPPORT_WINDOW_SECONDS
    flight = pd.Series(pd.date_range("2026-11-10 02:30", "2026-11-10 03:30", freq="1s"))
    result = apply_diurnal_correction(flight, np.full(len(flight), 50100.0), base)
    assert result.coverage_pct == 100.0


# ------------------------------------------------------------------ levelling

def _survey(cross_positions, gradient_nt_per_m):
    y = np.arange(0.0, 1000.0, 5.0)
    return pd.concat(
        [pd.DataFrame({"x": cx, "y": y, "line_id": i, "anomaly": gradient_nt_per_m * cx}) for i, cx in enumerate(cross_positions)],
        ignore_index=True,
    )


def test_a_missing_line_does_not_turn_the_regional_gradient_into_level_corrections():
    """20 lines 50 m apart, the tenth excluded; a regional gradient of 10 nT
    per line spacing and no level error at all."""
    positions = np.delete(np.arange(0.0, 1000.0, 50.0), 9)
    result = sl.compute_statistical_leveling(_survey(positions, 0.2), "anomaly", 90.0, 50.0)
    assert result.applied
    assert max(abs(v) for v in result.line_shifts.values()) < 1e-6        # fitted against line rank this was 3.5 nT

    assert np.allclose(sl._line_positions(list(range(5)), dict(enumerate([0.0, 50.0, 100.0, 200.0, 250.0]))), [0, 1, 2, 4, 5])


def test_a_real_level_error_is_still_found_on_evenly_spaced_lines():
    df = _survey(np.arange(0.0, 1000.0, 50.0), 0.02)
    offsets = np.zeros(20)
    offsets[7], offsets[12] = 6.0, -4.0
    df["anomaly"] = df["anomaly"] + offsets[df["line_id"].to_numpy()]
    result = sl.compute_statistical_leveling(df, "anomaly", 90.0, 50.0)
    assert result.applied
    assert result.line_shifts[7] < -3.0 and result.line_shifts[12] > 2.0   # the shift is what is added to the line
    assert result.roughness_after_nt < 0.5 * result.roughness_before_nt


# ------------------------------------------------------------------ repeat passes

def test_a_line_flown_in_two_flights_is_never_attributed_to_a_flight_it_is_not_in():
    y = np.arange(0.0, 400.0, 2.0)
    t0 = pd.Timestamp("2026-11-10 01:00:00")

    def line(line_id, x, flights, value_offset=0.0):
        n = len(y)
        flight = np.where(np.arange(n) < n // 2, flights[0], flights[1])
        return pd.DataFrame({
            "x": x, "y": y, "line_id": line_id, "source_file_index": flight,
            "anomaly": 100.0 * np.sin(y / 60.0) + value_offset,
            "timestamp": t0 + pd.to_timedelta(np.arange(n) + 1000 * line_id, unit="s"),
        })

    # line 0: first half in flight 0, second half in flight 2 (resumed after a battery change);
    # line 1: the same ground again, all in flight 3, reading 5 nT higher
    df = pd.concat([line(0, 0.0, (0, 2)), line(1, 1.0, (3, 3), 5.0)], ignore_index=True)
    pairs = find_repeat_passes(df, 0.0, 50.0)
    assert len(pairs) == 1
    offsets = solve_offsets(pairs)
    assert 1 not in offsets                                  # the median of (0, 2) - a flight this line is not in
    assert set(offsets) <= {0, 2, 3}
