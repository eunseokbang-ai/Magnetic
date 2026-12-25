import DroneUploadSection from "./workflow/DroneUploadSection";
import BaseStationSection from "./workflow/BaseStationSection";
import HeadingCalibrationSection from "./workflow/HeadingCalibrationSection";
import ProcessingSection from "./workflow/ProcessingSection";
import MapValueSection from "./workflow/MapValueSection";
import GriddingSection from "./workflow/GriddingSection";
import DerivedGridSection from "./workflow/DerivedGridSection";
import BasemapSection from "./workflow/BasemapSection";
import { useApp } from "../AppContext";
import { sectionStyle } from "./workflow/shared";

export default function WorkflowSteps() {
  const { error, setError } = useApp();

  return (
    <div>
      {error && (
        // Stays at the top of the panel however far it is scrolled: the
        // button that failed is usually a screen or two further down, and
        // the message used to be left behind at the very top.
        <div
          data-testid="app-error"
          role="alert"
          style={{
            ...sectionStyle, position: "sticky", top: 0, zIndex: 5, padding: "8px 10px", background: "#fef2f2",
            color: "#dc2626", fontSize: 12, borderColor: "#f3b4b4", boxShadow: "0 2px 6px rgba(0,0,0,0.15)",
            display: "flex", gap: 8, alignItems: "flex-start",
          }}
        >
          <span style={{ flex: 1, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{error}</span>
          <button
            onClick={() => setError(null)}
            title="이 메시지 닫기"
            aria-label="오류 메시지 닫기"
            style={{ border: "none", background: "transparent", color: "#dc2626", cursor: "pointer", fontSize: 14, lineHeight: 1, padding: 0 }}
          >
            ✕
          </button>
        </div>
      )}

      <DroneUploadSection />

      <BaseStationSection />

      <HeadingCalibrationSection />

      <ProcessingSection />

      <MapValueSection />

      <GriddingSection />

      <DerivedGridSection />

      <BasemapSection />
    </div>
  );
}
