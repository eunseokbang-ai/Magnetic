import { useRef, useState } from "react";
import * as api from "../api";
import { canPickFolderHandle, filesOfFolder, writeFileInFolder } from "../lib/folderAccess";
import { isObservatoryFileName, observatoryCsvName, pickObservatoryFiles } from "../lib/observatoryFolder";

// 자료 올리기: 드론·베이스 파일, INTERMAGNET 관측소, 헤딩 캘리브레이션 비행, 베이스 기록 보기.
//
// One of the hooks App() is composed of (split out of App.jsx in 2026-11;
// the statements are unchanged). It receives what the hooks called before
// it returned and returns everything it declares.
export default function useSurveyUploads(app) {
  const {
    ensureProject, handleError, processSummary, projectId, setBaseSummary, setDroneSummary, setError,
    setReprocessNotice,
  } = app;

  const [headingCalibrationSummary, setHeadingCalibrationSummary] = useState(null);
  const [headingCalibrationUploadProgress, setHeadingCalibrationUploadProgress] = useState(null);
  const [nearestIntermagnetCsvFilename, setNearestIntermagnetCsvFilename] = useState("intermagnet_nearest_estimate.csv");
  const [droneUploadProgress, setDroneUploadProgress] = useState(null);
  const [baseUploadProgress, setBaseUploadProgress] = useState(null);
  // The folder the Cheongyang files were read from, when it was picked in
  // a way that lets a file be written back (lib/folderAccess.js); null
  // after the plain folder input, or once the page was reloaded.
  const observatoryFolderRef = useRef(null);
  const [observatoryFolderName, setObservatoryFolderName] = useState(null);
  const [observatoryCsvSaving, setObservatoryCsvSaving] = useState(false);
  const [observatoryFetching, setObservatoryFetching] = useState(false);
  const [observatoryCsvNote, setObservatoryCsvNote] = useState(null);
  const [intermagnetPreview, setIntermagnetPreview] = useState(null);
  const [intermagnetLoading, setIntermagnetLoading] = useState(false);
  const [intermagnetApplying, setIntermagnetApplying] = useState(false);
  const [intermagnetError, setIntermagnetError] = useState(null);
  const [nearestIntermagnetPreview, setNearestIntermagnetPreview] = useState(null);
  const [nearestIntermagnetLoading, setNearestIntermagnetLoading] = useState(false);
  const [nearestIntermagnetApplying, setNearestIntermagnetApplying] = useState(false);
  const [nearestIntermagnetError, setNearestIntermagnetError] = useState(null);
  // Tracks whether a nearest-observatory fetch has ever succeeded, so the
  // comparison button stays enabled even after apply clears the preview
  // above (the backend keeps the underlying station data around regardless).
  const [nearestIntermagnetHasResult, setNearestIntermagnetHasResult] = useState(false);
  const [nearestIntermagnetComparison, setNearestIntermagnetComparison] = useState(null);
  const [nearestIntermagnetComparisonLoading, setNearestIntermagnetComparisonLoading] = useState(false);
  const [baseTimeseries, setBaseTimeseries] = useState(null);
  const [baseTimeseriesLoading, setBaseTimeseriesLoading] = useState(false);

  // Returns true when the flights were replaced (App then clears what was
  // worked out on the old ones - the server already has).
  const handleUploadDrone = async (files) => {
    try {
      setError(null);
      setDroneUploadProgress(0);
      const id = await ensureProject();
      const summary = await api.uploadDrone(id, files, setDroneUploadProgress);
      setDroneSummary(summary);
      // the base summary's flight-day coverage describes the flights it was
      // worked out against; the server sends it again for the new ones
      if (summary?.base_summary) setBaseSummary(summary.base_summary);
      return true;
    } catch (e) {
      handleError(e);
      return false;
    } finally {
      setDroneUploadProgress(null);
    }
  };

  // Every way a base record is put in place ends here. The processed
  // values on screen were corrected with the record that was there before
  // (or with none): say so until processing is run again.
  const noteBaseReplaced = () => {
    if (processSummary) setReprocessNotice("베이스 자료가 바뀌었습니다 — 자료 처리를 다시 실행하세요. 지금 값에는 새 베이스가 반영되지 않았습니다.");
  };

  // Returns true when the base was replaced.
  const handleUploadBase = async (files) => {
    try {
      setError(null);
      setBaseUploadProgress(0);
      const id = await ensureProject();
      const summary = await api.uploadBase(id, files, setBaseUploadProgress);
      setBaseSummary(summary);
      noteBaseReplaced();
      return true;
    } catch (e) {
      handleError(e);
      return false;
    } finally {
      setBaseUploadProgress(null);
    }
  };

  // "청양 베이스 자료 이용": every observatory file under the picked folder,
  // used as the base at once. Returns true when the base was replaced.
  const handleUploadObservatoryFolder = async (fileList, folderHandle = null) => {
    const { files } = pickObservatoryFiles(fileList);
    if (files.length === 0) {
      setError("선택한 폴더에 관측소 자료 파일(.min 또는 .sec, 예: cyg20261103pmin.min)이 없습니다.");
      return false;
    }
    try {
      setError(null);
      setBaseUploadProgress(0);
      const id = await ensureProject();
      const summary = await api.uploadObservatoryFiles(id, files, setBaseUploadProgress);
      setBaseSummary(summary);
      noteBaseReplaced();
      observatoryFolderRef.current = folderHandle;
      setObservatoryFolderName(folderHandle ? folderHandle.name : null);
      setObservatoryCsvNote(null);
      return true;
    } catch (e) {
      handleError(e);
      return false;
    } finally {
      setBaseUploadProgress(null);
    }
  };

  // "청양 자료 내려받기": no files at hand - the server downloads the flight
  // days of the Cheongyang record and uses them the way it uses a folder.
  // Returns true when the base was replaced.
  const handleFetchObservatoryFiles = async () => {
    try {
      setError(null);
      setObservatoryFetching(true);
      const id = await ensureProject();
      const summary = await api.fetchObservatoryFiles(id);
      setBaseSummary(summary);
      noteBaseReplaced();
      observatoryFolderRef.current = null;       // nothing was read from a folder
      setObservatoryFolderName(null);
      setObservatoryCsvNote(null);
      return true;
    } catch (e) {
      handleError(e);
      return false;
    } finally {
      setObservatoryFetching(false);
    }
  };

  // The same, with the folder picked so that the joined record can be
  // saved back into it. Resolves to true (base replaced), false (failed or
  // cancelled) or "fallback" (this browser, or this folder, needs the plain
  // folder input instead).
  const handlePickObservatoryFolder = async () => {
    if (!canPickFolderHandle()) return "fallback";
    let handle;
    try {
      handle = await window.showDirectoryPicker({ id: "observatory-folder", mode: "read" });
    } catch (e) {
      return e?.name === "AbortError" ? false : "fallback";
    }
    try {
      const { files } = await filesOfFolder(handle, isObservatoryFileName);
      return await handleUploadObservatoryFolder(files, handle);
    } catch (e) {
      handleError(e);
      return false;
    }
  };

  // "CSV로 파일 저장": the joined, checked record as (timestamp, mag_nT) -
  // into the folder the daily files came from when the page may write
  // there, as a browser download otherwise.
  const handleSaveObservatoryCsv = async (filename, source) => {
    const typed = (filename || "").trim().replace(/\.csv$/i, "");
    const name = typed ? `${typed}.csv` : observatoryCsvName(source);
    try {
      setObservatoryCsvSaving(true);
      setObservatoryCsvNote(null);
      const blob = await api.getObservatoryFilesCsv(projectId);
      const folder = observatoryFolderRef.current;
      if (folder) {
        let result = await writeFileInFolder(folder, name, blob);
        if (result === "exists") {
          if (!window.confirm(`'${folder.name}' 폴더에 ${name} 파일이 이미 있습니다. 덮어쓸까요?`)) {
            setObservatoryCsvNote({ level: "info", text: "저장하지 않았습니다. 파일명을 바꿔 다시 저장할 수 있습니다." });
            return;
          }
          result = await writeFileInFolder(folder, name, blob, { overwrite: true });
        }
        if (result === "written") {
          setObservatoryCsvNote({ level: "ok", text: `'${folder.name}' 폴더에 ${name} 파일을 저장했습니다.` });
          return;
        }
      }
      api.downloadBlob(blob, name);
      setObservatoryCsvNote({
        level: "info",
        text: folder
          ? `폴더에 쓰는 것이 허용되지 않아, 브라우저의 다운로드 폴더에 ${name} 파일을 저장했습니다.`
          : `브라우저의 다운로드 폴더에 ${name} 파일을 저장했습니다. 자료가 있는 폴더에 바로 저장하려면 "청양 자료 폴더 선택"으로 폴더를 다시 고른 뒤 저장하세요.`,
      });
    } catch (e) {
      setObservatoryCsvNote({ level: "error", text: e.message || String(e) });
    } finally {
      setObservatoryCsvSaving(false);
    }
  };

  const handleUploadIaga2002 = async (file) => {
    try {
      setIntermagnetError(null);
      setIntermagnetLoading(true);
      const id = await ensureProject();
      const preview = await api.uploadIaga2002(id, file);
      setIntermagnetPreview(preview);
    } catch (e) {
      setIntermagnetError(e.message || String(e));
    } finally {
      setIntermagnetLoading(false);
    }
  };

  const handleFetchIntermagnet = async (req) => {
    try {
      setIntermagnetError(null);
      setIntermagnetLoading(true);
      const id = await ensureProject();
      const preview = await api.fetchIntermagnet(id, req);
      setIntermagnetPreview(preview);
    } catch (e) {
      setIntermagnetError(e.message || String(e));
    } finally {
      setIntermagnetLoading(false);
    }
  };

  // Returns true when the base was replaced.
  const handleApplyIntermagnet = async () => {
    try {
      setIntermagnetError(null);
      setIntermagnetApplying(true);
      const summary = await api.applyIntermagnet(projectId);
      setBaseSummary(summary);
      noteBaseReplaced();
      setIntermagnetPreview(null);
      return true;
    } catch (e) {
      setIntermagnetError(e.message || String(e));
      return false;
    } finally {
      setIntermagnetApplying(false);
    }
  };

  const handleCancelIntermagnetPreview = () => {
    setIntermagnetPreview(null);
    setIntermagnetError(null);
  };

  const handleFetchNearestIntermagnet = async (req) => {
    try {
      setNearestIntermagnetError(null);
      setNearestIntermagnetLoading(true);
      const id = await ensureProject();
      const preview = await api.fetchNearestIntermagnet(id, req);
      setNearestIntermagnetPreview(preview);
      setNearestIntermagnetHasResult(true);
    } catch (e) {
      setNearestIntermagnetError(e.message || String(e));
    } finally {
      setNearestIntermagnetLoading(false);
    }
  };

  // Returns true when the base was replaced.
  const handleApplyNearestIntermagnet = async () => {
    try {
      setNearestIntermagnetError(null);
      setNearestIntermagnetApplying(true);
      const summary = await api.applyNearestIntermagnet(projectId);
      setBaseSummary(summary);
      noteBaseReplaced();
      setNearestIntermagnetPreview(null);
      return true;
    } catch (e) {
      setNearestIntermagnetError(e.message || String(e));
      return false;
    } finally {
      setNearestIntermagnetApplying(false);
    }
  };

  const handleCancelNearestIntermagnetPreview = () => {
    setNearestIntermagnetPreview(null);
    setNearestIntermagnetError(null);
  };

  const handleExportNearestIntermagnetCsv = async () => {
    try {
      const base = nearestIntermagnetCsvFilename.trim().replace(/\.csv$/i, "") || "intermagnet_nearest_estimate";
      await api.exportNearestIntermagnetCsv(projectId, `${base}.csv`);
    } catch (e) {
      setNearestIntermagnetError(e.message || String(e));
    }
  };

  const handleShowNearestIntermagnetComparison = async () => {
    try {
      setNearestIntermagnetError(null);
      setNearestIntermagnetComparisonLoading(true);
      const comparison = await api.getNearestIntermagnetComparison(projectId);
      setNearestIntermagnetComparison(comparison);
    } catch (e) {
      setNearestIntermagnetError(e.message || String(e));
    } finally {
      setNearestIntermagnetComparisonLoading(false);
    }
  };

  const handleUploadHeadingCalibration = async (files) => {
    try {
      setError(null);
      setHeadingCalibrationUploadProgress(0);
      const id = await ensureProject();
      const summary = await api.uploadHeadingCalibration(id, files, setHeadingCalibrationUploadProgress);
      setHeadingCalibrationSummary(summary);
    } catch (e) {
      handleError(e);
    } finally {
      setHeadingCalibrationUploadProgress(null);
    }
  };

  // Another project is on screen: what was fetched, previewed or opened
  // for the one before it goes. (The base and drone summaries, and the
  // heading calibration flight, come with the project and are set by App.)
  const resetSurveyUploads = () => {
    observatoryFolderRef.current = null;
    setObservatoryFolderName(null);
    setObservatoryCsvNote(null);
    setIntermagnetPreview(null);
    setIntermagnetError(null);
    setNearestIntermagnetPreview(null);
    setNearestIntermagnetError(null);
    setNearestIntermagnetHasResult(false);
    setNearestIntermagnetComparison(null);
    setBaseTimeseries(null);
  };

  return {
    resetSurveyUploads,
    headingCalibrationSummary, setHeadingCalibrationSummary, headingCalibrationUploadProgress,
    setHeadingCalibrationUploadProgress, nearestIntermagnetCsvFilename, setNearestIntermagnetCsvFilename,
    droneUploadProgress, setDroneUploadProgress, baseUploadProgress, setBaseUploadProgress,
    intermagnetPreview, setIntermagnetPreview, intermagnetLoading, setIntermagnetLoading,
    intermagnetApplying, setIntermagnetApplying, intermagnetError, setIntermagnetError,
    nearestIntermagnetPreview, setNearestIntermagnetPreview, nearestIntermagnetLoading,
    setNearestIntermagnetLoading, nearestIntermagnetApplying, setNearestIntermagnetApplying,
    nearestIntermagnetError, setNearestIntermagnetError, nearestIntermagnetHasResult,
    setNearestIntermagnetHasResult, nearestIntermagnetComparison, setNearestIntermagnetComparison,
    nearestIntermagnetComparisonLoading, setNearestIntermagnetComparisonLoading, baseTimeseries,
    setBaseTimeseries, baseTimeseriesLoading, setBaseTimeseriesLoading, handleUploadDrone, handleUploadBase,
    handleUploadObservatoryFolder, handlePickObservatoryFolder, handleSaveObservatoryCsv,
    observatoryFolderName, observatoryCsvSaving, observatoryCsvNote,
    handleFetchObservatoryFiles, observatoryFetching,
    handleUploadIaga2002, handleFetchIntermagnet, handleApplyIntermagnet, handleCancelIntermagnetPreview,
    handleFetchNearestIntermagnet, handleApplyNearestIntermagnet, handleCancelNearestIntermagnetPreview,
    handleExportNearestIntermagnetCsv, handleShowNearestIntermagnetComparison,
    handleUploadHeadingCalibration,
  };
}
