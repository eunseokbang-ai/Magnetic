import { describe, expect, it } from "vitest";
import { lineExclusionState, nextOverlapChoice, pendingOverlapChoice } from "./lineExclusion";

const pt = (line_id, excluded) => ({ line_id, excluded });

describe("lineExclusionState", () => {
  it("is empty without points", () => {
    expect(lineExclusionState(undefined)).toEqual({ off: new Set(), partial: new Set() });
    expect(lineExclusionState([])).toEqual({ off: new Set(), partial: new Set() });
  });

  it("marks a line off only when every one of its points is excluded", () => {
    const state = lineExclusionState([pt(0, false), pt(0, false), pt(1, true), pt(1, true), pt(2, true), pt(2, false)]);
    expect([...state.off]).toEqual([1]);
    expect([...state.partial]).toEqual([2]);
  });

  it("does not count the points that are on no line", () => {
    const state = lineExclusionState([pt(-1, true), pt(-1, true), pt(null, true), pt(3, false)]);
    expect(state.off.size).toBe(0);
    expect(state.partial.size).toBe(0);
  });

  it("follows the points, so a line put back by any other tool is on again", () => {
    const before = lineExclusionState([pt(4, true), pt(4, true)]);
    expect(before.off.has(4)).toBe(true);
    const after = lineExclusionState([pt(4, false), pt(4, false)]);
    expect(after.off.has(4)).toBe(false);
  });
});

describe("the overlap badge", () => {
  const decision = { line_id: 7, kept: "first" };

  it("has nothing waiting when no choice was made, or the choice is the one in force", () => {
    expect(pendingOverlapChoice(decision, undefined)).toBeNull();
    expect(pendingOverlapChoice(decision, {})).toBeNull();
    expect(pendingOverlapChoice(decision, { 7: "first" })).toBeNull();
    expect(pendingOverlapChoice(null, { 7: "second" })).toBeNull();
  });

  it("reports the record a re-run would switch to", () => {
    expect(pendingOverlapChoice(decision, { 7: "second" })).toBe("second");
    expect(pendingOverlapChoice(decision, { 8: "second" })).toBeNull();
  });

  it("asks for the other record on the first click and takes it back on the second", () => {
    expect(nextOverlapChoice(decision, {})).toBe("second");
    expect(nextOverlapChoice(decision, { 7: "second" })).toBe("first");
    expect(nextOverlapChoice({ line_id: 7, kept: "second" }, {})).toBe("first");
  });
});
