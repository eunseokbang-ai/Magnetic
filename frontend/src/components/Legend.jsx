import { getColorFn, COLORMAP_OPTIONS } from "../colormap";
import { formatValue, resultInfo, statDigits, valueDigits } from "../lib/resultLabels";

const inputStyle = { width: "100%", padding: "4px 6px", fontSize: 12, borderRadius: 4, border: "1px solid #ddd0b2" };
const jumpButtonStyle = {
  marginLeft: 4,
  padding: "1px 4px",
  fontSize: 10,
  borderRadius: 4,
  border: "1px solid #dcb37a",
  background: "#faf0e2",
  color: "#8a4f18",
  cursor: "pointer",
};

function Gradient({ cmapName }) {
  const fn = getColorFn(cmapName);
  const stops = Array.from({ length: 20 }, (_, i) => fn(i / 19));
  return (
    <div
      style={{
        height: 14,
        borderRadius: 4,
        background: `linear-gradient(to right, ${stops.join(",")})`,
        border: "1px solid #ddd0b2",
      }}
    />
  );
}

const STRETCH_NOTES = {
  equalize: "히스토그램 균등화 스트레치 — 색 간격이 값에 비례하지 않습니다 (눈금 참조)",
  normal: "정규분포 스트레치 — 색 간격이 값에 비례하지 않습니다 (눈금 참조)",
};

// The legend sits at the top of the right panel, above every other panel,
// so it is kept short and - above all - of constant height: the point
// readout at its foot keeps its room while nothing is hovered, or every
// panel below would jump as the mouse crosses the survey points.
//
// `cmapName` is the colormap of the image on the map (the server says
// which it drew with), so the bar and the map cannot differ; picking
// another redraws the map. The manual range is typed first and put on the
// map with its own button - until then the bar keeps the range of the
// image that is up.
//
// `kind` is the result on the map (lib/resultLabels.js) and decides the
// decimals; `unit` is its unit. The hovered survey point is not that
// result: it carries the points' own value (`pointKind`: anomaly or TMI),
// named and measured as such even while a derived grid is shown.
export default function Legend({
  label,
  unit,
  kind,
  pointKind,
  showPointReadout,
  vmin,
  vmax,
  ticks,
  stretch,
  cmapName,
  onCmapChange,
  manualRange,
  onManualRangeChange,
  manualRangePending,
  onApplyManualRange,
  busy,
  stats,
  hoverPoint,
  extrema,
  onJumpToExtremum,
}) {
  const updateManual = (key, value) => onManualRangeChange({ ...manualRange, [key]: value });
  // Backend legend_ticks: the data value whose color sits at each of 5
  // equally spaced positions along the bar (0/25/50/75/100%). For the
  // equalize/normal stretches these are NOT linearly spaced values (the
  // midpoint is the data's median/mean, not (vmin+vmax)/2) - showing them
  // is what keeps the legend honest for a non-linear stretch, instead of
  // implying a linear mapping by labeling only the two ends.
  const tickValues = Array.isArray(ticks) && ticks.length >= 2 ? ticks : [vmin, vmax];
  const stretchNote = STRETCH_NOTES[stretch];
  const tickDigits = valueDigits(kind, vmin, vmax);
  const fmt = (v) => formatValue(v, statDigits(kind, vmin, vmax));
  const pointInfo = resultInfo(pointKind);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div>
        <div data-testid="legend-title" style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>
          {label} {unit ? `(${unit})` : ""}
        </div>
        <Gradient cmapName={cmapName} />
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10, color: "#8a7a5c", marginTop: 2, fontVariantNumeric: "tabular-nums" }}>
          {tickValues.map((t, i) => (
            <span
              key={i}
              style={{
                flex: 1,
                textAlign: i === 0 ? "left" : i === tickValues.length - 1 ? "right" : "center",
              }}
            >
              {formatValue(t, tickDigits)}
            </span>
          ))}
        </div>
        {stretchNote && (
          <div style={{ fontSize: 10.5, color: "#a9631f", marginTop: 4, lineHeight: 1.5 }}>{stretchNote}</div>
        )}
      </div>

      <div style={{ fontSize: 12 }}>
        <label style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 4 }}>
          <span style={{ color: "#6b5c42", whiteSpace: "nowrap" }}>컬러맵</span>
          <select data-testid="legend-cmap" style={inputStyle} value={cmapName} disabled={busy} onChange={(e) => onCmapChange(e.target.value)}>
            {COLORMAP_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>

        <label style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: manualRange.enabled ? 4 : 0 }}>
          <input type="checkbox" checked={manualRange.enabled} onChange={(e) => updateManual("enabled", e.target.checked)} />
          <span style={{ color: "#6b5c42" }}>표시 범위 수동 지정</span>
        </label>
        {manualRange.enabled && (
          <div style={{ display: "flex", gap: 6 }}>
            <input
              type="number"
              style={inputStyle}
              placeholder="최소"
              value={manualRange.vmin ?? ""}
              onChange={(e) => updateManual("vmin", e.target.value === "" ? null : parseFloat(e.target.value))}
            />
            <input
              type="number"
              style={inputStyle}
              placeholder="최대"
              value={manualRange.vmax ?? ""}
              onChange={(e) => updateManual("vmax", e.target.value === "" ? null : parseFloat(e.target.value))}
            />
          </div>
        )}
        {manualRangePending && onApplyManualRange && (
          <button
            data-testid="legend-apply-range"
            onClick={onApplyManualRange}
            disabled={busy || (manualRange.enabled && (manualRange.vmin == null || manualRange.vmax == null))}
            title="위에 적은 표시 범위로 지도를 다시 그립니다. 누르기 전까지 지도와 범례는 지금 그려진 범위 그대로입니다."
            style={{ marginTop: 4, width: "100%", padding: "4px 6px", fontSize: 11.5, borderRadius: 4, border: "1px solid #dcb37a", background: "#faf0e2", color: "#8a4f18", cursor: "pointer" }}
          >
            {busy ? "다시 그리는 중..." : manualRange.enabled ? "이 범위로 지도 다시 그리기" : "자동 범위로 지도 다시 그리기"}
          </button>
        )}
      </div>

      {stats && (
        <div style={{ fontSize: 12, color: "#4a3d28" }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", columnGap: 10, rowGap: 2, fontVariantNumeric: "tabular-nums" }}>
            <div style={statCellStyle}>
              <span style={statNameStyle}>Min</span>
              <span>
                {fmt(stats.min)}
                {extrema?.min && onJumpToExtremum && (
                  <button onClick={() => onJumpToExtremum("min")} title="지도에서 최솟값 위치로 이동" style={jumpButtonStyle}>
                    📍
                  </button>
                )}
              </span>
            </div>
            <div style={statCellStyle}>
              <span style={statNameStyle}>Max</span>
              <span>
                {fmt(stats.max)}
                {extrema?.max && onJumpToExtremum && (
                  <button onClick={() => onJumpToExtremum("max")} title="지도에서 최댓값 위치로 이동" style={jumpButtonStyle}>
                    📍
                  </button>
                )}
              </span>
            </div>
            <div style={statCellStyle}>
              <span style={statNameStyle}>Mean</span>
              <span>{fmt(stats.mean)}</span>
            </div>
            <div style={statCellStyle}>
              <span style={statNameStyle}>Std</span>
              <span>{fmt(stats.std)}</span>
            </div>
          </div>
        </div>
      )}

      {(showPointReadout || hoverPoint) && (
        // three lines, always: see the note above the component
        <div style={{ fontSize: 11, color: "#4a3d28", borderTop: "1px solid #e6dac0", paddingTop: 4, minHeight: 50, lineHeight: "15px" }}>
          {hoverPoint ? (
            <>
              <div style={pointLineStyle}>
                <b>
                  측점 {pointInfo.name}: {formatValue(hoverPoint.value, 2)} {pointInfo.unit}
                </b>
              </div>
              <div style={pointLineStyle}>
                위도 {hoverPoint.lat.toFixed(6)} · 경도 {hoverPoint.lon.toFixed(6)}
              </div>
              <div style={pointLineStyle} title={hoverPoint.timestamp}>
                {hoverPoint.line_id >= 0 ? `측선 ${hoverPoint.line_id}` : "제외됨"} · {hoverPoint.timestamp}
              </div>
            </>
          ) : (
            <div style={{ color: "#ab9a78" }}>지도의 측점에 마우스를 올리면 그 측점의 값이 여기에 나옵니다.</div>
          )}
        </div>
      )}
    </div>
  );
}

const statCellStyle = { display: "flex", justifyContent: "space-between", alignItems: "center", gap: 4 };
const statNameStyle = { color: "#8a7a5c" };
const pointLineStyle = { whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" };
