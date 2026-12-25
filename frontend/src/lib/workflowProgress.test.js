import { describe, expect, it } from "vitest";
import { workflowStatus } from "./workflowProgress";

const labelOf = (status, key) => status.steps.find((s) => s.key === key).label;

describe("workflowStatus", () => {
  it("starts at the drone upload", () => {
    const status = workflowStatus({});
    expect(status.currentKey).toBe("drone");
    expect(status.steps.map((s) => s.done)).toEqual([false, false, false, false, false]);
  });

  it("asks for the base next when there is none", () => {
    const status = workflowStatus({ droneSummary: {} });
    expect(status.currentKey).toBe("base");
    expect(labelOf(status, "base")).toBe("베이스 자료 업로드");
  });

  it("counts the base step as settled when the survey goes on without one", () => {
    const status = workflowStatus({ droneSummary: {}, noBaseMode: true });
    expect(status.done.base).toBe(true);
    expect(status.currentKey).toBe("process");
    expect(labelOf(status, "base")).toBe("베이스 자료 생략 (일변화 미보정)");
  });

  it("does not send a finished base-less run back to step 2", () => {
    const status = workflowStatus({ droneSummary: {}, processSummary: {}, overlay: {}, noBaseMode: true });
    expect(status.currentKey).toBeNull();
    expect(status.steps.filter((s) => s.current)).toEqual([]);
  });

  it("says the base is left out even when a file is uploaded but not used", () => {
    const status = workflowStatus({ droneSummary: {}, baseSummary: {}, noBaseMode: true });
    expect(labelOf(status, "base")).toBe("베이스 자료 생략 (일변화 미보정)");
  });

  it("never makes the optional step the next one", () => {
    const status = workflowStatus({ droneSummary: {}, baseSummary: {}, processSummary: {}, overlay: {} });
    expect(status.currentKey).toBeNull();
    expect(status.done.advanced).toBe(false);
    expect(workflowStatus({ eulerResult: {} }).done.advanced).toBe(true);
  });
});
