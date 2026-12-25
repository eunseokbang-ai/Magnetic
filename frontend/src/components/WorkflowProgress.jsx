import { workflowStatus } from "../lib/workflowProgress";

// Which steps are done and which is next is worked out in
// lib/workflowProgress.js. `noBaseMode` is "베이스 자료 없이 진행": the base
// step then counts as settled instead of staying "next" for ever.
export default function WorkflowProgress({ droneSummary, baseSummary, processSummary, overlay, inversionSummary, eulerResult, noBaseMode, onStepClick }) {
  const { steps } = workflowStatus({ droneSummary, baseSummary, processSummary, overlay, inversionSummary, eulerResult, noBaseMode });

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 4, marginBottom: 12, fontSize: 11 }}>
      {steps.map((s, i) => {
        const isDone = s.done;
        const isCurrent = s.current;
        return (
          <div
            key={s.key}
            onClick={() => onStepClick && onStepClick(s.sectionId)}
            title="클릭하면 해당 단계로 이동합니다"
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              cursor: onStepClick ? "pointer" : "default",
              borderRadius: 4,
              padding: "2px 4px",
              marginLeft: -4,
            }}
            onMouseEnter={(e) => onStepClick && (e.currentTarget.style.background = "#eef2ff")}
            onMouseLeave={(e) => (e.currentTarget.style.background = "transparent")}
          >
            <div
              style={{
                width: 16,
                height: 16,
                borderRadius: "50%",
                flexShrink: 0,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: 10,
                fontWeight: 700,
                background: isDone ? "#22c55e" : isCurrent ? "#a9631f" : "#e6dac0",
                color: isDone || isCurrent ? "white" : "#ab9a78",
              }}
            >
              {isDone ? "✓" : i + 1}
            </div>
            <span style={{ color: isDone ? "#16a34a" : isCurrent ? "#a9631f" : "#ab9a78", fontWeight: isCurrent ? 600 : 400 }}>
              {s.label}
            </span>
          </div>
        );
      })}
    </div>
  );
}
