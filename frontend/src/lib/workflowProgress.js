// The checklist at the top of the left panel: which steps are done and
// which one is next. No React here; tested in workflowProgress.test.js.

export const WORKFLOW_STEPS = [
  { key: "drone", label: "드론 자료 업로드", sectionId: "wf-section-drone" },
  { key: "base", label: "베이스 자료 업로드", sectionId: "wf-section-base" },
  { key: "process", label: "자료 처리 실행", sectionId: "wf-section-process" },
  { key: "grid", label: "그리드/시각화 생성", sectionId: "wf-section-grid" },
  { key: "advanced", label: "(선택) 3차원 역산 · 오일러 디컨볼루션", sectionId: "wf-section-advanced" },
];

// `noBaseMode` is "베이스 자료 없이 진행" (diurnal_params.mode ===
// "assume_constant"): the base step is then settled - by leaving it out -
// and must not stay "next" for ever.
export function workflowStatus({ droneSummary, baseSummary, processSummary, overlay, inversionSummary, eulerResult, noBaseMode }) {
  const done = {
    drone: !!droneSummary,
    base: !!baseSummary || !!noBaseMode,
    process: !!processSummary,
    grid: !!overlay,
    advanced: !!inversionSummary || !!eulerResult,
  };
  // the first not-yet-done step is "current"; once everything through grid
  // is done, the optional advanced step just stays available (not "next")
  const currentKey = WORKFLOW_STEPS.find((s) => !done[s.key] && s.key !== "advanced")?.key ?? null;
  const steps = WORKFLOW_STEPS.map((s) => ({
    ...s,
    // processing does not use a base in this mode, uploaded or not
    label: s.key === "base" && noBaseMode ? "베이스 자료 생략 (일변화 미보정)" : s.label,
    done: done[s.key],
    current: s.key === currentKey,
  }));
  return { steps, done, currentKey };
}
