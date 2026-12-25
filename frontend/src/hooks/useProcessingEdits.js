import { useCallback, useMemo, useRef, useState } from "react";
import * as api from "../api";
import { DEFAULT_PARAMS } from "../appDefaults";
import { reprocessConfirmText } from "../lib/reprocessEdits";
import { summariseRun } from "../lib/runSelection";

// 처리 실행과 그 뒤의 편집: 처리 설정, 측점 제외, 측선 프로파일, 평활, 측선 편집기.
//
// One of the hooks App() is composed of (split out of App.jsx in 2026-11;
// the statements are unchanged). It receives what the hooks called before
// it returned and returns everything it declares.
export default function useProcessingEdits(app) {
  const {
    handleError, overlay, points, processSummary, projectId, refreshCurrentOverlay, refreshPoints, setActiveTransform,
    setBaseTimeseries, setConfidenceOverlay, setError, setInversionSummary, setLastDrawnPolygon, setOverlay,
    setPoints, setProcessSummary, setRegridNotice, setReprocessNotice, setSectionResult, setValueField,
    setVolumeData, valueField,
  } = app;

  const [processParams, setProcessParams] = useState(DEFAULT_PARAMS);
  const [processing, setProcessing] = useState(false);
  const [drawMode, setDrawMode] = useState(false);
  const [drawAction, setDrawAction] = useState("exclude");
  // 이착륙 램프 구간(이륙->측선시작, 측선종료->착륙)은 기본적으로 편집 화면에서
  // 숨기고 제외/복원 드로잉의 영향도 받지 않도록 보호한다 - 켜면 다시 보이고
  // 편집도 가능해진다 (backend: ManualExcludeRequest.include_ramp).
  const [showRampPoints, setShowRampPoints] = useState(false);
  // 지도에서 측점을 클릭하면 그 점이 속한 연속 구간(한 번의 측선 통과, 이동
  // 구간, 선회 하나)이 선택되고 제외/복원을 묻는 카드가 뜬다 (lib/runSelection.js).
  // selectedRun = { runId, fit }: fit은 목록에서 골랐을 때 지도를 그 구간으로 옮기라는 표시.
  const [runSelectEnabled, setRunSelectEnabled] = useState(true);
  const [selectedRun, setSelectedRun] = useState(null);
  const [runActionBusy, setRunActionBusy] = useState(false);
  const [flightPathEditorOpen, setFlightPathEditorOpen] = useState(false);
  const [lineProfileData, setLineProfileData] = useState(null);
  const [lineProfileLoadingId, setLineProfileLoadingId] = useState(null);
  const [smoothing, setSmoothing] = useState(false);
  const [smoothDrawMode, setSmoothDrawMode] = useState(false);
  // Undo history for manual smoothing: each entry is the FULL set of
  // smoothed point_ids right after that apply call (not just the delta),
  // so undo can restore an exact prior state via reset + a single
  // point_ids call, regardless of whether entries came from the map
  // polygon tool or the time-series drag-select.
  const [smoothHistory, setSmoothHistory] = useState([]);
  // The smoothed set as it was before the first smoothing of this screen
  // session: what the last "undo" goes back to. Empty for a fresh run; the
  // set a reopened project came with otherwise - undoing one new smoothing
  // used to clear that too.
  const smoothBaselineRef = useRef([]);

  // Every smoothing response goes through here: the full set after it joins
  // the undo history, and the set before the first one becomes the baseline.
  const recordSmoothing = (summary) => {
    if (!Array.isArray(summary?.manual_smooth_point_ids)) return;
    const before = Array.isArray(summary.manual_smooth_point_ids_before) ? summary.manual_smooth_point_ids_before : [];
    setSmoothHistory((prev) => {
      if (prev.length === 0) smoothBaselineRef.current = before;
      return [...prev, summary.manual_smooth_point_ids];
    });
  };

  // manual-exclude responses carry just the (point_id -> excluded) delta,
  // not the whole point list (lat/lon/value/line_id/timestamp never
  // change from a manual edit) - patching it in place avoids re-fetching
  // and re-parsing the full point set, which gets slow at 100k+ points.
  const applyExclusionDelta = useCallback((exclusion) => {
    if (!exclusion) return;
    const excludedById = new Map(exclusion.point_id.map((id, i) => [id, exclusion.excluded[i]]));
    setPoints((prev) => prev.map((p) => (excludedById.has(p.point_id) ? { ...p, excluded: excludedById.get(p.point_id) } : p)));
  }, [setPoints]);

  const handleProcess = async () => {
    // A new run starts over without the edits made after the last one
    // (manual exclusions, smoothing, structure removal, levelling, height
    // normalisation). Ask first - but only when there are any.
    const question = reprocessConfirmText(processSummary);
    if (question && !window.confirm(question)) return;
    try {
      setError(null);
      setProcessing(true);
      const summary = await api.processProject(projectId, processParams);
      setProcessSummary(summary);
      setOverlay(null);
      setActiveTransform("none");
      setConfidenceOverlay(null);
      setInversionSummary(null);
      setSectionResult(null);
      setVolumeData(null);
      setLineProfileData(null);
      setSelectedRun(null);
      // the smoothing the undo history describes is gone with the old run
      setSmoothHistory([]);
      smoothBaselineRef.current = [];
      // this run used the records now in place, and the map has no grid image to be out of date
      setReprocessNotice(null);
      setRegridNotice(null);
      await refreshPoints(projectId, valueField);
    } catch (e) {
      handleError(e);
    } finally {
      setProcessing(false);
    }
  };

  const handleSetValueField = async (value) => {
    setValueField(value);
    // The grid on the map was made from the other value. Left up, it was
    // the old numbers under the new name (the legend follows the selector).
    if (value !== valueField) {
      setOverlay(null);
      // ... and so were a derived grid and its confidence layer: with the
      // image gone the map shows the survey points, not that grid
      setActiveTransform("none");
      setConfidenceOverlay(null);
    }
    if (projectId && processSummary) {
      try {
        await refreshPoints(projectId, value);
      } catch (e) {
        handleError(e);
      }
    }
  };

  const handleToggleLines = async (lineIds, action) => {
    try {
      setError(null);
      const summary = await api.manualExclude(projectId, { mode: "lines", action, line_ids: lineIds });
      setProcessSummary(summary);
      applyExclusionDelta(summary.exclusion);
      setOverlay(null);
    } catch (e) {
      handleError(e);
    }
  };

  const handleShapeDrawn = async (latlngCoords) => {
    setLastDrawnPolygon(latlngCoords);
    try {
      setError(null);
      const summary = await api.manualExclude(projectId, { mode: "polygon", action: drawAction, polygon: latlngCoords, include_ramp: showRampPoints });
      setProcessSummary(summary);
      applyExclusionDelta(summary.exclusion);
      setOverlay(null);
    } catch (e) {
      handleError(e);
    }
  };

  const handleResetManual = async () => {
    if (!processSummary) return;
    // cannot be taken back: every exclusion and restore made by hand goes at once
    const nManual = (processSummary.n_manual_excluded || 0) + (processSummary.n_manual_included || 0);
    if (nManual > 0 && !window.confirm(`수동으로 제외·복원한 측점 ${nManual}개를 모두 자동 판정으로 되돌립니다. 되돌린 뒤에는 복구할 수 없습니다. 계속할까요?`)) return;
    try {
      setError(null);
      const summary = await api.manualExclude(projectId, { mode: "reset" });
      setProcessSummary(summary);
      applyExclusionDelta(summary.exclusion);
      setOverlay(null);
    } catch (e) {
      handleError(e);
    }
  };

  const handleManualExcludePointIds = async (pointIds, action) => {
    try {
      setError(null);
      const summary = await api.manualExclude(projectId, { mode: "point_ids", action, point_ids: pointIds, include_ramp: showRampPoints });
      setProcessSummary(summary);
      applyExclusionDelta(summary.exclusion);
      setOverlay(null);
    } catch (e) {
      handleError(e);
    }
  };

  // A click on the map: the point under it (or null for a click on nothing).
  const handleMapPointClick = useCallback((point) => {
    setSelectedRun(point && point.run_id != null ? { runId: point.run_id, fit: false } : null);
  }, []);

  // From a list (the ferry legs the detection took out): select and show.
  const handleSelectRun = useCallback((runId) => {
    setSelectedRun(runId == null ? null : { runId, fit: true, nonce: Date.now() });
  }, []);

  const selectedRunInfo = useMemo(
    () => (selectedRun ? summariseRun(points, selectedRun.runId, processSummary?.transit?.runs) : null),
    [selectedRun, points, processSummary]
  );

  // The card's buttons: exclude or put back the selected run, or the whole
  // line it is a pass of. A ramp is protected from edits unless asked for
  // by name, and clicking one is asking for it by name.
  const handleRunAction = async (action, scope) => {
    if (!selectedRunInfo) return;
    try {
      setError(null);
      setRunActionBusy(true);
      const body =
        scope === "line"
          ? { mode: "lines", action, line_ids: [selectedRunInfo.lineId] }
          : { mode: "point_ids", action, point_ids: selectedRunInfo.pointIds, include_ramp: showRampPoints || selectedRunInfo.isRamp };
      const summary = await api.manualExclude(projectId, body);
      setProcessSummary(summary);
      applyExclusionDelta(summary.exclusion);
      setOverlay(null);
      setSelectedRun(null);
    } catch (e) {
      handleError(e);
    } finally {
      setRunActionBusy(false);
    }
  };

  const handleShowLineProfile = async (lineId) => {
    try {
      setError(null);
      setBaseTimeseries(null);
      setLineProfileLoadingId(lineId);
      const resp = await api.getLineProfile(projectId, lineId, valueField);
      setLineProfileData(resp);
    } catch (e) {
      handleError(e);
    } finally {
      setLineProfileLoadingId(null);
    }
  };

  // Removes a user-identified ground-structure distortion (house, fence,
  // parked vehicle...) by interpolating anomaly/tmi across the selected
  // points - see backend set_manual_smoothing. Always recomputed fresh
  // from the pristine post-pipeline snapshot server-side, so this is safe
  // to call repeatedly without compounding smoothing on smoothing.
  //
  // If a grid/overlay was already being shown, regenerate it with the
  // same settings instead of just clearing it - otherwise the map simply
  // goes blank after applying smoothing, with nothing visually confirming
  // whether the edit actually worked (the underlying point values do
  // update either way; this only affects the gridded raster view).
  const _afterSmoothingApplied = async (summary) => {
    setProcessSummary(summary);
    await refreshPoints(projectId, valueField);
    if (lineProfileData) {
      const refreshed = await api.getLineProfile(projectId, lineProfileData.line_id, valueField);
      setLineProfileData(refreshed);
    }
    // the result that was on the map, redrawn from the edited points - the
    // derived grid stays a derived grid (it used to fall back to the plain grid)
    if (overlay) {
      await refreshCurrentOverlay();
    } else {
      setOverlay(null);
    }
  };

  // A correction that rewrites the point values was applied or taken back
  // (sensor height, height normalisation, block levelling, repeat-pass
  // levelling): the grid image on the map was made from the values before
  // it. Take the image down and say so, rather than leave old numbers up.
  const handleCorrectionApplied = async (summary) => {
    setProcessSummary(summary);
    if (overlay) {
      setOverlay(null);
      setActiveTransform("none");
      setConfidenceOverlay(null);
      setRegridNotice("보정으로 측점 값이 바뀌어 지도의 그리드 그림을 지웠습니다 — 그리드를 다시 생성하세요.");
    }
    await refreshPoints(projectId, valueField);
  };

  // Another survey is on screen: the selections, the profile and the
  // smoothing undo history of the one before it go (the history holds
  // point ids of that project - undoing with them would smooth this one).
  const resetProcessingEdits = () => {
    setDrawMode(false);
    setSmoothDrawMode(false);
    setSelectedRun(null);
    setFlightPathEditorOpen(false);
    setLineProfileData(null);
    setSmoothHistory([]);
    smoothBaselineRef.current = [];
  };

  const handleApplySmoothing = async (pointIds) => {
    try {
      setError(null);
      setSmoothing(true);
      const summary = await api.applySmoothing(projectId, { mode: "point_ids", point_ids: pointIds });
      recordSmoothing(summary);
      await _afterSmoothingApplied(summary);
    } catch (e) {
      handleError(e);
    } finally {
      setSmoothing(false);
    }
  };

  // Undoes only the most recent smoothing action, restoring whatever the
  // full smoothed-point set looked like right before it - reset (clear
  // manual_smooth_point_ids to empty) then, if any earlier actions
  // remain, re-apply their combined result in one point_ids call, since
  // the backend only ever unions point_ids into the set and has no
  // "shrink to exactly this" mode on its own.
  const handleUndoSmoothing = async () => {
    if (smoothHistory.length === 0) return;
    try {
      setError(null);
      setSmoothing(true);
      const newHistory = smoothHistory.slice(0, -1);
      const target = newHistory.length > 0 ? newHistory[newHistory.length - 1] : smoothBaselineRef.current;
      let summary = await api.applySmoothing(projectId, { mode: "reset" });
      if (target.length > 0) {
        summary = await api.applySmoothing(projectId, { mode: "point_ids", point_ids: target });
      }
      setSmoothHistory(newHistory);
      await _afterSmoothingApplied(summary);
    } catch (e) {
      handleError(e);
    } finally {
      setSmoothing(false);
    }
  };

  // Also for smoothing this session did not apply itself: a project saved
  // with smoothed points comes back with them (process_summary
  // n_manual_smoothed) but with no undo history, and used to offer no way
  // to take them back.
  const handleResetAllSmoothing = async () => {
    if (smoothHistory.length === 0 && !(processSummary?.n_manual_smoothed > 0)) return;
    if (!window.confirm("지금까지 적용한 스무딩을 모두 취소하고 원래 값으로 되돌립니다. 되돌린 뒤에는 복구할 수 없습니다. 계속할까요?")) return;
    try {
      setError(null);
      setSmoothing(true);
      const summary = await api.applySmoothing(projectId, { mode: "reset" });
      setSmoothHistory([]);
      await _afterSmoothingApplied(summary);
    } catch (e) {
      handleError(e);
    } finally {
      setSmoothing(false);
    }
  };

  // 이착륙 램프 구간은 기본적으로 지도/측선 편집 화면에서 숨긴다 (표시 옵션을
  // 켜기 전까지는 제외/복원 드로잉의 대상도 되지 않도록 백엔드에서도 별도로
  // 보호함 - handleShapeDrawn의 include_ramp 참고).
  const editablePoints = useMemo(() => {
    if (showRampPoints) return points;
    return points.filter((p) => !(p.is_ramp && p.excluded));
  }, [points, showRampPoints]);

  return {
    processParams, setProcessParams, processing, setProcessing, drawMode, setDrawMode, drawAction,
    setDrawAction, showRampPoints, setShowRampPoints, flightPathEditorOpen, setFlightPathEditorOpen,
    lineProfileData, setLineProfileData, lineProfileLoadingId, setLineProfileLoadingId, smoothing,
    setSmoothing, smoothDrawMode, setSmoothDrawMode, smoothHistory, setSmoothHistory, recordSmoothing, applyExclusionDelta,
    handleProcess, handleSetValueField, handleToggleLines, handleShapeDrawn, handleResetManual,
    handleManualExcludePointIds, handleShowLineProfile, _afterSmoothingApplied, handleApplySmoothing,
    handleUndoSmoothing, handleResetAllSmoothing, editablePoints, runSelectEnabled, setRunSelectEnabled,
    selectedRun, setSelectedRun, runActionBusy, handleMapPointClick, handleSelectRun, selectedRunInfo,
    handleRunAction, handleCorrectionApplied, resetProcessingEdits,
  };
}
