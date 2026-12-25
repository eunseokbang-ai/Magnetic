const sectionStyle = { border: "1px solid #e6dac0", borderRadius: 8, marginBottom: 10, background: "white" };
const bodyStyle = { padding: "10px 12px", display: "flex", flexDirection: "column", gap: 8, fontSize: 12 };
const inputStyle = { width: "100%", padding: "4px 6px", fontSize: 12, borderRadius: 4, border: "1px solid #ddd0b2" };
const buttonStyle = {
  padding: "7px 10px",
  fontSize: 12,
  fontWeight: 600,
  borderRadius: 6,
  border: "1px solid #a9631f",
  background: "#a9631f",
  color: "white",
  cursor: "pointer",
};

function Field({ label, children }) {
  return (
    <label style={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <span style={{ color: "#6b5c42" }}>{label}</span>
      {children}
    </label>
  );
}

const DEPTH_REFERENCE_LABELS = {
  flat_datum: "비행고도 평면 기준 (지형 미고려)",
  flight_altitude: "각 탐색창의 평균 비행고도 기준",
  ground_surface: "지표면 기준 (등고비행 AGL 반영)",
};

export default function EulerPanel({
  ready,
  structuralIndex,
  setStructuralIndex,
  windowSize,
  setWindowSize,
  maxUncertaintyPct,
  setMaxUncertaintyPct,
  flightAglM,
  setFlightAglM,
  onRun,
  running,
  result,
  error,
  showSolutions,
  setShowSolutions,
}) {
  return (
    <div style={sectionStyle}>
      <div style={bodyStyle}>
        <div style={{ color: "#8a7a5c" }}>
          그리드된 이상값의 수평/수직 미분을 이용해 이상체의 위치와 깊이를 자동으로 추정합니다 (Euler's homogeneity equation). 3차원
          역산보다 훨씬 빠르지만 개략적인 결과입니다.
        </div>
        <Field label="구조지수 (Structural Index)">
          <select style={inputStyle} value={structuralIndex} onChange={(e) => setStructuralIndex(parseFloat(e.target.value))}>
            <option value={0}>0 - 접촉면/단층 경계 (Contact/Fault)</option>
            <option value={1}>1 - 얇은 암맥/실 경계 (Dyke/Sill edge)</option>
            <option value={2}>2 - 파이프형 (수직 원통, Pipe)</option>
            <option value={3}>3 - 구형/점자기쌍극자 (Sphere)</option>
          </select>
        </Field>
        <Field label="탐색창 크기 (m)">
          <input type="number" style={inputStyle} value={windowSize} onChange={(e) => setWindowSize(parseFloat(e.target.value))} />
        </Field>
        <Field label="깊이 불확실도 허용 한계 (%) — 낮을수록 더 신뢰도 높은 결과만 표시">
          <input
            type="number"
            style={inputStyle}
            value={maxUncertaintyPct}
            onChange={(e) => setMaxUncertaintyPct(parseFloat(e.target.value))}
          />
        </Field>
        <Field label="등고비행 고도(AGL, m) — 비워두면 미반영(비행고도 평면 기준)">
          <input
            type="number"
            style={inputStyle}
            placeholder="예: 50"
            value={flightAglM ?? ""}
            onChange={(e) => setFlightAglM(e.target.value === "" ? null : parseFloat(e.target.value))}
          />
        </Field>
        <div style={{ color: "#ab9a78", fontSize: 11 }}>
          지형고려(등고) 비행이었고 지표면 기준 일정 고도(AGL)를 유지했다면 그 값을 입력하세요 — 드론이 실제 기록한 GPS 고도를 각
          탐색창의 관측 높이로 반영해(지형이 평평하다고 가정하지 않음) 심도를 지표면 기준으로 다시 계산합니다. 지형 기복이 있는데도
          비워두면 실제로는 비행고도 아래 얼마인지가 아니라 하나의 평평한 가상 평면 아래 얼마인지로 계산되어, 등고비행 고도만큼
          심도가 과대평가될 수 있습니다.
        </div>
        <button style={buttonStyle} disabled={!ready || running} onClick={onRun}>
          {running ? "계산 중..." : "오일러 디컨볼루션 실행"}
        </button>
        {error && <div style={{ color: "#dc2626" }}>{error}</div>}
        {result?.altitude_warning && (
          <div style={{ padding: "6px 8px", color: "#b45309", background: "#fffbeb", border: "1px solid #fde68a", borderRadius: 6 }}>⚠ {result.altitude_warning}</div>
        )}
        {result && (
          <div style={{ color: "#4a3d28" }}>
            해 {result.n_solutions}개
            {result.n_outside_boundary > 0 && (
              <span style={{ color: "#6b5c42" }} title="격자는 탐사 구역을 감싸는 볼록 껍질까지 채워지고 거기서 끝납니다. 그 끝에 걸친 창에서 나온 해는 격자의 끝을 맞춘 것이지 땅속 이상원이 아니므로, 표시 경계 밖의 해는 결과에서 뺍니다.">
                {" "}(표시 경계 밖 {result.n_outside_boundary}개 제외 ⓘ)
              </span>
            )}
            {result.n_low_confidence > 0 && (
              <span style={{ color: "#b45309" }} title="격자 신뢰도를 오일러가 쓰는 미분과 창 크기로 전파한 값이 0.5 미만인 해입니다. 측선 사이 빈 곳처럼 보간된 구배에서 나온 해이므로 위치·심도를 덜 믿어야 합니다.">
                {" "}· 그중 {result.n_low_confidence}개는 보간에 기댄 해 (신뢰도 {result.low_confidence_threshold} 미만) ⓘ
              </span>
            )}
            {result.depth_reference && (
              <>
                <br />
                심도 기준: {DEPTH_REFERENCE_LABELS[result.depth_reference] || result.depth_reference}
              </>
            )}
            {result.depth_stats && (
              <>
                <br />
                깊이 범위: {result.depth_stats.min?.toFixed(1)} ~ {result.depth_stats.max?.toFixed(1)} m (평균{" "}
                {result.depth_stats.mean?.toFixed(1)} m)
              </>
            )}
            <label style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 6 }}>
              <input type="checkbox" checked={showSolutions} onChange={(e) => setShowSolutions(e.target.checked)} />
              <span>지도에 결과 표시</span>
            </label>
          </div>
        )}
      </div>
    </div>
  );
}
