"""In-memory per-project state and pipeline orchestration."""
from __future__ import annotations


import io
import threading
import time
import uuid
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import rasterio
from matplotlib.path import Path as MplPath
from pyproj import Transformer

from .io_.base_loader import load_base_csvs
from .io_.drone_loader import load_drone_csvs
from .models import (
    HeightNormalizationApplyRequest,
    RepeatPassApplyRequest,
    RepeatPassRequest,
    SourceRemovalRequest,
    InversionParams,
    ManualExcludeRequest,
    ManualSmoothRequest,
    ProcessParams,
    QcCertificateRequest,
)
from magcore import progress
from magcore.base_qc import process_base_station
from magcore.base_segments import level_base_segments
from magcore.manual_smooth import apply_manual_smoothing
from magcore.source_removal import apply_source_removals, fit_source_removal
from magcore.height_normalization import (
    HeightNormalization,
    HeightNormalizationError,
    altitude_stats,
    correction_stats,
    fit_height_normalization,
)
from magcore.crossover_leveling import CrossoverLevelingResult, apply_crossover_leveling, compute_crossover_leveling
from magcore.despike import despike
from magcore.diurnal import BASE_SUPPORT_WINDOW_SECONDS, apply_diurnal_correction
from magcore.filters import filter_by_record, lowpass_filter, moving_average_filter, notch_filter, savgol_filter_1d
from magcore.gridding import GridResult
from magcore.igrf import compute_igrf_total_field, mean_inclination_declination
from magcore.intermagnet import haversine_km
from magcore.inversion import InversionResult
from magcore.leveling import HeadingLevelingResult, apply_heading_correction, compute_heading_correction
from magcore.line_overlap import resolve_line_overlaps
from magcore.lines import (
    detect_lines,
    detect_tie_lines,
    estimate_line_spacing_m,
    group_turn_segments,
    project_to_local_xy,
    resolve_korea_projection_epsg,
)
from magcore.gps_lag import apply_gps_mag_lag
from magcore.heading_calibration import (
    HeadingCalibrationError,
    build_turn_based_calibration,
    calibration_angular_coverage_deg,
    cross_validate_heading_effect_map,
    fit_heading_effect_map,
    magnetic_heading,
)
from magcore.qc_certificate import evaluate_qc_certificate
from magcore.report import generate_report_markdown
from magcore.sway import detect_sway
from magcore.render import polygon_to_bln_bytes
from magcore.line_resolution import assess_line_resolution
from magcore.repeat_passes import find_repeat_passes, solve_offsets
from magcore.repeat_passes import summarize as summarize_repeat_passes
from magcore.statistical_leveling import (
    StatisticalLevelingResult,
    apply_statistical_leveling,
    compute_statistical_leveling,
    measure_striping,
)
from magcore.noise_qc import compute_difference_qc
from magcore.export_formats import ExportError, points_to_geosoft_xyz, points_to_gpkg
from magcore.render import grid_to_png_overlay
from magcore.repeatability import analyze_repeatability
from magcore.sampling_qc import compute_sampling_distance_qc
from .project_common import (
    azimuth_from_north,
    OverlayState,
    ProjectError,
    _GRID_CACHE_MAX_ENTRIES,
    _PIPELINE_PROGRESS,
    _TRANSFORM_CACHE_MAX_ENTRIES,
    _as_job,
    _detection_params,
    _heading_correction_should_apply,
    _heading_correction_summary,
    _line_summaries,
    _median_speed_mps,
    _overlap_overrides_for,
    point_run_ids,
    transit_summary,
    _statistical_leveling_summary,
    _stats,
    boundary_rings,
)
from .project_block_leveling import BlockLevelingMixin
from .project_sensor_height import SensorHeightMixin
from magcore.sensor_height import SensorHeightCorrection
from .project_report import ReportMixin
from .project_observatory import ObservatoryMixin
from magcore.sensor_pair import sensor_pair_report
from .project_grids import GridMixin
from .project_interpretation import InterpretationMixin
from .project_inversion import InversionMixin
from .project_persistence import PersistenceMixin


def _sensor_pair_summary(df: pd.DataFrame, labels: list | None, used: str) -> dict:
    """What the two sensors say about each other on this survey, from
    magcore.sensor_pair (the report MineMag shows): their offset, how
    much their difference scatters in flight, each one's direction effect
    (mean reading on the lines flown one way against the other way) and
    background scatter - the numbers that say which channel to process.
    Needs the lines, so it runs after line detection."""
    labels = list(labels or ["1", "2"])[:2]
    both = df["mag_ch1"].notna() & df["mag_ch2"].notna()
    sub = df.loc[both]
    if len(sub) < 100:
        return {"available": False, "labels": labels, "used": used, "reason": "두 센서가 함께 기록된 측점이 부족합니다."}
    t_ms = (sub["timestamp"] - sub["timestamp"].min()).dt.total_seconds().to_numpy() * 1000.0
    long = pd.concat([
        pd.DataFrame({"sensor": k, "t_ms": t_ms, "tfa": (sub[f"mag_ch{k}"] - sub["mag_ch1"].median()).to_numpy(),
                      "x": sub["x"].to_numpy(), "y": sub["y"].to_numpy(), "line_id": sub["line_id"].to_numpy()})
        for k in (1, 2)
    ], ignore_index=True)
    try:
        report = sensor_pair_report(long)
    except Exception as exc:  # noqa: BLE001 - a diagnostic must never fail a run
        return {"available": False, "labels": labels, "used": used, "reason": f"센서 쌍 진단 실패: {exc}"}
    if report is None:
        return {"available": False, "labels": labels, "used": used, "reason": "두 센서가 함께 기록된 측점이 부족합니다."}
    name = {"1": labels[0], "2": labels[1]}
    direction = report.get("direction") or {}
    effect = direction.get("forward_minus_backward_nt")
    background = report.get("background_std_nt")
    cleaner = min(background, key=lambda k: background[k]) if background and all(v is not None for v in background.values()) else None
    return {
        "available": True,
        "labels": labels,
        "used": used,
        "n_paired": report["n_paired"],
        "offset_nt": report["offset_nt"],                                   # sensor 2 minus sensor 1
        "difference_std_flight_nt": report["difference_std_flight_nt"],
        "direction_effect_nt": {name[k]: v for k, v in effect.items()} if effect else None,
        "background_std_nt": {name[k]: v for k, v in background.items()} if background else None,
        "cleaner": name[cleaner] if cleaner else None,
    }


# File-to-file level check (Project._check_file_level_offsets): the cell two
# files must share to be compared there, and how many such cells a file
# needs before its offset is judged (20 x 5 m = 100 m of track flown twice).
FILE_LEVEL_CELL_M = 5.0
FILE_LEVEL_MIN_CELLS = 20

@dataclass
class Project(BlockLevelingMixin, SensorHeightMixin, ReportMixin, ObservatoryMixin, GridMixin, InterpretationMixin, InversionMixin, PersistenceMixin):
    id: str
    drone_raw: pd.DataFrame | None = None
    base_raw: pd.DataFrame | None = None
    base_processed: pd.DataFrame | None = None  # base_raw after trim+despike QC (base_qc.py) - see run_pipeline
    base_qc_info: dict | None = None
    base_leveling = None            # BaseLevelingResult when a base log was levelled
    base_leveling_info: dict | None = None
    overlap_info: dict | None = None
    # the ferry legs line detection took out, as detect_lines reported them
    # (rows named by point_id) - see project_common.transit_summary
    transit_runs: list | None = None
    base_source: dict | None = None  # set when base_raw came from an INTERMAGNET observatory rather than a local upload
    # A parsed-but-not-yet-applied INTERMAGNET observatory fetch/upload -
    # see preview_intermagnet_text/fetch_intermagnet_preview and
    # apply_intermagnet_preview. Kept server-side so "이 자료 사용" doesn't
    # need to re-send the whole (potentially large) IAGA-2002 text.
    intermagnet_preview: object = None
    # A parsed-but-not-yet-applied multi-observatory nearest-station
    # estimate (list of IagaObservatoryData + combined IDW DataFrame) - see
    # fetch_nearest_intermagnet_preview / apply_nearest_intermagnet_preview.
    intermagnet_nearest_preview: object = None
    # Same shape as intermagnet_nearest_preview, but kept around after
    # apply_nearest_intermagnet_preview clears the preview - backs the
    # comparison chart (get_nearest_intermagnet_comparison) so the user can
    # still see the individual station data an already-applied estimate
    # was built from, not just while it's pending confirmation.
    intermagnet_nearest_last_result: object = None
    processed: pd.DataFrame | None = None
    # processed, before any manual smoothing (set_manual_smoothing) is
    # applied - the pristine base that manual smoothing is re-derived from
    # on every call, so toggling/adding smoothed points never compounds.
    processed_base: pd.DataFrame | None = None
    # point_ids flagged as affected by a localized non-geological
    # disturbance (building, fence, vehicle, ...) and interpolated across
    # - see _apply_manual_smoothing / set_manual_smoothing.
    manual_smooth_point_ids: set = field(default_factory=set)
    # Ground-structure fields fitted and subtracted as models, in the order
    # they were added - see processing/source_removal.py. Applied to
    # processed_base before the point smoothing above, so either can be
    # undone without disturbing the other.
    source_removals: list = field(default_factory=list)
    # Optional user-drawn [[lat, lon], ...] polygon that clips grid display
    # (overlay/export) to exactly that outline, on top of the automatic
    # convex-hull extrapolation cap in gridding.py - see set_display_boundary.
    display_boundary_polygon: list[list[float]] | None = None
    # True once the user has set the boundary themselves - drawn it, read
    # it from a file, or taken it off (GridMixin.set_display_boundary).
    # Processing then leaves it alone instead of replacing it with the
    # automatic one; asking for an automatic boundary clears it again.
    display_boundary_manual: bool = False
    # Diagnostics from the last automatic boundary generation (buffer used,
    # area, dropped parts/holes, warnings) or {"failed": True, "reason":...}
    # - surfaced in process_summary so the user can see what the boundary
    # they didn't draw themselves actually did.
    auto_boundary_info: dict | None = None
    # point_id -> True (force include, even if auto-excluded) | False (force
    # exclude, even if auto-included). Absent point_ids fall back to the
    # automatic line_id>=0 result.
    manual_overrides: dict = field(default_factory=dict)
    utm_epsg: int | None = None
    dominant_azimuth_deg: float | None = None
    line_spacing_m: float | None = None
    heading_leveling: HeadingLevelingResult | None = None
    # Whether heading_leveling's offset was actually subtracted from the
    # data, as opposed to only measured - see run_pipeline.
    heading_correction_applied: bool = False
    statistical_leveling: StatisticalLevelingResult | None = None
    striping_info: dict | None = None
    line_resolution_info: dict | None = None
    sensor_pair_info: dict | None = None      # two-sensor loggers only - see _sensor_pair_summary
    inclination_deg: float | None = None
    declination_deg: float | None = None
    diurnal_info: dict | None = None
    despike_info: dict | None = None
    sway_info: dict | None = None
    calibration_raw: pd.DataFrame | None = None
    heading_calibration_info: dict | None = None
    crossover_info: dict | None = None
    gps_lag_info: dict | None = None
    noise_qc_info: dict | None = None
    sampling_qc_info: dict | None = None
    file_level_info: dict | None = None
    repeatability_raw: pd.DataFrame | None = None
    repeatability_summary_cache: dict | None = None
    multiscale_edges_summary_cache: dict | None = None
    lineament_summary_cache: dict | None = None
    tilt_depth_cache: dict | None = None
    as_depth_cache: dict | None = None
    spectral_depth_cache: dict | None = None
    contact_summary_cache: dict | None = None
    prospectivity_summary_cache: dict | None = None
    prospectivity_score_grid: np.ndarray | None = None
    prospectivity_score_easting: np.ndarray | None = None
    prospectivity_score_northing: np.ndarray | None = None
    prospectivity_score_cell_size_m: float | None = None
    inversion_summary_cache: dict | None = None
    euler_summary_cache: dict | None = None
    target_summary_cache: dict | None = None
    qc_certificate_cache: dict | None = None
    repeat_pass_summary_cache: dict | None = None
    geology_stats_cache: dict | None = None
    reference_layers: dict = field(default_factory=dict)  # name -> raw GeoTIFF bytes
    reference_vectors: dict = field(default_factory=dict)  # name -> parsed vector layer (magcore.vector_layer)
    # What the layer manager shows, in its order: [{type, name, opacity,
    # visible, path?, scheme?}]. The map's own state, mirrored here by the
    # frontend so a saved project comes back with its layers.
    reference_layer_state: list = field(default_factory=list)
    last_params: ProcessParams | None = None
    grid_cache: dict = field(default_factory=dict)
    transform_cache: dict = field(default_factory=dict)
    dem_bytes: bytes | None = None
    dem_name: str | None = None
    # User-digitized geology blocks for the inversion reference model -
    # each: {"id": int, "name": str, "susceptibility_si": float,
    # "path": [[lat, lon], ...]}. See run_inversion's geology reference
    # handling and add/update/remove_geology_unit below.
    geology_units: list = field(default_factory=list)
    geology_unit_next_id: int = 1
    inversion_result: InversionResult | None = None
    inversion_params: InversionParams | None = None
    inversion_field_intensity_nt: float | None = None
    inversion_obs_grid: GridResult | None = None
    inversion_value_field: str | None = None
    # One level offset per flight, solved on the ground the survey flew
    # twice - see processing/repeat_passes.py and _flight_levelled_base.
    repeat_pass_offsets: dict = field(default_factory=dict)
    # Shifts that bring one block of files onto another's level: [{files, model, constant_nt, ...}]
    # - see project_block_leveling.py. Applied with the repeat-pass offsets, first in the edit chain.
    block_shifts: list = field(default_factory=list)
    # The equivalent layers that restate every reading at one altitude -
    # see processing/height_normalization.py and _height_normalized_base.
    # The per-point correction they imply for processed_base is cached
    # alongside (point ids, corrections), because it costs seconds on a
    # large survey and the chain is rebuilt on every edit.
    height_normalization: HeightNormalization | None = None
    _height_correction_cache: tuple | None = field(default=None, repr=False, compare=False)
    # The sensor's GPS height anchored to the ground it stood on at takeoff
    # and landing - see project_sensor_height.py. Survives reprocessing
    # (it depends on time only); cleared when other flights are loaded.
    sensor_height: SensorHeightCorrection | None = None
    # Operator decisions about anomaly candidates: which were confirmed as
    # ground structures, which turned out to be geology, which are on
    # hold. Kept by position, not by rank - see set_candidate_note.
    candidate_notes: list = field(default_factory=list)
    # Which state of the readings each derived result was computed from.
    # data_revision goes up whenever the readings in use change (a rerun,
    # excluded points, levelling, smoothing, a structure removed); a result
    # in DERIVED_RESULTS notes the revision it was assigned at (__setattr__
    # below). One made before the last change is still there to look at -
    # an inversion is minutes of work and should not vanish because one
    # point was excluded - but it is reported as stale (stale_results) and
    # is not fed into anything new (project_interpretation.run_prospectivity).
    data_revision: int = 0
    derived_revisions: dict = field(default_factory=dict)
    # What the last edit did besides what was asked of it (a height
    # normalisation taken off because the levelling under it changed).
    # Sent with every process summary until the next edit replaces it.
    edit_notices: list = field(default_factory=list)
    # Wall-clock time of the last change worth saving, set by mark_changed
    # below and read by autosave.py. 0 means "nothing to save yet".
    changed_at: float = 0.0
    # Taken by the bundle writer while it reads the project's frames and
    # edits together, and by the methods that replace them, so an autosave
    # on its own thread never captures half of an edit.
    _edit_lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)
    last_overlay: OverlayState | None = None
    # The settings of the grid and derived grid last put on the map (cell
    # size, interpolation, background removal, the derivative options...):
    # the report draws its maps with them, so they show what the screen
    # showed. Empty until a grid is made. See GridMixin._remember_screen_grid.
    screen_grid_settings: dict = field(default_factory=dict)

    def load_drone(self, buffers: list) -> dict:
        with self._edit_lock:
            return self._load_drone_unlocked(buffers)

    @_as_job("드론 자료 읽기", rollback=True)
    def _load_drone_unlocked(self, buffers: list) -> dict:
        self.drone_raw = load_drone_csvs(buffers)
        # Everything below was worked out on the flights that were here
        # before. Left in place it was served as if it were the new survey
        # until the next run, and - worse - saved next to the new readings:
        # on reopening, the exclusions and smoothing of the old survey were
        # applied to whatever new readings happened to get the same point_id.
        self._reset_processing_state()
        self.mark_changed()
        return self.drone_summary()

    # ------------------------------------------------- derived results
    def __setattr__(self, name, value):
        object.__setattr__(self, name, value)
        if name in DERIVED_RESULTS:
            revisions = self.__dict__.get("derived_revisions")
            if revisions is not None:
                # a new dict, not a mutation: a rolled-back job (_as_job)
                # restores the dict it started with
                revisions = {k: v for k, v in revisions.items() if k != name}
                if value is not None:
                    revisions[name] = self.__dict__.get("data_revision", 0)
                object.__setattr__(self, "derived_revisions", revisions)

    def _invalidate_derived(self) -> None:
        """The readings in use changed: grids and transforms are dropped
        (they are cheap and keyed by settings, not by data), and everything
        derived from the old readings becomes stale."""
        self.grid_cache = {}
        self.transform_cache = {}
        self.data_revision += 1
        self.edit_notices = []

    def is_stale(self, name: str) -> bool:
        return getattr(self, name, None) is not None and self.derived_revisions.get(name, -1) != self.data_revision

    def stale_results(self) -> list[dict]:
        """Derived results still held that were computed before the last
        change to the readings, for the screen and the report to say so."""
        return [{"key": name, "label": label} for name, label in DERIVED_RESULTS.items() if self.is_stale(name)]

    def _reset_processing_state(self) -> None:
        """The readings themselves were replaced (new flights uploaded, a
        project file opened over this one): nothing worked out on the old
        ones describes the new ones - not the processed table, not the
        edits keyed by its point ids, not the results derived from it."""
        self.sensor_height = None
        self.processed = None
        self.processed_base = None
        self.manual_overrides = {}
        self.manual_smooth_point_ids = set()
        self.source_removals = []
        self.repeat_pass_offsets = {}
        self.block_shifts = []
        self.height_normalization = None
        self._height_correction_cache = None
        self.last_overlay = None
        self.screen_grid_settings = {}
        # the boundary belonged to the survey that is being replaced: a
        # hand-drawn one kept over flights somewhere else would mask the
        # whole grid. The next processing run makes an automatic one.
        self.display_boundary_polygon = None
        self.display_boundary_manual = False
        self.auto_boundary_info = None
        for name in DERIVED_RESULTS:
            setattr(self, name, None)
        self.inversion_summary_cache = None
        self.inversion_obs_grid = None
        self.prospectivity_score_grid = None
        self.repeat_pass_summary_cache = None
        self._invalidate_derived()

    def _mark_derived_current(self) -> None:
        """After a load: what was restored belongs to the data restored with it."""
        self.derived_revisions = {name: self.data_revision for name in DERIVED_RESULTS if getattr(self, name, None) is not None}

    def load_base(self, buffers: list, filenames: list | None = None) -> dict:
        with self._edit_lock:
            return self._load_base_unlocked(buffers, filenames)

    def _load_base_unlocked(self, buffers: list, filenames: list | None = None) -> dict:
        self.base_raw = load_base_csvs(buffers, filenames)
        self.base_source = None
        self.mark_changed()
        return self.base_summary()

    def _is_observatory_record(self) -> bool:
        """Whether the base is an observatory's filtered minute record
        rather than a field logger's: a folder of observatory files, or
        any base sampled every OBSERVATORY_RECORD_MIN_STEP_SECONDS or
        slower (a field base logs every 1-10 s; an observatory record,
        its CSV export and a nearest-observatory estimate are 60 s).

        Measured 2026-11-17 on the saved 60 s CSVs of four surveys put
        back in as base files: the field-logger QC changed 3 % of the
        values every time - 145 of 5,760 by up to 1.0 nT (Cheongyang,
        GaSaDo), 172 by up to 2.4 nT (GaSaDo nearest estimate), 92 by up
        to 0.7 nT (AnDong), 438 by up to 3.1 nT (a ten-day estimate) - and dropped
        the first and last minute."""
        if (self.base_source or {}).get("type") == "observatory_files":
            return True
        if self.base_raw is None or len(self.base_raw) < 3:
            return False
        step = self.base_raw["timestamp"].sort_values().diff().dt.total_seconds().median()
        return bool(np.isfinite(step) and step >= OBSERVATORY_RECORD_MIN_STEP_SECONDS)

    def _survey_centroid(self) -> tuple[float, float] | None:
        if self.drone_raw is None or len(self.drone_raw) == 0:
            return None
        return float(self.drone_raw["lat"].mean()), float(self.drone_raw["lon"].mean())

    def load_heading_calibration(self, buffers: list) -> dict:
        """A short calibration flight (same instrument/file format as the
        main survey) flown sweeping through many orientations over a
        magnetically quiet patch - see processing/heading_calibration.py.
        Parsed with the same multi-format loader as the main survey since
        it's the identical instrument output."""
        self.calibration_raw = load_drone_csvs(buffers)
        self.mark_changed()
        return self.heading_calibration_summary()

    def load_repeatability(self, buffers: list) -> dict:
        """A dedicated repeatability-test flight (same file format as the
        main survey) - see processing/repeatability.py. Not mixed into the
        main survey data; analysed on its own via run_repeatability_analysis."""
        self.repeatability_raw = load_drone_csvs(buffers)
        self.mark_changed()
        return {
            "n_points": len(self.repeatability_raw),
            "time_range": [
                self.repeatability_raw["timestamp"].min().isoformat(),
                self.repeatability_raw["timestamp"].max().isoformat(),
            ],
        }

    def run_repeatability_analysis(self) -> dict:
        if self.repeatability_raw is None:
            raise ProjectError("반복측선(Repeatability) 자료를 먼저 업로드하세요.")
        if self.base_raw is None:
            raise ProjectError("베이스(일변화) 자료를 먼저 업로드하세요.")
        diurnal_params = self.last_params.diurnal_params if self.last_params else None
        line_params = (
            _detection_params(self.last_params.line_params) if self.last_params else None
        )
        result = analyze_repeatability(
            self.repeatability_raw,
            self.base_raw,
            time_offset_seconds=diurnal_params.time_offset_seconds if diurnal_params else 0.0,
            diurnal_reference=diurnal_params.reference if diurnal_params else "mean",
            line_params=line_params,
            utm_epsg_override=self.utm_epsg,
        )
        self.repeatability_summary_cache = result
        return result

    def heading_calibration_summary(self) -> dict:
        if self.calibration_raw is None:
            return {}
        d = self.calibration_raw
        has_compass = d["compass_x"].notna().sum() >= 10
        return {
            "n_points": len(d),
            "time_range": [d["timestamp"].min().isoformat(), d["timestamp"].max().isoformat()],
            "has_compass_data": bool(has_compass),
        }

    def drone_summary(self) -> dict:
        if self.drone_raw is None:
            return {}
        d = self.drone_raw
        return {
            "n_points": len(d),
            "time_range": [d["timestamp"].min().isoformat(), d["timestamp"].max().isoformat()],
            "lat_range": [float(d["lat"].min()), float(d["lat"].max())],
            "lon_range": [float(d["lon"].min()), float(d["lon"].max())],
            "mag_range": [float(d["mag_raw"].min()), float(d["mag_raw"].max())],
            "n_duplicate_timestamps_removed": d.attrs.get("n_duplicate_timestamps_removed", 0),
            "n_invalid_coords_removed": d.attrs.get("n_invalid_coords_removed", 0),
            "source_formats": d.attrs.get("source_formats", []),
            # Whether the uploaded files' own "MagComp" column (a prior
            # heading/system-error compensation, e.g. from the companion
            # MagArrow-heading-error-calibration tool or the vendor's own
            # LabVIEW processor with "Keep Raw Data" on) was actually used
            # in place of the raw field - see io_/drone_loader.py
            # _parse_generic. Surfaced explicitly because it is easy to
            # upload a "-comp.csv" and assume its correction was applied
            # when, before this was tracked, there was no way to tell.
            "n_files_using_precompensated_mag": d.attrs.get("n_files_using_precompensated_mag", 0),
            "n_files_total": d.attrs.get("n_files_total", 0),
            "median_speed_mps": _median_speed_mps(d),
            # a second sensor on the carrier (None for single-sensor data), and
            # files stamped with a made-up date because their name had none
            "sensor_labels": d.attrs.get("sensor_labels") if "mag_ch2" in d.columns else None,
            "n_files_placeholder_date": d.attrs.get("n_files_placeholder_date", 0),
            "flight_dates": [dt.isoformat() for dt in self._survey_dates() or []],
        }

    def _survey_dates(self) -> list | None:
        """The distinct calendar dates the drone actually flew, straight
        from its own (GPS-time) timestamps - used to auto-target exactly
        the INTERMAGNET dates a survey needs (see
        fetch_nearest_intermagnet_preview/fetch_intermagnet_preview)
        instead of every day across the survey's full min-max span, which
        can be mostly empty padding for a survey flown on a few separate
        days weeks apart."""
        if self.drone_raw is None or len(self.drone_raw) == 0:
            return None
        return sorted(set(self.drone_raw["timestamp"].dt.date))

    def base_summary(self) -> dict:
        if self.base_raw is None:
            return {}
        b = self.base_raw
        source = self.base_source
        if source is not None and source.get("lat") is not None and source.get("lon") is not None:
            centroid = self._survey_centroid()
            if centroid is not None:
                source = {**source, "distance_from_survey_km": haversine_km(centroid[0], centroid[1], source["lat"], source["lon"])}
        return {
            "n_points": len(b),
            "time_range": [b["timestamp"].min().isoformat(), b["timestamp"].max().isoformat()],
            "mag_range": [float(b["mag"].min()), float(b["mag"].max())],
            "n_duplicate_timestamps_removed": b.attrs.get("n_duplicate_timestamps_removed", 0),
            "date_fallback_used": b.attrs.get("date_fallback_used", False),
            "source": source,
            "flight_coverage": self._base_flight_coverage(),
        }

    # A drone sample counts as covered when the base has a reading within
    # this long on both sides of it - the same rule, and the same figure,
    # the diurnal correction itself reports by (diurnal.py).
    _BASE_COVER_WINDOW = pd.Timedelta(seconds=BASE_SUPPORT_WINDOW_SECONDS)

    def _base_flight_coverage(self) -> list | None:
        """Per flight date, the share of drone samples the base record
        brackets - so a folder of observatory files that is missing one of
        the flight days says so at upload, not as extrapolation warnings
        after processing. None until both drone and base are loaded."""
        if self.base_raw is None or self.drone_raw is None or len(self.drone_raw) == 0 or len(self.base_raw) == 0:
            return None
        bt = np.sort(self.base_raw["timestamp"].to_numpy())
        dt = self.drone_raw["timestamp"].to_numpy()
        i = np.searchsorted(bt, dt)
        window = self._BASE_COVER_WINDOW.to_timedelta64()
        before = (i > 0) & (dt - bt[np.clip(i - 1, 0, len(bt) - 1)] <= window)
        after = (i < len(bt)) & (bt[np.clip(i, 0, len(bt) - 1)] - dt <= window)
        covered = pd.Series(before & after).groupby(self.drone_raw["timestamp"].dt.normalize().to_numpy()).mean()
        return [{"date": pd.Timestamp(d).date().isoformat(), "covered_frac": float(f)} for d, f in covered.items()]

    def get_base_timeseries(self) -> dict:
        """Raw vs QC-corrected (transient-trimmed + despiked) base-station
        log, for the user to visually confirm the installation/pickup trim
        and interior despiking did the right thing (see base_qc.py). Falls
        back to the raw series alone (base_processed=None) when the pipeline
        hasn't been run yet, so this is usable right after upload."""
        if self.base_raw is None:
            raise ProjectError("베이스(일변화) 자료를 먼저 업로드하세요.")
        raw = self.base_raw.sort_values("timestamp")
        out = {
            "raw_timestamp": raw["timestamp"].astype(str).tolist(),
            "raw_mag": raw["mag"].tolist(),
            "corrected_timestamp": None,
            "corrected_mag": None,
            "qc_info": self.base_qc_info,
        }
        if self.base_processed is not None:
            corrected = self.base_processed.sort_values("timestamp")
            out["corrected_timestamp"] = corrected["timestamp"].astype(str).tolist()
            out["corrected_mag"] = corrected["mag"].tolist()
        return out

    def run_pipeline(self, params: ProcessParams) -> dict:
        with self._edit_lock:
            return self._run_pipeline_unlocked(params)

    @_as_job("자료 처리", rollback=True)
    def _run_pipeline_unlocked(self, params: ProcessParams) -> dict:
        if self.drone_raw is None:
            raise ProjectError("드론 자료를 먼저 업로드하세요.")
        if self.base_raw is None and params.diurnal_params.mode != "assume_constant":
            raise ProjectError(
                "베이스(일변화) 자료를 먼저 업로드하세요. 베이스 자료가 없다면 "
                "일변화 보정 방식을 '베이스 자료 없음(지구자기장 일정 가정)'으로 설정하세요."
            )

        progress.report("전처리 (스파이크 제거·필터)", _PIPELINE_PROGRESS["P0"])
        df = self.drone_raw.copy()
        # Two sensors on the carrier: process the one the user chose. Rows
        # from a single-sensor file in a mixed upload keep their own reading.
        two_sensors = "mag_ch2" in df.columns and df["mag_ch2"].notna().any()
        if two_sensors and params.sensor_channel != "1":
            both = df["mag_ch1"].notna() & df["mag_ch2"].notna()
            chosen = df["mag_ch2"] if params.sensor_channel == "2" else 0.5 * (df["mag_ch1"] + df["mag_ch2"])
            df.loc[both, "mag_raw"] = chosen[both]

        n_before_lag = len(df)
        if params.gps_mag_lag_seconds != 0.0:
            df = apply_gps_mag_lag(df, params.gps_mag_lag_seconds)
        self.gps_lag_info = {
            "lag_seconds": params.gps_mag_lag_seconds,
            "n_points_dropped": n_before_lag - len(df),
        }

        # Pristine copy of the sensor reading, taken before despike/notch
        # touch mag_raw in place below - lets get_line_profile show what
        # the filtering pipeline actually changed (see its docstring).
        df["mag_original"] = df["mag_raw"].to_numpy(copy=True)

        dp = params.despike_params
        if dp.enabled:
            cleaned, spike_mask = despike(
                df["mag_raw"].to_numpy(),
                dp.window_size,
                dp.threshold_k,
                adaptive=dp.adaptive,
                adaptive_gradient_threshold=dp.adaptive_gradient_threshold,
                adaptive_expand_samples=dp.adaptive_expand_samples,
            )
            df["mag_raw"] = cleaned
            self.despike_info = {
                "enabled": True,
                "n_spikes_removed": int(spike_mask.sum()),
                "pct_spikes_removed": float(spike_mask.mean() * 100.0),
            }
        else:
            self.despike_info = {"enabled": False, "n_spikes_removed": 0, "pct_spikes_removed": 0.0}

        nf = params.notch_filter
        # Each flight filtered as its own record, at its own sampling rate
        # (filters.filter_by_record) - not the whole upload as one series.
        for freq_hz in nf.frequencies_hz:
            df["mag_raw"] = filter_by_record(
                df["mag_raw"].to_numpy(), df["timestamp"], notch_filter, freq_hz=freq_hz, quality_factor=nf.quality_factor
            )

        if params.filter_method == "savgol":
            df["mag_filtered"] = filter_by_record(
                df["mag_raw"].to_numpy(), df["timestamp"], savgol_filter_1d,
                window_seconds=params.filter_window_seconds, polyorder=params.filter_polyorder,
            )
        elif params.filter_method == "moving_average":
            df["mag_filtered"] = filter_by_record(
                df["mag_raw"].to_numpy(), df["timestamp"], moving_average_filter, window_seconds=params.filter_window_seconds
            )
        else:
            df["mag_filtered"] = filter_by_record(
                df["mag_raw"].to_numpy(), df["timestamp"], lowpass_filter, cutoff_hz=params.filter_cutoff_hz
            )

        utm_epsg_override = params.utm_epsg_override
        if utm_epsg_override is None and params.korea_projection:
            utm_epsg_override = resolve_korea_projection_epsg(params.korea_projection, float(df["lon"].mean()))

        overlap_resolution = params.line_params.overlap_resolution
        overlap_overrides = params.line_params.overlap_overrides or {}
        line_params = _detection_params(params.line_params)
        progress.report("측선 판별", _PIPELINE_PROGRESS["P1"])
        df = detect_lines(df, line_params, utm_epsg_override=utm_epsg_override)
        self.utm_epsg = df.attrs["utm_epsg"]
        self.dominant_azimuth_deg = df.attrs["dominant_azimuth_deg"]
        point_ids = df["point_id"].to_numpy()
        self.transit_runs = [
            {**run, "first_point_id": int(point_ids[run["first_index"]]), "last_point_id": int(point_ids[run["last_index"]])}
            for run in df.attrs.get("transit_runs", [])
        ]

        # A line the flight was interrupted on carries a stretch recorded
        # twice, because the drone backs up before resuming. Left in, the
        # two recordings are interleaved cell by cell at gridding time -
        # see processing/line_overlap.py.
        if overlap_resolution != "off":
            forced = {}
            if overlap_resolution == "keep_first":
                forced = {"__all__": "first"}
            elif overlap_resolution == "keep_second":
                forced = {"__all__": "second"}
            resolved = resolve_line_overlaps(
                df, "mag_filtered", self.dominant_azimuth_deg,
                df["line_id"].to_numpy(), df["exclusion_reason"].to_numpy(),
                overrides=_overlap_overrides_for(df, overlap_overrides, forced),
            )
            df["line_id"] = resolved.line_id
            df["exclusion_reason"] = resolved.exclusion_reason
            self.overlap_info = {"mode": overlap_resolution, "decisions": resolved.summary()}
        else:
            self.overlap_info = {"mode": "off", "decisions": []}

        if params.noise_qc.enabled:
            self.noise_qc_info = compute_difference_qc(df, "mag_filtered")
        else:
            self.noise_qc_info = {"available": False}
        progress.report("잡음·표본 간격 진단", _PIPELINE_PROGRESS["P2"])
        self.sensor_pair_info = _sensor_pair_summary(df, self.drone_raw.attrs.get("sensor_labels"), params.sensor_channel) if two_sensors else None
        self.sampling_qc_info = compute_sampling_distance_qc(df)

        sp = params.sway_detection
        if sp.enabled:
            sway_mask, self.sway_info = detect_sway(
                df["gyro_mag"].to_numpy(), df["accel_horiz_g"].to_numpy(), threshold_k=sp.threshold_k
            )
            if self.sway_info["available"]:
                # Only downgrade points that detect_lines already accepted
                # onto a line - a swinging sample during a turn is already
                # excluded, and re-tagging it wouldn't change anything but
                # would make n_points_excluded double-count.
                flagged_active = sway_mask & (df["line_id"].to_numpy() >= 0)
                df.loc[flagged_active, "exclusion_reason"] = "high_sway"
                df.loc[flagged_active, "line_id"] = -1
                self.sway_info["n_points_excluded"] = int(flagged_active.sum())
            else:
                self.sway_info["n_points_excluded"] = 0
        else:
            self.sway_info = {"enabled": False, "available": False, "n_points_excluded": 0}

        progress.report("일변화·기준장 보정", _PIPELINE_PROGRESS["P3"])
        self.line_spacing_m = estimate_line_spacing_m(df, self.dominant_azimuth_deg)

        if params.diurnal_params.mode == "assume_constant":
            # The user explicitly chose to proceed without diurnal
            # correction (checked "베이스 자료 없이 진행"): assume the
            # Earth's field was steady over the (short) survey window, so
            # there is no diurnal (solar-driven) variation to remove - the
            # drone's own filtered reading is used as-is. This governs on
            # its own regardless of whether a base file happens to be
            # uploaded (e.g. the user uploaded one, found it unusable -
            # no time overlap with the flight - and ticked this instead of
            # removing the file) - mathematically identical to a
            # base-station correction against a perfectly constant base
            # value (the correction term collapses to zero everywhere).
            self.base_processed = None
            self.base_qc_info = None
            self.base_leveling = None
            self.base_leveling_info = None
            df["mag_diurnal_corrected"] = df["mag_filtered"]
            self.diurnal_info = {
                "mode": "assume_constant",
                "coverage_pct": None,
                "has_overlap": False,
                "base_reference_value": None,
                "base_time_range": None,
                "drone_time_range": [str(df["timestamp"].min()), str(df["timestamp"].max())],
                "note": "베이스 자료 없이 지구자기장이 일정하다고 가정했습니다 - 일변화(태양풍에 의한 시간에 따른 자기장 변화) 보정이 적용되지 않았습니다.",
            }
        else:
            bqc = params.base_qc_params
            # The trim and the despike are for a field logger: the bumps of
            # setting it down and picking it up, and single bad 1 s readings.
            # An observatory's filtered 1-minute record has neither, and an
            # 11-sample despike reads its real minute-scale changes as
            # spikes - on the Cheongyang files of the GaSaDo survey it
            # altered 145 of 5,760 good values (up to 1.0 nT), moving the
            # drone field by up to 0.8 nT. So a folder of observatory files
            # is used as it is. (The disturbed scalar record such a file can
            # contain is dealt with on reading, against the file's own
            # X/Y/Z - see intermagnet.py::combine_observatory_files.)
            # The same record can come in by another door - saved as CSV
            # and uploaded as a base file, or fetched - so it is known by
            # its sampling, not only by how it was loaded.
            observatory_record = self._is_observatory_record()
            base_qc_result = process_base_station(
                self.base_raw,
                trim_enabled=bqc.trim_enabled and not observatory_record,
                trim_window_seconds=bqc.trim_window_seconds,
                trim_threshold_k=bqc.trim_threshold_k,
                trim_confirm_seconds=bqc.trim_confirm_seconds,
                trim_max_fraction=bqc.trim_max_fraction,
                despike_enabled=bqc.despike_enabled and not observatory_record,
                despike_window_size=bqc.despike_window_size,
                despike_threshold_k=bqc.despike_threshold_k,
            )
            base_processed = base_qc_result.corrected
            # Level the base's own deployments onto one common level before
            # it is used as a diurnal reference. A base that was moved reads
            # a different absolute field at each spot, and that step does not
            # cancel against the single survey-wide reference the correction
            # takes - it lands in the anomaly as a constant, whole-flight
            # offset, before any levelling step runs. See
            # processing/base_segments.py.
            # Always measured and reported; what actually gets levelled is
            # bqc.segment_mode's call. See processing/base_segments.py for
            # why a gap is not treated the same as a step.
            self.base_leveling = level_base_segments(
                base_processed,
                mode=bqc.segment_mode,
                gap_minutes=bqc.segment_gap_minutes,
                step_threshold_nt=bqc.segment_step_threshold_nt,
                gap_suspicious_nt=bqc.segment_gap_suspicious_nt,
            )
            base_processed = self.base_leveling.base
            self.base_leveling_info = self.base_leveling.summary()
            self.base_processed = base_processed
            self.base_qc_info = {
                "n_points_raw": len(self.base_raw),
                "n_points_corrected": len(base_qc_result.corrected),
                "n_trimmed_start": base_qc_result.n_trimmed_start,
                "n_trimmed_end": base_qc_result.n_trimmed_end,
                "n_spikes_removed": base_qc_result.n_spikes_removed,
                "skipped_for_observatory_record": observatory_record,
            }

            diurnal_result = apply_diurnal_correction(
                df["timestamp"],
                df["mag_filtered"].to_numpy(),
                self.base_processed,
                time_offset_seconds=params.diurnal_params.time_offset_seconds,
                reference=params.diurnal_params.reference,
            )
            df["mag_diurnal_corrected"] = diurnal_result.corrected
            n_extrapolated = int(diurnal_result.extrapolated_mask.sum())
            self.diurnal_info = {
                "mode": "base_station",
                "coverage_pct": diurnal_result.coverage_pct,
                "has_overlap": diurnal_result.has_overlap,
                "base_reference_value": diurnal_result.base_reference_value,
                "base_time_range": [str(diurnal_result.base_time_range[0]), str(diurnal_result.base_time_range[1])],
                "drone_time_range": [str(diurnal_result.drone_time_range[0]), str(diurnal_result.drone_time_range[1])],
                # Points whose timestamp falls outside the base station's
                # own coverage window get a boundary-clamped (not truly
                # extrapolated) correction - see DiurnalResult.extrapolated_mask.
                "n_extrapolated": n_extrapolated,
                "pct_extrapolated": float(100.0 * n_extrapolated / len(diurnal_result.extrapolated_mask))
                if len(diurnal_result.extrapolated_mask) else 0.0,
            }

        hec = params.heading_effect_calibration
        if hec.enabled:
            self.heading_calibration_info = self._apply_heading_effect_calibration(df, params)
        else:
            self.heading_calibration_info = {
                "enabled": False,
                "available": self.calibration_raw is not None,
                "applied": False,
            }

        igrf_total = compute_igrf_total_field(
            df["lat"].to_numpy(), df["lon"].to_numpy(), df["altitude_ellipsoidal_m"].to_numpy(), df["timestamp"]
        )
        if not np.isfinite(igrf_total).any():
            # compute_igrf_total_field leaves a row NaN whenever its
            # lat/lon/altitude is non-finite (see igrf.py) - if EVERY row
            # is NaN, the whole survey's altitude is unusable (e.g. the
            # SENSYS MagDrone R3 ASC format, which always reports
            # altitude_msl_m as NaN - see io_/drone_loader.py). Before this
            # check, that used to surface only much further downstream as
            # an opaque "그리딩을 위한 유효 포인트가 부족합니다" or a
            # silently blank map, with nothing pointing back at altitude as
            # the actual cause - raise here instead, where the cause is
            # still known.
            raise ProjectError(
                "고도 자료가 없어 IGRF(지구자기장) 보정을 계산할 수 없습니다 - 업로드한 파일 형식이 "
                "고도 정보를 제공하지 않는 것으로 보입니다. GPS 고도가 포함된 형식의 자료를 사용하거나, "
                "고도 열이 올바르게 인식되었는지 확인하세요."
            )
        df["igrf_total"] = igrf_total
        df["anomaly"] = df["mag_diurnal_corrected"] - igrf_total
        df["tmi"] = df["mag_diurnal_corrected"]

        self.inclination_deg, self.declination_deg = mean_inclination_declination(
            df["lat"].to_numpy(), df["lon"].to_numpy(), df["altitude_ellipsoidal_m"].to_numpy(), df["timestamp"]
        )

        hp = params.heading_correction
        # Always measured, applied only when the user asked for it.
        # "Do the forward and reverse lines read differently, and by how
        # much" is a question about the survey, not about this correction,
        # and it is the question people actually ask when they see
        # striping - they should not have to turn a correction on and
        # compare two maps by eye to get the number. Cheap enough to do
        # unconditionally: ~0.4s on a 120k-point, 40-line survey.
        progress.report("헤딩 차이 측정", _PIPELINE_PROGRESS["P4"])
        self.heading_leveling = compute_heading_correction(
            df,
            "anomaly",
            self.dominant_azimuth_deg,
            self.line_spacing_m,
            quiet_percentile=hp.quiet_percentile,
            max_match_distance_m=hp.max_match_distance_m,
            method=hp.method,
            neighborhood_radius_factor=hp.neighborhood_radius_factor,
        )
        self.heading_correction_applied = _heading_correction_should_apply(hp, self.heading_leveling)
        if self.heading_correction_applied:
            df["anomaly"] = apply_heading_correction(df, "anomaly", self.heading_leveling)
            df["tmi"] = apply_heading_correction(df, "tmi", self.heading_leveling)

        # Tie-line membership is computed unconditionally (cheap) so it can
        # always be shown to the user (e.g. in the flight-path editor),
        # independent of whether the crossover-leveling correction itself
        # is enabled.
        cp = params.crossover_leveling
        tie_line_id = detect_tie_lines(df, self.dominant_azimuth_deg, line_params, tie_tolerance_deg=cp.tie_tolerance_deg)
        df["tie_line_id"] = tie_line_id
        if cp.enabled:
            crossover_result = compute_crossover_leveling(
                df, tie_line_id, "anomaly", max_crossover_distance_m=cp.max_crossover_distance_m,
                iterative=cp.iterative, leveling_order=cp.leveling_order,
            )
            df["anomaly"] = apply_crossover_leveling(df, "anomaly", crossover_result)
            df["tmi"] = apply_crossover_leveling(df, "tmi", crossover_result)
        else:
            crossover_result = CrossoverLevelingResult(False, "사용자가 타이라인 보정을 비활성화했습니다 (기본값 - 타이라인 비행이 없을 수 있음).")
        self.crossover_info = {
            "applied": crossover_result.applied,
            "reason": crossover_result.reason,
            "n_tie_lines": crossover_result.n_tie_lines,
            "n_crossovers": crossover_result.n_crossovers,
            "n_survey_lines_corrected": crossover_result.n_survey_lines_corrected,
            "rms_before_nt": crossover_result.rms_before_nt,
            "rms_after_nt": crossover_result.rms_after_nt,
        }

        # Measured before the per-line correction runs, so it describes
        # the survey as flown - the number to compare between flights,
        # settings, or aircraft. Always computed, including when the
        # correction below declines.
        progress.report("줄무늬·측선 분해능 진단", _PIPELINE_PROGRESS["P5"])
        self.striping_info = measure_striping(df, "anomaly", self.dominant_azimuth_deg, self.line_spacing_m)

        # Whether the line spacing resolves this field at all. Measured on
        # the points rather than the grid, because once gridded the
        # question is unanswerable: the gridder has already filled the gaps
        # between the lines with its own guess. See
        # processing/line_resolution.py for why this is the number that
        # explains line-parallel striping on the Haenam block, after six
        # processing-side explanations were measured and ruled out.
        #
        # Until 2026-11 this block never ran in the app: `on_lines` was an
        # undefined name, the except below turned the NameError into
        # "진단 실패", and behind it the azimuth was passed in the wrong
        # convention - this method keeps atan2(dy, dx) (from east), the
        # diagnostic wants the flight direction from north. On the Andong
        # block (N-S lines, 89 deg here) the wrong one makes every line
        # look 13 m long. tests/test_regression_andong.py pins the result.
        on_lines = df["line_id"] >= 0
        try:
            self.line_resolution_info = assess_line_resolution(
                df.loc[on_lines, "x"].to_numpy(),
                df.loc[on_lines, "y"].to_numpy(),
                df.loc[on_lines, "anomaly"].to_numpy(),
                df.loc[on_lines, "line_id"].to_numpy(),
                azimuth_from_north(self.dominant_azimuth_deg),
            )
        except Exception as exc:  # noqa: BLE001 - a diagnostic must never fail a run
            self.line_resolution_info = {"available": False, "reason": f"측선 분해능 진단 실패: {exc}"}

        # Last of the three leveling steps, so it only has to explain what
        # the direction-based and tie-line corrections above could not.
        slp = params.statistical_leveling
        progress.report("통계적 레벨링", _PIPELINE_PROGRESS["P6"])
        if slp.enabled:
            self.statistical_leveling = compute_statistical_leveling(
                df, "anomaly", self.dominant_azimuth_deg, self.line_spacing_m,
                trend_window_lines=slp.trend_window_lines,
                order=slp.order,
                n_segments=slp.n_segments,
                max_shift_nt=slp.max_shift_nt,
            )
            df["anomaly"] = apply_statistical_leveling(df, "anomaly", self.statistical_leveling)
            df["tmi"] = apply_statistical_leveling(df, "tmi", self.statistical_leveling)
        else:
            self.statistical_leveling = StatisticalLevelingResult(
                False, "사용자가 통계적 레벨링을 비활성화했습니다."
            )

        self.file_level_info = self._check_file_level_offsets(df)

        df = self._with_sensor_height(df)
        self.processed = df
        self.processed_base = df.copy()
        self.manual_overrides = {}
        progress.report("경계·품질 요약 정리", _PIPELINE_PROGRESS["P7"])
        self.manual_smooth_point_ids = set()
        self.source_removals = []
        self.repeat_pass_offsets = {}
        self.block_shifts = []
        self.height_normalization = None
        self._height_correction_cache = None
        self._invalidate_derived()
        self.last_params = params

        # Derived from the lines this run just produced, so it has to come
        # after self.processed/line_spacing_m are in place. Never fatal:
        # the boundary is a display refinement, and a survey too sparse or
        # oddly shaped to outline should still process and grid normally
        # (capped at the convex hull as before), with the reason surfaced
        # in the summary rather than failing the whole run.
        self.auto_boundary_info = None
        if self.display_boundary_manual:
            # the user's own boundary (drawn, read from a file, or taken
            # off) stays: it used to be replaced here without a word
            self.auto_boundary_info = {"kept_manual": True, "has_boundary": self.display_boundary_polygon is not None}
        elif params.auto_display_boundary:
            try:
                self.auto_boundary_info = self.auto_display_boundary(params.display_boundary_buffer_m)
            except ProjectError as exc:
                self.auto_boundary_info = {"failed": True, "reason": str(exc)}

        self.mark_changed()
        return self.process_summary()

    def _check_file_level_offsets(self, df: pd.DataFrame) -> dict:
        """Flags a DC level shift between separately-uploaded flight files
        (flown on different days, or with the base station moved in
        between) - the UAV magnetics guidelines' most-cited cause of
        artefacts when a survey is assembled from several files.

        Files are compared only where they were flown over the same
        ground: the survey is cut into FILE_LEVEL_CELL_M cells, and in
        every cell that holds readings of two or more files a file's
        median is set against the mean of the others'. A file's offset is
        the median of those differences, and it is judged only when it
        shares at least FILE_LEVEL_MIN_CELLS cells - about 100 m of track
        flown twice. With less, the file is reported as not compared.

        This replaced a comparison of each file's whole median against the
        pooled median, which measured the geology under each file: on the
        GaSaDo survey (41 flights over different blocks, anomaly std 65 nT)
        all 41 files were flagged, by up to 58 nT, against a 1 nT threshold.
        With the overlap rule 2 of the 41 are compared (the two flights
        that re-flew the same lines, 124 shared cells) and differ by
        +-0.26 nT; the other 39 share 0-2 cells, at the points where one
        flight's line ends and the next one's begins. Those few cells are
        why a minimum is needed: there the two files sit on either side of
        each other along the line, so the local gradient reads as a level
        (up to 8 nT on that survey). Takes 0.15 s for 454,021 readings.
        Never modifies the data."""
        if "source_file_index" not in df.columns:
            return {"available": False}
        active = df["line_id"] >= 0
        kept = df.loc[active]
        n_files = kept["source_file_index"].nunique()
        if n_files < 2:
            return {"available": False}

        # Robust point-to-point noise estimate (MAD-based std of adjacent
        # differences within each file) as the yardstick for "how big an
        # offset would actually be suspicious" - scale-appropriate for
        # this survey's own noise level rather than a fixed nT threshold.
        diffs = kept.groupby("source_file_index")["anomaly"].apply(lambda s: np.diff(s.to_numpy()))
        nonempty_diffs = [d for d in diffs if len(d)]
        # Guard on the filtered list, not on len(diffs) - a file whose group
        # has exactly one point contributes a length-0 diff array, so a
        # groupby result with several such single-point files would have
        # len(diffs) > 0 while every entry is empty, and np.concatenate([])
        # raises ValueError ("need at least one array to concatenate").
        all_diffs = np.concatenate(nonempty_diffs) if nonempty_diffs else np.array([])
        noise_std = float(1.4826 * np.median(np.abs(all_diffs - np.median(all_diffs)))) if all_diffs.size else 0.0
        flag_threshold_nt = max(3.0 * noise_std, 1.0)

        offsets: dict = {}
        if {"x", "y"}.issubset(kept.columns):
            cells = pd.DataFrame(
                {
                    "cx": np.floor(kept["x"].to_numpy() / FILE_LEVEL_CELL_M).astype(np.int64),
                    "cy": np.floor(kept["y"].to_numpy() / FILE_LEVEL_CELL_M).astype(np.int64),
                    "f": kept["source_file_index"].to_numpy(),
                    "v": kept["anomaly"].to_numpy(),
                }
            ).dropna(subset=["v"])
            per_cell = cells.groupby(["cx", "cy", "f"], sort=False)["v"].median().reset_index()
            shared = per_cell[per_cell.groupby(["cx", "cy"])["f"].transform("size") >= 2].copy()
            if len(shared):
                total = shared.groupby(["cx", "cy"])["v"].transform("sum")
                count = shared.groupby(["cx", "cy"])["v"].transform("size")
                shared["d"] = shared["v"] - (total - shared["v"]) / (count - 1)
                offsets = shared.groupby("f")["d"].agg(["size", "median"]).to_dict("index")

        files_out = []
        for idx, group in kept.groupby("source_file_index"):
            found = offsets.get(idx)
            n_cells = int(found["size"]) if found else 0
            compared = n_cells >= FILE_LEVEL_MIN_CELLS
            deviation = float(found["median"]) if compared else None
            files_out.append(
                {
                    "source_file_index": int(idx),
                    "n_points": int(len(group)),
                    "median_anomaly_nt": float(group["anomaly"].median()),
                    # against the other files, over the ground they share; None when not compared
                    "deviation_nt": deviation,
                    "n_overlap_cells": n_cells,
                    "compared": compared,
                    "flagged": bool(compared and abs(deviation) > flag_threshold_nt),
                }
            )

        return {
            "available": True,
            "n_files": int(n_files),
            "n_compared": int(sum(f["compared"] for f in files_out)),
            "overlap_cell_m": FILE_LEVEL_CELL_M,
            "min_overlap_cells": FILE_LEVEL_MIN_CELLS,
            "flag_threshold_nt": flag_threshold_nt,
            "flagged_any": any(f["flagged"] for f in files_out),
            "files": files_out,
        }

    def _apply_heading_effect_calibration(self, df: pd.DataFrame, params: ProcessParams) -> dict:
        """Zhang et al. (2022) heading-effect compensation (see
        processing/heading_calibration.py): fits a DeltaB(theta, phi)
        deviation surface and subtracts it from df["mag_diurnal_corrected"]
        in place, before IGRF/anomaly are derived from it. A no-op
        (returns available=False) whenever no calibration source (uploaded
        flight or, failing that, the survey's own turn segments) is usable
        - callers don't need to check beforehand.

        The calibration source is a dedicated uploaded flight
        (self.calibration_raw) if present, otherwise - when
        auto_calibrate_from_turns is enabled - the survey's own turn
        segments (see processing/lines.py:group_turn_segments), per the
        manufacturer's own guidance that turns make good calibration data
        when no dedicated flight was flown."""
        hec = params.heading_effect_calibration
        # compass_x/y/z are always present (possibly all-NaN) on anything
        # that went through io_/drone_loader.py, but a hand-built
        # DataFrame (as in some tests, or any future caller) may omit them
        # entirely - treat a missing column the same as an all-NaN one
        # rather than raising a KeyError.
        if "compass_x" not in df.columns or df["compass_x"].notna().sum() < 1:
            return {"enabled": True, "available": False, "applied": False}

        if self.calibration_raw is not None:
            cal = self.calibration_raw
            if "compass_x" not in cal.columns or cal["compass_x"].notna().sum() < 30:
                return {
                    "enabled": True,
                    "available": False,
                    "applied": False,
                    "reason": "업로드된 캘리브레이션 자료에 나침반(Compass) 데이터가 부족합니다 (지원 포맷: Geometrics MagArrow 등).",
                }
            if self.base_processed is not None:
                cal_diurnal_corrected = apply_diurnal_correction(
                    cal["timestamp"],
                    cal["mag_raw"].to_numpy(),
                    self.base_processed,
                    time_offset_seconds=params.diurnal_params.time_offset_seconds,
                    reference=params.diurnal_params.reference,
                ).corrected
            else:
                # No base station (assume_constant mode) - nothing to
                # subtract, use the calibration flight's own reading as-is.
                cal_diurnal_corrected = cal["mag_raw"].to_numpy()
            theta_cal, phi_cal = magnetic_heading(
                cal["compass_x"].to_numpy(), cal["compass_y"].to_numpy(), cal["compass_z"].to_numpy()
            )
            try:
                heading_map = fit_heading_effect_map(theta_cal, phi_cal, cal_diurnal_corrected)
            except HeadingCalibrationError as exc:
                return {"enabled": True, "available": False, "applied": False, "reason": str(exc)}
            calibration_source = "uploaded_file"
        elif hec.auto_calibrate_from_turns:
            turn_group_id = group_turn_segments(df)
            theta_turn, phi_turn = magnetic_heading(
                df["compass_x"].to_numpy(), df["compass_y"].to_numpy(), df["compass_z"].to_numpy()
            )
            try:
                heading_map = build_turn_based_calibration(
                    theta_turn, phi_turn, df["mag_diurnal_corrected"].to_numpy(), turn_group_id
                )
            except HeadingCalibrationError as exc:
                return {"enabled": True, "available": False, "applied": False, "reason": str(exc)}
            calibration_source = "auto_turns"
        else:
            return {"enabled": True, "available": False, "applied": False}

        quality = cross_validate_heading_effect_map(
            heading_map.theta_cal, heading_map.phi_cal, heading_map.deviation_cal
        )
        quality_pass = quality["available"] and quality["residual_std_nt"] <= hec.quality_threshold_nt

        coverage = calibration_angular_coverage_deg(heading_map.theta_cal, heading_map.phi_cal)

        # A calibration surface that fails its own held-out quality check
        # (see cross_validate_heading_effect_map) is fit to noise/real
        # spatial gradient rather than a clean heading effect - querying it
        # would inject that noise into every survey sample it touches
        # (point-to-point jumps as large as the underlying anomaly signal
        # itself, confirmed on real survey data), showing up as along-track
        # corrugation in the gridded output. Geometrics' own processing
        # software gates compensation the same way (Pass/Fail on the
        # calibration file before it can be used) - mirror that rather than
        # silently applying a failed calibration anyway.
        if not quality_pass:
            return {
                "enabled": True,
                "available": True,
                "applied": False,
                "calibration_source": calibration_source,
                "n_calibration_points": int(len(heading_map.theta_cal)),
                "quality_check": quality,
                "quality_pass": False,
                "quality_threshold_nt": hec.quality_threshold_nt,
                "theta_range_deg": coverage["theta_range_deg"],
                "phi_range_deg": coverage["phi_range_deg"],
                "reason": (
                    "캘리브레이션 품질검증 실패로 보정을 적용하지 않았습니다 "
                    f"(held-out 잔차 표준편차 {quality.get('residual_std_nt', float('nan')):.2f}nT > "
                    f"허용기준 {hec.quality_threshold_nt}nT). 측선 자료 자체가 원래 상태로 유지됩니다."
                ),
            }

        theta_survey, phi_survey = magnetic_heading(
            df["compass_x"].to_numpy(), df["compass_y"].to_numpy(), df["compass_z"].to_numpy()
        )
        deviation, extrapolated = heading_map.query(theta_survey, phi_survey)

        corrected_mask = np.isfinite(deviation)
        if corrected_mask.any():
            df.loc[corrected_mask, "mag_diurnal_corrected"] = (
                df.loc[corrected_mask, "mag_diurnal_corrected"] - deviation[corrected_mask]
            )

        n = len(corrected_mask)
        pct_extrapolated = float(100.0 * (extrapolated & corrected_mask).sum() / n) if n else 0.0
        return {
            "enabled": True,
            "available": True,
            "applied": bool(corrected_mask.any()),
            "calibration_source": calibration_source,
            "n_calibration_points": int(len(heading_map.theta_cal)),
            "n_survey_points_corrected": int(corrected_mask.sum()),
            "n_survey_points_extrapolated": int((extrapolated & corrected_mask).sum()),
            "pct_survey_points_corrected": float(100.0 * corrected_mask.sum() / n) if n else 0.0,
            "pct_survey_points_extrapolated": pct_extrapolated,
            "coverage_warning": (
                "캘리브레이션이 실제 비행에서 나타난 자세 범위의 일부만 포괄합니다 "
                f"(측선 포인트의 {pct_extrapolated:.1f}%가 캘리브레이션 범위 밖 - 가장 가까운 값으로 대체 보정됨)."
                if pct_extrapolated > 20.0
                else None
            ),
            "mean_abs_correction_nt": float(np.nanmean(np.abs(deviation[corrected_mask]))) if corrected_mask.any() else 0.0,
            "theta_range_deg": coverage["theta_range_deg"],
            "phi_range_deg": coverage["phi_range_deg"],
            "quality_check": quality,
            "quality_pass": quality_pass,
            "quality_threshold_nt": hec.quality_threshold_nt,
        }

    def process_summary(self) -> dict:
        df = self.processed
        active = self._active_mask()
        n_lines = int(df.loc[df["line_id"] >= 0, "line_id"].nunique())
        return {
            "n_points": len(df),
            "n_lines": n_lines,
            "n_kept": int(active.sum()),
            "n_excluded_auto": int((df["line_id"] < 0).sum()),
            "n_manual_included": sum(1 for v in self.manual_overrides.values() if v),
            "source_removals": [r.summary() for r in self.source_removals],
            "repeat_pass_leveling": {
                "applied": bool(self.repeat_pass_offsets),
                "offsets": {str(k): round(float(v), 3) for k, v in self.repeat_pass_offsets.items()},
            },
            "block_leveling": {"applied": bool(self.block_shifts), "shifts": self._block_shift_summaries()},
            "height_normalization": self._height_normalization_summary(),
            "sensor_height": self._sensor_height_summary(),
            "n_manual_excluded": sum(1 for v in self.manual_overrides.values() if not v),
            # readings replaced by manual smoothing: a reopened project has
            # no undo history on screen, but the smoothing is still in force
            "n_manual_smoothed": len(self.manual_smooth_point_ids),
            "stale_results": self.stale_results(),
            "edit_notices": list(self.edit_notices),
            "utm_epsg": self.utm_epsg,
            "dominant_azimuth_deg": self.dominant_azimuth_deg,
            "line_spacing_m": self.line_spacing_m,
            "inclination_deg": self.inclination_deg,
            "declination_deg": self.declination_deg,
            "diurnal": self.diurnal_info,
            "base_qc": self.base_qc_info,
            "despike": self.despike_info,
            "sway_detection": self.sway_info,
            "heading_effect_calibration": self.heading_calibration_info,
            "gps_mag_lag": self.gps_lag_info,
            "heading_correction": _heading_correction_summary(self.heading_leveling, self.heading_correction_applied),
            "crossover_leveling": self.crossover_info,
            "statistical_leveling": _statistical_leveling_summary(self.statistical_leveling),
            "striping": self.striping_info,
            "line_resolution": self.line_resolution_info,
            "sensor_pair": self.sensor_pair_info,
            "noise_qc": self.noise_qc_info,
            "sampling_qc": self.sampling_qc_info,
            "file_level_check": self.file_level_info,
            "anomaly_stats": _stats(df.loc[active, "anomaly"]),
            "tmi_stats": _stats(df.loc[active, "tmi"]),
            "lines": _line_summaries(df, self.heading_leveling, self.heading_correction_applied),
            "line_overlaps": self.overlap_info,
            "transit": transit_summary(
                self.transit_runs, df, bool(self.last_params.line_params.remove_transit) if self.last_params else True,
                self.drone_raw.attrs.get("source_files") if self.drone_raw is not None else None),
            "display_boundary_polygon": self.display_boundary_polygon,
            "display_boundary_manual": self.display_boundary_manual,
            "auto_boundary": self.auto_boundary_info,
        }

    def run_chat(self, message: str, history: list[dict]) -> dict:
        from .chat import run_chat_turn

        return run_chat_turn(self, message, history)

    def stream_chat(self, message: str, history: list[dict]):
        from .chat import stream_chat_turn

        return stream_chat_turn(self, message, history)

    def generate_report(self) -> str:
        return generate_report_markdown(
            self.drone_summary() if self.drone_raw is not None else None,
            self.base_summary() if self.base_raw is not None else None,
            self.process_summary() if self.processed is not None else None,
            self.last_params.model_dump() if self.last_params is not None else None,
            self.inversion_summary_cache,
            self.euler_summary_cache,
            self.target_summary_cache,
            repeatability_summary=self.repeatability_summary_cache,
            multiscale_edges_summary=self.multiscale_edges_summary_cache,
            qc_certificate=self.qc_certificate_cache,
            candidate_notes=self.candidate_notes,
            repeat_pass_summary=self.repeat_pass_summary_cache,
            geology_stats=self.geology_stats_cache,
        )

    def _active_mask(self) -> pd.Series:
        df = self.processed
        auto = df["line_id"] >= 0
        if not self.manual_overrides:
            return auto
        override = df["point_id"].map(self.manual_overrides)
        return override.where(override.notna(), auto).astype(bool)

    def get_points(self, value: str) -> list[dict]:
        if self.processed is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        df = self.processed
        active = self._active_mask()
        col = "anomaly" if value == "anomaly" else "tmi"
        out = pd.DataFrame(
            {
                "point_id": df["point_id"],
                "lat": df["lat"],
                "lon": df["lon"],
                "x": df["x"],
                "y": df["y"],
                "value": df[col],
                "line_id": df["line_id"],
                "tie_line_id": df["tie_line_id"],
                "excluded": ~active,
                "is_ramp": df["exclusion_reason"].isin(["takeoff_ramp", "landing_ramp"]),
                # the stretch of flight a click on this point selects
                "run_id": point_run_ids(df),
                "timestamp": df["timestamp"].astype(str),
            }
        )
        return out.to_dict(orient="records")

    def get_line_profile(self, line_id: int, value: str) -> dict:
        """Value-vs-along-track-distance series for a single flight line -
        a QC view distinct from the map/grid overlays, for spotting
        spikes, drift, or leveling offsets directly along one pass rather
        than inferring them from the 2D color pattern.

        Also returns a raw_value trace alongside the processed value, so
        the user can compare what despike/notch/lowpass filtering removed.
        Since diurnal and IGRF correction are purely additive/subtractive
        terms computed from timestamp/position alone (not from the drone's
        own magnetometer reading), the filtering pipeline's effect on the
        final anomaly/tmi can be isolated without re-running diurnal/IGRF/
        heading-correction on a separate raw path:
            raw_value = value + (mag_original - mag_filtered)
        mag_original is the sensor reading captured before despike/notch
        mutate mag_raw in place (see run_pipeline); mag_filtered is what
        those steps plus the lowpass/Savitzky-Golay filter produced.

        raw_value's `value` term is deliberately taken from
        processed_base (the pre-manual-smoothing snapshot), not the
        possibly-smoothed self.processed - manual smoothing is a separate,
        later edit from filtering, and letting it leak into the "before
        filtering" reference trace would distort that comparison (and,
        once a stretch is smoothed, make the reference trace mirror the
        smoothing edit instead of showing the true original signal it's
        meant to show)."""
        if self.processed is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        df = self.processed
        line_df = df[df["line_id"] == line_id].sort_values("timestamp")
        if line_df.empty:
            raise ProjectError(f"측선 {line_id}을 찾을 수 없습니다.")

        x = line_df["x"].to_numpy()
        y = line_df["y"].to_numpy()
        distance_m = np.r_[0.0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        col = "anomaly" if value == "anomaly" else "tmi"
        active = self._active_mask()
        filter_delta = line_df["mag_original"] - line_df["mag_filtered"]
        pre_smooth_df = self.processed_base if self.processed_base is not None else self.processed
        pre_smooth_value = pre_smooth_df.loc[line_df.index, col]

        return {
            "line_id": line_id,
            "point_id": line_df["point_id"].tolist(),
            "distance_m": distance_m.tolist(),
            "value": line_df[col].tolist(),
            "raw_value": (pre_smooth_value + filter_delta).tolist(),
            "lat": line_df["lat"].tolist(),
            "lon": line_df["lon"].tolist(),
            "excluded": (~active.reindex(line_df.index)).tolist(),
            "smoothed": line_df["point_id"].isin(self.manual_smooth_point_ids).tolist(),
        }

    def get_exclusion_state(self) -> dict:
        """Just the (point_id, excluded) pairs, not the full point record
        (lat/lon/value/line_id/timestamp never change from a manual-edit
        action) - vectorized, so it stays fast even at 100k+ points where
        get_points()'s per-row to_dict(orient="records") does not (see
        set_manual_exclude, which returns this instead of making the
        frontend re-fetch the full point list after every edit)."""
        df = self.processed
        active = self._active_mask()
        return {"point_id": df["point_id"].tolist(), "excluded": (~active).tolist()}

    def set_manual_exclude(self, req: ManualExcludeRequest) -> dict:
        with self._edit_lock:
            return self._set_manual_exclude_unlocked(req)

    def _set_manual_exclude_unlocked(self, req: ManualExcludeRequest) -> dict:
        if self.processed is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        df = self.processed

        if req.mode == "reset":
            self.manual_overrides = {}
            self.grid_cache = {}
            self.transform_cache = {}
            self.mark_changed()
            return {**self.process_summary(), "exclusion": self.get_exclusion_state()}

        if req.mode == "lines":
            if not req.line_ids:
                raise ProjectError("line_ids가 필요합니다.")
            target_ids = set(df.loc[df["line_id"].isin(req.line_ids), "point_id"])
        elif req.mode == "point_ids":
            if not req.point_ids:
                raise ProjectError("point_ids가 필요합니다.")
            target_ids = set(req.point_ids)
        else:
            if not req.polygon or len(req.polygon) < 3:
                raise ProjectError("polygon은 최소 3개의 [lat, lon] 좌표가 필요합니다.")
            poly_path = MplPath([(pt[1], pt[0]) for pt in req.polygon])  # (lon, lat)
            inside = poly_path.contains_points(np.column_stack([df["lon"], df["lat"]]))
            target_ids = set(df.loc[inside, "point_id"])

        # Takeoff/landing ramp points are protected from exclude/include
        # drawing by default (see ManualExcludeRequest.include_ramp) - the
        # line editor hides them and this stops a draw action from
        # silently toggling them just because they happened to fall
        # inside the drawn shape.
        if not req.include_ramp:
            ramp_ids = set(df.loc[df["exclusion_reason"].isin(["takeoff_ramp", "landing_ramp"]), "point_id"])
            target_ids -= ramp_ids

        # action="include" force-includes points regardless of automatic
        # line detection (e.g. restoring a turbulence segment the auto
        # detector dropped); action="exclude" force-excludes regardless.
        # An edit that asks for what detection decided anyway is not an
        # override: putting back a line that was excluded by hand a moment
        # ago leaves nothing behind, where it used to leave every point of
        # it counted as "manually included".
        forced_value = req.action == "include"
        auto = pd.Series(df["line_id"].to_numpy() >= 0, index=df["point_id"].to_numpy())
        ids = [int(pid) for pid in target_ids]
        for pid, is_auto in zip(ids, auto.reindex(ids).tolist()):
            if is_auto == forced_value:
                self.manual_overrides.pop(pid, None)
            else:
                self.manual_overrides[pid] = forced_value
        self._invalidate_derived()
        self.mark_changed()
        return {**self.process_summary(), "exclusion": self.get_exclusion_state()}

    def _flight_levelled_base(self) -> pd.DataFrame:
        """processed_base with the levelling corrections subtracted: the
        per-flight offsets solved on repeated ground (see
        analyze_repeat_passes), then the block shifts (see
        project_block_leveling.py). First in the chain, because a
        structure model fitted on unlevelled data would absorb part of
        the level difference."""
        return self._block_shifted(self._repeat_levelled_base())

    def _repeat_levelled_base(self) -> pd.DataFrame:
        base = self.processed_base
        if not self.repeat_pass_offsets or base is None:
            return base
        if "source_file_index" not in base.columns:
            return base
        shift = base["source_file_index"].map(
            {int(k): float(v) for k, v in self.repeat_pass_offsets.items()}
        ).fillna(0.0).to_numpy()
        out = base.copy()
        for col in ("anomaly", "tmi"):
            out[col] = out[col].to_numpy() - shift
        return out

    def _height_normalized_base(self) -> pd.DataFrame:
        """The flight-levelled base with every reading restated at the
        normalisation's reference altitude. After the levelling, because
        the layers are fitted on levelled data; before the structure
        models, so those are fitted on readings at one height."""
        base = self._flight_levelled_base()
        if self.height_normalization is None or base is None:
            return base
        correction = self._height_correction_for(base)
        out = base.copy()
        for col in ("anomaly", "tmi"):
            out[col] = out[col].to_numpy() + correction
        return out

    def _height_correction_for(self, base: pd.DataFrame) -> np.ndarray:
        """Per-row correction of `base` (aligned to its rows), from the
        cache when the rows are the ones it was computed for."""
        ids = base["point_id"].to_numpy()
        cache = self._height_correction_cache
        if cache is not None and len(cache[0]) == len(ids) and np.array_equal(cache[0], ids):
            return cache[1]
        if "altitude_ellipsoidal_m" in base.columns:
            z = base["altitude_ellipsoidal_m"].to_numpy(dtype=float)
        else:
            z = np.full(len(base), np.nan)
        correction = self.height_normalization.correction(base["x"].to_numpy(), base["y"].to_numpy(), z)
        self._height_correction_cache = (ids.copy(), correction)
        return correction

    def _height_normalization_summary(self) -> dict:
        model = self.height_normalization
        return {"applied": model is not None, **(model.summary() if model is not None else {})}

    def _base_without_structures(self) -> pd.DataFrame:
        """processed_base, levelled on repeated ground and restated at one
        altitude, with every fitted structure model subtracted."""
        base = self._height_normalized_base()
        if not self.source_removals:
            return base
        out = base.copy()
        x, y = out["x"].to_numpy(), out["y"].to_numpy()
        for col in ("anomaly", "tmi"):
            out[col] = apply_source_removals(x, y, out[col].to_numpy(), self.source_removals)
        return out

    def _rebuild_processed(self, base_df: pd.DataFrame | None = None) -> None:
        if base_df is None:
            base_df = self._base_without_structures()
        self.processed = apply_manual_smoothing(base_df, self.manual_smooth_point_ids)
        self._invalidate_derived()

    def _levelling_changed(self) -> dict:
        """A levelling step changed: what was fitted on the readings as
        they were levelled before. The equivalent layers of the height
        normalisation are taken off (cheap to fit again, and wrong to keep:
        they absorbed the level difference that has just been removed);
        structure models are kept - each is a local fit a person set up -
        and counted, so the screen can say they predate the change."""
        reset = self.height_normalization is not None
        if reset:
            self.height_normalization = None
            self._height_correction_cache = None
        return {"height_normalization_reset": reset, "n_structure_models_kept": len(self.source_removals)}

    def _note_downstream(self, what_changed: str, height_normalization_reset: bool = False) -> None:
        """Say, with the next process summary, what an upstream change left
        standing or took away. Call after _rebuild_processed (which clears
        the notices of the edit before)."""
        notes = []
        if height_normalization_reset:
            notes.append(f"비행 고도 정규화는 {what_changed} 전의 자료에 맞춘 것이라 해제했습니다. 다시 적용하세요.")
        if self.source_removals:
            notes.append(
                f"구조물 제거 모델 {len(self.source_removals)}개는 {what_changed} 전의 자료에 맞춘 것입니다. "
                "제거 결과가 어긋나 보이면 구조물 제거를 초기화하고 다시 맞추세요."
            )
        self.edit_notices = notes

    def set_source_removal(self, req: SourceRemovalRequest) -> dict:
        with self._edit_lock:
            return self._set_source_removal_unlocked(req)

    def _set_source_removal_unlocked(self, req: SourceRemovalRequest) -> dict:
        """Remove ground-structure anomalies by fitting each marked region
        as a patch of dipoles and subtracting the fitted field - see
        processing/source_removal.py for why this, rather than cutting the
        region out and interpolating across it."""
        if self.processed_base is None or self.inclination_deg is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        added: list[dict] = []
        if req.mode == "reset":
            self.source_removals = []
        elif req.mode == "undo":
            if self.source_removals:
                self.source_removals.pop()
        else:
            if not req.polygons:
                raise ProjectError("polygons가 필요합니다.")
            if self.utm_epsg is None:
                raise ProjectError("좌표계 정보가 없습니다.")
            to_local = Transformer.from_crs("EPSG:4326", f"EPSG:{self.utm_epsg}", always_xy=True)
            active = self._active_mask().to_numpy()
            # All of the batch or none of it: a model appended before a
            # later polygon failed used to stay in the list without the
            # readings being rebuilt, and surfaced at the next unrelated edit.
            before_batch = list(self.source_removals)
            for i, polygon in enumerate(req.polygons):
                if len(polygon) < 3:
                    continue
                # Fit against the data with earlier removals already taken
                # out, so two neighbouring structures are not counted twice.
                current = self._base_without_structures()
                xs, ys = to_local.transform([pt[1] for pt in polygon], [pt[0] for pt in polygon])
                hint = None
                if req.depth_hints_m and i < len(req.depth_hints_m):
                    hint = req.depth_hints_m[i]
                try:
                    removal = fit_source_removal(
                        current["x"].to_numpy()[active],
                        current["y"].to_numpy()[active],
                        current["anomaly"].to_numpy()[active],
                        current["line_id"].to_numpy()[active],
                        list(zip(xs, ys)),
                        self.inclination_deg,
                        self.declination_deg,
                        self.line_spacing_m,
                        depth_hint_m=hint,
                    )
                except ValueError as exc:
                    self.source_removals = before_batch
                    raise ProjectError(f"구조물 모델을 맞출 수 없습니다: {exc}") from exc
                self.source_removals = self.source_removals + [removal]
                added.append(removal.summary())
        self._rebuild_processed()
        self.mark_changed()
        return {
            **self.process_summary(),
            "exclusion": self.get_exclusion_state(),
            "n_source_removals": len(self.source_removals),
            "added": added,
            "source_removals": [r.summary() for r in self.source_removals],
        }

    def set_manual_smoothing(self, req: ManualSmoothRequest) -> dict:
        with self._edit_lock:
            return self._set_manual_smoothing_unlocked(req)

    def _set_manual_smoothing_unlocked(self, req: ManualSmoothRequest) -> dict:
        """Remove a user-identified ground-structure distortion (a house,
        building etc. visibly perturbing the signal) from a stretch of a
        line, by linearly interpolating anomaly/tmi across it - see
        processing/manual_smooth.py. Always recomputed from
        self.processed_base (the pristine post-pipeline, pre-smoothing
        snapshot) rather than compounding onto the currently-displayed
        values, mirroring why manual_overrides is applied lazily via
        _active_mask() instead of mutating stored values - except here the
        edit genuinely must mutate anomaly/tmi, so the pristine snapshot is
        what makes "always fresh, never compounding" possible."""
        if self.processed_base is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        base_df = self._base_without_structures()
        before = sorted(int(p) for p in self.manual_smooth_point_ids)

        if req.mode == "reset":
            self.manual_smooth_point_ids = set()
        else:
            if req.mode == "point_ids":
                if not req.point_ids:
                    raise ProjectError("point_ids가 필요합니다.")
                new_ids = set(req.point_ids)
            elif req.mode == "polygon":
                if not req.polygon or len(req.polygon) < 3:
                    raise ProjectError("polygon은 최소 3개의 [lat, lon] 좌표가 필요합니다.")
                poly_path = MplPath([(pt[1], pt[0]) for pt in req.polygon])  # (lon, lat)
                inside = poly_path.contains_points(np.column_stack([base_df["lon"], base_df["lat"]]))
                new_ids = set(base_df.loc[inside, "point_id"])
            else:  # "polygons" - a batch (e.g. every region a structure-
                # distortion auto-scan found and the user confirmed),
                # unioned into this single call/history entry instead of
                # one call per region.
                if not req.polygons:
                    raise ProjectError("polygons가 필요합니다.")
                new_ids = set()
                for polygon in req.polygons:
                    if len(polygon) < 3:
                        continue
                    poly_path = MplPath([(pt[1], pt[0]) for pt in polygon])  # (lon, lat)
                    inside = poly_path.contains_points(np.column_stack([base_df["lon"], base_df["lat"]]))
                    new_ids |= set(base_df.loc[inside, "point_id"])
            self.manual_smooth_point_ids |= new_ids

        self._rebuild_processed(base_df)
        self.mark_changed()
        return {
            **self.process_summary(),
            "exclusion": self.get_exclusion_state(),
            # Full current set (not just this call's delta) - lets the
            # frontend keep an undo history of complete states without
            # needing to separately track which points each past polygon/
            # point_ids call actually matched.
            "manual_smooth_point_ids": sorted(int(p) for p in self.manual_smooth_point_ids),
            # ...and the set as it was before this call: what "undo" goes
            # back to when the screen has no earlier state of its own - the
            # smoothing a reopened project came with.
            "manual_smooth_point_ids_before": before,
        }

    def export_polygon_bln(self, polygon_latlon: list[list[float]]) -> bytes:
        """Project a [[lat, lon], ...] polygon (e.g. from the map's
        include/exclude draw tool) into this project's local UTM meters
        and write it out as a Surfer Blanking File."""
        if self.utm_epsg is None:
            raise ProjectError("자료 처리를 먼저 실행하세요 (좌표계를 알 수 없습니다).")
        if not polygon_latlon or len(polygon_latlon) < 3:
            raise ProjectError("polygon은 최소 3개의 [lat, lon] 좌표가 필요합니다.")
        lat = np.array([pt[0] for pt in polygon_latlon], dtype=float)
        lon = np.array([pt[1] for pt in polygon_latlon], dtype=float)
        x, y, _epsg = project_to_local_xy(lat, lon, epsg_override=self.utm_epsg)
        return polygon_to_bln_bytes(x, y)

    def export_points_csv(self) -> bytes:
        """Every processed point (active and manually/auto-excluded alike,
        flagged via the `excluded` column) as plain CSV - lat/lon/x/y,
        both value fields, line assignment, and timestamp - for use in
        spreadsheets or other point-based tools that don't want the
        gridded/GeoTIFF form."""
        if self.processed is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        df = self.processed
        active = self._active_mask()
        out = pd.DataFrame(
            {
                "point_id": df["point_id"],
                "timestamp": df["timestamp"].astype(str),
                "lat": df["lat"],
                "lon": df["lon"],
                "x_m": df["x"],
                "y_m": df["y"],
                "anomaly_nt": df["anomaly"],
                "tmi_nt": df["tmi"],
                "line_id": df["line_id"],
                "excluded": ~active,
            }
        )
        return out.to_csv(index=False).encode("utf-8")

    def export_points(self, fmt: str, epsg: int | None = None) -> bytes:
        """Every reading on a line as Geosoft XYZ ("geosoft_xyz"), or every
        processed reading as a GeoPackage point layer ("gpkg"), with
        coordinates in EPSG:`epsg` (None = the project's CRS)."""
        if self.processed is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        df = self.processed
        dst = int(epsg) if epsg is not None else int(self.utm_epsg)
        try:
            if fmt == "geosoft_xyz":
                active = self._active_mask()
                tie = df.loc[active, "tie_line_id"].to_numpy() if "tie_line_id" in df.columns else None
                return points_to_geosoft_xyz(df.loc[active], self.utm_epsg, dst, tie_line_id=tie)
            if fmt == "gpkg":
                return points_to_gpkg(df, self.utm_epsg, dst, active=self._active_mask().to_numpy())
        except ExportError as exc:
            raise ProjectError(str(exc)) from exc
        raise ProjectError(f"알 수 없는 형식입니다: {fmt}")

    def generate_qc_certificate(self, req: QcCertificateRequest) -> dict:
        """Standard QC pass/fail certificate - see
        processing/qc_certificate.py for what each criterion checks and why
        a missing metric degrades to "평가 불가" instead of pass/fail."""
        if self.processed is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        result = evaluate_qc_certificate(
            self.process_summary(),
            self.repeatability_summary_cache,
            repeat_pass_summary=self.repeat_pass_summary_cache,
            noise_threshold_multiplier=req.noise_threshold_multiplier,
            max_repeatability_1sigma_nt=req.max_repeatability_1sigma_nt,
            max_sampling_gap_pct=req.max_sampling_gap_pct,
            max_excluded_pct=req.max_excluded_pct,
        )
        self.qc_certificate_cache = result
        return result

    # ------------------------------------------------------------ repeat passes
    def _repeat_pairs(self, req) -> list:
        if self.processed is None or self.dominant_azimuth_deg is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        df = self.processed.loc[self._active_mask()]
        return find_repeat_passes(
            df,
            azimuth_from_north(self.dominant_azimuth_deg),
            self.line_spacing_m,
            value=getattr(req, "value", "anomaly"),
            min_overlap_m=req.min_overlap_m,
            across_tolerance_m=req.across_tolerance_m,
        )

    def analyze_repeat_passes(self, req: RepeatPassRequest) -> dict:
        """Where the survey flew the same ground twice, how far apart the
        two readings are, and what one offset per flight would do about
        it. Measures only - see apply_repeat_pass_leveling."""
        pairs = self._repeat_pairs(req)
        offsets = solve_offsets(pairs)
        self.repeat_pass_summary_cache = summarize_repeat_passes(pairs, offsets)
        return {
            "pairs": [p.to_dict() for p in pairs],
            "offsets": {str(k): round(v, 3) for k, v in offsets.items()},
            "applied": bool(self.repeat_pass_offsets),
            "applied_offsets": {str(k): round(float(v), 3) for k, v in self.repeat_pass_offsets.items()},
            **summarize_repeat_passes(pairs, offsets),
        }

    def repeat_pass_map(self, req: RepeatPassRequest) -> dict:
        """How well the survey repeats itself, as a picture: over every
        stretch flown twice, the difference between the two passes after
        their level offset is taken out, drawn where it was measured.

        The level offset is what flight levelling removes; what is left is
        what no levelling removes - positioning, height, sensor noise, the
        field changing between the passes - and is the survey's own
        measure of how far to trust a single reading. `repeatability_nt`
        is that as one number: the rms of the differences over root two,
        the standard deviation of one reading on the assumption that the
        two passes are equally noisy."""
        pairs = [p for p in self._repeat_pairs(req) if p.profile is not None and len(p.profile)]
        if not pairs:
            raise ProjectError("같은 구간을 두 번 비행한 자료가 없어 재현성 지도를 만들 수 없습니다.")
        xyz = np.vstack([p.profile for p in pairs])
        cell = float(max(5.0, (self.line_spacing_m or 20.0) / 4.0))
        x0, y0 = float(xyz[:, 0].min()) - 2 * cell, float(xyz[:, 1].min()) - 2 * cell
        nx = int(np.ceil((xyz[:, 0].max() - x0) / cell)) + 3
        ny = int(np.ceil((xyz[:, 1].max() - y0) / cell)) + 3
        ix = np.floor((xyz[:, 0] - x0) / cell).astype(int)
        iy = np.floor((xyz[:, 1] - y0) / cell).astype(int)
        total = np.zeros((ny, nx))
        count = np.zeros((ny, nx))
        np.add.at(total, (iy, ix), np.abs(xyz[:, 2]))
        np.add.at(count, (iy, ix), 1.0)
        # a repeated line is one cell wide: widen it by a cell each way so it can be seen
        from scipy.ndimage import uniform_filter

        total_wide, count_wide = uniform_filter(total, 3, mode="constant") * 9.0, uniform_filter(count, 3, mode="constant") * 9.0
        values = np.where(count_wide > 0.5, total_wide / np.maximum(count_wide, 1e-9), np.nan)
        rms = float(np.sqrt(np.mean(xyz[:, 2] ** 2)))
        p95 = float(np.percentile(np.abs(xyz[:, 2]), 95))
        overlay = grid_to_png_overlay(
            values, x0 + (np.arange(nx) + 0.5) * cell, y0 + (np.arange(ny) + 0.5) * cell, self.utm_epsg,
            cmap_name="magma_r", symmetric=False, vmin=0.0, vmax=max(p95, 1e-6), cell_size_m=cell,
        )
        overlay.update({
            "n_pairs": len(pairs),
            "n_bins": int(len(xyz)),
            "difference_rms_nt": round(rms, 3),
            "repeatability_nt": round(rms / np.sqrt(2.0), 3),
            "difference_p95_nt": round(p95, 3),
            "total_overlap_m": round(float(sum(p.overlap_m for p in pairs)), 1),
            "cell_size_m": cell,
        })
        return overlay

    def apply_repeat_pass_leveling(self, req: RepeatPassApplyRequest) -> dict:
        with self._edit_lock:
            return self._apply_repeat_pass_leveling_unlocked(req)

    def _apply_repeat_pass_leveling_unlocked(self, req: RepeatPassApplyRequest) -> dict:
        """Subtract the solved per-flight offsets from the data, or put
        them back. Sits before structure removal and point smoothing in
        the chain, so both keep working on top of it."""
        if req.mode == "reset":
            self.repeat_pass_offsets = {}
        else:
            pairs = self._repeat_pairs(req)
            offsets = solve_offsets(pairs)
            if not offsets:
                raise ProjectError(
                    "같은 구간을 두 번 비행한 자료가 없어 비행 간 레벨을 맞출 수 없습니다."
                )
            # The pairs are measured on the readings as they are now, with
            # the offsets already in force taken out - so what is solved
            # here is what is left, and it is added to them. Storing it in
            # their place (as this did) put the original step back on a
            # second press of the button: the residual of a good levelling
            # is about zero, and zero replaced the offsets that made it so.
            current = {int(k): float(v) for k, v in self.repeat_pass_offsets.items()}
            self.repeat_pass_offsets = {
                k: current.get(k, 0.0) + float(offsets.get(k, 0.0)) for k in sorted(set(current) | set(offsets))
            }
        downstream = self._levelling_changed()
        self._rebuild_processed()
        self._note_downstream("비행 간 레벨 보정을 바꾸기", downstream["height_normalization_reset"])
        self.mark_changed()
        return {
            "applied": bool(self.repeat_pass_offsets),
            "offsets": {str(k): round(float(v), 3) for k, v in self.repeat_pass_offsets.items()},
            **downstream,
            **self.process_summary(),
        }

    # ------------------------------------------------- height normalisation
    def height_normalization_status(self) -> dict:
        """How much the sensor altitude varied over the readings in use,
        the height above the DEM when one is loaded, and the state of the
        normalisation. Measures only - see apply_height_normalization."""
        if self.processed is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        df = self.processed
        active = self._active_mask().to_numpy()
        if "altitude_ellipsoidal_m" in df.columns:
            z = df["altitude_ellipsoidal_m"].to_numpy(dtype=float)
        else:
            z = np.full(len(df), np.nan)
        stats = altitude_stats(z[active])
        available = stats["n"] >= 50
        return {
            "available": available,
            "reason": None if available else (
                "측점 고도(타원체고)가 없어 비행 고도 정규화를 할 수 없습니다. "
                "자료에 GPS 고도와 지오이드 높이가 있어야 합니다."
            ),
            "altitude": stats,
            "agl": self._agl_stats(df.loc[active]),
            "z_ref_default_m": stats["median_m"],
            "line_spacing_m": self.line_spacing_m,
            **self._height_normalization_summary(),
        }

    def _agl_stats(self, sub: pd.DataFrame) -> dict | None:
        """Height of the readings above the loaded DEM: a check that the
        flight really followed the terrain. The DEM is compared with the
        MSL altitude when the data has one, because DEMs are normally
        orthometric. Best effort - None when there is no DEM or it does
        not cover the survey."""
        if self.dem_bytes is None or len(sub) == 0:
            return None
        try:
            stride = max(1, len(sub) // 20000)
            pts = sub.iloc[::stride]
            if "altitude_msl_m" in pts.columns and pts["altitude_msl_m"].notna().any():
                alt_col = "altitude_msl_m"
            else:
                alt_col = "altitude_ellipsoidal_m"
            alt = pts[alt_col].to_numpy(dtype=float)
            with rasterio.open(io.BytesIO(self.dem_bytes)) as src:
                to_dem = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
                dx, dy = to_dem.transform(pts["lon"].to_numpy(dtype=float), pts["lat"].to_numpy(dtype=float))
                ground = np.array([v[0] for v in src.sample(zip(dx, dy))], dtype=float)
                if src.nodata is not None:
                    ground[ground == src.nodata] = np.nan
            agl = alt - ground
            agl = agl[np.isfinite(agl)]
            if len(agl) == 0:
                return None
            return {
                "n": int(len(agl)),
                "min_m": round(float(agl.min()), 1),
                "median_m": round(float(np.median(agl)), 1),
                "max_m": round(float(agl.max()), 1),
                "std_m": round(float(agl.std()), 1),
                "altitude_column": alt_col,
                "dem_name": self.dem_name,
            }
        except Exception:  # noqa: BLE001 - a report, never a failure
            return None

    def apply_height_normalization(self, req: HeightNormalizationApplyRequest) -> dict:
        with self._edit_lock:
            return self._apply_height_normalization_unlocked(req)

    @_as_job("비행 고도 정규화", rollback=True)
    def _apply_height_normalization_unlocked(self, req: HeightNormalizationApplyRequest) -> dict:
        """Fit the equivalent layers to the flight-levelled readings at
        their true altitudes and restate every reading at z_ref, or undo
        that. Sits after the flight levelling and before structure removal
        and point smoothing in the chain - see _height_normalized_base."""
        if self.processed_base is None or self.inclination_deg is None:
            raise ProjectError("자료 처리를 먼저 실행하세요.")
        if req.mode == "reset":
            self.height_normalization = None
            self._height_correction_cache = None
        else:
            base = self._flight_levelled_base()
            active = self._active_mask().to_numpy()
            if "altitude_ellipsoidal_m" in base.columns:
                z = base["altitude_ellipsoidal_m"].to_numpy(dtype=float)
            else:
                z = np.full(len(base), np.nan)
            values = base["anomaly"].to_numpy(dtype=float)
            usable = active & np.isfinite(z) & np.isfinite(values)
            if int(usable.sum()) < 50:
                raise ProjectError(
                    "측점 고도(타원체고)가 없어 비행 고도 정규화를 할 수 없습니다. "
                    "자료에 GPS 고도와 지오이드 높이가 있어야 합니다."
                )
            try:
                model = fit_height_normalization(
                    base["x"].to_numpy(dtype=float)[usable],
                    base["y"].to_numpy(dtype=float)[usable],
                    z[usable],
                    values[usable],
                    self.inclination_deg,
                    self.declination_deg,
                    self.line_spacing_m,
                    z_ref_m=req.z_ref_m,
                    cell_size_m=req.cell_size_m,
                    max_iter=req.max_iter,
                )
            except HeightNormalizationError as exc:
                raise ProjectError(f"비행 고도 정규화를 할 수 없습니다: {exc}") from exc
            self.height_normalization = model
            self._height_correction_cache = None
            correction = self._height_correction_for(base)
            model.correction_stats = correction_stats(correction[active])
        self._rebuild_processed()
        self._note_downstream("비행 고도 정규화를 바꾸기")
        self.mark_changed()
        return {
            "applied": self.height_normalization is not None,
            # fitted on the readings at the heights they had before this
            "n_structure_models_kept": len(self.source_removals),
            **self.process_summary(),
            "exclusion": self.get_exclusion_state(),
        }

    def mark_changed(self) -> None:
        """Note that this project now holds work that is not on disk.
        autosave.py writes it out a few seconds later - see that module
        for why the write does not happen here."""
        self.changed_at = time.time()


# Results kept on the project that are computed from the readings in use,
# and what the screen calls them. See Project.data_revision.
# A base sampled this slowly is an observatory's minute record, not a field
# logger's - see Project._is_observatory_record.
OBSERVATORY_RECORD_MIN_STEP_SECONDS = 30.0

DERIVED_RESULTS = {
    "inversion_result": "3차원 역산",
    "euler_summary_cache": "오일러 디컨볼루션",
    "target_summary_cache": "표적 탐지",
    "lineament_summary_cache": "선구조",
    "contact_summary_cache": "접촉부",
    "multiscale_edges_summary_cache": "다중 스케일 경계",
    "tilt_depth_cache": "틸트 심도",
    "as_depth_cache": "해석신호 심도",
    "spectral_depth_cache": "스펙트럼 심도",
    "prospectivity_summary_cache": "유망도",
    "geology_stats_cache": "지질 단위 통계",
    "qc_certificate_cache": "QC 인증서",
}


class ProjectStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._projects: dict[str, Project] = {}

    def create(self) -> Project:
        project_id = uuid.uuid4().hex[:12]
        project = Project(id=project_id)
        with self._lock:
            self._projects[project_id] = project
        return project

    def get(self, project_id: str) -> Project:
        with self._lock:
            project = self._projects.get(project_id)
        if project is None:
            raise ProjectError(f"프로젝트를 찾을 수 없습니다: {project_id}")
        return project

    def get_or_create(self, project_id: str) -> Project:
        """The project under this id, creating an empty one if this server
        has never seen it - how a project autosaved before a restart comes
        back under the same id (see autosave.py::restore)."""
        with self._lock:
            project = self._projects.get(project_id)
            if project is None:
                project = Project(id=project_id)
                self._projects[project_id] = project
        return project

    def peek(self, project_id: str) -> Project | None:
        """The project if this server has it in memory, without raising."""
        with self._lock:
            return self._projects.get(project_id)

    def all_projects(self) -> list[Project]:
        with self._lock:
            return list(self._projects.values())


store = ProjectStore()
