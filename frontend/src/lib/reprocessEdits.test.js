import { describe, expect, it } from "vitest";
import { editsResetByReprocess, reprocessConfirmText } from "./reprocessEdits";

const untouched = {
  n_manual_excluded: 0, n_manual_included: 0, n_manual_smoothed: 0, source_removals: [],
  block_leveling: { applied: false }, repeat_pass_leveling: { applied: false }, height_normalization: { applied: false },
  sensor_height: { applied: true },
};

describe("editsResetByReprocess", () => {
  it("is empty before processing and for a run nobody edited", () => {
    expect(editsResetByReprocess(null)).toEqual([]);
    expect(editsResetByReprocess(untouched)).toEqual([]);
    expect(reprocessConfirmText(untouched)).toBeNull();
  });

  it("does not count the sensor-height correction, which a new run keeps", () => {
    expect(editsResetByReprocess({ sensor_height: { applied: true } })).toEqual([]);
  });

  it("names each kind of edit in force", () => {
    const items = editsResetByReprocess({
      ...untouched,
      n_manual_excluded: 120, n_manual_included: 5, n_manual_smoothed: 40, source_removals: [{}, {}],
      block_leveling: { applied: true }, repeat_pass_leveling: { applied: true }, height_normalization: { applied: true },
    });
    expect(items).toEqual([
      "수동으로 제외·복원한 측점 125개",
      "스무딩한 측점 40개",
      "구조물 모델 차감 2건",
      "블록·센서 간 레벨 맞춤",
      "재비행 구간 레벨 맞춤",
      "비행 고도 정규화",
    ]);
  });

  it("works on a summary from before the smoothing count was sent", () => {
    expect(editsResetByReprocess({ n_manual_excluded: 3 })).toEqual(["수동으로 제외·복원한 측점 3개"]);
  });
});

describe("reprocessConfirmText", () => {
  it("lists what will be reset and asks", () => {
    const text = reprocessConfirmText({ ...untouched, n_manual_excluded: 3, height_normalization: { applied: true } });
    expect(text).toContain("초기화됩니다");
    expect(text).toContain("· 수동으로 제외·복원한 측점 3개");
    expect(text).toContain("· 비행 고도 정규화");
    expect(text.endsWith("계속할까요?")).toBe(true);
  });
});
