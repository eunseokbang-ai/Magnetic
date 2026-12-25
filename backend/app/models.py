from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class LineParams(BaseModel):
    heading_lag_seconds: float = 1.0
    heading_tolerance_deg: float = Field(20.0, ge=1, le=90)
    # See processing/lines.py:LineDetectionParams for why each of these
    # sits where it does.
    min_speed_mps: float = Field(0.1, ge=0)
    min_line_length_m: float = Field(20.0, ge=0)
    turn_buffer_m: float = Field(5.0, ge=0)
    max_gap_seconds: float = Field(1.0, ge=0.1)
    # "heading_histogram" (default) or "pca" - see processing/lines.py.
    direction_method: Literal["heading_histogram", "pca"] = "heading_histogram"
    # Bridge brief mid-line interruptions (wind, a momentary heading/GPS
    # blip) back into the same line instead of leaving a data gap - see
    # processing/lines.py::_bridge_line_gaps.
    bridge_gaps: bool = True
    bridge_max_gap_m: float = Field(100.0, ge=0)
    bridge_max_offset_m: float = Field(15.0, ge=0)
    bridge_straightness_factor: float = Field(2.0, ge=1.0)
    # Rejoin segments of one physical line that bridging cannot reach,
    # most often a flight interrupted and resumed as a separate file -
    # see processing/lines.py::merge_continued_lines.
    merge_continued_lines: bool = True
    merge_max_offset_m: float = Field(25.0, ge=0)
    merge_max_along_gap_m: float = Field(400.0, ge=0)
    merge_max_overlap_fraction: float = Field(0.35, ge=0, le=1)
    # Take out the legs flown between the takeoff point and the block
    # (and back) - see processing/lines.py::_exclude_transit_runs.
    remove_transit: bool = True
    transit_speed_factor: float = Field(1.1, gt=1.0)
    transit_azimuth_deg: float = Field(5.0, gt=0, le=90)
    transit_azimuth_spread_factor: float = Field(6.0, ge=0)
    # What to do with the stretch a resumed flight recorded twice - see
    # processing/line_overlap.py. "auto" keeps whichever recording is
    # quieter by the normalised 4th-difference metric; "keep_first" /
    # "keep_second" decide it the same way for every line; "off" leaves
    # both in, which lets gridding interleave them cell by cell.
    overlap_resolution: Literal["auto", "keep_first", "keep_second", "off"] = "auto"
    # Per-line override of the above, {line_id: "first"|"second"} - the
    # operator's call after looking at the profile.
    overlap_overrides: dict[str, str] = {}


class DiurnalParams(BaseModel):
    time_offset_seconds: float = 0.0
    reference: str = "mean"  # "mean" | "first" | numeric string
    # "base_station" (default) requires an uploaded/fetched base log and
    # subtracts its interpolated, mean-referenced variation from the drone
    # reading. "assume_constant" is for when no base station was measured
    # at all: the Earth's field is assumed steady over the (short) survey
    # window, so the diurnal correction step is skipped entirely and the
    # drone's own filtered reading is used as-is (mag_diurnal_corrected =
    # mag_filtered) - see store.py::run_pipeline.
    mode: Literal["base_station", "assume_constant"] = "base_station"


class BaseQCParams(BaseModel):
    # Trims the noisy installation/pickup transient at the start/end of
    # the base station log (handling, mechanical shock, proximity to the
    # operator) before it's used for diurnal correction - see
    # processing/base_qc.py:trim_base_transients.
    trim_enabled: bool = True
    trim_window_seconds: float = Field(30.0, gt=0)
    trim_threshold_k: float = Field(6.0, gt=0)
    trim_confirm_seconds: float = Field(60.0, gt=0)
    trim_max_fraction: float = Field(0.2, ge=0, le=0.49)
    # Despikes the (already-trimmed) interior with the same robust
    # median/MAD logic as the drone despike step - see processing/despike.py.
    despike_enabled: bool = True
    despike_window_size: int = Field(11, ge=3, le=101)
    despike_threshold_k: float = Field(5.0, gt=0)
    # What to do about a base log whose deployments sit at different
    # levels - see processing/base_segments.py, which has the measurements.
    #
    # "steps" (default) levels only discontinuities inside continuous
    # logging. Diurnal variation moves at 0.1-2 nT per minute, so tens of
    # nT between consecutive samples is the instrument's surroundings
    # changing, never the field.
    #
    # "off" measures and reports but changes nothing.
    #
    # "all" additionally levels across gaps in logging - for a base the
    # operator knows was moved between days. Not the default, because the
    # level difference across an overnight gap is normally the real
    # day-to-day field change, which the base exists to capture and pass
    # on to the drone data: ten days of Cheongyang observatory 1 s data, a
    # station that never moves, differ between consecutive days by a
    # median of 5.1 nT and at most 22.0 nT. Levelling that away would
    # remove real signal; leaving a 200 nT relocation in place would put a
    # constant per-flight offset into the anomaly. Only the operator knows
    # which happened, so a gap difference beyond a fixed station's own
    # range is flagged for them rather than decided here.
    segment_mode: Literal["off", "steps", "all"] = "steps"
    segment_gap_minutes: float = Field(10.0, gt=0)
    segment_step_threshold_nt: float = Field(20.0, gt=0)
    segment_gap_suspicious_nt: float = Field(30.0, gt=0)


class HeadingCorrectionParams(BaseModel):
    """One forward/reverse offset shared by the whole survey, estimated
    from its own opposite-heading lines. Always measured; applied only on
    request - see `enabled`."""

    # Off by default. The measurement is worth having on every survey; the
    # correction has turned out not to be, for data that reached this app
    # already heading-compensated - which is the normal route in, since
    # both the vendor tool and the companion MagArrow calibration tool
    # write their compensated field to a MagComp column that io_/
    # drone_loader.py prefers automatically.
    #
    # Measured on the 42-file HaeNam M350 block, gridded and levelled the
    # way the app now does it by default (final stripe ratio of the
    # processed anomaly, not the pre-levelling diagnostic):
    #
    #     neither correction            3.32%   jitter 4.047 nT
    #     this one alone                3.32%   jitter 4.047 nT
    #     statistical levelling alone   1.00%   jitter 1.208 nT
    #     both                          1.00%   jitter 1.208 nT
    #
    # It contributes nothing there because it correctly declines: the
    # residual offset is 0.85 nT against a 1.70 nT spread between
    # neighbourhoods, i.e. below its own noise floor. The heading effect
    # had already been removed upstream - on that block the per-sample
    # dB(theta, phi) compensation took about 84% of the raw forward/reverse
    # bias out (5.4 -> 0.9 nT), and what is left is not a survey-wide
    # constant any more.
    #
    # On genuinely uncompensated data it does still earn its place (raw
    # Mag on the same block: 1.75% -> 0.90% with statistical levelling
    # already applied), so it stays available rather than being removed.
    # But it is opt-in: a user on this app's normal path was shown visible
    # wrinkles by it before the reliability gate existed, and a correction
    # that usually has nothing to do should not be the default.
    #
    # The right place to improve the heading effect is upstream anyway. A
    # single global forward/reverse step is a weak model of something that
    # actually varies with the platform's attitude sample by sample, which
    # is what a calibration-flight-based dB(theta, phi) compensation fits
    # directly.
    enabled: bool = False
    quiet_percentile: float = Field(40.0, ge=1, le=100)
    max_match_distance_m: Optional[float] = None
    # "local_plane" (default) fits a local plane plus a forward/reverse
    # step over overlapping neighbourhoods, so the estimate is not
    # contaminated by the geological gradient across the line gap the way
    # the older "nearest_pair" point-matching is. See processing/leveling.py.
    method: Literal["local_plane", "nearest_pair"] = "local_plane"
    # local_plane only: neighbourhood radius as a multiple of the line
    # spacing. Must stay >= 1.5 or a neighbourhood can't hold the three
    # lines needed to separate gradient from step.
    neighborhood_radius_factor: float = Field(2.0, ge=1.5, le=6.0)


class StatisticalLevelingParams(BaseModel):
    """Per-line level correction from the survey's own neighbouring lines -
    no tie lines, no calibration flight. This is the correction that
    targets visible striping; see processing/statistical_leveling.py."""

    # On by default, unlike the other leveling steps: per-line level error
    # is present in most surveys and is the usual cause of visible
    # striping, and this is the only correction here that can remove it.
    # It declines rather than guesses when the survey is too small to
    # separate error from geology (see processing/statistical_leveling.py),
    # so leaving it on costs nothing on data it cannot help.
    enabled: bool = True
    # How many lines the local trend is fitted over. There is a sweet spot
    # rather than a safe direction - too narrow and the trend follows the
    # error itself, too wide and it stops following the geology and its
    # own misfit gets removed as if it were error. See the measured table
    # in processing/statistical_leveling.py. The survey needs two more
    # lines than this, or the correction is skipped.
    trend_window_lines: int = Field(9, ge=7, le=51)
    # 0 = one constant shift per line. 1 = shift varies linearly along
    # each line, which also catches drift within one long line.
    order: int = Field(0, ge=0, le=1)
    # order=1 only: how many along-line segments the per-line correction
    # is estimated over before the straight line is fitted through them.
    n_segments: int = Field(4, ge=2, le=20)
    # Optional clamp (nT) on any single line's correction, so a line that
    # genuinely flew over a strong anomaly isn't flattened into its
    # neighbours. None = no clamp.
    max_shift_nt: Optional[float] = Field(None, gt=0)


class DespikeParams(BaseModel):
    enabled: bool = True
    window_size: int = Field(11, ge=3, le=101)  # samples
    threshold_k: float = Field(4.0, gt=0)  # robust-std multiples before a sample counts as a spike
    # Adaptive Hampel: widen the local median/MAD window on steep
    # along-track gradients so a genuine ramp isn't mistaken for a run of
    # spikes. See processing/despike.py:despike for details.
    adaptive: bool = True
    adaptive_gradient_threshold: float = Field(5.0, gt=0)  # nT/sample
    adaptive_expand_samples: int = Field(4, ge=0, le=50)


class SwayDetectionParams(BaseModel):
    # Flags samples where the IMU (gyroscope/accelerometer) shows the
    # sensor was swinging/rotating abnormally, and excludes them the same
    # way turn/takeoff-landing samples already are - see processing/sway.py.
    # A no-op when the source file has no gyro/accel columns (only the
    # generic/Geometrics MagArrow schema carries them). Off by default - an
    # optional correction the user opts into, not a baseline QC step every
    # survey needs.
    enabled: bool = False
    threshold_k: float = Field(4.0, gt=0)  # robust-z multiples before a sample counts as high-sway


class HeadingEffectCalibrationParams(BaseModel):
    # Applies the Zhang et al. (2022, The Leading Edge) heading-effect
    # compensation: uses a separately-uploaded short calibration flight
    # (see /upload/heading_calibration) to model each sample's magnetometer
    # reading offset as a function of its 3-axis-compass-derived orientation,
    # then subtracts it from the survey data - recovering samples that
    # sway detection (processing/sway.py) would otherwise just exclude.
    # A no-op whenever no calibration flight has been uploaded, or the
    # source format has no Compass columns. Off by default - an optional
    # correction the user opts into, not a baseline QC step every survey
    # needs.
    enabled: bool = False
    # When no dedicated calibration flight was uploaded, auto-build one
    # from the survey's own turn segments instead (see
    # processing/heading_calibration.py:build_turn_based_calibration) -
    # per Geometrics' own MagArrow guidance, turns are usually the best
    # calibration data available. Ignored once a dedicated calibration
    # flight is uploaded (that always takes precedence).
    auto_calibrate_from_turns: bool = True
    # Held-out cross-validation residual standard deviation (nT) above
    # which the calibration data is flagged as likely contaminated (real
    # gradient, drone noise, ...) rather than pure heading effect - see
    # processing/heading_calibration.py:cross_validate_heading_effect_map.
    # Std rather than peak-to-peak: a single held-out point near a sparse
    # region can spike p2p even for genuinely clean data, while std stays
    # stable and separates clean (~1 nT observed) from contaminated
    # (~10 nT observed) calibration data by a wide margin. A calibration
    # that fails this is not applied: the lines keep their values and the
    # summary reports applied=False with quality_pass=False (store.py).
    quality_threshold_nt: float = Field(3.0, gt=0)


class NoiseQcParams(BaseModel):
    # Normalised 4th/8th difference noise QC channels (Denisov et al.,
    # 2006), computed per line right after flight-path cleaning - see
    # processing/noise_qc.py. Purely diagnostic (surfaced in the process
    # summary/report), never modifies the data.
    enabled: bool = True


class CrossoverLevelingParams(BaseModel):
    # Off by default - tie lines aren't always flown, and this only does
    # anything useful when perpendicular calibration lines are present in
    # the raw flight (see processing/lines.py:detect_tie_lines).
    enabled: bool = False
    tie_tolerance_deg: float = Field(20.0, ge=1, le=90)
    max_crossover_distance_m: float = Field(15.0, gt=0)
    # Iterative network adjustment (survey <-> tie shifts refined together)
    # instead of treating the tie-line network as a perfect fixed
    # reference - see processing/crossover_leveling.py.
    iterative: bool = True
    # 0 (default) = constant DC shift per line ("zero order" levelling).
    # 1 = polynomial/linear levelling - shift varies along each line
    # instead of being one constant, per the UAV magnetics guidelines'
    # "Polynomial Levelling" method. Needs at least 2 tie-line crossings
    # per survey line to fit a slope; falls back to a constant for lines
    # with fewer. Always uses the single-pass (non-iterative) fit
    # regardless of the `iterative` setting above - see
    # processing/crossover_leveling.py:compute_crossover_leveling.
    leveling_order: int = Field(0, ge=0, le=1)


class NotchFilterParams(BaseModel):
    # Removes specific interference frequencies (e.g. UAV motor rotation
    # ~45-60Hz, or a known cultural noise source) from the raw magnetometer
    # signal before the main low-pass filter - see processing/filters.py:
    # notch_filter and the power-spectrum diagnostic
    # (processing/spectrum.py) used to find candidate frequencies. Empty
    # list (default) = no-op.
    frequencies_hz: list[float] = Field(default_factory=list)
    quality_factor: float = Field(30.0, gt=0)


FilterMethod = Literal["butterworth", "savgol", "moving_average"]


class ProcessParams(BaseModel):
    # Which sensor's reading is processed when the logger carries two
    # (the Log_Drone / MicroInfinity optically pumped pair): "1", "2", or
    # "mean". Ignored for single-sensor data. "1" is the vendor's default
    # channel and what this program always used; on the Gongju 2026-10-19
    # flights it is also the cleaner sensor (background 2.4 vs 3.5 nT,
    # direction effect -2 vs +9 nT), and the mean gains 0.07 nT over it -
    # see magcore/sensor_pair.py. The other choices are for a survey where
    # the pair diagnostic in the processing summary says otherwise.
    sensor_channel: Literal["1", "2", "mean"] = "1"
    filter_method: FilterMethod = "butterworth"
    filter_cutoff_hz: float = Field(1.0, gt=0)  # used when filter_method="butterworth"
    filter_window_seconds: float = Field(1.0, gt=0)  # used when filter_method="savgol" or "moving_average"
    filter_polyorder: int = Field(3, ge=1, le=7)  # used when filter_method="savgol"
    # A known constant delay (seconds) between the magnetometer and GPS
    # position streams - some loggers' internal filtering/telemetry path
    # lags the GPS fix by a fraction of a second, which shows up as a
    # small along-track position error. 0.0 = no correction (default).
    gps_mag_lag_seconds: float = 0.0
    # Target EPSG code for the local projected CRS used throughout
    # processing/export (grid, GeoTIFF, XYZ, ...). Left as None (the
    # default), the UTM zone is auto-detected from the data's centroid -
    # set this to override it, e.g. to match a national grid or to keep
    # results consistent with a survey area that straddles a UTM zone
    # boundary. Takes precedence over korea_projection when both are set.
    utm_epsg_override: Optional[int] = None
    # Convenience alternative to utm_epsg_override for Korean surveys:
    # "korea_utm" = EPSG:5179 (KGD2002 Unified CS), "korea2010" =
    # EPSG:5185-5188 (KGD2002 Belt 2010, picked by longitude band), "utm" =
    # Korea-domestic UTM 51N/52N. None (default) = generic auto UTM.
    korea_projection: Optional[Literal["korea_utm", "korea2010", "utm"]] = None
    despike_params: DespikeParams = DespikeParams()
    base_qc_params: BaseQCParams = BaseQCParams()
    sway_detection: SwayDetectionParams = SwayDetectionParams()
    heading_effect_calibration: HeadingEffectCalibrationParams = HeadingEffectCalibrationParams()
    line_params: LineParams = LineParams()
    diurnal_params: DiurnalParams = DiurnalParams()
    heading_correction: HeadingCorrectionParams = HeadingCorrectionParams()
    crossover_leveling: CrossoverLevelingParams = CrossoverLevelingParams()
    # Runs after the two above: they remove what they can explain (a
    # direction-dependent offset, a tie-line-measured shift), and this
    # takes out whatever per-line level error is left.
    statistical_leveling: StatisticalLevelingParams = StatisticalLevelingParams()
    noise_qc: NoiseQcParams = NoiseQcParams()
    notch_filter: NotchFilterParams = NotchFilterParams()
    # Derive the display boundary from the flown lines at the end of
    # processing (see store.auto_display_boundary and
    # processing/boundary.py) instead of leaving the grid capped only at
    # the convex hull, which over-fills any concave footprint. On by
    # default because that over-fill is the common case and shows up as
    # interpolated surface over unflown ground; a boundary the user drew
    # or imported by hand is replaced on the next processing run, so turn
    # this off to keep one.
    auto_display_boundary: bool = True
    # How far outside the outermost flight line the boundary sits. None
    # (the default) means "one line spacing", resolved per-survey in
    # store.auto_display_boundary - a fixed metre value is either far too
    # tight on a 100 m-spaced survey or too loose on a 5 m-spaced one.
    display_boundary_buffer_m: Optional[float] = Field(None, gt=0)


ValueField = Literal["tmi", "anomaly"]
# 3D inversion only ever accepts "anomaly", never "tmi" - see
# InversionParams.value's comment for why.
InversionValueField = Literal["anomaly"]
TransformName = Literal[
    "rtp", "rte", "1vd", "2vd", "as", "thdr", "tilt", "theta",
    "dx", "dy", "dxx", "dyy", "dxy", "dxz", "dyz",
    "upward_continuation", "detrend", "microlevel",
]
GridMethod = Literal["nearest", "linear", "cubic", "spline", "minimum_curvature", "boxing"]

# Default for map and derivative products. "nearest" (raw cell) assigns
# every cell its closest measurement, so between flight lines the grid is
# piecewise constant with step edges at exactly the line spacing. Those
# steps are the interpolator, not the field, and differentiation scales
# amplitude with wavenumber, so they arrive in the derivative grids far
# stronger than the geology - which is the fine hatching that made dyz/AS
# unreadable on the 74-file HaeNam block (measured there at 10 m cells,
# 49.6 m line spacing: dyz artifact power in the 20-60 m band was 17.9%
# on "nearest" against 1.8% on "linear", with 96% of the compact-anomaly
# amplitude kept - 83.0 nT vs 86.6 nT at the 99.5th percentile).
#
# "spline" scores better still on the artifact number but must not be the
# default: processing/gridding.py caps its fit at 3000 control points, so
# on a survey this size it fits a much-decimated set and smooths compact
# anomalies almost away (2.4 nT of the same 86.6 nT). "cubic" overshoots
# at the steps instead (250 nT). "linear" is the one that removes the
# artifact without trading away real short-wavelength signal.
#
# Requests that want native sample resolution rather than a map - compact
# target detection, and the coverage diagnostic - deliberately keep
# "nearest" below.
DEFAULT_GRID_METHOD: GridMethod = "linear"


class HillshadeParams(BaseModel):
    # Geosoft Oasis Montaj-style "color-shaded relief" - the grid values
    # are treated as a pseudo-terrain and illuminated, so subtle
    # gradients read as raised/shadowed texture instead of flat color
    # bands. Common defaults for cartographic hillshading (NW light,
    # 45 deg altitude) work well here too.
    hillshade: bool = False
    hillshade_azimuth_deg: float = Field(315.0, ge=0, le=360)
    hillshade_altitude_deg: float = Field(45.0, ge=1, le=90)
    hillshade_exaggeration: float = Field(3.0, gt=0, le=20)


StretchName = Literal["linear", "equalize", "normal"]


class ContourParams(BaseModel):
    # Contours are always computed with the grid (2026-10-31); this flag is
    # kept so older clients still validate, and the map toggles display.
    show_contours: bool = True
    # if None, contour_n_levels evenly-spaced levels are picked from the
    # grid's own min/max range instead of a fixed nT interval.
    contour_interval_nt: Optional[float] = Field(None, gt=0)
    contour_n_levels: int = Field(10, ge=2, le=50)


class _ExportCrs(BaseModel):
    """Mixed into the grid requests: the CRS an *export* should leave in.
    None = the project's own projected CRS for GeoTIFF / Surfer / GeoPackage,
    and longitude-latitude for the XYZ text grid (what it has always
    written). Ignored by the map overlays, which are drawn in the
    project CRS. See magcore/export_formats.py."""
    export_epsg: Optional[int] = Field(None, ge=1024, le=998999)


class GridRequest(_ExportCrs, HillshadeParams, ContourParams):
    value: ValueField = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    cmap: Optional[str] = None
    vmin: Optional[float] = None
    vmax: Optional[float] = None
    stretch: StretchName = "linear"
    colored: bool = False  # GeoTIFF export only: bake in the on-screen colormap as an RGBA GeoTIFF instead of raw float values
    # Along-line low-pass applied before gridding, to prevent flight-line-parallel
    # "corrugation" ridges (along-line detail no cross-line interpolation can
    # resolve anyway, given lines are typically 5-50x farther apart than the
    # along-line sample spacing). Defaults to on, at a wavelength matched to the
    # estimated line spacing; see processing.gridding._along_line_lowpass.
    along_line_smooth: bool = True
    along_line_smooth_wavelength_m: Optional[float] = Field(None, gt=0)
    # The base grid: the anomaly as it is ("none"), or with a background
    # taken out of it first - its median ("level") or a robust first- or
    # second-order surface. Everything made from the grid is then made
    # from that residual: the map, its exports, and (TransformRequest)
    # every derived grid. See processing/trend.py::separate_regional and
    # GridMixin._regional_split. Off by default: results stay what they
    # were until it is asked for.
    regional_removal: Literal["none", "level", "plane", "quadratic"] = "none"
    # See TransformRequest.microlevel_pre_apply - applies here too so the
    # plain "그리드(원본)" view can show the same pre-leveled surface that
    # derived transforms are computed from, instead of only being
    # reachable via the "마이크로레벨링" transform itself.
    microlevel_pre_apply: bool = False
    microlevel_strength: float = Field(0.8, ge=0, le=1)
    microlevel_angle_tolerance_deg: float = Field(15.0, gt=0, le=45)
    microlevel_wavelength_factor: float = Field(1.5, gt=1)
    # "decorrugation" (default) removes all across-line energy shorter
    # than microlevel_cutoff_factor line spacings - the classic Minty
    # micro-levelling high-pass, and the one that actually catches
    # striping, which spans a harmonic series rather than one wavelength.
    # "notch" is the narrower band-reject around one line spacing;
    # microlevel_wavelength_factor applies to it alone. See
    # processing/microlevel.py.
    microlevel_mode: Literal["decorrugation", "notch"] = "decorrugation"
    microlevel_cutoff_factor: float = Field(4.0, gt=1, le=20)


class TransformRequest(_ExportCrs, HillshadeParams, ContourParams):
    transform: TransformName
    value: ValueField = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    cmap: Optional[str] = None
    vmin: Optional[float] = None
    vmax: Optional[float] = None
    stretch: StretchName = "linear"
    colored: bool = False  # GeoTIFF export only: bake in the on-screen colormap as an RGBA GeoTIFF instead of raw float values
    # See GridRequest.along_line_smooth - equally relevant here since every
    # derived transform is computed from this same underlying grid, and
    # derivative-based ones (RTP/1VD/tilt/etc.) amplify corrugation the most.
    along_line_smooth: bool = True
    along_line_smooth_wavelength_m: Optional[float] = Field(None, gt=0)
    # transform="upward_continuation" only: how far to continue the field upward.
    continuation_height_m: Optional[float] = Field(None, gt=0)
    # transform="detrend" only: order of the polynomial regional surface removed (1=plane, 2=quadratic, 3=cubic).
    trend_order: int = Field(1, ge=1, le=3)
    # The base grid's background removal - see GridRequest.regional_removal.
    regional_removal: Literal["none", "level", "plane", "quadratic"] = "none"
    # Compute the edge- and peak-reading products (tilt, theta, the
    # vertical and horizontal derivatives) from the base grid reduced to
    # the pole instead of from the base grid itself, which is how they are
    # conventionally made: on RTP an edge sits over the edge of the body,
    # on the anomaly it sits where the inclination pushed it. Not applied
    # to the analytic signal (used because it depends little on the
    # magnetization direction; reducing it first would undo that), nor to
    # products RTP commutes with. See GridMixin._RTP_DERIVED_TRANSFORMS.
    derive_from_rtp: bool = False
    # Low-pass the base grid to its real across-line resolution before
    # any derivative-based transform (see
    # processing/transforms.py:limit_to_line_spacing_resolution). On by
    # default: differentiation multiplies amplitude by the wavenumber, so
    # across-line detail the survey never resolved - invisible in the
    # anomaly map - arrives in AS and the second derivatives eighty times
    # stronger, as the fine hatching those grids show. The filter is
    # directional, so compact targets keep their amplitude.
    derivative_presmooth: bool = True
    # Cutoff wavelength as a fraction of the line spacing. 1.0 is the
    # measured optimum: the artifact bottoms out there and 93% of a
    # compact dipole survives. Higher does not keep helping.
    derivative_presmooth_factor: float = Field(1.0, gt=0, le=3.0)
    # transform="microlevel" only: see processing/microlevel.py for what each controls.
    microlevel_strength: float = Field(0.8, ge=0, le=1)
    microlevel_angle_tolerance_deg: float = Field(15.0, gt=0, le=45)
    microlevel_wavelength_factor: float = Field(1.5, gt=1)
    # "decorrugation" (default) removes all across-line energy shorter
    # than microlevel_cutoff_factor line spacings - the classic Minty
    # micro-levelling high-pass, and the one that actually catches
    # striping, which spans a harmonic series rather than one wavelength.
    # "notch" is the narrower band-reject around one line spacing;
    # microlevel_wavelength_factor applies to it alone. See
    # processing/microlevel.py.
    microlevel_mode: Literal["decorrugation", "notch"] = "decorrugation"
    microlevel_cutoff_factor: float = Field(4.0, gt=1, le=20)
    # Applies microleveling (using the three params above) to the base grid
    # *before* computing whatever transform is requested (RTP/2VD/AS/etc.,
    # or even "none"), instead of microleveling only being its own
    # mutually-exclusive transform choice - lets line-parallel corrugation
    # get cleaned up before a derivative-based transform amplifies it,
    # rather than only after. No-op when transform="microlevel" itself.
    microlevel_pre_apply: bool = False
    # What to do about the band along the edge of the data, where every
    # derived grid is partly measuring its own boundary rather than the
    # ground: "off" (nothing), "outline" (draw the line where the margin
    # ends, hide nothing) or "mask" (blank the band out). Off by default -
    # a target sitting on the survey edge is real data and hiding it
    # without being asked would be worse than the streak. See
    # processing/edge_margin.py for why marking is the remedy and no
    # filter is.
    # Continue the field into the ground outside the survey with a fitted
    # equivalent-source layer before transforming, instead of copying the
    # nearest reading out into it. On by default: measured against a known
    # answer on three synthetic worlds masked to a real survey footprint,
    # the error a derivative inherits from the boundary in quiet ground
    # falls from 19-47x the true signal to 1.4-2.2x, and the strongest
    # anomalies keep 100.0% of their amplitude. Costs one solve (~11 s per
    # 480k-cell grid), cached on the grid contents, so only the first
    # transform of a grid waits. See processing/continuation.py.
    boundary_continuation: bool = True
    # Replace the grid with the field of an equivalent source layer at
    # this depth, in line spacings, before computing the transform. None
    # or 0 leaves the grid alone. This is the strongest tool here against
    # line-parallel striping in the second derivatives, because a source
    # distribution at depth h cannot produce structure finer than h, so
    # what it removes is what the survey could not resolve - measured on
    # the Haenam grid, dXX striping 24.7% -> 3.7% at 1.6 line spacings
    # while the strongest anomalies keep 75% of their derivative
    # amplitude, against 6.9% / 72% for the across-line filter tuned to
    # match. 1.6 is the conservative setting, 2.0 the clean one. Needs a
    # line-spacing estimate; declines visibly without one.
    equivalent_source_factor: Optional[float] = Field(None, gt=0, le=4.0)
    boundary_margin_mode: Literal["off", "outline", "mask"] = "off"
    # Width of that band. None = the gridding's own extrapolation radius
    # (max(2 cells, 1.2x line spacing)), i.e. exactly the strip whose
    # values were extrapolated outward from the flight lines rather than
    # interpolated between them.
    boundary_margin_m: Optional[float] = Field(None, gt=0)


class PolygonExportRequest(BaseModel):
    polygon: list[list[float]] = Field(..., min_length=3)  # [[lat, lon], ...]


class ManualExcludeRequest(BaseModel):
    mode: Literal["lines", "polygon", "point_ids", "reset"]
    action: Optional[Literal["exclude", "include"]] = None
    line_ids: Optional[list[int]] = None
    polygon: Optional[list[list[float]]] = None  # [[lat, lon], ...]
    point_ids: Optional[list[int]] = None
    # By default, takeoff/landing ramp points (exclusion_reason
    # takeoff_ramp/landing_ramp - see processing/lines.py) are protected
    # from exclude/include drawing so they don't get accidentally toggled
    # while editing the survey lines around them. Set True to allow them
    # to be affected too (paired with the line editor's "show ramp
    # points" toggle).
    include_ramp: bool = False


class ManualSmoothRequest(BaseModel):
    """Marks points as affected by a localized, non-geological
    disturbance (a building, fence, parked vehicle, ...) so their
    anomaly/TMI value is replaced with a straight-line interpolation from
    the nearest unflagged points on either side along their own line,
    instead of being fabricated from a fitted model. See
    store.py::_apply_manual_smoothing. Points are targeted either by an
    explicit point_id list (e.g. a drag-selected range on a line's time
    series chart), a single lat/lon polygon (e.g. drawn on the map over a
    structure visible in an imported orthophoto reference layer), or a
    batch of polygons at once (mode "polygons" - e.g. every region the
    structure-distortion auto-scan found and the user confirmed; unioned
    into the same single history entry rather than one call per region)."""
    mode: Literal["point_ids", "polygon", "polygons", "reset"]
    point_ids: Optional[list[int]] = None
    polygon: Optional[list[list[float]]] = None  # [[lat, lon], ...]
    polygons: Optional[list[list[list[float]]]] = None  # [[[lat, lon], ...], ...]


class SourceRemovalRequest(BaseModel):
    """Remove ground-structure anomalies by modelling them - see
    processing/source_removal.py. Each polygon marks one structure; its
    field is fitted as a patch of dipoles inside the polygon and subtracted
    wherever it reaches, lobes and tails included. "undo" drops the most
    recent removal, "reset" all of them."""
    mode: Literal["add", "undo", "reset"] = "add"
    polygons: Optional[list[list[list[float]]]] = None  # [[[lat, lon], ...], ...]
    # Optional per-polygon depth estimate (m), e.g. from the anomaly
    # candidate scan; centres the depth search.
    depth_hints_m: Optional[list[Optional[float]]] = None


class DisplayBoundaryRequest(BaseModel):
    """Optional user-drawn polygon that further restricts where grid
    interpolation/extrapolation is shown, on top of the automatic
    convex-hull cap in processing/gridding.py::grid_points. The hull cap
    alone still over-fills a concave (e.g. L-shaped) survey footprint's
    notch since the notch is inside the hull; drawing an explicit boundary
    lets the user clip exactly to the real survey outline in that case.
    None/omit clears the boundary (shows the full auto-capped extent)."""
    polygon: Optional[list[list[float]]] = None  # [[lat, lon], ...] or None to clear


class AutoBoundaryRequest(BaseModel):
    """Regenerate the display boundary from the flown lines - the same
    thing processing does by default (ProcessParams.auto_display_boundary),
    exposed on its own so the buffer can be retuned without reprocessing.
    See processing/boundary.py. buffer_m=None means "one line spacing",
    the same default processing uses."""
    buffer_m: Optional[float] = Field(None, gt=0)


class ObservatoryFetchRequest(BaseModel):
    """Download the Cheongyang record for the survey's own flight days and
    use it as the base ("청양 자료 내려받기"). Leave the dates unset for the
    flight days; set both for an explicit span."""

    iaga_code: str = "CYG"
    start_date: str | None = None
    end_date: str | None = None


class IntermagnetFetchRequest(BaseModel):
    """Downloads IAGA-2002 data for a public INTERMAGNET observatory to use
    as a stand-in base station when no local base was measured - see
    processing/intermagnet.py. Requires this server's own outbound network
    to reach the data service; if that's blocked, use the IAGA-2002 file
    upload endpoint instead (same parser, no network access needed).

    Leave start_date/end_date both unset to auto-target exactly the
    project's own drone survey flight dates (see Project._survey_dates) -
    the recommended default, since it downloads only the days actually
    needed rather than every day across a survey's full min-to-max span
    (which can be mostly empty padding for a survey flown on a few
    separate days weeks apart). Set both to override with an explicit
    inclusive date range instead (e.g. no drone data uploaded yet, or a
    deliberately different period). Any requested date that comes back
    missing (e.g. the most recent day or two, before definitive data is
    published) is estimated from its own immediate day-before/day-after
    neighbors - see processing/intermagnet.py::fetch_observatory_dates."""
    iaga_code: str
    start_date: str | None = None  # "YYYY-MM-DD"; omit with end_date for survey-date auto-detect
    end_date: str | None = None  # "YYYY-MM-DD", inclusive


class NearestIntermagnetRequest(BaseModel):
    """Auto-selects a directionally spread set of nearby INTERMAGNET
    observatories around the project's survey area (or an explicit
    override point) and combines their data via inverse-distance
    weighting into one substitute base station series - see
    processing/intermagnet.py::select_nearest_observatories /
    estimate_base_from_observatories. Requires this server's own outbound
    network to reach the data service.

    start_date/end_date behave exactly as in IntermagnetFetchRequest -
    leave both unset to auto-target the project's own survey flight
    dates, or set both for an explicit override range.

    max_distance_km caps how far a candidate observatory may be from the
    target point and still be picked (see select_nearest_observatories's
    docstring for why very distant stations - beyond mid-latitude Sq
    phase/amplitude coherence - are more a liability than a help once a
    nearer station has a gap); n_stations then becomes a ceiling rather
    than a guaranteed count if fewer stations exist within the cutoff.
    Set to null to disable the cutoff and reach as far as needed."""
    start_date: str | None = None  # "YYYY-MM-DD"; omit with end_date for survey-date auto-detect
    end_date: str | None = None  # "YYYY-MM-DD", inclusive
    n_stations: int = Field(4, ge=1, le=8)
    max_distance_km: float | None = Field(2000.0, gt=0)
    target_lat: float | None = None
    target_lon: float | None = None


class TileBboxRequest(BaseModel):
    """A bounding box + zoom range to estimate or bulk-download offline
    basemap tiles for - see processing/tile_cache.py. Used for both the
    /tiles/estimate (dry run) and /tiles/download endpoints.

    Every source the cache knows (magcore.tile_cache.TILE_SOURCES).
    OpenStreetMap is not one of them - its tile policy forbids bulk
    downloading, see tile_cache.py. The KIGAM geology layers were missing
    here until 2026-11 although the panel offered them, so choosing one
    answered 422."""
    source: Literal["esri", "kigam_50k", "kigam_250k", "kigam_1m", "kigam_fault_50k"]
    min_lat: float = Field(ge=-90, le=90)
    min_lon: float = Field(ge=-180, le=180)
    max_lat: float = Field(ge=-90, le=90)
    max_lon: float = Field(ge=-180, le=180)
    min_zoom: int = Field(ge=0, le=19)
    max_zoom: int = Field(ge=0, le=19)


class ReferenceLayerState(BaseModel):
    """One row of the layer manager as the frontend shows it."""
    type: Literal["image", "vector", "tiles", "raster"]
    name: str = Field(..., min_length=1, max_length=300)
    opacity: float = Field(1.0, ge=0.0, le=1.0)
    visible: bool = True
    path: Optional[str] = Field(None, max_length=1024)      # tiles / raster: where it lives on this machine
    scheme: Optional[Literal["xyz", "tms"]] = None            # tiles only


class ReferenceLayerStateRequest(BaseModel):
    layers: list[ReferenceLayerState] = Field(default_factory=list, max_length=200)


class LocalRasterRequest(BaseModel):
    """A GeoTIFF on the backend's own disk to serve as map tiles without
    uploading or re-tiling it - see magcore/local_raster.py."""
    path: str = Field(..., min_length=1, max_length=1024)
    label: Optional[str] = Field(None, max_length=200)


class LocalTileFolderRequest(BaseModel):
    """Points the backend at a local folder containing an already-tiled
    {z}/{x}/{y}.<ext> raster pyramid (e.g. produced by QGIS or GDAL's
    gdal2tiles.py) so it can be served as a map layer directly from disk -
    see processing/local_tiles.py. Used for very large orthophotos where
    uploading+re-rendering the raw GeoTIFF (see /overlay-images) is
    impractical."""
    path: str
    label: Optional[str] = None
    scheme: Literal["auto", "xyz", "tms"] = "auto"


class InversionParams(BaseModel):
    # Always "anomaly", never "tmi" - the inversion solve has no free
    # constant/DC-level unknown, only a non-negative susceptibility per
    # cell (see processing/inversion.py::invert). TMI's absolute level
    # (tens of thousands of nT) would either force every cell to the
    # non-negativity clip ceiling or, even under "anomaly", have any
    # leftover regional DC offset misread as a blanket layer of
    # susceptibility - so this is pinned to the one physically sound
    # option rather than left as a user-selectable ValueField.
    value: InversionValueField = "anomaly"
    # Any of these left as None (the default) is auto-estimated from the
    # survey's own line spacing/extent and anomaly spectrum - see
    # processing/inversion_auto.py.
    obs_cell_size_m: Optional[float] = Field(None, gt=0)
    depth_extent_m: Optional[float] = Field(None, gt=0)
    n_layers: Optional[int] = Field(None, ge=1, le=80)
    # Per-layer thickness growth ratio with depth (thickness_k = thickness_0
    # * depth_growth_factor^k) - see processing/inversion.py:build_mesh.
    # None (default) uses processing/inversion_auto.DEFAULT_DEPTH_GROWTH_FACTOR.
    # 1.0 reproduces the old uniform-thickness mesh.
    depth_growth_factor: Optional[float] = Field(None, ge=1.0, le=2.0)
    # The background taken out of the data before they are inverted - see
    # processing/trend.py::separate_regional. The model has no unknown for
    # a level (see `value` above), so one left in is explained with
    # susceptibility that is not there. "level" (the median) is the default
    # because it is the one that assumes least; "none" inverts the data as
    # they are.
    regional_removal: Literal["none", "level", "plane", "quadratic"] = "level"
    assumed_agl_m: float = Field(50.0, gt=0)  # used only when no DEM is uploaded
    # Most published DEMs report orthometric height (above the geoid,
    # i.e. mean sea level) while the drone's own GPS records ellipsoidal
    # height (above the WGS84 reference ellipsoid) - the two differ by
    # the local geoid undulation N (h_ellipsoidal = H_orthometric + N),
    # which is tens of meters in many regions (e.g. roughly +25m across
    # South Korea). Left uncorrected, the mesh's DEM-derived ground
    # surface and the drone's own recorded flight altitude sit in two
    # different vertical datums, silently offsetting the active-cell
    # mask and every reported depth by that same amount whenever a DEM
    # is uploaded (the no-DEM path, which derives ground purely from the
    # drone's own ellipsoidal altitude, has no such mismatch since both
    # sides already share one datum). Added here, not applied
    # automatically - the true local N depends on both location and the
    # specific DEM's own datum, which callers must determine themselves
    # (e.g. from the DEM's metadata or a geoid calculator for the
    # survey's coordinates). 0.0 (default) reproduces the original
    # uncorrected behavior. Only used when a DEM is uploaded.
    dem_geoid_offset_m: float = 0.0
    regularization_strength: float = Field(1.0, gt=0)
    n_irls_iterations: int = Field(6, ge=1, le=30)
    # When set, overrides regularization_strength via a discrepancy-
    # principle search that targets this RMS misfit level (nT) instead of
    # using regularization_strength directly - see
    # processing/inversion.py:_select_regularization_strength. Leave None
    # (default) to keep manually setting regularization_strength.
    assumed_noise_nt: Optional[float] = Field(None, gt=0)
    # When the project has user-digitized geology blocks (see
    # GeologyUnitInput / Project.geology_units), regularize the inversion
    # toward their susceptibility values instead of toward zero - see
    # processing/inversion.py:invert's m_ref parameter. True by default so
    # digitizing geology and simply re-running "just works"; set False for
    # a quick side-by-side comparison against the no-prior-information run.
    use_geology_reference: bool = True


class GeologyUnitInput(BaseModel):
    """One user-digitized geological block for the 3D inversion's
    reference model: a polygon (traced over an uploaded geology map
    raster, e.g. the "12. 참조 레이어" GeoTIFF) plus the susceptibility
    value assigned to whatever rock unit it represents. Repeated with
    depth for every mesh column inside the polygon (a "2.5D" assumption -
    the unit is assumed to continue straight down, since early-stage
    geology maps rarely include cross-sections showing dip)."""
    name: str = Field(..., min_length=1, max_length=100)
    susceptibility_si: float = Field(..., ge=0, le=1.0)
    path: list[list[float]] = Field(..., min_length=3)  # [[lat, lon], ...] polygon vertices


class GeologyUnitUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    susceptibility_si: Optional[float] = Field(None, ge=0, le=1.0)


class InversionSliceRequest(HillshadeParams):
    layer_index: int = Field(0, ge=0)
    threshold: Optional[float] = None
    threshold_max: Optional[float] = None
    cmap: Optional[str] = None
    vmin: Optional[float] = None
    vmax: Optional[float] = None


SectionProfile = Literal["custom", "ew", "ns"]


class InversionSectionRequest(BaseModel):
    profile: SectionProfile = "custom"
    position_frac: Optional[float] = Field(None, ge=0, le=1)  # required for ew/ns
    path: Optional[list[list[float]]] = Field(None, min_length=2)  # [[lat, lon], ...], required for custom
    threshold: Optional[float] = None
    threshold_max: Optional[float] = None
    cmap: Optional[str] = None
    vmin: Optional[float] = None
    vmax: Optional[float] = None
    sample_spacing_m: float = Field(10.0, gt=0)


Slice3DOrientation = Literal["custom", "ew", "ns", "azimuth"]


class InversionSlice3DRequest(BaseModel):
    """One interior cutting plane through the 3D inversion mesh, for the
    combined "isosurface volume + several simultaneous section planes"
    3D view - see store.py:get_inversion_slice_3d. "ew"/"ns" cut at an
    arbitrary interior position_frac (0-1) instead of only the mesh
    boundary; "azimuth" cuts through the mesh's own center at an
    arbitrary compass bearing (no map drawing needed - just a slider);
    "custom" follows an arbitrary-direction path (same [[lat, lon], ...]
    convention as InversionSectionRequest.path)."""
    orientation: Slice3DOrientation = "custom"
    position_frac: Optional[float] = Field(None, ge=0, le=1)  # required for ew/ns
    # Compass bearing (degrees, 0=north-south trending line, 90=east-west
    # trending line) of the section line through the mesh center -
    # required for "azimuth". 0-180 covers every distinct line direction
    # (a line at az and az+180 is the same line).
    azimuth_deg: Optional[float] = Field(None, ge=0, lt=180)
    path: Optional[list[list[float]]] = Field(None, min_length=2)  # [[lat, lon], ...], required for custom
    threshold: Optional[float] = None
    threshold_max: Optional[float] = None
    sample_spacing_m: float = Field(10.0, gt=0)


class EulerDeconvolutionRequest(BaseModel):
    value: ValueField = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    # 0 = contact/fault edge, 1 = thin dyke/sill/sheet edge, 2 = pipe/vertical
    # cylinder, 3 = sphere/point dipole - the four textbook structural indices.
    structural_index: float = Field(1.0, ge=0, le=3)
    window_size_m: float = Field(100.0, gt=0)
    max_depth_uncertainty_pct: float = Field(30.0, gt=0, le=200)
    # When set, the drone's own recorded GPS altitude (already gridded and
    # used elsewhere for IGRF/3D-inversion) is used as each observation's
    # real z-coordinate in Euler's homogeneity equation instead of assuming
    # every point was measured on one flat plane - the standard "draped
    # survey" correction. This constant is the flight's height above ground
    # (AGL, e.g. 50 for a terrain-following survey held at 50m) and is used
    # only to relabel the solved depth as "depth below ground" instead of
    # "depth below the local flight point" - see
    # processing/euler_deconvolution.py and terrain.py:estimate_ground_elevation
    # for the same assumed-AGL convention used by the 3D inversion. None
    # (default) keeps the original flat-z=0 assumption unchanged.
    flight_agl_m: Optional[float] = Field(None, gt=0)


class TargetDetectionRequest(BaseModel):
    # Much finer default than the 10m used for regional geology grids -
    # near-surface compact targets (mines, ordnance, vehicles) need a
    # detection grid fine enough to resolve a footprint of a few meters.
    cell_size_m: float = Field(1.0, gt=0)
    method: GridMethod = "nearest"
    max_distance_m: Optional[float] = None
    # If omitted, auto = threshold_k * robust std of the anomaly grid.
    amplitude_threshold_nt: Optional[float] = Field(None, gt=0)
    threshold_k: float = Field(4.0, gt=0)
    min_footprint_m: float = Field(0.5, gt=0)
    max_footprint_m: float = Field(15.0, gt=0)
    fit_window_m: float = Field(8.0, gt=0)
    max_depth_m: float = Field(5.0, gt=0)
    min_fit_quality: float = Field(0.3, ge=0, le=1)


class StructureScanRequest(BaseModel):
    """Auto-detect ground-structure-caused magnetic distortion by
    combining an OpenStreetMap building/road location prior with the same
    compact-anomaly signal detector used for near-surface target
    detection (see TargetDetectionRequest) - see
    processing/osm_structures.py and store.py::scan_structure_distortion.
    Defaults are structure-scale rather than mine/UXO-scale: coarser
    detection grid, larger allowed footprint, more lenient fit quality
    (buildings are messier, less point-like sources than a compact
    target)."""
    cell_size_m: float = Field(2.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    # How far a building's/road's magnetic influence (rebar, buried
    # utilities, guardrails) is assumed to reach beyond its mapped
    # footprint - also how far apart nearby structures' regions get
    # merged into one when applying smoothing.
    building_buffer_m: float = Field(10.0, gt=0)
    road_buffer_m: float = Field(6.0, gt=0)
    # If omitted, auto = threshold_k * robust std of the anomaly grid.
    amplitude_threshold_nt: Optional[float] = Field(None, gt=0)
    threshold_k: float = Field(4.0, gt=0)
    min_footprint_m: float = Field(1.0, gt=0)
    max_footprint_m: float = Field(40.0, gt=0)
    fit_window_m: float = Field(25.0, gt=0)
    max_depth_m: float = Field(10.0, gt=0)
    min_fit_quality: float = Field(0.2, ge=0, le=1)


# What candidate peaks are ranked on. "as" (analytic signal) is the
# default because it puts one peak over each source regardless of
# magnetization direction; the raw anomaly instead splits every compact
# source into a positive peak and a negative lobe, so the same object
# would take two of the ten slots. See processing/anomaly_candidates.py
# for the measured comparison.
CandidateField = Literal["as", "rtp", "residual", "anomaly"]


class AnomalyCandidateRequest(BaseModel):
    """List the strongest local anomalies in the survey, each with a
    suggested removal region, so ground structures can be worked through
    one at a time instead of hunted for by eye - see
    processing/anomaly_candidates.py and
    store.py::scan_anomaly_candidates.

    This finds and ranks; it removes nothing. The regions it suggests are
    fed to the existing ManualSmoothRequest(mode="polygons") once the
    operator has chosen which ones are structures and which are geology."""
    field: CandidateField = "as"
    n_candidates: int = Field(10, gt=0, le=100)
    # 5 m, the value the screen has always sent (appDefaults.js
    # DEFAULT_ANOMALY_CANDIDATE_PARAMS): the default here used to be 2 m,
    # so a request that left it out scanned a different grid from the one
    # the panel's "default" scans - and 2 m over a survey of a few km2 is
    # millions of cells. One default now, for both.
    cell_size_m: float = Field(5.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    # Order of the polynomial regional removed when field="residual".
    trend_order: int = Field(1, ge=1, le=3)
    # Level the suggested region is grown down to, as a fraction of the
    # candidate's own peak.
    region_level_fraction: float = Field(0.25, gt=0, lt=1)
    # How far the region is pushed out past the grown blob. None = one
    # estimated source depth, which is what it takes to get a compact
    # source's negative lobe inside the region instead of leaving it
    # behind as a crater.
    region_margin_m: Optional[float] = Field(None, gt=0)
    # A region wanting to grow beyond this is not a compact source.
    max_radius_m: float = Field(60.0, gt=0)
    # How far apart two candidates must be. None = 2.5x the first one's
    # own region radius.
    min_separation_m: Optional[float] = Field(None, gt=0)
    # How far a candidate's peak may be from the nearest sample. None =
    # 0.75 line spacings, which keeps the search on ground the survey
    # actually flew instead of on the interpolator's fill between blocks.
    support_radius_m: Optional[float] = Field(None, gt=0)
    # Fit each candidate's magnetization direction and report whether it
    # points along the present field or somewhere else - see
    # processing/magnetization.py. Steel carries remanence and rock
    # usually does not, so this is evidence for the structure-or-geology
    # call. On by default; costs one small least-squares fit per
    # candidate.
    estimate_magnetization: bool = True


CandidateVerdict = Literal["structure", "geology", "hold", "clear"]


class CandidateNoteRequest(BaseModel):
    """One operator decision about one anomaly candidate - see
    store.py::set_candidate_note.

    Kept by position rather than by rank: ranks are a property of the
    scan, and re-running it with a different cell size or ranking field
    renumbers everything, while the structure on the ground stays where
    it is.
    """
    lat: float
    lon: float
    verdict: CandidateVerdict
    note: Optional[str] = Field(None, max_length=2000)
    # Snapshot of what was on screen when the call was made, so the log
    # reads on its own later and in the exported table.
    peak_anomaly_nt: Optional[float] = None
    depth_m: Optional[float] = None
    radius_m: Optional[float] = None
    magnetization: Optional[str] = None
    removed_method: Optional[str] = None


class RepeatPassRequest(BaseModel):
    """Find stretches flown more than once and measure how well they
    agree - see processing/repeat_passes.py."""
    value: ValueField = "anomaly"
    # Shorter shared stretches are dominated by whatever single anomaly
    # sits in them.
    min_overlap_m: float = Field(100.0, gt=0)
    # How far apart two tracks may be and still count as the same ground.
    # None = a quarter of the line spacing.
    across_tolerance_m: Optional[float] = Field(None, gt=0)


class RepeatPassApplyRequest(BaseModel):
    """Level the flights on their repeated ground, or undo that."""
    mode: Literal["apply", "reset"] = "apply"
    min_overlap_m: float = Field(100.0, gt=0)
    across_tolerance_m: Optional[float] = Field(None, gt=0)


class SurveyDesignRequest(BaseModel):
    """Line spacing and detectability for a planned survey - see
    magcore/survey_design.py. Not tied to a project: this is used before
    there is any data."""
    target_depth_m: float = Field(..., ge=0)             # shallowest source of interest, below ground
    flight_height_m: float = Field(..., gt=0)            # sensor above ground
    product: Literal["field", "first_derivative", "second_derivative"] = "first_derivative"
    alias_tolerance: float = Field(0.05, gt=0, lt=1)
    speed_mps: float = Field(5.0, gt=0)
    sample_rate_hz: float = Field(10.0, gt=0)
    noise_nt: float = Field(0.5, gt=0)
    target_radius_m: Optional[float] = Field(None, gt=0)
    susceptibility_si: Optional[float] = Field(None, gt=0)
    field_nt: float = Field(50000.0, gt=0)
    min_snr: float = Field(3.0, gt=0)


class FlightPlanRequest(BaseModel):
    """Survey lines, tie lines and a repeated line over a polygon."""
    polygon: list[list[float]] = Field(..., min_length=3, max_length=2000)     # [[lat, lon], ...]
    line_spacing_m: float = Field(..., gt=0)
    azimuth_deg: Optional[float] = None                  # clockwise from north; None = along the longer side
    tie_spacing_m: Optional[float] = Field(None, gt=0)   # None = 10 x the line spacing (at least three tie lines)
    lead_in_m: float = Field(30.0, ge=0)
    speed_mps: float = Field(5.0, gt=0)
    endurance_min: float = Field(25.0, gt=0)
    turn_time_s: float = Field(20.0, ge=0)
    repeat_line: bool = True


class BlockShiftRequest(BaseModel):
    """Measure what one block of files reads above another over their
    shared ground - see magcore/block_leveling.py. Files are named by
    their upload order (source_file_index)."""
    reference_files: list[int] = Field(default_factory=list, max_length=2000)
    target_files: list[int] = Field(default_factory=list, max_length=2000)
    # "auto" = a plane only when its gradient is significant, else a constant
    model: Literal["auto", "constant", "plane"] = "auto"
    # Mesh the two blocks are compared on. None = the survey's line spacing.
    cell_size_m: Optional[float] = Field(None, gt=0)


class BlockShiftApplyRequest(BlockShiftRequest):
    """Level the target block (mode "apply": from the overlap; "manual":
    by a known constant, e.g. a sensor offset from a ground comparison),
    or remove its shift ("reset"; no target files = remove all)."""
    mode: Literal["apply", "manual", "reset"] = "apply"
    # target minus reference, nT: what is subtracted from the target block
    manual_constant_nt: Optional[float] = None


class HeightNormalizationApplyRequest(BaseModel):
    """Restate every reading at one altitude with equivalent layers fitted
    at the readings' true 3D positions, or undo that - see
    processing/height_normalization.py."""
    mode: Literal["apply", "reset"] = "apply"
    # Reference altitude, ellipsoidal metres. None = the median altitude of
    # the readings in use.
    z_ref_m: Optional[float] = None
    # Cell the readings are block-averaged to before the fit.
    cell_size_m: float = Field(10.0, gt=0)
    # Conjugate-gradient iterations per layer. 30 reaches the noise floor
    # on the synthetic; more buys under 1%.
    max_iter: int = Field(30, ge=1, le=500)


class GeologyStatsRequest(BaseModel):
    """Join the readings to the national geology map and summarise the
    field per rock unit - see processing/geology_stats.py."""
    scale: Literal["50k", "250k", "1m"] = "50k"
    value: ValueField = "anomaly"
    # Cell size of the grid the analytic signal is sampled from. None
    # skips the signal column.
    cell_size_m: Optional[float] = Field(10.0, gt=0)
    use_cache: bool = True


class MultiscaleEdgeRequest(BaseModel):
    # Multi-scale edge detection ("worming") - see
    # processing/multiscale_edges.py. Traces THDR ridges at a series of
    # upward-continued heights, a quick structural-mapping complement to
    # Euler deconvolution recommended by the UAV magnetics guidelines.
    value: ValueField = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    heights_m: list[float] = Field(default_factory=lambda: [0.0, 25.0, 50.0, 100.0, 200.0])
    percentile: float = Field(80.0, gt=0, lt=100)


class PowerSpectrumRequest(BaseModel):
    line_id: int
    value: Literal["mag_raw", "mag_filtered"] = "mag_raw"


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[ChatMessage] = []


class InversionVolumeRequest(BaseModel):
    threshold: Optional[float] = None
    threshold_max: Optional[float] = None


class OverlaySampleRequest(BaseModel):
    lat: float
    lon: float


class QcCertificateRequest(BaseModel):
    """Acceptance thresholds for the QC pass/fail certificate (see
    processing/qc_certificate.py) - defaults are reasonable starting
    points, not a formal published standard, since acceptable noise/
    repeatability/gap levels genuinely vary by survey purpose and
    equipment; adjust to match the actual delivery spec."""
    noise_threshold_multiplier: float = Field(2.0, gt=0)
    max_repeatability_1sigma_nt: float = Field(5.0, gt=0)
    max_sampling_gap_pct: float = Field(5.0, gt=0)
    max_excluded_pct: float = Field(30.0, gt=0)


class LineamentRequest(BaseModel):
    """See processing/lineaments.py. `source` selects which derivative of
    the grid ridge-maxima are traced on - THD/analytic-signal/tilt/1VD are
    the standard lineament-extraction inputs (a plain TMI/anomaly grid has
    no sharp ridge over a contact the way its derivatives do)."""
    value: str = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    source: Literal["thd", "as", "tilt", "1vd"] = "thd"
    percentile_threshold: float = Field(90.0, gt=0, le=100)
    min_segment_points: int = Field(4, ge=2)
    min_length_m: float = Field(0.0, ge=0)
    rose_bin_width_deg: float = Field(10.0, gt=0, le=90)
    max_gap_cells: float = Field(2.5, gt=0)


class TiltDepthRequest(BaseModel):
    """See processing/depth_estimation.py:tilt_depth_estimates (Salem et
    al. 2007)."""
    value: str = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    min_depth_m: float = Field(1.0, gt=0)
    max_depth_m: float = Field(500.0, gt=0)


class AnalyticSignalDepthRequest(BaseModel):
    """See processing/depth_estimation.py:analytic_signal_depth_estimates
    (Nabighian 1972 / Roest et al. 1992 half-width method)."""
    value: str = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    percentile_threshold: float = Field(90.0, gt=0, le=100)
    search_radius_cells: int = Field(15, gt=0)


class SpectralDepthRequest(BaseModel):
    """See processing/depth_estimation.py:spectral_depth_diagnostic
    (Spector & Grant 1970)."""
    value: str = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None


class ContactDetectionRequest(BaseModel):
    """Magnetic contact detection - see processing/contacts.py. Reuses
    multiscale_edges.py's per-height THDR ridge points but keeps only
    those that persist across several heights, then vectorizes them into
    contact segments (distinct from LineamentRequest's single-height
    structural-trend extraction)."""
    value: ValueField = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    heights_m: list[float] = Field(default_factory=lambda: [0.0, 20.0, 40.0, 60.0, 80.0])
    percentile_threshold: float = Field(80.0, gt=0, lt=100)
    min_persistence: float = Field(0.5, gt=0, le=1.0)
    min_segment_points: int = Field(4, ge=2)
    min_length_m: float = Field(0.0, ge=0)
    max_gap_cells: float = Field(3.0, gt=0)


class ProspectivityRequest(BaseModel):
    """Rule-based mineral prospectivity ("target score") mapping - see
    processing/prospectivity.py. Weights a set of normalized magnetic-
    derivative/structural layers into one 0-1 score grid and reports
    ranked, auto-explained local-maximum targets. purpose selects a
    preset weighting ("magnetite_fe" | "skarn" | "ni_cu_pge"); pass
    purpose="custom" with weights to set your own."""
    value: str = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = DEFAULT_GRID_METHOD
    max_distance_m: Optional[float] = None
    purpose: Literal["magnetite_fe", "skarn", "ni_cu_pge", "custom"] = "magnetite_fe"
    weights: Optional[dict[str, float]] = None
    decay_length_m: float = Field(200.0, gt=0)
    score_threshold: float = Field(0.6, ge=0, le=1)
    max_targets: int = Field(20, ge=1, le=200)
    min_target_separation_m: Optional[float] = None
    colormap: str = "viridis"


class TransformConfidenceRequest(TransformRequest):
    """The confidence layer of a derived grid: the same request as the
    transform itself, plus how to colour it - see magcore/uncertainty.py."""
    colormap: str = "RdYlGn"


class GridConfidenceRequest(BaseModel):
    """Requests a companion "how much should I trust this cell" layer for
    an already-gridded result - see processing/gridding.py::grid_confidence
    and store.py::get_grid_confidence_overlay."""
    value: str = "anomaly"
    cell_size_m: float = Field(10.0, gt=0)
    method: GridMethod = "nearest"
    max_distance_m: Optional[float] = None
    colormap: str = "RdYlGn"
