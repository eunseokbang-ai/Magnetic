import { describe, expect, it } from "vitest";
import { eulerDepthRange, eulerMarkerStyle } from "./eulerDisplay.js";

describe("eulerMarkerStyle", () => {
  it("draws smaller markers as the count grows", () => {
    expect(eulerMarkerStyle(50)).toEqual({ radius: 5, weight: 1 });
    expect(eulerMarkerStyle(500)).toEqual({ radius: 4, weight: 0.75 });
    expect(eulerMarkerStyle(3359)).toEqual({ radius: 3, weight: 0.5 });
  });
});

describe("eulerDepthRange", () => {
  it("is not stretched by one deep outlier", () => {
    const depths = Array.from({ length: 100 }, (_, i) => 10 + i); // 10 .. 109 m
    depths.push(5000);
    const [lo, hi] = eulerDepthRange(depths);
    expect(lo).toBe(15);
    expect(hi).toBe(105);
  });
  it("uses the full range for a handful of solutions", () => {
    expect(eulerDepthRange([30, 10, 20])).toEqual([10, 30]);
  });
  it("never returns an empty range", () => {
    expect(eulerDepthRange([])).toEqual([0, 1]);
    expect(eulerDepthRange([7, 7, 7])).toEqual([7, 8]);
    expect(eulerDepthRange(Array(50).fill(12))).toEqual([12, 13]);
  });
});
