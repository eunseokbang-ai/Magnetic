import { useEffect, useMemo, useState } from "react";
import * as api from "../api";
import { minMax } from "../arrayUtils";
import { DEFAULT_TRANSFORM_EXTRA_PARAMS } from "../appDefaults";
import { changedSettings, exportStem, overlayRequestParams } from "../lib/gridRequest";
import { legendTitle, resultInfo, shownResultKind } from "../lib/resultLabels";

// 그리드와 파생 그리드의 계산·표시·내보내기, 색과 음영, 신뢰도 레이어, 표시 경계, 지점값 확인.
//
// One of the hooks App() is composed of (split out of App.jsx in 2026-11;
// the statements are unchanged). It receives what the hooks called before
// it returned and returns everything it declares.
export default function useGridDisplay(app) {
  const {
    handleError, points, processSummary, projectId, setError, setFlyToTarget, setRegridNotice, valueField,
  } = app;

  const [gridCellSize, setGridCellSize] = useState(10.0);
  const [gridMethod, setGridMethod] = useState("linear");
  const [gridMaxDistance, setGridMaxDistance] = useState(null);
  const [alongLineSmooth, setAlongLineSmooth] = useState(true);
  const [alongLineSmoothWavelength, setAlongLineSmoothWavelength] = useState(null);
  const [gridding, setGridding] = useState(false);
  const [boundaryMode, setBoundaryMode] = useState(false);
  const [boundaryPolygon, setBoundaryPolygon] = useState(null);
  // the boundary is the user's own (drawn, read from a file, taken off):
  // processing keeps it instead of making an automatic one
  const [boundaryManual, setBoundaryManual] = useState(false);
  const [boundaryFilename, setBoundaryFilename] = useState("boundary.json");
  // Buffer distance (m) for the auto-generated boundary - the one number
  // that decides how far past the outermost flight line the map extends.
  // Empty means "let the backend pick one line spacing", which is what
  // processing itself does (ProcessParams.display_boundary_buffer_m=None);
  // it gets filled in with the resolved value once processing reports back.
  const [boundaryBufferM, setBoundaryBufferM] = useState("");
  const [autoBoundaryBusy, setAutoBoundaryBusy] = useState(false);
  const [autoBoundaryInfo, setAutoBoundaryInfo] = useState(null);
  const [exportingGeotiff, setExportingGeotiff] = useState(false);
  const [activeTransform, setActiveTransform] = useState("none");
  const [transformLoading, setTransformLoading] = useState(false);
  const [overlay, setOverlay] = useState(null);
  // The request the image on the map was made with ({ transform, params }).
  // Everything that means "the result on the map" - saving it, its
  // confidence layer, redrawing it after an edit or in another colour -
  // goes by this, not by the input fields, which may have been changed
  // since (lib/gridRequest.js).
  const [shownRequest, setShownRequest] = useState(null);
  const [confidenceOverlay, setConfidenceOverlay] = useState(null);
  const [showConfidenceOverlay, setShowConfidenceOverlay] = useState(false);
  const [confidenceLoading, setConfidenceLoading] = useState(false);
  const [inspectMode, setInspectMode] = useState(false);
  const [inspectPoints, setInspectPoints] = useState([]);
  const [cmapName, setCmapName] = useState("RdYlBu_r");
  const [manualRange, setManualRange] = useState({ enabled: false, vmin: null, vmax: null });
  const [gridOpacity, setGridOpacity] = useState(0.85);
  const [hillshade, setHillshade] = useState(false);
  const [hillshadeAzimuth, setHillshadeAzimuth] = useState(315);
  const [hillshadeAltitude, setHillshadeAltitude] = useState(45);
  const [hillshadeExaggeration, setHillshadeExaggeration] = useState(3);
  const [stretch, setStretch] = useState("linear");
  const [exportGeotiffColored, setExportGeotiffColored] = useState(false);
  const [showContours, setShowContours] = useState(true);    // display only: contours always come with the grid
  const [contourInterval, setContourInterval] = useState(null);
  const [contourNLevels, setContourNLevels] = useState(10);
  // Off by default. Points are drawn *over* the grid image, and since
  // that image is itself semi-transparent over the basemap while the
  // points are not, a point always composites more saturated than the
  // grid cell holding the same value - so every flight line shows as a
  // colored stripe whether or not the data has anything wrong with it.
  // No alpha fixes that (matching the grid exactly needs alpha 0), so the
  // overlay is opt-in: it answers "where did I actually fly", not "what
  // does the field look like", which is what the grid is for.
  const [showPointsOverGrid, setShowPointsOverGrid] = useState(false);
  const [showLineLabels, setShowLineLabels] = useState(false);
  const [transformExtraParams, setTransformExtraParams] = useState(DEFAULT_TRANSFORM_EXTRA_PARAMS);
  const [exportingXyz, setExportingXyz] = useState(false);
  const [exportingGrd, setExportingGrd] = useState(false);
  const [exportingPointsCsv, setExportingPointsCsv] = useState(false);
  const [lastDrawnPolygon, setLastDrawnPolygon] = useState(null);
  const [exportingBln, setExportingBln] = useState(false);
  // Opacity of the KIGAM geology overlays (MapView.GEOLOGY_LAYERS).
  const [geologyOpacity, setGeologyOpacity] = useState(0.6);

  // The settings on screen, as lib/gridRequest.js reads them.
  const settings = {
    valueField, gridCellSize, gridMethod, gridMaxDistance, alongLineSmooth, alongLineSmoothWavelength,
    cmapName, manualRange, hillshade, hillshadeAzimuth, hillshadeAltitude, hillshadeExaggeration,
    showContours, contourInterval, contourNLevels, stretch, transformExtraParams,
  };

  // Ask for the plain grid ("none") or a derived grid and put it on the map.
  const requestOverlay = async (transform, params) => {
    const resp = transform === "none"
      ? await api.getGrid(projectId, params)
      : await api.getTransform(projectId, { ...params, transform });
    setOverlay(resp);
    setShownRequest({ transform, params });
    setActiveTransform(transform);
    // the confidence layer on the map belonged to the result before this one
    setConfidenceOverlay(null);
    setRegridNotice(null);
  };

  const handleGrid = async () => {
    try {
      setError(null);
      setGridding(true);
      await requestOverlay("none", overlayRequestParams("none", settings));
    } catch (e) {
      handleError(e);
    } finally {
      setGridding(false);
    }
  };

  // An inversion depth slice is not a derived grid: the grid, transform
  // and confidence requests do not take it (the server answers 422).
  // `sliceShown` is a slice on the map; `gridTransform` is what those
  // requests are made for - the derived grid chosen, or the plain grid
  // when the last thing shown was a slice. `currentResult` names the two
  // together, for the buttons that act on "the current result".
  const sliceShown = !!overlay && activeTransform === "inversion_slice";
  const gridTransform = activeTransform === "inversion_slice" ? "none" : activeTransform;
  const currentResult = sliceShown ? "inversion_slice" : gridTransform;

  // The grid or derived grid the buttons for "the current result" act on:
  // the one on the map, with the settings it was made with; with no image
  // up, the plain grid or the derived grid last chosen, with the settings
  // as they stand.
  const resultRequest = () => {
    if (overlay && shownRequest && !sliceShown) return shownRequest;
    return { transform: gridTransform, params: overlayRequestParams(gridTransform, settings) };
  };

  const handleGridConfidence = async () => {
    if (sliceShown) return;                 // no confidence layer exists for a slice; the button is off
    try {
      setError(null);
      setConfidenceLoading(true);
      // for the layer that is on the map: a derived grid has its own, carried through the transform
      const { transform, params } = resultRequest();
      const resp = transform !== "none"
        ? await api.getTransformConfidence(projectId, { ...params, transform })
        : await api.getGridConfidence(projectId, params);
      setConfidenceOverlay(resp);
      setShowConfidenceOverlay(true);
    } catch (e) {
      handleError(e);
    } finally {
      setConfidenceLoading(false);
    }
  };

  // Pinned points are only valid for the overlay they were read from - if a
  // new grid/transform gets generated while some are still pinned, clear
  // them rather than leaving stale values floating over the new surface.
  useEffect(() => {
    setInspectPoints([]);
  }, [overlay]);

  // Keep the boundary shown on the map in sync with what the backend
  // actually has stored (e.g. after loading a saved project, or after any
  // process_summary refresh) rather than only updating it locally when the
  // user draws/clears it themselves.
  useEffect(() => {
    if (processSummary && "display_boundary_polygon" in processSummary) {
      setBoundaryPolygon(processSummary.display_boundary_polygon || null);
      setBoundaryManual(!!processSummary.display_boundary_manual);
    }
    // Processing reports what its own automatic boundary did (buffer used,
    // area, any warning about split blocks) - show that, not a stale
    // result from a previous manual regeneration.
    if (processSummary && "auto_boundary" in processSummary) {
      setAutoBoundaryInfo(processSummary.auto_boundary || null);
      if (processSummary.auto_boundary?.buffer_m) {
        setBoundaryBufferM(processSummary.auto_boundary.buffer_m);
      }
    }
  }, [processSummary]);

  // Re-request the result that is on the map - the same grid or derived
  // grid with the same settings - so that a boundary draw/clear or an edit
  // of the points shows at once. (It used to fall back to the plain grid
  // with the settings in the input fields: after removing a structure while
  // looking at AS, the map went back to the anomaly grid.)
  const refreshCurrentOverlay = async () => {
    if (!overlay) return;
    // a depth slice is cut from the inversion mesh, not from the grid: the
    // display boundary does not change it, so it stays as it is
    if (sliceShown) return;
    try {
      setTransformLoading(true);
      if (shownRequest) await requestOverlay(shownRequest.transform, shownRequest.params);
      else await requestOverlay("none", overlayRequestParams("none", settings));
    } catch (e) {
      handleError(e);
    } finally {
      setTransformLoading(false);
    }
  };

  // The image on the map again, drawn differently (colormap, range): the
  // same result and settings, only the given drawing settings changed.
  const restyleShown = async (patch) => {
    if (!overlay) return;
    try {
      setError(null);
      setTransformLoading(true);
      if (sliceShown) {
        const req = { ...(overlay.slice_request || { layer_index: overlay.layer_index }), ...patch };
        const resp = await api.getInversionSlice(projectId, req);
        setOverlay({ ...resp, slice_request: req });
      } else if (shownRequest) {
        await requestOverlay(shownRequest.transform, { ...shownRequest.params, ...patch });
      }
    } catch (e) {
      handleError(e);
    } finally {
      setTransformLoading(false);
    }
  };

  // A colormap picked in the legend goes onto the map at once: the legend
  // shows the colours of the image that is up, so the two cannot differ.
  // On an inversion slice it recolours that slice only; the grid keeps its own.
  const handleCmapChange = async (name) => {
    if (!sliceShown) setCmapName(name);
    await restyleShown({ cmap: name });
  };

  // "표시 범위 수동 지정" as it stands in the legend, onto the map.
  const handleApplyManualRange = () =>
    restyleShown({
      vmin: manualRange.enabled ? manualRange.vmin : null,
      vmax: manualRange.enabled ? manualRange.vmax : null,
    });

  const handleBoundaryDrawn = async (coords) => {
    setBoundaryMode(false);
    if (!projectId) return;
    try {
      const resp = await api.setDisplayBoundary(projectId, coords);
      setBoundaryPolygon(resp.display_boundary_polygon || null);
      setBoundaryManual(true);
      setAutoBoundaryInfo(null);
      await refreshCurrentOverlay();
    } catch (e) {
      handleError(e);
    }
  };

  const handleClearBoundary = async () => {
    if (!projectId) return;
    try {
      const resp = await api.setDisplayBoundary(projectId, null);
      setBoundaryPolygon(resp.display_boundary_polygon || null);
      setBoundaryManual(true);
      setAutoBoundaryInfo(null);
      await refreshCurrentOverlay();
    } catch (e) {
      handleError(e);
    }
  };

  // Lets a boundary drawn once be reused later - on a re-processed version
  // of the same survey, or on an entirely different project covering the
  // same physical area - without having to redraw the polygon by hand.
  const handleExportBoundary = () => {
    if (!boundaryPolygon) return;
    const base = boundaryFilename.trim().replace(/\.json$/i, "") || "boundary";
    api.downloadJson({ polygon: boundaryPolygon }, `${base}.json`);
  };

  // Regenerate the boundary from the flown lines at the current buffer.
  // Processing already does this once with the default buffer (see
  // ProcessParams.auto_display_boundary); this is how the user retunes it
  // without paying for a full reprocess.
  const handleAutoBoundary = async () => {
    if (!projectId) return;
    try {
      setError(null);
      setAutoBoundaryBusy(true);
      // Blank field = null = "one line spacing", same as processing's default.
      const bufferM = boundaryBufferM === "" || boundaryBufferM === null ? null : Number(boundaryBufferM);
      const resp = await api.autoDisplayBoundary(projectId, bufferM);
      setBoundaryPolygon(resp.display_boundary_polygon || null);
      setBoundaryManual(false);
      setAutoBoundaryInfo(resp);
      // Show whatever the backend actually used, so an auto run stops
      // looking like an empty box.
      if (resp.buffer_m) setBoundaryBufferM(resp.buffer_m);
      await refreshCurrentOverlay();
    } catch (e) {
      handleError(e);
    } finally {
      setAutoBoundaryBusy(false);
    }
  };

  const handleExportBoundaryGis = async (format) => {
    if (!projectId || !boundaryPolygon) return;
    try {
      setError(null);
      const base = boundaryFilename.trim().replace(/\.(json|kml|zip)$/i, "") || "boundary";
      await api.exportDisplayBoundary(projectId, format, base);
    } catch (e) {
      handleError(e);
    }
  };

  const handleImportBoundaryFile = async (file) => {
    if (!projectId || !file) return;
    try {
      setError(null);
      const text = await file.text();
      const data = JSON.parse(text);
      const polygon = Array.isArray(data) ? data : data.polygon;
      if (!Array.isArray(polygon) || polygon.length < 3) {
        throw new Error("올바른 경계 파일이 아닙니다 (최소 3개의 [위도, 경도] 좌표 배열이 필요합니다).");
      }
      const resp = await api.setDisplayBoundary(projectId, polygon);
      setBoundaryPolygon(resp.display_boundary_polygon || null);
      setBoundaryManual(true);
      setAutoBoundaryInfo(null);
      await refreshCurrentOverlay();
    } catch (e) {
      handleError(e);
    }
  };

  const toggleInspectMode = () => {
    setInspectMode((v) => !v);
    setInspectPoints([]);
  };

  const handleInspectClick = async (lat, lon) => {
    if (!projectId) return;
    try {
      const resp = await api.sampleOverlayValue(projectId, lat, lon);
      setInspectPoints((prev) => [...prev, resp]);
    } catch (e) {
      handleError(e);
    }
  };

  // "최댓값/최솟값 위치로 이동" - clicking the exact extreme cell by hand is
  // genuinely hard once cells are only a few screen pixels wide at typical
  // map zoom, so this flies the map straight to the backend-reported
  // extremum and drops an inspect pin there instead of relying on the
  // user's click precision.
  const handleJumpToExtremum = (which) => {
    const loc = overlay?.extrema?.[which];
    if (!loc) return;
    setFlyToTarget({ lat: loc.lat, lon: loc.lon, nonce: Date.now() });
    setInspectMode(true);
    handleInspectClick(loc.lat, loc.lon);
  };

  const handleTransform = async (name) => {
    try {
      setError(null);
      if (name === "none") {
        // "그리드(원본)" must redisplay the plain gridded raster, not just
        // clear the overlay - clearing it left nothing but the raw survey
        // point layer showing through underneath, which looks like the
        // grid silently reverted to scattered points instead of the
        // interpolated surface.
        setTransformLoading(true);
        try {
          await handleGrid();
        } finally {
          setTransformLoading(false);
        }
        return;
      }
      setTransformLoading(true);
      await requestOverlay(name, overlayRequestParams(name, settings));
    } catch (e) {
      handleError(e);
    } finally {
      setTransformLoading(false);
    }
  };

  const handleExportGeotiff = async () => {
    try {
      setError(null);
      setExportingGeotiff(true);
      if (sliceShown) {
        // the slice has its own export: the values of the layer and
        // threshold on the map (it has no colored variant)
        const req = overlay.slice_request || { layer_index: overlay.layer_index };
        await api.exportInversionSliceGeotiff(projectId, req, `inversion_slice_layer${req.layer_index}.tif`);
        return;
      }
      // the result on the map, with the settings and colours it was made with
      const { transform, params } = resultRequest();
      const body = { ...params, colored: exportGeotiffColored };
      const name = `${exportStem(transform, params)}${exportGeotiffColored ? "_colored" : ""}.tif`;
      if (transform === "none") await api.exportGridGeotiff(projectId, body, name);
      else await api.exportTransformGeotiff(projectId, { ...body, transform }, name);
    } catch (e) {
      handleError(e);
    } finally {
      setExportingGeotiff(false);
    }
  };

  // XYZ, GRD and GeoPackage exist for grids only. The buttons are off while
  // a slice is shown; this is for any other way in.
  const sliceExportUnavailable = () => {
    if (!sliceShown) return false;
    setError("역산 단면은 GeoTIFF로만 저장할 수 있습니다. 전체 모델은 3차원 역산의 내보내기를 쓰세요.");
    return true;
  };

  const handleExportXyz = async () => {
    if (sliceExportUnavailable()) return;
    try {
      setError(null);
      setExportingXyz(true);
      const { transform, params } = resultRequest();
      const name = `${exportStem(transform, params)}.xyz`;
      if (transform === "none") await api.exportGridXyz(projectId, params, name);
      else await api.exportTransformXyz(projectId, { ...params, transform }, name);
    } catch (e) {
      handleError(e);
    } finally {
      setExportingXyz(false);
    }
  };

  const handleExportGrd = async () => {
    if (sliceExportUnavailable()) return;
    try {
      setError(null);
      setExportingGrd(true);
      const { transform, params } = resultRequest();
      const name = `${exportStem(transform, params)}.grd`;
      if (transform === "none") await api.exportGridGrd(projectId, params, name);
      else await api.exportTransformGrd(projectId, { ...params, transform }, name);
    } catch (e) {
      handleError(e);
    } finally {
      setExportingGrd(false);
    }
  };

  const handleExportBln = async () => {
    if (!lastDrawnPolygon || lastDrawnPolygon.length < 3) {
      setError("먼저 지도에서 영역을 그려야 BLN으로 저장할 수 있습니다 (측선 편집의 '지도에서 영역 그리기' 기능 사용).");
      return;
    }
    try {
      setError(null);
      setExportingBln(true);
      await api.exportPolygonBln(projectId, lastDrawnPolygon, "area.bln");
    } catch (e) {
      handleError(e);
    } finally {
      setExportingBln(false);
    }
  };

  const handleExportGpkg = async () => {
    if (sliceExportUnavailable()) return;
    try {
      setError(null);
      const { transform, params } = resultRequest();
      const name = `${exportStem(transform, params)}.gpkg`;
      if (transform === "none") await api.exportGridGpkg(projectId, params, name);
      else await api.exportTransformGpkg(projectId, { ...params, transform }, name);
    } catch (e) {
      handleError(e);
    }
  };

  const handleExportPointsCsv = async () => {
    try {
      setError(null);
      setExportingPointsCsv(true);
      await api.exportPointsCsv(projectId, "points.csv");
    } catch (e) {
      handleError(e);
    } finally {
      setExportingPointsCsv(false);
    }
  };

  const autoColorRange = useMemo(() => {
    const stats = valueField === "anomaly" ? processSummary?.anomaly_stats : processSummary?.tmi_stats;
    if (stats && stats.min != null) return { vmin: stats.min, vmax: stats.max };
    if (points.length > 0) {
      const values = points.map((p) => p.value);
      const [vmin, vmax] = minMax(values);
      return { vmin, vmax };
    }
    return { vmin: 0, vmax: 1 };
  }, [processSummary, valueField, points]);

  const colorRange = useMemo(() => {
    if (manualRange.enabled && manualRange.vmin != null && manualRange.vmax != null) {
      return { vmin: manualRange.vmin, vmax: manualRange.vmax };
    }
    return autoColorRange;
  }, [manualRange, autoColorRange]);

  const legendStats = overlay?.stats || (valueField === "anomaly" ? processSummary?.anomaly_stats : processSummary?.tmi_stats);

  // What the map shows now - the derived grid or slice whose image is up,
  // otherwise the survey points' own value - and its name and unit, for the
  // legend, the contour labels and the buttons that act on "this result"
  // (lib/resultLabels.js).
  const shownResult = shownResultKind({ overlay, activeTransform, valueField });
  const legendLabel = legendTitle(shownResult, overlay);
  const legendUnit = resultInfo(shownResult).unit;

  const legendRange = overlay ? { vmin: overlay.vmin, vmax: overlay.vmax } : colorRange;
  // The colours of the image on the map (a slice has its own colormap);
  // with no image, the colormap the survey points are drawn in.
  const legendCmap = overlay?.cmap || cmapName;

  // Settings changed since the image on the map was made: it does not show
  // them yet, and neither does a file saved from it.
  const pendingSettingChanges = overlay && shownRequest && !sliceShown
    ? changedSettings(shownRequest.params, overlayRequestParams(shownRequest.transform, settings), shownRequest.transform)
    : [];
  // the manual range in the legend differs from the range the image was asked with
  const shownRange = sliceShown ? overlay?.slice_request : shownRequest?.params;
  const wantedVmin = manualRange.enabled ? manualRange.vmin : null;
  const wantedVmax = manualRange.enabled ? manualRange.vmax : null;
  const manualRangePending = !!overlay && !!shownRange
    && ((shownRange.vmin ?? null) !== (wantedVmin ?? null) || (shownRange.vmax ?? null) !== (wantedVmax ?? null));

  // Another survey is on screen (a project opened, new flights uploaded):
  // nothing drawn from the one before it may stay. Settings (cell size,
  // interpolation, colors) are the user's and are kept.
  const resetGridDisplay = () => {
    setOverlay(null);
    setShownRequest(null);
    setActiveTransform("none");
    setConfidenceOverlay(null);
    setShowConfidenceOverlay(false);
    setInspectMode(false);
    setInspectPoints([]);
    setBoundaryMode(false);
    setBoundaryPolygon(null);            // set again from the new process summary, if it has one
    setBoundaryManual(false);
    setAutoBoundaryInfo(null);
    setBoundaryBufferM("");
    setLastDrawnPolygon(null);
  };

  return {
    gridCellSize, setGridCellSize, gridMethod, setGridMethod, gridMaxDistance, setGridMaxDistance,
    alongLineSmooth, setAlongLineSmooth, alongLineSmoothWavelength, setAlongLineSmoothWavelength, gridding,
    setGridding, boundaryMode, setBoundaryMode, boundaryPolygon, setBoundaryPolygon, boundaryFilename,
    setBoundaryFilename, boundaryBufferM, setBoundaryBufferM, autoBoundaryBusy, setAutoBoundaryBusy,
    autoBoundaryInfo, setAutoBoundaryInfo, exportingGeotiff, setExportingGeotiff, activeTransform,
    setActiveTransform, transformLoading, setTransformLoading, overlay, setOverlay, confidenceOverlay,
    setConfidenceOverlay, showConfidenceOverlay, setShowConfidenceOverlay, confidenceLoading,
    setConfidenceLoading, inspectMode, setInspectMode, inspectPoints, setInspectPoints, cmapName,
    setCmapName, manualRange, setManualRange, gridOpacity, setGridOpacity, hillshade, setHillshade,
    hillshadeAzimuth, setHillshadeAzimuth, hillshadeAltitude, setHillshadeAltitude, hillshadeExaggeration,
    setHillshadeExaggeration, stretch, setStretch, exportGeotiffColored, setExportGeotiffColored,
    showContours, setShowContours, contourInterval, setContourInterval, contourNLevels, setContourNLevels,
    showPointsOverGrid, setShowPointsOverGrid, showLineLabels, setShowLineLabels, transformExtraParams,
    setTransformExtraParams, exportingXyz, setExportingXyz, exportingGrd, setExportingGrd,
    exportingPointsCsv, setExportingPointsCsv, lastDrawnPolygon, setLastDrawnPolygon, exportingBln,
    setExportingBln, geologyOpacity, setGeologyOpacity, handleGrid, handleGridConfidence,
    refreshCurrentOverlay, handleBoundaryDrawn, handleClearBoundary, handleExportBoundary,
    handleAutoBoundary, handleExportBoundaryGis, handleImportBoundaryFile, toggleInspectMode,
    handleInspectClick, handleJumpToExtremum, handleTransform, handleExportGeotiff, handleExportXyz,
    handleExportGrd, handleExportBln, handleExportGpkg, handleExportPointsCsv, autoColorRange, colorRange,
    legendStats, legendLabel, legendRange, sliceShown, currentResult, shownResult, legendUnit, resetGridDisplay,
    boundaryManual, legendCmap, handleCmapChange, handleApplyManualRange, manualRangePending, pendingSettingChanges, shownRequest,
  };
}
