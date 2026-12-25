// What a result on the map is called and measured in: one table for the
// legend, the contour labels, the point-value pins, the export buttons
// and the confidence layer, so they cannot disagree. The keys are the
// base value fields ("anomaly", "tmi"), the derived-grid names the
// backend takes (models.TransformName) and "inversion_slice". No React
// here; tested in resultLabels.test.js.
//
// Most results are still nT, but the derivatives are not (nT/m, nT/m²),
// tilt and theta are angles, and an inversion slice is susceptibility.
// `digits` fixes the decimals where the range of the values does not say
// enough (susceptibility: 0.001-0.05 SI must not print as 0.0).

export const RESULT_INFO = {
  anomaly: { name: "자력 이상", unit: "nT" },
  tmi: { name: "TMI", unit: "nT" },
  inversion_slice: { name: "자화율", unit: "SI", digits: 4 },
  rtp: { name: "RTP", unit: "nT" },
  rte: { name: "RTE", unit: "nT" },
  "1vd": { name: "1VD", unit: "nT/m" },
  "2vd": { name: "2VD", unit: "nT/m²" },
  as: { name: "AS", unit: "nT/m" },
  thdr: { name: "THDR", unit: "nT/m" },
  tilt: { name: "틸트각", unit: "°" },
  theta: { name: "세타맵", unit: "°" },
  dx: { name: "dX", unit: "nT/m" },
  dy: { name: "dY", unit: "nT/m" },
  dxx: { name: "dXX", unit: "nT/m²" },
  dyy: { name: "dYY", unit: "nT/m²" },
  dxy: { name: "dXY", unit: "nT/m²" },
  dxz: { name: "dXZ", unit: "nT/m²" },
  dyz: { name: "dYZ", unit: "nT/m²" },
  upward_continuation: { name: "상향연속", unit: "nT" },
  detrend: { name: "추세면제거", unit: "nT" },
  microlevel: { name: "마이크로레벨링", unit: "nT" },
};

// Name and unit of a result. An unknown key gets a neutral name and no
// unit rather than the key itself or a guessed "nT".
export function resultInfo(kind) {
  return RESULT_INFO[kind] || { name: "결과", unit: "" };
}

// The name for a button or a sentence ("현재 결과(…)를 저장"): "그리드"
// for the plain grid, "역산 단면" for an inversion slice.
export function resultName(kind) {
  if (kind === "none" || kind == null) return "그리드";
  if (kind === "inversion_slice") return "역산 단면";
  return resultInfo(kind).name;
}

// What the map shows now. With a grid image up it is the derived grid that
// was asked for (or the base value for the plain grid); with no image the
// map shows the survey points, whatever derived grid was shown last.
export function shownResultKind({ overlay, activeTransform, valueField }) {
  if (overlay && activeTransform && activeTransform !== "none") return activeTransform;
  return valueField;
}

// Whether the survey points drawn over the grid image can be coloured on
// the image's own scale. Only when the image is the points' own quantity:
// over AS, a tilt angle or a susceptibility slice the points still carry
// nT of anomaly, and over a grid with its background removed they sit a
// level or a trend away from it - on that scale they would saturate or
// mean nothing. They are then drawn in one colour, as positions.
export function pointsShareOverlayScale(kind, overlay) {
  if (!overlay) return true;
  if (kind !== "anomaly" && kind !== "tmi") return false;
  const removal = overlay.regional_removal?.method;
  return !removal || removal === "none";
}

// The legend's title, without the unit (the legend adds it).
export function legendTitle(kind, overlay) {
  if (kind === "inversion_slice") {
    const elevation = Number.isFinite(overlay?.elevation_m) ? overlay.elevation_m.toFixed(0) : "?";
    const layer = overlay?.layer_index ?? "?";
    const last = Number.isFinite(overlay?.n_layers) ? overlay.n_layers - 1 : "?";
    return `역산 자화율 — 고도 약 ${elevation} m (레이어 ${layer}/${last})`;
  }
  return resultInfo(kind).name;
}

// Decimals for the values of a result shown over [vmin, vmax]: enough to
// tell the ends of the range apart. 1 for a range of tens of nT or more
// (what the legend always printed), more as the range shrinks - a 2VD
// grid spans thousandths of nT/m². A kind with fixed `digits` uses those.
export function valueDigits(kind, vmin, vmax) {
  const fixed = RESULT_INFO[kind]?.digits;
  if (fixed != null) return fixed;
  const span = Math.abs(vmax - vmin);
  if (!Number.isFinite(span) || span <= 0) return 1;
  return Math.min(6, Math.max(1, Math.ceil(-Math.log10(span)) + 2));
}

// The statistics under the legend carry one decimal more than its ticks
// (as they always did: 0.1 nT ticks, 0.01 nT statistics).
export function statDigits(kind, vmin, vmax) {
  const fixed = RESULT_INFO[kind]?.digits;
  return fixed != null ? fixed : valueDigits(kind, vmin, vmax) + 1;
}

export function formatValue(value, digits) {
  return value == null || !Number.isFinite(value) ? "-" : value.toFixed(digits);
}
