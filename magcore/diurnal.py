"""Diurnal correction: remove the time-varying background field measured by
a stationary base station from the drone's magnetic readings.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


# A drone sample is supported by the base record when the record has a
# reading within this long on both sides of it. Ten minutes is ten samples
# of a 1-minute observatory file - one or two missing minutes are not a
# hole - and far less than the hours a real hole is: a base logger that
# stopped and was restarted, a day whose observatory file is not there.
# The same figure decides the flight-day coverage shown when the base is
# uploaded (store.Project._base_flight_coverage), so the two agree.
BASE_SUPPORT_WINDOW_SECONDS = 600.0


@dataclass
class DiurnalResult:
    corrected: np.ndarray
    coverage_pct: float
    base_reference_value: float
    base_time_range: tuple
    drone_time_range: tuple
    has_overlap: bool
    # True for each drone sample the base record does not support: one
    # outside the record's own [t0, t1] - np.interp has no extrapolation
    # mode, so those get base_interp clamped to the nearest boundary
    # reading instead of tracking the (still varying) real field, a real
    # mechanism for a day-specific offset (the base logger powered on after
    # takeoff or off before landing) - or one inside a hole in the record
    # (BASE_SUPPORT_WINDOW_SECONDS), where np.interp draws a straight line
    # from the last reading before the hole to the first one after it.
    # Until 2026-11 only the first kind was counted: a record of 09-10 h
    # and 12-13 h reported a flight at 11 h as 100% covered, none
    # extrapolated. Same length as drone_mag/corrected.
    extrapolated_mask: np.ndarray


def apply_diurnal_correction(
    drone_timestamps: pd.Series,
    drone_mag: np.ndarray,
    base_df: pd.DataFrame,
    time_offset_seconds: float = 0.0,
    reference: str = "mean",
) -> DiurnalResult:
    """Subtract (interpolated base reading - reference level) from drone_mag.

    time_offset_seconds shifts the base station clock to compensate for an
    unsynced logger clock (common when the base unit isn't GPS-time-synced);
    positive shifts the base timestamps later.
    reference: "mean" (mean of base samples inside the drone's flight
    window) or a fixed numeric string/float base level.
    """
    base = base_df.sort_values("timestamp").copy()
    base["timestamp"] = base["timestamp"] + pd.Timedelta(seconds=time_offset_seconds)

    base_t = base["timestamp"].astype("int64").to_numpy()
    drone_t = pd.Series(drone_timestamps).astype("int64").to_numpy()

    base_interp = np.interp(drone_t, base_t, base["mag"].to_numpy())

    # supported: a base reading within the window before and after
    window_ns = int(BASE_SUPPORT_WINDOW_SECONDS * 1e9)
    after_index = np.searchsorted(base_t, drone_t, side="left")
    last = len(base_t) - 1
    before_t = base_t[np.clip(after_index - 1, 0, last)]
    after_t = base_t[np.clip(after_index, 0, last)]
    exact = (after_index <= last) & (after_t == drone_t)
    within = exact | (
        (after_index > 0) & (after_index <= last)
        & (drone_t - before_t <= window_ns) & (after_t - drone_t <= window_ns)
    )
    coverage_pct = float(100.0 * within.sum() / len(within)) if len(within) else 0.0

    if reference == "mean":
        window = base[
            (base["timestamp"] >= pd.Timestamp(drone_timestamps.min()))
            & (base["timestamp"] <= pd.Timestamp(drone_timestamps.max()))
        ]
        ref_value = float(window["mag"].mean()) if len(window) else float(base["mag"].mean())
    elif reference == "first":
        ref_value = float(base["mag"].iloc[0])
    else:
        ref_value = float(reference)

    correction = base_interp - ref_value
    corrected = np.asarray(drone_mag, dtype=float) - correction

    return DiurnalResult(
        corrected=corrected,
        coverage_pct=coverage_pct,
        base_reference_value=ref_value,
        base_time_range=(base["timestamp"].min(), base["timestamp"].max()),
        drone_time_range=(drone_timestamps.min(), drone_timestamps.max()),
        has_overlap=bool(coverage_pct > 0),
        extrapolated_mask=~within,
    )
