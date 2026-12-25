import { useRef, useState } from "react";
import { useApp } from "../../AppContext";
import IntermagnetPanel from "../IntermagnetPanel";
import { canPickFolderHandle } from "../../lib/folderAccess";
import { describeDays, observatoryCsvName, observatoryWarnings } from "../../lib/observatoryFolder";
import { Field, ProgressBar, bodyStyle, buttonStyle, inputStyle, sectionStyle, summaryStyle } from "./shared";

// Workflow step 2: the base station (diurnal) record - an uploaded log, an
// INTERMAGNET observatory, or none - and its QC options.
// One section of components/WorkflowSteps.jsx; it reads App's state with useApp().
export default function BaseStationSection() {
  const {
    baseSummary, baseTimeseriesLoading, baseUploadProgress, droneSummary, handleApplyIntermagnet,
    handleApplyNearestIntermagnet, handleCancelIntermagnetPreview, handleCancelNearestIntermagnetPreview,
    handleExportNearestIntermagnetCsv, handleFetchIntermagnet, handleFetchNearestIntermagnet,
    handleShowBaseTimeseries, handleShowNearestIntermagnetComparison, handleUploadBase, handleUploadIaga2002,
    handleFetchObservatoryFiles, handlePickObservatoryFolder, handleSaveObservatoryCsv, handleUploadObservatoryFolder,
    observatoryCsvNote, observatoryCsvSaving, observatoryFetching, observatoryFolderName,
    intermagnetApplying, intermagnetError, intermagnetLoading, intermagnetPreview,
    nearestIntermagnetApplying, nearestIntermagnetComparisonLoading, nearestIntermagnetCsvFilename,
    nearestIntermagnetError, nearestIntermagnetHasResult, nearestIntermagnetLoading,
    nearestIntermagnetPreview, processParams, processSummary, setNearestIntermagnetCsvFilename,
    setProcessParams,
  } = useApp();

  const [baseFileNames, setBaseFileNames] = useState([]);
  // null = the name made from the observatory code and the days
  const [observatoryCsvFilename, setObservatoryCsvFilename] = useState(null);
  const observatoryInputRef = useRef(null);
  const dp = processParams.diurnal_params;
  const updateDiurnal = (key, val) => setProcessParams((p) => ({ ...p, diurnal_params: { ...p.diurnal_params, [key]: val } }));
  // Every way a base record is put in place ends here (`ok` is what the
  // handler returned). "베이스 자료 없이 진행" wins over an uploaded base on
  // the server (store.py: assume_constant skips the diurnal correction even
  // with a base loaded), so left on it would quietly make the record just
  // applied do nothing: applying a base turns it off, and says so.
  const [noBaseOffNote, setNoBaseOffNote] = useState(null);
  const afterBaseApplied = (ok) => {
    if (ok !== true) return;
    if (dp.mode === "assume_constant") {
      updateDiurnal("mode", "base_station");
      setNoBaseOffNote("베이스 자료를 적용해 '베이스 자료 없이 진행'을 껐습니다 — 일변화 보정이 적용됩니다.");
    }
  };
  const afterObservatoryFolder = (ok) => {
    if (ok !== true) return;
    setBaseFileNames([]);
    setObservatoryCsvFilename(null);       // other days, another name
    afterBaseApplied(ok);
  };
  const observatorySource = baseSummary?.source?.type === "observatory_files" ? baseSummary.source : null;
  const flightDates = droneSummary?.flight_dates || [];

  return (
    <details id="wf-section-base" style={sectionStyle} open>
      <summary style={summaryStyle}>2. 베이스(일변화) 자료 업로드</summary>
      <div style={bodyStyle}>
        <label style={{ display: "flex", alignItems: "flex-start", gap: 6, background: "#faf6ec", border: "1px solid #e6dac0", borderRadius: 6, padding: "6px 8px" }}>
          <input
            type="checkbox"
            checked={dp.mode === "assume_constant"}
            onChange={(e) => {
              setNoBaseOffNote(null);
              updateDiurnal("mode", e.target.checked ? "assume_constant" : "base_station");
            }}
          />
          <span>베이스 자료 없이 진행 — 지구자기장이 일정하다고 가정 (일변화 보정 생략, 측정값을 그대로 사용)</span>
        </label>
        {noBaseOffNote && dp.mode !== "assume_constant" && (
          <div data-testid="no-base-off-note" style={{ color: "#166534" }}>ℹ {noBaseOffNote}</div>
        )}
        {dp.mode === "assume_constant" && baseSummary && (
          <div data-testid="no-base-with-base" style={{ color: "#b45309" }}>
            ⚠ 베이스 자료가 올라와 있지만 이 선택이 켜져 있어 처리에 쓰이지 않습니다. 쓰려면 체크를 끄세요.
          </div>
        )}
        {dp.mode === "assume_constant" && (
          <div style={{ color: "#b45309" }}>
            ⚠ 태양풍 등에 의한 시간에 따른 자기장 변화(일변화)가 보정되지 않습니다. 짧은 조사(하루 이내)라면 영향이 작지만,
            가능하면 아래 "INTERMAGNET 관측소 자료 사용"으로 인근 관측소 자료를 대신 활용하는 것을 권장합니다.
          </div>
        )}
        <input
          type="file"
          accept=".csv,.txt"
          multiple
          style={inputStyle}
          onChange={(e) => {
            const files = Array.from(e.target.files);
            if (files.length > 0) {
              setBaseFileNames(files.map((f) => f.name));
              handleUploadBase(files).then(afterBaseApplied);
            }
          }}
        />
        <div style={{ color: "#8a7a5c" }}>
          여러 베이스 로그 파일을 함께 선택하면 하나로 합쳐 처리합니다. 쉼표구분 CSV(오전/오후 시각) 형식과, 파일명에
          날짜(YYYYMMDD)가 포함된 "시 분 초 X Y Z F" 공백구분 1초간격 텍스트(예: cyg202607151s.txt) 형식을 모두
          자동으로 인식합니다.
        </div>
        {handleUploadObservatoryFolder && (
          <div data-testid="observatory-folder" style={{ background: "#f3f7ee", border: "1px solid #c9d8b6", borderRadius: 6, padding: "8px 10px" }}>
            <div style={{ fontWeight: 600, color: "#3d5320" }}>청양 베이스 자료 이용</div>
            <div style={{ color: "#5b6b45", margin: "2px 0 6px" }}>
              기상청 청양 지자기관측소에서 받은 파일(예: cyg20261103pmin.min)이 들어 있는 폴더를 통째로 선택하면, 그 안의
              여러 날짜 파일을 하나로 이어 베이스 자료로 바로 사용합니다. 현장 베이스가 없는 국내 탐사에서는 주변 관측소
              합성보다 이쪽이 안정적입니다.
            </div>
            <button
              type="button"
              style={buttonStyle}
              data-testid="observatory-folder-pick"
              onClick={async () => {
                // picked this way, the joined record can be saved back into the folder
                const ok = handlePickObservatoryFolder ? await handlePickObservatoryFolder() : "fallback";
                if (ok === "fallback") observatoryInputRef.current?.click();
                else afterObservatoryFolder(ok);
              }}
            >
              📁 청양 자료 폴더 선택
            </button>
            <input
              type="file"
              multiple
              // a folder, not files: Chrome/Edge hand back everything under it
              ref={(el) => {
                observatoryInputRef.current = el;
                if (el) {
                  el.setAttribute("webkitdirectory", "");
                  el.setAttribute("directory", "");
                }
              }}
              style={{ display: "none" }}
              data-testid="observatory-folder-input"
              onChange={async (e) => {
                const picked = e.target.files;
                const ok = await handleUploadObservatoryFolder(picked);
                e.target.value = "";     // the same folder can be picked again after adding a day
                afterObservatoryFolder(ok);
              }}
            />
            {canPickFolderHandle() && (
              <button
                type="button"
                onClick={() => observatoryInputRef.current?.click()}
                style={{ background: "none", border: "none", color: "#5b6b45", textDecoration: "underline", cursor: "pointer", fontSize: 11, marginLeft: 8, padding: 0 }}
                title="브라우저가 그 폴더를 열어 주지 않을 때(예: 다운로드 폴더 자체) 쓰는 방식입니다. 이렇게 고르면 CSV는 브라우저의 다운로드 폴더에 저장됩니다."
              >
                폴더가 열리지 않으면 다른 방식으로 선택
              </button>
            )}
            {handleFetchObservatoryFiles && (
              <div data-testid="observatory-fetch" style={{ marginTop: 8, paddingTop: 8, borderTop: "1px dashed #c9d8b6" }}>
                <div style={{ color: "#5b6b45", marginBottom: 4 }}>
                  받아 둔 파일이 없으면: 비행한 날짜의 청양 자료만 자료 서버(INTERMAGNET)에서 내려받아 같은 검사를 거쳐
                  바로 씁니다. 직접 받은 파일과 같은 기록입니다(인터넷 연결 필요).
                </div>
                <button
                  type="button"
                  style={{ ...buttonStyle, opacity: flightDates.length > 0 ? 1 : 0.5 }}
                  disabled={flightDates.length === 0 || observatoryFetching}
                  data-testid="observatory-fetch-button"
                  onClick={async () => afterObservatoryFolder(await handleFetchObservatoryFiles())}
                >
                  {observatoryFetching ? "내려받는 중..." : "🌐 비행 날짜의 청양 자료 내려받기"}
                </button>
                <span style={{ color: "#8a7a5c", fontSize: 11, marginLeft: 8 }}>
                  {flightDates.length > 0
                    ? `비행한 날 ${flightDates.length}일: ${describeDays(flightDates.map((date) => ({ date })))}`
                    : "드론 자료를 먼저 올리면 비행한 날짜를 알 수 있습니다."}
                </span>
              </div>
            )}
            {observatorySource && handleSaveObservatoryCsv && (
              <div data-testid="observatory-csv-save" style={{ marginTop: 8, paddingTop: 8, borderTop: "1px dashed #c9d8b6" }}>
                <div style={{ color: "#5b6b45", marginBottom: 4 }}>
                  합치고 검토·보정한 자료를 주변 관측소 자료와 같은 형식(timestamp, mag_nT · UTC)의 CSV 하나로 저장합니다.
                  다른 프로젝트에서 베이스 파일로 그대로 올려 쓸 수 있습니다.
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                  <input
                    type="text"
                    value={observatoryCsvFilename ?? observatoryCsvName(observatorySource)}
                    onChange={(e) => setObservatoryCsvFilename(e.target.value)}
                    placeholder="저장할 파일명"
                    style={{ ...inputStyle, width: 240 }}
                    data-testid="observatory-csv-filename"
                  />
                  <button
                    type="button"
                    style={buttonStyle}
                    disabled={observatoryCsvSaving}
                    data-testid="observatory-csv-button"
                    onClick={() => handleSaveObservatoryCsv(observatoryCsvFilename ?? "", observatorySource)}
                  >
                    {observatoryCsvSaving ? "저장 중..." : "💾 CSV로 파일 저장"}
                  </button>
                </div>
                <div style={{ color: "#8a7a5c", fontSize: 11, marginTop: 3 }}>
                  저장 위치: {observatoryFolderName ? `자료를 읽은 '${observatoryFolderName}' 폴더 (처음 저장할 때 브라우저가 쓰기 허용을 묻습니다)` : "브라우저의 다운로드 폴더"}
                </div>
                {observatoryCsvNote && (
                  <div
                    data-testid="observatory-csv-note"
                    style={{ color: observatoryCsvNote.level === "error" ? "#dc2626" : observatoryCsvNote.level === "ok" ? "#3d5320" : "#8a7a5c", marginTop: 3 }}
                  >
                    {observatoryCsvNote.level === "ok" ? "✓ " : observatoryCsvNote.level === "error" ? "⚠ " : ""}
                    {observatoryCsvNote.text}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
        <ProgressBar fraction={baseUploadProgress} />
        {baseFileNames.length > 0 && <div style={{ color: "#8a7a5c" }}>{baseFileNames.join(", ")}</div>}
        {baseSummary && (
          <div style={{ color: "#4a3d28" }}>
            포인트 수: {baseSummary.n_points}
            <br />
            시간범위: {baseSummary.time_range?.[0]} ~ {baseSummary.time_range?.[1]}
            <br />
            Mag 범위: {baseSummary.mag_range?.[0]?.toFixed(1)} ~ {baseSummary.mag_range?.[1]?.toFixed(1)} nT
            {baseSummary.n_duplicate_timestamps_removed > 0 && (
              <>
                <br />
                <span style={{ color: "#b45309" }}>품질검사로 제외됨: 중복 시각 {baseSummary.n_duplicate_timestamps_removed}개</span>
              </>
            )}
            {baseSummary.date_fallback_used && (
              <>
                <br />
                <span style={{ color: "#dc2626" }}>
                  ⚠ 파일명에서 날짜(YYYYMMDD)를 찾지 못해 오늘 날짜를 임시로 사용했습니다 - 실제 측정일과 다르면
                  드론 자료와 시간이 맞지 않아 일변화 보정이 실패합니다. 파일명에 날짜를 포함해 다시 올려주세요.
                </span>
              </>
            )}
            {baseSummary.source?.type === "observatory_files" && (
              <div data-testid="observatory-folder-summary">
                <span style={{ color: "#3d5320" }}>
                  출처: {baseSummary.source.station_name === "Cheongyang" ? "청양" : baseSummary.source.station_name}
                  {baseSummary.source.iaga_code ? ` (${baseSummary.source.iaga_code})` : ""} 관측소{" "}
                  {baseSummary.source.downloaded ? "자료(자료 서버에서 내려받음)" : "파일"}{" "}
                  {baseSummary.source.days?.length}일치 — {describeDays(baseSummary.source.days)}
                  {baseSummary.source.days?.[0]?.interval_seconds
                    ? ` · ${baseSummary.source.days[0].interval_seconds >= 60 ? `${baseSummary.source.days[0].interval_seconds / 60}분` : `${baseSummary.source.days[0].interval_seconds}초`} 간격`
                    : ""}
                  {baseSummary.source.distance_from_survey_km != null
                    ? ` · 탐사 지역에서 ${Math.round(baseSummary.source.distance_from_survey_km)} km`
                    : ""}
                  {baseSummary.source.days?.some((d) => d.data_type === "Provisional") ? " · 잠정(Provisional) 자료" : ""}
                </span>
                {baseSummary.flight_coverage?.length > 0 && baseSummary.flight_coverage.every((c) => c.covered_frac >= 0.99) && (
                  <>
                    <br />
                    <span style={{ color: "#3d5320" }}>✓ 비행한 {baseSummary.flight_coverage.length}일 모두 자료가 있습니다.</span>
                  </>
                )}
              </div>
            )}
            {observatoryWarnings(baseSummary).map((w, i) => (
              <div key={i} style={{ color: w.level === "error" ? "#dc2626" : w.level === "warn" ? "#b45309" : "#8a7a5c" }}>
                {w.level === "info" ? "" : "⚠ "}
                {w.text}
              </div>
            ))}
            {baseSummary.source?.type === "intermagnet" && (
              <>
                <br />
                <span style={{ color: "#a9631f" }}>
                  출처: INTERMAGNET 관측소 {baseSummary.source.station_name} ({baseSummary.source.iaga_code})
                </span>
              </>
            )}
            {baseSummary.source?.type === "intermagnet_nearest" && (
              <>
                <br />
                <span style={{ color: "#a9631f" }}>
                  출처: 주변 INTERMAGNET 관측소 {baseSummary.source.station_name} 자료의 거리가중평균(IDW) 추정값
                </span>
              </>
            )}
          </div>
        )}

        {handleUploadIaga2002 && (
          <details style={{ marginTop: 6 }}>
            <summary style={{ cursor: "pointer", color: "#4a3d28" }}>
              INTERMAGNET 관측소 자료 사용 (베이스 자료 대신 - 로컬 일변화는 반영 못하지만 태양풍에 의한 지역/전지구적 변화는 반영)
            </summary>
            <IntermagnetPanel
              onUploadIaga2002={handleUploadIaga2002}
              onFetchIntermagnet={handleFetchIntermagnet}
              onApplyIntermagnet={async () => afterBaseApplied(await handleApplyIntermagnet())}
              onCancelPreview={handleCancelIntermagnetPreview}
              preview={intermagnetPreview}
              loading={intermagnetLoading}
              applying={intermagnetApplying}
              error={intermagnetError}
              onFetchNearestIntermagnet={handleFetchNearestIntermagnet}
              onApplyNearestIntermagnet={async () => afterBaseApplied(await handleApplyNearestIntermagnet())}
              onCancelNearestPreview={handleCancelNearestIntermagnetPreview}
              onExportNearestCsv={handleExportNearestIntermagnetCsv}
              nearestCsvFilename={nearestIntermagnetCsvFilename}
              onNearestCsvFilenameChange={setNearestIntermagnetCsvFilename}
              onShowNearestComparison={handleShowNearestIntermagnetComparison}
              nearestPreview={nearestIntermagnetPreview}
              nearestLoading={nearestIntermagnetLoading}
              nearestApplying={nearestIntermagnetApplying}
              nearestError={nearestIntermagnetError}
              nearestHasResult={nearestIntermagnetHasResult}
              nearestComparisonLoading={nearestIntermagnetComparisonLoading}
              flightDates={droneSummary?.flight_dates}
            />
          </details>
        )}

        {handleShowBaseTimeseries && (
          <button
            type="button"
            onClick={handleShowBaseTimeseries}
            disabled={!baseSummary || baseTimeseriesLoading}
            style={{ ...buttonStyle, opacity: baseSummary ? 1 : 0.5 }}
          >
            {baseTimeseriesLoading ? "불러오는 중..." : "📈 베이스 원본/보정 자료 그래프 보기"}
          </button>
        )}
        <details style={{ marginTop: 6 }}>
          <summary style={{ cursor: "pointer", color: "#4a3d28" }}>베이스 자료 QC 옵션 (설치/회수 노이즈 트림 · 스파이크 제거)</summary>
          <div style={{ ...bodyStyle, paddingTop: 8 }}>
            <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                checked={processParams.base_qc_params.trim_enabled}
                onChange={(e) =>
                  setProcessParams((p) => ({ ...p, base_qc_params: { ...p.base_qc_params, trim_enabled: e.target.checked } }))
                }
              />
              <span>설치/회수 구간 트림 사용 (베이스 로거를 내려놓거나 집어들 때의 큰 노이즈 제거)</span>
            </label>
            {processParams.base_qc_params.trim_enabled && (
              <Field label="트림 민감도 (임계값 배수 - 낮을수록 더 많이 트림)">
                <input
                  type="number"
                  step="0.5"
                  style={inputStyle}
                  value={processParams.base_qc_params.trim_threshold_k}
                  onChange={(e) =>
                    setProcessParams((p) => ({
                      ...p,
                      base_qc_params: { ...p.base_qc_params, trim_threshold_k: parseFloat(e.target.value) || 6.0 },
                    }))
                  }
                />
              </Field>
            )}
            <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                checked={processParams.base_qc_params.despike_enabled}
                onChange={(e) =>
                  setProcessParams((p) => ({ ...p, base_qc_params: { ...p.base_qc_params, despike_enabled: e.target.checked } }))
                }
              />
              <span>중간 구간 스파이크 제거 사용</span>
            </label>

            <Field label="기준국 구간 레벨 보정 — 기준국을 옮겼는지 여부에 따라 다르게 처리합니다">
              <select
                style={inputStyle}
                value={processParams.base_qc_params.segment_mode}
                onChange={(e) =>
                  setProcessParams((p) => ({
                    ...p,
                    base_qc_params: { ...p.base_qc_params, segment_mode: e.target.value },
                  }))
                }
              >
                <option value="steps">기록 중간 불연속만 보정 (기본, 기준국 고정)</option>
                <option value="all">기준국을 옮김 — 기록이 끊긴 구간도 레벨 맞춤</option>
                <option value="off">보정 안 함 (측정·표시만)</option>
              </select>
            </Field>
            <div style={{ fontSize: 11, color: "#7b6f5a", marginTop: -4, marginBottom: 6 }}>
              위치가 고정된 기준국의 날짜 간 레벨 차이(보통 20nT 이내)는 실제 지자기 변화라
              드론 자료에 전달되어야 합니다. 기준국을 옮겨 생긴 단차(수십~수백 nT)만 제거 대상입니다.
            </div>
            {processParams.base_qc_params.despike_enabled && (
              <Field label="스파이크 민감도 (임계값 배수 - 낮을수록 더 많이 제거)">
                <input
                  type="number"
                  step="0.5"
                  style={inputStyle}
                  value={processParams.base_qc_params.despike_threshold_k}
                  onChange={(e) =>
                    setProcessParams((p) => ({
                      ...p,
                      base_qc_params: { ...p.base_qc_params, despike_threshold_k: parseFloat(e.target.value) || 5.0 },
                    }))
                  }
                />
              </Field>
            )}
            {processSummary?.base_qc?.skipped_for_observatory_record && (
              <div style={{ color: "#3d5320" }}>
                관측소 1분 자료는 트림·스파이크 제거를 하지 않고 그대로 씁니다 (현장 로거용 검사라, 관측소 자료의 실제 변화를
                스파이크로 잘못 지웁니다).
              </div>
            )}
            {processSummary?.base_qc && !processSummary.base_qc.skipped_for_observatory_record && (
              <div style={{ color: "#4a3d28" }}>
                설치구간 트림: {processSummary.base_qc.n_trimmed_start}건 · 회수구간 트림: {processSummary.base_qc.n_trimmed_end}건 · 스파이크
                제거: {processSummary.base_qc.n_spikes_removed}건
              </div>
            )}
          </div>
        </details>
      </div>
    </details>
  );
}
