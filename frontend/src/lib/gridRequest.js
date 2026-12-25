// The request a grid or derived grid is made with, built from the screen's
// settings in one place, and what differs between the request behind the
// image on the map and the settings as they stand now. No React here;
// tested in gridRequest.test.js.
//
// Why it matters: "현재 결과 저장", the confidence layer and a redraw after
// an edit all mean the result *on the map*. They used to rebuild the
// request from the input fields, so a cell size changed after the grid was
// made went into the saved file while the map still showed the old grid.

// the settings that decide the values of the grid
const DATA_LABELS = {
  value: "표시 값",
  cell_size_m: "셀 크기",
  method: "보간 방법",
  max_distance_m: "보간 반경",
  along_line_smooth: "측선방향 평활",
  along_line_smooth_wavelength_m: "측선방향 평활 파장",
  regional_removal: "광역 배경 제거",
  derive_from_rtp: "RTP 기준 파생",
  continuation_height_m: "상향연속 높이",
  trend_order: "추세면 차수",
  derivative_presmooth: "측선직각 평활",
  derivative_presmooth_factor: "측선직각 평활 배수",
  boundary_continuation: "탐사 바깥 연속",
  equivalent_source_factor: "등가 소스층",
  boundary_margin_mode: "경계 여백",
  boundary_margin_m: "경계 여백 폭",
};
const MICROLEVEL_LABEL = "마이크로레벨링 설정";

// the settings that decide only how the image is drawn
const STYLE_KEYS = [
  "cmap", "vmin", "vmax", "hillshade", "hillshade_azimuth_deg", "hillshade_altitude_deg",
  "hillshade_exaggeration", "show_contours", "contour_interval_nt", "contour_n_levels", "stretch",
];
const STYLE_LABEL = "색 · 음영 · 등고선";

function styleParams(s) {
  return {
    cmap: s.cmapName,
    vmin: s.manualRange?.enabled ? s.manualRange.vmin : null,
    vmax: s.manualRange?.enabled ? s.manualRange.vmax : null,
    hillshade: s.hillshade,
    hillshade_azimuth_deg: s.hillshadeAzimuth,
    hillshade_altitude_deg: s.hillshadeAltitude,
    hillshade_exaggeration: s.hillshadeExaggeration,
    show_contours: s.showContours,
    contour_interval_nt: s.contourInterval,
    contour_n_levels: s.contourNLevels,
    stretch: s.stretch,
  };
}

function baseParams(s) {
  return {
    value: s.valueField,
    cell_size_m: s.gridCellSize,
    method: s.gridMethod,
    max_distance_m: s.gridMaxDistance,
    along_line_smooth: s.alongLineSmooth,
    along_line_smooth_wavelength_m: s.alongLineSmoothWavelength,
  };
}

// The request for the plain grid ("none") or a derived grid, without the
// `transform` name. The plain grid takes only the part of the derived-grid
// settings that changes the base grid itself.
export function overlayRequestParams(transform, s) {
  const extra = s.transformExtraParams || {};
  if (!transform || transform === "none") {
    return {
      ...baseParams(s),
      ...styleParams(s),
      regional_removal: extra.regional_removal,
      microlevel_pre_apply: extra.microlevel_pre_apply,
      microlevel_strength: extra.microlevel_strength,
      microlevel_angle_tolerance_deg: extra.microlevel_angle_tolerance_deg,
      microlevel_wavelength_factor: extra.microlevel_wavelength_factor,
      microlevel_mode: extra.microlevel_mode,
      microlevel_cutoff_factor: extra.microlevel_cutoff_factor,
    };
  }
  return { ...baseParams(s), ...styleParams(s), ...extra };
}

const same = (a, b) => (a ?? null) === (b ?? null);
const ONLY_FOR = { continuation_height_m: "upward_continuation", trend_order: "detrend" };

// Names of the settings that differ between the request behind the image
// on the map (`shown`) and the request the same result would be made with
// now (`current`), `transform` being the result shown. Empty when a redraw
// would give the same thing.
export function changedSettings(shown, current, transform = "none") {
  if (!shown || !current) return [];
  const labels = [];
  const add = (label) => {
    if (!labels.includes(label)) labels.push(label);
  };
  for (const key of Object.keys(shown)) {
    if (same(shown[key], current[key])) continue;
    // a setting only one derived grid reads does not change the others
    if (ONLY_FOR[key] && ONLY_FOR[key] !== transform) continue;
    if (STYLE_KEYS.includes(key)) add(STYLE_LABEL);
    else if (key.startsWith("microlevel_")) add(MICROLEVEL_LABEL);
    else add(DATA_LABELS[key] || key);
  }
  return labels;
}

// File name stem of an export: what the grid is and its cell size.
export function exportStem(transform, params) {
  const what = !transform || transform === "none" ? params.value : transform;
  return `${what}_${params.cell_size_m}m`;
}
