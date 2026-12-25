import { useMemo } from "react";
import { finiteRange, gapThreshold, seriesPath, thinMinMax } from "../lib/seriesPath";

// Plain-SVG time-vs-value chart for the base (diurnal) station log: raw as
// recorded vs. QC-corrected (installation/pickup transient trimmed,
// interior spikes despiked - see backend processing/base_qc.py). Lets the
// user visually confirm the trim/despike behaved sensibly before it's used
// for diurnal correction. Mirrors LineProfileView's floating-panel layout.
//
// A record can be several hundred thousand samples (1 Hz over days). The
// trace is thinned to the lowest and highest value per pixel column -
// identical on screen, spikes kept - and built once per record, not on
// every render; a gap between survey days breaks the line instead of
// being bridged (lib/seriesPath.js).
const WIDTH = 900;
const HEIGHT = 340;
const PADDING = { left: 70, right: 20, top: 16, bottom: 36 };
const PLOT_W = WIDTH - PADDING.left - PADDING.right;
const PLOT_H = HEIGHT - PADDING.top - PADDING.bottom;

function chartOf(data) {
  const { raw_timestamp, raw_mag, corrected_timestamp, corrected_mag } = data;
  const hasCorrected = Array.isArray(corrected_timestamp) && corrected_timestamp.length > 0;
  const t0 = new Date(raw_timestamp[0]).getTime();
  const seconds = (stamps) => stamps.map((t) => (new Date(t).getTime() - t0) / 1000);
  const rawSeconds = seconds(raw_timestamp);
  const correctedSeconds = hasCorrected ? seconds(corrected_timestamp) : [];

  const xMax = Math.max(rawSeconds.length ? rawSeconds[rawSeconds.length - 1] : 0, 1);
  const [yMinRaw, yMaxRaw] = finiteRange(raw_mag, hasCorrected ? corrected_mag : null);
  const yPad = (yMaxRaw - yMinRaw) * 0.08 || 1;
  const y0 = yMinRaw - yPad;
  const y1 = yMaxRaw + yPad;
  const xScale = (s) => PADDING.left + (s / xMax) * PLOT_W;
  const yScale = (v) => PADDING.top + (1 - (v - y0) / (y1 - y0)) * PLOT_H;

  // a break only where the record itself has one: not between two points
  // the thinning left a bucket apart
  const trace = (xs, ys) => {
    const thin = thinMinMax(xs, ys, PLOT_W);
    const breakAbove = Math.max(gapThreshold(xs), (2.5 * xMax) / PLOT_W);
    return seriesPath(thin.xs, thin.ys, xScale, yScale, breakAbove);
  };
  return {
    hasCorrected, xMax, y0, y1, yMinRaw, yMaxRaw, yScale,
    rawPathD: trace(rawSeconds, raw_mag),
    correctedPathD: hasCorrected ? trace(correctedSeconds, corrected_mag) : "",
  };
}

export default function BaseStationView({ data, onClose }) {
  const chart = useMemo(() => (data ? chartOf(data) : null), [data]);
  if (!data) return null;
  const { raw_mag, corrected_mag, qc_info } = data;
  const { hasCorrected, xMax, y0, y1, yMinRaw, yMaxRaw, yScale, rawPathD, correctedPathD } = chart;
  const width = WIDTH;
  const height = HEIGHT;
  const padding = PADDING;

  const fmtSeconds = (s) => {
    if (s < 120) return `${s.toFixed(0)}s`;
    if (s < 2 * 3600) return `${(s / 60).toFixed(1)}min`;
    if (s < 48 * 3600) return `${(s / 3600).toFixed(1)}h`;
    return `${(s / 86400).toFixed(1)}일`;
  };

  return (
    <div
      style={{
        position: "absolute",
        top: 16,
        right: 16,
        bottom: 16,
        left: 16,
        background: "white",
        border: "1px solid #ddd0b2",
        borderRadius: 8,
        boxShadow: "0 4px 20px rgba(0,0,0,0.25)",
        zIndex: 1000,
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "8px 12px", borderBottom: "1px solid #e6dac0" }}>
        <div style={{ fontSize: 13, fontWeight: 600 }}>베이스(일변화) 자료 - 원본 vs 보정</div>
        <button onClick={onClose} style={{ border: "none", background: "none", cursor: "pointer", fontSize: 14 }}>
          ✕ 닫기
        </button>
      </div>
      <div style={{ flex: 1, padding: 16, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", overflow: "auto" }}>
        <div style={{ width: "100%", maxWidth: width, display: "flex", alignItems: "center", gap: 16, marginBottom: 6, fontSize: 12 }}>
          <span style={{ color: "#f59e0b" }}>━━ 원본 (설치/회수 노이즈 포함)</span>
          {hasCorrected && <span style={{ color: "#a9631f" }}>━━ 보정 후 (트림 + 스파이크 제거)</span>}
        </div>
        <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", height: "auto", maxHeight: "65vh", background: "white" }}>
          <line x1={padding.left} y1={padding.top} x2={padding.left} y2={height - padding.bottom} stroke="#ab9a78" strokeWidth="1" />
          <line x1={padding.left} y1={height - padding.bottom} x2={width - padding.right} y2={height - padding.bottom} stroke="#ab9a78" strokeWidth="1" />
          <text x={padding.left - 6} y={yScale(y1) + 4} fontSize="11" textAnchor="end" fill="#8a7a5c">
            {y1.toFixed(1)}
          </text>
          <text x={padding.left - 6} y={yScale(y0) + 4} fontSize="11" textAnchor="end" fill="#8a7a5c">
            {y0.toFixed(1)}
          </text>
          <text x={padding.left} y={height - padding.bottom + 18} fontSize="11" fill="#8a7a5c">
            0s
          </text>
          <text x={width - padding.right} y={height - padding.bottom + 18} fontSize="11" textAnchor="end" fill="#8a7a5c">
            {fmtSeconds(xMax)}
          </text>
          <path d={rawPathD} fill="none" stroke="#f59e0b" strokeWidth="1" opacity={0.85} />
          {hasCorrected && <path d={correctedPathD} fill="none" stroke="#a9631f" strokeWidth="1.5" />}
        </svg>
        <div style={{ fontSize: 12, color: "#8a7a5c", marginTop: 8, display: "flex", gap: 20, flexWrap: "wrap" }}>
          <span>
            원본 nT: {yMinRaw.toFixed(1)} ~ {yMaxRaw.toFixed(1)} ({raw_mag.length.toLocaleString()}포인트)
          </span>
          {hasCorrected && <span>보정 후: {corrected_mag.length}포인트</span>}
        </div>
        {qc_info && (
          <div style={{ marginTop: 10, fontSize: 12, color: "#4a3d28", background: "#faf6ec", border: "1px solid #e6dac0", borderRadius: 6, padding: "8px 12px" }}>
            설치구간 트림: <b>{qc_info.n_trimmed_start}</b>건 · 회수구간 트림: <b>{qc_info.n_trimmed_end}</b>건 · 중간 스파이크 제거: <b>{qc_info.n_spikes_removed}</b>건
          </div>
        )}
        {!hasCorrected && (
          <div style={{ marginTop: 10, fontSize: 12, color: "#b45309" }}>
            ⚠ 아직 자료 처리를 실행하지 않아 보정된 자료가 없습니다. "자료 처리 실행" 후 다시 확인하세요.
          </div>
        )}
      </div>
    </div>
  );
}
