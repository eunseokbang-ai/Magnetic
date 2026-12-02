const BASE = "/api";

// How many state-changing requests are in flight. The progress bar
// (components/JobProgress.jsx) only asks the backend what it is doing
// while this is above zero, instead of polling for the whole session.
let busyCount = 0;
const busyListeners = new Set();
function setBusy(delta) {
  busyCount += delta;
  busyListeners.forEach((fn) => fn(busyCount > 0));
}
export function subscribeBusy(fn) {
  busyListeners.add(fn);
  fn(busyCount > 0);
  return () => busyListeners.delete(fn);
}

async function request(path, options = {}) {
  const tracked = options.method && options.method !== "GET" && !options.untracked;
  if (tracked) setBusy(+1);
  try {
    return await requestInner(path, options);
  } finally {
    if (tracked) setBusy(-1);
  }
}

async function requestInner(path, { untracked: _untracked, ...options }) {
  const res = await fetch(`${BASE}${path}`, {
    headers: options.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") {
        detail = data.detail;
      } else if (Array.isArray(data.detail)) {
        // FastAPI/Pydantic validation errors: [{loc, msg, type}, ...]
        detail = data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
      } else if (data.detail) {
        detail = JSON.stringify(data.detail);
      } else {
        detail = JSON.stringify(data);
      }
    } catch {
      // ignore, keep statusText
    }
    throw new Error(detail);
  }
  return res.json();
}

// fetch() has no upload-progress event, so file uploads that want a
// progress bar go through XMLHttpRequest instead - the rest of the app
// still uses the plain fetch-based request() above.
function uploadWithProgress(path, form, onProgress) {
  setBusy(+1);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.addEventListener("loadend", () => setBusy(-1));
    xhr.open("POST", `${BASE}${path}`);
    if (onProgress) {
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) onProgress(e.loaded / e.total);
      };
    }
    xhr.onload = () => {
      let data;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data);
      } else {
        let detail = xhr.statusText;
        if (data) {
          if (typeof data.detail === "string") detail = data.detail;
          else if (Array.isArray(data.detail)) detail = data.detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
          else if (data.detail) detail = JSON.stringify(data.detail);
        }
        reject(new Error(detail));
      }
    };
    xhr.onerror = () => reject(new Error("네트워크 오류로 업로드에 실패했습니다."));
    xhr.send(form);
  });
}

export function createProject() {
  return request("/projects", { method: "POST" });
}

export function uploadDrone(projectId, files, onProgress) {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  return uploadWithProgress(`/projects/${projectId}/upload/drone`, form, onProgress);
}

export function uploadBase(projectId, files, onProgress) {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  return uploadWithProgress(`/projects/${projectId}/upload/base`, form, onProgress);
}

// The same base without the files: the survey's flight days of the
// Cheongyang record, downloaded by the server and used at once.
export function fetchObservatoryFiles(projectId, req = {}) {
  return request(`/projects/${projectId}/base/observatory-files/fetch`, { method: "POST", body: JSON.stringify(req) });
}

// The joined and checked record of that folder as (timestamp, mag_nT) CSV.
// Returned, not downloaded: the caller writes it into the folder it came
// from when the browser allows that (hooks/useSurveyUploads.js).
export function getObservatoryFilesCsv(projectId) {
  return requestBlob(`/projects/${projectId}/base/observatory-files/csv`);
}

// A folder of observatory files (one IAGA-2002 file per day) as the base
// station, applied at once - "청양 베이스 자료 이용".
export function uploadObservatoryFiles(projectId, files, onProgress) {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  return uploadWithProgress(`/projects/${projectId}/base/observatory-files/upload`, form, onProgress);
}

export function uploadIaga2002(projectId, file) {
  const form = new FormData();
  form.append("file", file);
  return request(`/projects/${projectId}/base/iaga2002/upload`, { method: "POST", body: form });
}

export function fetchIntermagnet(projectId, req) {
  return request(`/projects/${projectId}/base/intermagnet/fetch`, { method: "POST", body: JSON.stringify(req) });
}

export function applyIntermagnet(projectId) {
  return request(`/projects/${projectId}/base/intermagnet/apply`, { method: "POST" });
}

export function fetchNearestIntermagnet(projectId, req) {
  return request(`/projects/${projectId}/base/intermagnet/nearest/fetch`, { method: "POST", body: JSON.stringify(req) });
}

export function applyNearestIntermagnet(projectId) {
  return request(`/projects/${projectId}/base/intermagnet/nearest/apply`, { method: "POST" });
}

export function getNearestIntermagnetComparison(projectId) {
  return request(`/projects/${projectId}/base/intermagnet/nearest/comparison`);
}

export function uploadHeadingCalibration(projectId, files, onProgress) {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  return uploadWithProgress(`/projects/${projectId}/upload/heading_calibration`, form, onProgress);
}

export function processProject(projectId, params) {
  return request(`/projects/${projectId}/process`, { method: "POST", body: JSON.stringify(params) });
}

export function getSummary(projectId) {
  return request(`/projects/${projectId}/summary`);
}

export function getPoints(projectId, value) {
  return request(`/projects/${projectId}/points?value=${value}`);
}

export function manualExclude(projectId, req) {
  return request(`/projects/${projectId}/manual-exclude`, { method: "POST", body: JSON.stringify(req) });
}

export function getGrid(projectId, req) {
  return request(`/projects/${projectId}/grid`, { method: "POST", body: JSON.stringify(req) });
}

export function getTransform(projectId, req) {
  return request(`/projects/${projectId}/transform`, { method: "POST", body: JSON.stringify(req) });
}

export function runEulerDeconvolution(projectId, req) {
  return request(`/projects/${projectId}/euler-deconvolution`, { method: "POST", body: JSON.stringify(req) });
}

export function runTargetDetection(projectId, req) {
  return request(`/projects/${projectId}/target-detection`, { method: "POST", body: JSON.stringify(req) });
}

export function getGridConfidence(projectId, req) {
  return request(`/projects/${projectId}/grid/confidence`, { method: "POST", body: JSON.stringify(req) });
}

// The grid's confidence carried through a transform (magcore/uncertainty.py):
// the same request as the transform, answered with a 0-1 support layer.
export function getTransformConfidence(projectId, req) {
  return request(`/projects/${projectId}/transform/confidence`, { method: "POST", body: JSON.stringify(req) });
}

// Where the survey flew the same ground twice, how far the two passes
// differ once their level offset is out - as a map layer and one figure.
export function getRepeatPassMap(projectId, req) {
  return request(`/projects/${projectId}/repeat-passes/map`, { method: "POST", body: JSON.stringify(req || {}) });
}

export function runQcCertificate(projectId, req) {
  return request(`/projects/${projectId}/qc-certificate`, { method: "POST", body: JSON.stringify(req) });
}

export function runMultiscaleEdges(projectId, req) {
  return request(`/projects/${projectId}/multiscale-edges`, { method: "POST", body: JSON.stringify(req) });
}

export function runLineamentExtraction(projectId, req) {
  return request(`/projects/${projectId}/lineaments`, { method: "POST", body: JSON.stringify(req) });
}

export function runTiltDepth(projectId, req) {
  return request(`/projects/${projectId}/depth-estimation/tilt`, { method: "POST", body: JSON.stringify(req) });
}

export function runAnalyticSignalDepth(projectId, req) {
  return request(`/projects/${projectId}/depth-estimation/analytic-signal`, { method: "POST", body: JSON.stringify(req) });
}

export function runSpectralDepth(projectId, req) {
  return request(`/projects/${projectId}/depth-estimation/spectral`, { method: "POST", body: JSON.stringify(req) });
}

export function runContactDetection(projectId, req) {
  return request(`/projects/${projectId}/contacts`, { method: "POST", body: JSON.stringify(req) });
}

// The readings joined to the national geology map, per rock unit
// (backend processing/geology_stats.py).
export function runGeologyStats(projectId, req) {
  return request(`/projects/${projectId}/geology-stats`, { method: "POST", body: JSON.stringify(req) });
}

export async function exportGeologyStatsCsv(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/geology-stats/csv`);
  downloadBlob(blob, filename);
}

export function runProspectivity(projectId, req) {
  return request(`/projects/${projectId}/prospectivity`, { method: "POST", body: JSON.stringify(req) });
}

export function getProspectivityOverlay(projectId, colormap) {
  const query = colormap ? `?colormap=${encodeURIComponent(colormap)}` : "";
  return request(`/projects/${projectId}/prospectivity/overlay${query}`);
}

export function getPowerSpectrum(projectId, req) {
  return request(`/projects/${projectId}/spectrum`, { method: "POST", body: JSON.stringify(req) });
}

export function uploadRepeatability(projectId, files, onProgress) {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  return uploadWithProgress(`/projects/${projectId}/upload/repeatability`, form, onProgress);
}

export function analyzeRepeatability(projectId) {
  return request(`/projects/${projectId}/repeatability/analyze`, { method: "POST" });
}

export function getLineProfile(projectId, lineId, value) {
  return request(`/projects/${projectId}/line-profile?line_id=${lineId}&value=${value}`);
}

export function getBaseTimeseries(projectId) {
  return request(`/projects/${projectId}/base/timeseries`);
}

export function applySmoothing(projectId, req) {
  return request(`/projects/${projectId}/smooth`, { method: "POST", body: JSON.stringify(req) });
}

export function scanStructureDistortion(projectId, req) {
  return request(`/projects/${projectId}/structure-scan`, { method: "POST", body: JSON.stringify(req) });
}

export function applySourceRemoval(projectId, req) {
  return request(`/projects/${projectId}/source-removal`, { method: "POST", body: JSON.stringify(req) });
}

export function scanAnomalyCandidates(projectId, req) {
  return request(`/projects/${projectId}/anomaly-candidates`, { method: "POST", body: JSON.stringify(req) });
}

export function setDisplayBoundary(projectId, polygon) {
  return request(`/projects/${projectId}/display-boundary`, { method: "POST", body: JSON.stringify({ polygon }) });
}

export function autoDisplayBoundary(projectId, bufferM) {
  return request(`/projects/${projectId}/display-boundary/auto`, {
    method: "POST",
    body: JSON.stringify({ buffer_m: bufferM }),
  });
}

export async function exportDisplayBoundary(projectId, format, name) {
  const query = new URLSearchParams({ format, name }).toString();
  const blob = await requestBlob(`/projects/${projectId}/display-boundary/export?${query}`);
  downloadBlob(blob, format === "shp" ? `${name}_shapefile.zip` : `${name}.kml`);
}

export function estimateOfflineTiles(req) {
  return request(`/tiles/estimate`, { method: "POST", body: JSON.stringify(req) });
}

export function downloadOfflineTiles(req) {
  return request(`/tiles/download`, { method: "POST", body: JSON.stringify(req) });
}

export function getOfflineTileStatus() {
  return request(`/tiles/status`);
}

export function registerLocalRaster(req) {
  return request(`/local-rasters/register`, { method: "POST", body: JSON.stringify(req) });
}

export function unregisterLocalRaster(layerId) {
  return request(`/local-rasters/${encodeURIComponent(layerId)}`, { method: "DELETE" });
}

export function pickLocalRasterFile() {
  return request(`/local-rasters/pick-file`, { method: "POST" });
}

export function registerLocalTileFolder(req) {
  return request(`/local-tiles/register`, { method: "POST", body: JSON.stringify(req) });
}

export function unregisterLocalTileFolder(layerId) {
  return request(`/local-tiles/${layerId}`, { method: "DELETE" });
}

export function pickLocalTileFolder() {
  return request(`/local-tiles/pick-folder`, { method: "POST" });
}

export function uploadOverlayImage(file) {
  const form = new FormData();
  form.append("file", file);
  return request(`/overlay-images`, { method: "POST", body: form });
}

// Project-scoped copy of an uploaded reference layer (e.g. geology map) so
// the chat assistant's sample_point tool can read real pixel values at a
// point - separate from uploadOverlayImage above, which only produces a
// display image for the map and is not tied to a project.
export const VECTOR_LAYER_EXTENSIONS = [".kml", ".kmz", ".geojson", ".json", ".csv", ".txt"];
export function isVectorLayerFile(name) {
  const n = (name || "").toLowerCase();
  return VECTOR_LAYER_EXTENSIONS.some((ext) => n.endsWith(ext));
}

export function uploadVectorLayer(file) {
  const form = new FormData();
  form.append("file", file);
  return request(`/vector-layers`, { method: "POST", body: form });
}

export function uploadReferenceLayer(projectId, file) {
  const form = new FormData();
  form.append("file", file);
  return request(`/projects/${projectId}/reference-layers`, { method: "POST", body: form });
}

// The layer manager's list (order, opacity, visibility, paths) mirrored to
// the project, so saving or autosaving the project keeps its layers.
export function setReferenceLayerState(projectId, layers) {
  return request(`/projects/${projectId}/reference-layers/state`, { method: "PUT", body: JSON.stringify({ layers }), untracked: true });
}

// Long operations the backend is running, and a request to stop one
// (magcore/progress.py). Cancelling is itself untracked so it does not
// keep the progress bar alive.
export function listJobs() {
  return request("/jobs");
}

export function cancelJob(jobId) {
  return request(`/jobs/${jobId}/cancel`, { method: "POST", untracked: true });
}

export function deleteReferenceLayer(projectId, name) {
  return request(`/projects/${projectId}/reference-layers/${encodeURIComponent(name)}`, { method: "DELETE" });
}

export function sendChatMessage(projectId, message, history) {
  return request(`/projects/${projectId}/chat`, { method: "POST", body: JSON.stringify({ message, history }) });
}

// The same turn as a stream: onEvent gets {type: "text", delta},
// {type: "tool", name, input} and finally {type: "done", reply, tool_calls,
// stop_reason, usage}. The body is newline-delimited JSON, read as it
// arrives so the answer appears while it is being written. Resolves with
// the "done" event; an "error" event or a non-2xx status rejects.
export async function streamChatMessage(projectId, message, history, onEvent) {
  const res = await fetch(`${BASE}/projects/${projectId}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, history }),
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      // keep statusText
    }
    throw new Error(detail);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let done = null;
  const handle = (line) => {
    if (!line.trim()) return;
    const event = JSON.parse(line);
    if (event.type === "error") throw new Error(event.message);
    if (event.type === "done") done = event;
    onEvent?.(event);
  };
  for (;;) {
    const { value, done: finished } = await reader.read();
    if (finished) break;
    buffer += decoder.decode(value, { stream: true });
    let newline;
    while ((newline = buffer.indexOf("\n")) >= 0) {
      handle(buffer.slice(0, newline));
      buffer = buffer.slice(newline + 1);
    }
  }
  handle(buffer + decoder.decode());
  if (!done) throw new Error("응답이 중간에 끊겼습니다. 다시 시도하세요.");
  return done;
}

export function sampleOverlayValue(projectId, lat, lon) {
  return request(`/projects/${projectId}/overlay/sample`, { method: "POST", body: JSON.stringify({ lat, lon }) });
}

export function listGeologyUnits(projectId) {
  return request(`/projects/${projectId}/geology/units`);
}

export function addGeologyUnit(projectId, unit) {
  return request(`/projects/${projectId}/geology/units`, { method: "POST", body: JSON.stringify(unit) });
}

export function updateGeologyUnit(projectId, unitId, patch) {
  return request(`/projects/${projectId}/geology/units/${unitId}`, { method: "PATCH", body: JSON.stringify(patch) });
}

export function deleteGeologyUnit(projectId, unitId) {
  return request(`/projects/${projectId}/geology/units/${unitId}`, { method: "DELETE" });
}

export function uploadDem(projectId, file) {
  const form = new FormData();
  form.append("file", file);
  return request(`/projects/${projectId}/upload/dem`, { method: "POST", body: form });
}

export function clearDem(projectId) {
  return request(`/projects/${projectId}/dem`, { method: "DELETE" });
}

export function runInversion(projectId, params) {
  return request(`/projects/${projectId}/inversion`, { method: "POST", body: JSON.stringify(params) });
}

export function getInversionSlice(projectId, req) {
  return request(`/projects/${projectId}/inversion/slice`, { method: "POST", body: JSON.stringify(req) });
}

export function getInversionSection(projectId, req) {
  return request(`/projects/${projectId}/inversion/section`, { method: "POST", body: JSON.stringify(req) });
}

export function getInversionVolume(projectId, threshold, thresholdMax) {
  const params = new URLSearchParams();
  if (threshold != null) params.set("threshold", threshold);
  if (thresholdMax != null) params.set("threshold_max", thresholdMax);
  const q = params.toString() ? `?${params.toString()}` : "";
  return request(`/projects/${projectId}/inversion/volume${q}`);
}

export function getInversionBoxFaces(projectId, topLayerIndex) {
  const params = new URLSearchParams();
  if (topLayerIndex != null) params.set("top_layer_index", topLayerIndex);
  const q = params.toString() ? `?${params.toString()}` : "";
  return request(`/projects/${projectId}/inversion/box_faces${q}`);
}

export function getInversionSlice3D(projectId, req) {
  return request(`/projects/${projectId}/inversion/slice_3d`, { method: "POST", body: JSON.stringify(req) });
}

async function requestBlob(path, options = {}) {
  // exports recompute the grid, so they count as work in progress too
  const tracked = options.method && options.method !== "GET";
  if (tracked) setBusy(+1);
  try {
    return await requestBlobInner(path, options);
  } finally {
    if (tracked) setBusy(-1);
  }
}

async function requestBlobInner(path, options) {
  const res = await fetch(`${BASE}${path}`, {
    headers: options.body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    } catch {
      // ignore, keep statusText
    }
    throw new Error(detail);
  }
  return res.blob();
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// Purely client-side (no backend round-trip needed - the data is already
// in frontend state) - used for the display-boundary polygon so it can be
// saved to a file and re-loaded later or reused across projects.
export function downloadJson(data, filename) {
  downloadBlob(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }), filename);
}

// The coordinate system grid and point exports leave in (components/
// ExportOptions.jsx sets it). null = each format's default: the project's
// CRS for GeoTIFF / Surfer / GeoPackage, longitude-latitude for XYZ text.
let exportEpsg = null;
export function setExportCrs(epsg) {
  exportEpsg = epsg;
}
function withExportCrs(req) {
  return exportEpsg == null ? req : { ...req, export_epsg: exportEpsg };
}

export async function exportGridGpkg(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/grid/gpkg`, { method: "POST", body: JSON.stringify(withExportCrs(req)) });
  downloadBlob(blob, filename);
}

export async function exportTransformGpkg(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/transform/gpkg`, { method: "POST", body: JSON.stringify(withExportCrs(req)) });
  downloadBlob(blob, filename);
}

export async function exportPointsGeosoftXyz(projectId, epsg, filename) {
  const blob = await requestBlob(`/projects/${projectId}/points/geosoft-xyz${epsg ? `?epsg=${epsg}` : ""}`);
  downloadBlob(blob, filename);
}

export async function exportPointsGpkg(projectId, epsg, filename) {
  const blob = await requestBlob(`/projects/${projectId}/points/gpkg${epsg ? `?epsg=${epsg}` : ""}`);
  downloadBlob(blob, filename);
}

export async function exportGridGeotiff(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/grid/geotiff`, { method: "POST", body: JSON.stringify(withExportCrs(req)) });
  downloadBlob(blob, filename);
}

export async function exportTransformGeotiff(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/transform/geotiff`, { method: "POST", body: JSON.stringify(withExportCrs(req)) });
  downloadBlob(blob, filename);
}

export async function exportGridXyz(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/grid/xyz`, { method: "POST", body: JSON.stringify(withExportCrs(req)) });
  downloadBlob(blob, filename);
}

export async function exportTransformXyz(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/transform/xyz`, { method: "POST", body: JSON.stringify(withExportCrs(req)) });
  downloadBlob(blob, filename);
}

export async function exportPointsCsv(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/points/csv`);
  downloadBlob(blob, filename);
}

export async function exportTargetsCsv(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/target-detection/csv`);
  downloadBlob(blob, filename);
}

export async function exportTargetsShapefile(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/target-detection/shapefile`);
  downloadBlob(blob, filename);
}

export async function exportGridGrd(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/grid/grd`, { method: "POST", body: JSON.stringify(withExportCrs(req)) });
  downloadBlob(blob, filename);
}

export async function exportTransformGrd(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/transform/grd`, { method: "POST", body: JSON.stringify(withExportCrs(req)) });
  downloadBlob(blob, filename);
}

export async function exportPolygonBln(projectId, polygon, filename) {
  const blob = await requestBlob(`/projects/${projectId}/export/bln`, { method: "POST", body: JSON.stringify({ polygon }) });
  downloadBlob(blob, filename);
}

export async function exportInversionSliceGeotiff(projectId, req, filename) {
  const blob = await requestBlob(`/projects/${projectId}/inversion/slice/geotiff`, { method: "POST", body: JSON.stringify(req) });
  downloadBlob(blob, filename);
}

export async function exportInversionResult(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/inversion/export`);
  downloadBlob(blob, filename);
}

export async function exportNearestIntermagnetCsv(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/base/intermagnet/nearest/csv`);
  downloadBlob(blob, filename);
}

export async function exportInversionCsv(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/inversion/export/csv`);
  downloadBlob(blob, filename);
}

export function importInversionResult(projectId, file) {
  const form = new FormData();
  form.append("file", file);
  return request(`/projects/${projectId}/inversion/import`, { method: "POST", body: form });
}

export async function saveProject(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/save`);
  downloadBlob(blob, filename);
}

export async function exportReport(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/report`);
  downloadBlob(blob, filename);
}

// The same report with its figures: "docx", "html" (prints to PDF from the
// browser) or "pdf" (the figures with a summary page).
export async function exportReportDocument(projectId, format, filename) {
  const blob = await requestBlob(`/projects/${projectId}/report/${format}`);
  downloadBlob(blob, filename);
}

// Projects the backend saved by itself (backend/app/autosave.py), so a
// session that ended in a crash or a closed window can be picked up
// again instead of being re-uploaded and re-edited from scratch.
export function listAutosaves() {
  return request(`/projects/autosaves`);
}

// Pick a project up by id: from the server's memory if it is still
// loaded, from its autosaved bundle if the server was restarted.
export function openProject(projectId) {
  return request(`/projects/${encodeURIComponent(projectId)}/open`, { method: "POST" });
}

export function restoreAutosave(projectId) {
  return request(`/projects/autosaves/${projectId}/restore`, { method: "POST" });
}

export function deleteAutosave(projectId) {
  return request(`/projects/autosaves/${projectId}`, { method: "DELETE" });
}

// Stretches the survey flew twice, and the per-flight levels solved from
// them (backend processing/repeat_passes.py).
export function analyzeRepeatPasses(projectId, req) {
  return request(`/projects/${projectId}/repeat-passes`, { method: "POST", body: JSON.stringify(req || {}) });
}

// Survey design (before there is any data, so not project-scoped): line
// spacing and detectability for a target, and a flight plan over an area.
export function recommendSurveyDesign(req) {
  return request("/survey-design/recommend", { method: "POST", body: JSON.stringify(req), untracked: true });
}

export function planFlight(req) {
  return request("/survey-design/plan", { method: "POST", body: JSON.stringify(req), untracked: true });
}

export async function downloadFlightPlanKml(req, filename) {
  const blob = await requestBlob("/survey-design/plan/kml", { method: "POST", body: JSON.stringify(req) });
  downloadBlob(blob, filename);
}

// Block levelling: the uploaded files as blocks, the difference between two
// blocks over their shared ground, and applying / removing it.
export function getBlockFiles(projectId) {
  return request(`/projects/${projectId}/block-leveling/files`);
}

export function estimateBlockShift(projectId, req) {
  return request(`/projects/${projectId}/block-leveling/estimate`, { method: "POST", body: JSON.stringify(req) });
}

export function applyBlockShift(projectId, req) {
  return request(`/projects/${projectId}/block-leveling/apply`, { method: "POST", body: JSON.stringify(req) });
}

export function applyRepeatPassLeveling(projectId, req) {
  return request(`/projects/${projectId}/repeat-passes/apply`, { method: "POST", body: JSON.stringify(req || {}) });
}

// Sensor height correction: the state of it (with its ground checks), and
// apply / reset. The terrain model goes with the request when one is
// chosen; without it the backend uses the project's DEM.
export function getSensorHeight(projectId) {
  return request(`/projects/${projectId}/sensor-height`);
}

export function applySensorHeight(projectId, { mode = "apply", file = null, resting_offset_m = 0, exclude_sea_level = true } = {}) {
  const form = new FormData();
  form.append("mode", mode);
  form.append("resting_offset_m", String(resting_offset_m));
  form.append("exclude_sea_level", exclude_sea_level ? "true" : "false");
  if (file) form.append("file", file);
  return request(`/projects/${projectId}/sensor-height/apply`, { method: "POST", body: form });
}

// Flight-height normalisation: the altitude spread and the state of the
// normalisation (cheap), and the fit-and-apply / reset (a minute or two on
// a large survey).
export function getHeightNormalization(projectId) {
  return request(`/projects/${projectId}/height-normalization`);
}

export function applyHeightNormalization(projectId, req) {
  return request(`/projects/${projectId}/height-normalization/apply`, { method: "POST", body: JSON.stringify(req || {}) });
}

// The operator's structure-or-geology calls on anomaly candidates, kept
// by position so a re-scan does not lose them (backend store.py::
// set_candidate_note).
export function listCandidateNotes(projectId) {
  return request(`/projects/${projectId}/candidate-notes`);
}

export function setCandidateNote(projectId, note) {
  return request(`/projects/${projectId}/candidate-notes`, { method: "POST", body: JSON.stringify(note) });
}

export async function exportCandidateNotesCsv(projectId, filename) {
  const blob = await requestBlob(`/projects/${projectId}/candidate-notes/csv`);
  downloadBlob(blob, filename);
}

export function loadProject(projectId, file) {
  const form = new FormData();
  form.append("file", file);
  return request(`/projects/${projectId}/load`, { method: "POST", body: form });
}

// Which commit the connected backend is actually running - lets the UI
// show this directly, since "이미 고친 버그가 재현된다" reports have
// repeatedly turned out to be a stale run.bat build rather than a real
// regression (see main.py::_detect_running_version).
export function getVersion() {
  return request("/version");
}
