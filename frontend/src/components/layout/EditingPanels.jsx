import { useMemo } from "react";
import * as api from "../../api";
import { useApp } from "../../AppContext";
import { lineExclusionState } from "../../lib/lineExclusion";
import AnomalyCandidatePanel from "../AnomalyCandidatePanel";
import BlockLevelingPanel from "../BlockLevelingPanel";
import FlightPathEditor from "../FlightPathEditor";
import HeightNormalizationPanel from "../HeightNormalizationPanel";
import LayerManager from "../LayerManager";
import LineEditor from "../LineEditor";
import SensorHeightPanel from "../SensorHeightPanel";
import RepeatPassPanel from "../RepeatPassPanel";
import StructureDistortionPanel from "../StructureDistortionPanel";

// Right column, after the legend: what changes the data after processing -
// the height corrections and the block and repeat-pass levelling (5-0 to
// 5-3), line and point editing, anomaly candidates and ground structures -
// and the reference layers.
// A region of App's screen; it reads App's state with useApp().
export default function EditingPanels() {
  const {
    candidateApplying, candidateError, candidateParams, candidateResult, candidateRunning, candidateShow,
    drawAction, drawMode, editablePoints, exitAllDrawModes, exportingBln, flightPathEditorOpen,
    handleApplyCandidateSmoothing, handleApplyStructureSmoothing, handleError, handleExportBln,
    handleManualExcludePointIds, handleMoveOverlay, handlePickRasterFile, handlePickTileFolder,
    handleRegisterLocalRaster, handleRegisterLocalTileFolder, handleRemoveOverlay, handleResetAllSmoothing,
    handleResetManual, handleRunAnomalyCandidates, handleRunStructureScan, handleSetCandidateNote,
    handleSetOverlayOpacity, handleShowLineProfile, handleSourceRemovalHistory, handleToggleCandidate,
    handleToggleLines, handleToggleOverlayVisible, handleToggleStructureAnomaly,
    handleToggleStructurePolygon, handleUndoSmoothing, handleUploadOverlayImage, lastDrawnPolygon,
    lastRemovalAdded, lineProfileLoadingId, overlayError, overlayLayers, overlayUploading, points, pointsLoading,
    processParams, processSummary, projectId, handleCorrectionApplied, removalMethod, removalWorking, saveFilename,
    selectedCandidateIndices, selectedStructureAnomalyIndices, selectedStructurePolygonIndices,
    setCandidateParams, setCandidateShow, setDrawAction, setDrawMode, setError, setFlightPathEditorOpen,
    setFlyToTarget, setProcessParams, setRemovalMethod, setSelectedCandidateIndices,
    setShowLineLabels, setShowPointsOverGrid, setShowRampPoints, setSmoothDrawMode, setStructureScanParams,
    setStructureScanShow, showGeneratedLayer, showLineLabels, showPointsOverGrid, showRampPoints,
    smoothDrawMode, smoothHistory, smoothing, structureScanApplying, structureScanError, structureScanParams,
    structureScanResult, structureScanRunning, structureScanShow, tileFolderError, tileFolderRegistering,
    handleSelectRun, runSelectEnabled, selectedRun, setRunSelectEnabled, setSelectedRun,
  } = useApp();

  // which lines are switched off, as the points themselves say (lib/lineExclusion.js)
  const lineState = useMemo(() => lineExclusionState(points), [points]);

  // The four corrections below rewrite the point values, whether applied or
  // taken back: handleCorrectionApplied also takes the grid image made from
  // the old values off the map and says to make it again.
  return (
    <>
      <SensorHeightPanel
        projectId={projectId}
        processSummary={processSummary}
        onApplied={handleCorrectionApplied}
        onError={handleError}
      />

      <HeightNormalizationPanel
        projectId={projectId}
        processSummary={processSummary}
        onApplied={handleCorrectionApplied}
        onError={handleError}
      />

      <BlockLevelingPanel
        projectId={projectId}
        processSummary={processSummary}
        onApplied={handleCorrectionApplied}
        onError={handleError}
      />

      <RepeatPassPanel
        projectId={projectId}
        processSummary={processSummary}
        onShowMap={showGeneratedLayer}
        onApplied={handleCorrectionApplied}
        onError={handleError}
      />

      <h2 style={{ fontSize: 13, margin: "4px 0 10px 0" }}>7. 수동 측선 편집</h2>
      <LineEditor
        lines={processSummary?.lines}
        linesOff={lineState.off}
        linesPartlyOff={lineState.partial}
        onToggleLines={handleToggleLines}
        drawMode={drawMode}
        drawAction={drawAction}
        onSetDrawAction={setDrawAction}
        onToggleDrawMode={() => {
          const next = !drawMode;
          exitAllDrawModes();
          if (next) setDrawMode(true);
        }}
        smoothDrawMode={smoothDrawMode}
        onToggleSmoothDrawMode={() => {
          const next = !smoothDrawMode;
          exitAllDrawModes();
          if (next) setSmoothDrawMode(true);
        }}
        smoothing={smoothing}
        nSmoothedActions={smoothHistory.length}
        nSmoothedPoints={processSummary?.n_manual_smoothed || 0}
        onUndoSmoothing={handleUndoSmoothing}
        onResetAllSmoothing={handleResetAllSmoothing}
        removalMethod={removalMethod}
        setRemovalMethod={setRemovalMethod}
        nSourceRemovals={(processSummary?.source_removals || []).length}
        onUndoSourceRemoval={() => handleSourceRemovalHistory("undo")}
        onResetSourceRemovals={() => handleSourceRemovalHistory("reset")}
        onResetManual={handleResetManual}
        runSelectEnabled={runSelectEnabled}
        onToggleRunSelect={(on) => {
          setRunSelectEnabled(on);
          if (!on) setSelectedRun(null);
        }}
        transit={processSummary?.transit}
        onSelectRun={(runId) => {
          exitAllDrawModes();
          handleSelectRun(runId);
        }}
        selectedRunId={selectedRun?.runId}
        nManualIncluded={processSummary?.n_manual_included}
        nManualExcluded={processSummary?.n_manual_excluded}
        overlapFor={(lineId) =>
          (processSummary?.line_overlaps?.decisions || []).find((d) => d.line_id === lineId)
        }
        overlapOverrides={processParams?.line_params?.overlap_overrides}
        onToggleOverlap={(lineId, keep) => {
          // The choice for this line on the next processing run; the rest
          // keep whatever the automatic comparison decided. Nothing changes
          // until then, which the badge and the line under the list say.
          setProcessParams((p) => ({
            ...p,
            line_params: {
              ...p.line_params,
              overlap_overrides: { ...(p.line_params.overlap_overrides || {}), [lineId]: keep },
            },
          }));
          setError(null);
        }}
        showPointsOverGrid={showPointsOverGrid}
        onToggleShowPointsOverGrid={setShowPointsOverGrid}
        showLineLabels={showLineLabels}
        onToggleShowLineLabels={setShowLineLabels}
        onShowLineProfile={handleShowLineProfile}
        lineProfileLoadingId={lineProfileLoadingId}
        onOpenFlightPathEditor={() => setFlightPathEditorOpen(true)}
        onExportBln={handleExportBln}
        exportingBln={exportingBln}
        canExportBln={!!lastDrawnPolygon}
        showRampPoints={showRampPoints}
        onToggleShowRampPoints={setShowRampPoints}
      />

      <h2 style={{ fontSize: 13, margin: "16px 0 10px 0" }}>7-1. 이상 후보 표시 후 수동 제거 (편집 모드)</h2>
      <AnomalyCandidatePanel
        ready={!!processSummary}
        params={candidateParams}
        setParams={setCandidateParams}
        onRun={handleRunAnomalyCandidates}
        running={candidateRunning}
        result={candidateResult}
        error={candidateError}
        showOnMap={candidateShow}
        setShowOnMap={setCandidateShow}
        selectedIndices={selectedCandidateIndices}
        onToggle={handleToggleCandidate}
        onSelectAll={() =>
          setSelectedCandidateIndices(new Set((candidateResult?.candidates || []).map((_c, i) => i)))
        }
        onSelectClean={() =>
          setSelectedCandidateIndices(
            new Set(
              (candidateResult?.candidates || []).flatMap((c, i) => (c.single_line || c.at_coverage_edge ? [] : [i]))
            )
          )
        }
        onClearSelection={() => setSelectedCandidateIndices(new Set())}
        onSetNote={handleSetCandidateNote}
        onExportNotes={() =>
          api.exportCandidateNotesCsv(projectId, `${saveFilename || "project"}_candidate_decisions.csv`).catch(handleError)
        }
        onFocusCandidate={(c) => setFlyToTarget({ lat: c.lat, lon: c.lon, nonce: Date.now() })}
        onApplySelected={handleApplyCandidateSmoothing}
        applying={candidateApplying}
        removalMethod={removalMethod}
        setRemovalMethod={setRemovalMethod}
        sourceRemovals={processSummary?.source_removals || []}
        lastRemovalAdded={lastRemovalAdded}
        onUndoSourceRemoval={() => handleSourceRemovalHistory("undo")}
        onResetSourceRemovals={() => handleSourceRemovalHistory("reset")}
        removalWorking={removalWorking}
      />

      <h2 style={{ fontSize: 13, margin: "16px 0 10px 0" }}>7-2. 지상구조물 왜곡 자동탐지 (OSM + 신호분석)</h2>
      <StructureDistortionPanel
        ready={!!processSummary}
        params={structureScanParams}
        setParams={setStructureScanParams}
        onRun={handleRunStructureScan}
        running={structureScanRunning}
        result={structureScanResult}
        error={structureScanError}
        showOnMap={structureScanShow}
        setShowOnMap={setStructureScanShow}
        selectedPolygonIndices={selectedStructurePolygonIndices}
        onTogglePolygon={handleToggleStructurePolygon}
        selectedAnomalyIndices={selectedStructureAnomalyIndices}
        onToggleAnomaly={handleToggleStructureAnomaly}
        onApplySelected={handleApplyStructureSmoothing}
        applying={structureScanApplying}
      />

      {flightPathEditorOpen && (
        <FlightPathEditor
          points={editablePoints}
          loading={pointsLoading}
          lines={processSummary?.lines}
          onApply={handleManualExcludePointIds}
          onClose={() => setFlightPathEditorOpen(false)}
        />
      )}

      <h2 style={{ fontSize: 13, margin: "16px 0 10px 0" }}>12. 참조 레이어 (GeoTIFF · KML/KMZ · GeoJSON · CSV)</h2>
      <LayerManager
        layers={overlayLayers}
        onUpload={handleUploadOverlayImage}
        onToggleVisible={handleToggleOverlayVisible}
        onSetOpacity={handleSetOverlayOpacity}
        onMove={handleMoveOverlay}
        onRemove={handleRemoveOverlay}
        uploading={overlayUploading}
        error={overlayError}
        onRegisterTileFolder={handleRegisterLocalTileFolder}
        tileFolderRegistering={tileFolderRegistering}
        tileFolderError={tileFolderError}
        onPickTileFolder={handlePickTileFolder}
        onRegisterRaster={handleRegisterLocalRaster}
        onPickRasterFile={handlePickRasterFile}
      />
    </>
  );
}
