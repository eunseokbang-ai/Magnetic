import { Suspense } from "react";
import { useApp } from "../../AppContext";
import { toggleButtonStyle } from "../../appDefaults";
import BaseStationView from "../BaseStationView";
import InversionSectionView from "../InversionSectionView";
import LineProfileView from "../LineProfileView";
import MapView from "../MapView";
import NearestIntermagnetComparisonView from "../NearestIntermagnetComparisonView";
import RunSelectionCard from "../RunSelectionCard";
import { InversionVolumeView } from "./shared";

// The middle of the screen: the map, and whichever view is open over its lower
// part - the 3D inversion volume, a section, a line profile, the base station
// record, the observatory comparison.
// A region of App's screen; it reads App's state with useApp().
export default function MapArea() {
  const {
    asDepthResult, baseTimeseries, boundaryMode, boundaryPolygon, boxFacesData, boxFacesLoading,
    boxTopLayerIndex, candidateResult, candidateShow, cmapName, confidenceOverlay, contactResult, drawMode,
    editablePoints, eulerResult, flyToTarget, geologyDrawMode, geologyOpacity, geologyStatsResult, geologyUnits,
    gridOpacity, handleAddVolumeSlice, handleApplySmoothing, handleBoundaryDrawn, handleInspectClick,
    handleLoadBoxFaces, handleMapBoundsChange, handleMapShapeDrawn, handleMeasureShapeDrawn,
    handleRemoveVolumeSlice, handleUpdateVolumeSlice, inspectMode, inspectPoints, inversionSummary,
    lastCustomSectionPath, legendRange, lineProfileData, lineamentResult, measureMode, measurements,
    multiscaleResult, nearestIntermagnetComparison, overlay, overlayLayers, processSummary,
    prospectivityOverlay, prospectivityResult, removalMethod, sectionDrawMode, sectionResult,
    selectedCandidateIndices, selectedStructureAnomalyIndices, selectedStructurePolygonIndices,
    setBaseTimeseries, setHoverPoint, setLeftSidebarOpen, setLineProfileData,
    setNearestIntermagnetComparison, setRightSidebarOpen, setSectionResult, setVolumeData, setVolumeOpacity,
    showAsDepth, showConfidenceOverlay, showContacts, showContours, showDetectedTargets, showEulerSolutions,
    showGeologyUnits, showLineLabels, showLineaments, showMultiscaleLayer, showPointsOverGrid,
    showProspectivityOverlay, showProspectivityTargets, showTiltDepth, smoothDrawMode, smoothing,
    structureScanResult, structureScanShow, targetDetectionResult, tiltDepthResult, valueField, volumeData,
    volumeOpacity, volumeSlices, handleMapPointClick, handleRunAction, handleShowLineProfile, runActionBusy,
    runSelectEnabled, selectedRun, selectedRunInfo, setSelectedRun, mapFitNonce, regridNotice,
    reprocessNotice, shownResult,
  } = useApp();

  // a click on a survey point selects its stretch of flight - unless
  // another map tool is waiting for clicks of its own
  const otherToolActive = drawMode || sectionDrawMode || smoothDrawMode || geologyDrawMode || inspectMode || !!measureMode || boundaryMode;

  return (
    <div style={{ flex: 1, position: "relative", minWidth: 0 }}>
      <div style={{ position: "absolute", top: 60, left: 8, zIndex: 1200, display: "flex", gap: 6 }}>
        <button className="app-sidebar-toggle" onClick={() => setLeftSidebarOpen((v) => !v)} style={toggleButtonStyle} title="자료 처리 패널 열기/닫기">
          ☰
        </button>
      </div>
      <div style={{ position: "absolute", top: 60, right: 8, zIndex: 1200, display: "flex", gap: 6 }}>
        <button className="app-sidebar-toggle" onClick={() => setRightSidebarOpen((v) => !v)} style={toggleButtonStyle} title="지도 도구 패널 열기/닫기">
          🛠
        </button>
      </div>
      {(reprocessNotice || regridNotice || processSummary?.stale_results?.length > 0 || processSummary?.edit_notices?.length > 0) && (
        <div
          data-testid="data-notices"
          style={{
            position: "absolute", top: 8, left: "50%", transform: "translateX(-50%)", zIndex: 1200, maxWidth: "70%",
            background: "#fff7e6", border: "1px solid #e0b252", borderRadius: 6, padding: "6px 10px", fontSize: 12,
            color: "#7a4b00", boxShadow: "0 1px 4px rgba(0,0,0,0.25)",
          }}
        >
          {/* what the screen itself knows is out of date: the processed values, the grid image */}
          {reprocessNotice && <div>⚠ {reprocessNotice}</div>}
          {regridNotice && <div>⚠ {regridNotice}</div>}
          {processSummary?.stale_results?.length > 0 && (
            <div>
              ⚠ 측점 자료가 바뀐 뒤 다시 계산하지 않은 결과: <b>{processSummary.stale_results.map((r) => r.label).join(", ")}</b> — 지도·보고서에
              나오는 이 결과들은 바뀌기 전 자료로 계산한 것입니다. 다시 실행하세요.
            </div>
          )}
          {(processSummary?.edit_notices || []).map((note, i) => (
            <div key={i}>ℹ {note}</div>
          ))}
        </div>
      )}
      <MapView
        geologyOpacity={geologyOpacity}
        points={editablePoints}
        colorRange={legendRange}
        cmapName={cmapName}
        overlay={overlay}
        showContours={showContours}
        gridOpacity={gridOpacity}
        confidenceOverlay={showConfidenceOverlay ? confidenceOverlay : null}
        showPointsOverGrid={showPointsOverGrid}
        overlayLayers={overlayLayers}
        lines={processSummary?.lines}
        showLineLabels={showLineLabels}
        onHoverPoint={setHoverPoint}
        onPointClick={handleMapPointClick}
        pointsClickable={runSelectEnabled && !otherToolActive}
        selectedRunLatLngs={selectedRunInfo?.latlngs}
        selectedRunFit={!!selectedRun?.fit}
        selectedRunFitKey={selectedRun?.nonce}
        drawMode={drawMode || sectionDrawMode || smoothDrawMode || geologyDrawMode}
        drawShapeType={sectionDrawMode ? "polyline" : "polygon"}
        onShapeDrawn={handleMapShapeDrawn}
        eulerSolutions={showEulerSolutions ? eulerResult?.solutions : null}
        detectedTargets={showDetectedTargets ? targetDetectionResult?.targets : null}
        multiscaleEdgePoints={showMultiscaleLayer ? multiscaleResult?.points : null}
        lineaments={showLineaments ? lineamentResult?.lineaments : null}
        tiltDepthPoints={showTiltDepth ? tiltDepthResult?.points : null}
        analyticSignalDepthPoints={showAsDepth ? asDepthResult?.points : null}
        contacts={showContacts ? contactResult?.contacts : null}
        geologyUnits={showGeologyUnits ? geologyStatsResult?.geojson : null}
        inversionBlocks={geologyUnits}
        prospectivityTargets={showProspectivityTargets ? prospectivityResult?.targets : null}
        prospectivityOverlay={showProspectivityOverlay ? prospectivityOverlay : null}
        onBoundsChange={handleMapBoundsChange}
        overlayKind={shownResult}
        fitKey={mapFitNonce}
        inspectMode={inspectMode}
        inspectPoints={inspectPoints}
        onInspectClick={handleInspectClick}
        measureMode={measureMode}
        measurements={measurements}
        onMeasureShapeDrawn={handleMeasureShapeDrawn}
        anomalyCandidateResult={candidateShow ? candidateResult : null}
        anomalyCandidateRemovalMethod={removalMethod}
        selectedAnomalyCandidateIndices={selectedCandidateIndices}
        structureScanResult={structureScanShow ? structureScanResult : null}
        selectedStructurePolygonIndices={selectedStructurePolygonIndices}
        selectedStructureAnomalyIndices={selectedStructureAnomalyIndices}
        boundaryMode={boundaryMode}
        boundaryPolygon={boundaryPolygon}
        onBoundaryDrawn={handleBoundaryDrawn}
        flyToTarget={flyToTarget}
      />
      <RunSelectionCard
        run={otherToolActive ? null : selectedRunInfo}
        busy={runActionBusy}
        onAction={handleRunAction}
        onShowProfile={handleShowLineProfile}
        onClose={() => setSelectedRun(null)}
      />
      {volumeData && (
        <Suspense
          fallback={
            <div
              style={{
                position: "absolute",
                inset: 0,
                background: "rgba(255,255,255,0.9)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 14,
                color: "#4a3d28",
              }}
            >
              3D 뷰어 불러오는 중...
            </div>
          }
        >
          <InversionVolumeView
            data={volumeData}
            onClose={() => setVolumeData(null)}
            boxData={boxFacesData}
            boxTopLayerIndex={boxTopLayerIndex}
            onBoxTopLayerIndexChange={handleLoadBoxFaces}
            boxLoading={boxFacesLoading}
            nLayers={inversionSummary?.n_layers}
            slices={volumeSlices}
            onAddSlice={handleAddVolumeSlice}
            onRemoveSlice={handleRemoveVolumeSlice}
            onUpdateSlice={handleUpdateVolumeSlice}
            customSliceAvailable={!!lastCustomSectionPath}
            opacity={volumeOpacity}
            onOpacityChange={setVolumeOpacity}
          />
        </Suspense>
      )}
      {!volumeData && sectionResult && <InversionSectionView data={sectionResult} onClose={() => setSectionResult(null)} />}
      {!volumeData && !sectionResult && lineProfileData && (
        <LineProfileView
          data={lineProfileData}
          valueLabel={valueField === "anomaly" ? "자력 이상 (nT)" : "TMI (nT)"}
          onClose={() => setLineProfileData(null)}
          onApplySmoothing={handleApplySmoothing}
          smoothing={smoothing}
        />
      )}
      {!volumeData && !sectionResult && !lineProfileData && baseTimeseries && (
        <BaseStationView data={baseTimeseries} onClose={() => setBaseTimeseries(null)} />
      )}
      {!volumeData && !sectionResult && !lineProfileData && !baseTimeseries && nearestIntermagnetComparison && (
        <NearestIntermagnetComparisonView
          data={nearestIntermagnetComparison}
          onClose={() => setNearestIntermagnetComparison(null)}
        />
      )}
    </div>
  );
}
