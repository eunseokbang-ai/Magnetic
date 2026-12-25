// What "자료 처리 실행" throws away when it is run again over a processed
// project: the edits made after processing, which the pipeline starts
// over without (backend store.py, the end of _run_pipeline_unlocked).
// The sensor-height correction is not in the list - it is carried over.
// No React here; tested in reprocessEdits.test.js.

// The edits in force, as lines for a confirmation. Empty = nothing to lose.
export function editsResetByReprocess(processSummary) {
  if (!processSummary) return [];
  const items = [];
  const nManual = (processSummary.n_manual_excluded || 0) + (processSummary.n_manual_included || 0);
  if (nManual > 0) items.push(`수동으로 제외·복원한 측점 ${nManual}개`);
  if (processSummary.n_manual_smoothed > 0) items.push(`스무딩한 측점 ${processSummary.n_manual_smoothed}개`);
  const nRemovals = (processSummary.source_removals || []).length;
  if (nRemovals > 0) items.push(`구조물 모델 차감 ${nRemovals}건`);
  if (processSummary.block_leveling?.applied) items.push("블록·센서 간 레벨 맞춤");
  if (processSummary.repeat_pass_leveling?.applied) items.push("재비행 구간 레벨 맞춤");
  if (processSummary.height_normalization?.applied) items.push("비행 고도 정규화");
  return items;
}

// The question to ask before running again, or null when there is nothing to ask.
export function reprocessConfirmText(processSummary) {
  const items = editsResetByReprocess(processSummary);
  if (items.length === 0) return null;
  return `자료 처리를 다시 실행하면 처리 뒤에 한 아래 편집이 초기화됩니다.\n\n${items.map((t) => `· ${t}`).join("\n")}\n\n계속할까요?`;
}
