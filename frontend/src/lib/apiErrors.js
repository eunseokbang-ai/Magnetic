// What the server's error answer says, as one line for the screen. No
// React here; tested in apiErrors.test.js.
//
// A validation failure (HTTP 422) comes as a list of {loc, msg, type}.
// Only `msg` used to be shown - "Input should be greater than 0" - which
// does not say which of twenty fields to fix. The field is named now, by
// the label it has on screen where one is known, and the commonest
// messages are put in Korean.

const FIELD_LABELS = {
  cell_size_m: "셀 크기(m)",
  max_distance_m: "보간 반경(m)",
  along_line_smooth_wavelength_m: "측선방향 평활 파장(m)",
  contour_interval_nt: "등고선 간격",
  contour_n_levels: "등고선 개수",
  vmin: "표시 범위 최소",
  vmax: "표시 범위 최대",
  hillshade_azimuth_deg: "음영 방위각(°)",
  hillshade_altitude_deg: "음영 고도각(°)",
  hillshade_exaggeration: "음영 과장",
  continuation_height_m: "상향연속 고도(m)",
  trend_order: "추세면 차수",
  microlevel_strength: "마이크로레벨링 강도",
  microlevel_angle_tolerance_deg: "마이크로레벨링 각도 허용(°)",
  microlevel_wavelength_factor: "마이크로레벨링 파장 대역폭 배수",
  microlevel_cutoff_factor: "마이크로레벨링 차단 파장 배수",
  derivative_presmooth_factor: "측선직각 평활 배수",
  equivalent_source_factor: "등가 소스층 깊이 배수",
  boundary_margin_m: "경계 여백 폭(m)",
  buffer_m: "경계 버퍼(m)",
  cutoff_hz: "차단 주파수(Hz)",
  filter_order: "필터 차수",
  window_s: "창 길이(초)",
  min_line_length_m: "최소 측선 길이(m)",
  heading_tolerance_deg: "방위 허용 범위(°)",
  line_spacing_m: "측선 간격(m)",
  structural_index: "구조 지수",
  window_size_m: "창 크기(m)",
  n_candidates: "후보 개수",
  max_radius_m: "최대 반경(m)",
  depth_extent_m: "역산 깊이 범위(m)",
  n_layers: "레이어 수",
  obs_cell_size_m: "역산 관측 셀 크기(m)",
  regularization_strength: "정규화 세기",
  dem_geoid_offset_m: "DEM 지오이드 보정(m)",
  susceptibility_si: "자화율(SI)",
  layer_index: "레이어 번호",
  polygon: "다각형",
  amplitude_threshold_nt: "진폭 임계값(nT)",
  time_offset_s: "시간 오프셋(초)",
  gps_lag_s: "GPS 지연(초)",
  epsg: "좌표계(EPSG)",
  export_epsg: "내보낼 좌표계(EPSG)",
};

// the request part of a location ("body", "query", "path") is not a field
const LOCATION_ROOTS = new Set(["body", "query", "path"]);

function fieldLabel(loc) {
  if (!Array.isArray(loc)) return null;
  const parts = loc.filter((p) => !LOCATION_ROOTS.has(p));
  // the innermost named field: skips list indexes such as polygon[3]
  const name = [...parts].reverse().find((p) => typeof p === "string");
  if (!name) return null;
  return FIELD_LABELS[name] || name;
}

function koreanMessage(d) {
  const limit = d.ctx && (d.ctx.gt ?? d.ctx.ge ?? d.ctx.lt ?? d.ctx.le);
  switch (d.type) {
    case "greater_than":
      return `${limit}보다 커야 합니다`;
    case "greater_than_equal":
      return `${limit} 이상이어야 합니다`;
    case "less_than":
      return `${limit}보다 작아야 합니다`;
    case "less_than_equal":
      return `${limit} 이하여야 합니다`;
    case "missing":
      return "값이 필요합니다";
    case "float_parsing":
    case "float_type":
    case "int_parsing":
    case "int_type":
    case "int_from_float":
      return "숫자여야 합니다";
    case "literal_error":
    case "enum":
      return d.ctx?.expected ? `다음 중 하나여야 합니다: ${d.ctx.expected}` : "허용되지 않는 값입니다";
    case "too_short":
      return d.ctx?.min_length != null ? `${d.ctx.min_length}개 이상이어야 합니다` : "너무 짧습니다";
    case "too_long":
      return d.ctx?.max_length != null ? `${d.ctx.max_length}개 이하여야 합니다` : "너무 깁니다";
    default:
      return d.msg || JSON.stringify(d);
  }
}

// One validation entry as a sentence: "셀 크기(m): 0보다 커야 합니다".
export function validationText(d) {
  if (!d || typeof d !== "object") return String(d);
  const label = fieldLabel(d.loc);
  const message = koreanMessage(d);
  return label ? `${label}: ${message}` : message;
}

// The text of an error answer's body, or `fallback` (the HTTP status
// text) when the body says nothing.
export function errorDetailText(data, fallback) {
  if (!data || typeof data !== "object") return fallback;
  const { detail } = data;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return `입력값을 확인하세요 — ${detail.map(validationText).join("; ")}`;
  if (detail) return JSON.stringify(detail);
  return JSON.stringify(data);
}
