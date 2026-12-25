import { describe, expect, it } from "vitest";
import { finiteRange, gapThreshold, seriesPath, thinMinMax } from "./seriesPath";

describe("finiteRange", () => {
  it("handles more values than a spread call can take, and skips gaps", () => {
    const big = Array.from({ length: 400_000 }, (_, i) => Math.sin(i / 1000));
    big[123] = null;
    big[456] = NaN;
    const [min, max] = finiteRange(big, [5, -7]);
    expect(min).toBe(-7);
    expect(max).toBe(5);
  });

  it("gives a usable range for nothing at all", () => {
    expect(finiteRange([], null)).toEqual([0, 1]);
  });
});

describe("thinMinMax", () => {
  it("leaves a short record as it is", () => {
    const { xs, ys } = thinMinMax([0, 1, 2, 3], [5, null, 7, 6], 100);
    expect(xs).toEqual([0, 2, 3]);
    expect(ys).toEqual([5, 7, 6]);
  });

  it("keeps every spike while cutting a long record down to two points a bucket", () => {
    const n = 200_000;
    const xs = Array.from({ length: n }, (_, i) => i);
    const ys = xs.map((i) => Math.sin(i / 5000));
    ys[77_777] = 50;          // one-sample spike up
    ys[150_001] = -40;        // and one down
    const thin = thinMinMax(xs, ys, 900);
    expect(thin.xs.length).toBeLessThanOrEqual(1800);
    expect(thin.xs.length).toBeGreaterThan(900);
    expect(Math.max(...thin.ys)).toBe(50);
    expect(Math.min(...thin.ys)).toBe(-40);
    // in order of x
    expect(thin.xs.every((x, i) => i === 0 || x > thin.xs[i - 1])).toBe(true);
  });
});

describe("seriesPath", () => {
  const id = (v) => v;

  it("draws one stroke through the points", () => {
    expect(seriesPath([0, 1, 2], [3, 4, 5], id, id)).toBe("M 0.0 3.0 L 1.0 4.0 L 2.0 5.0");
  });

  it("starts a new stroke after a missing value and after a long gap in x", () => {
    expect(seriesPath([0, 1, 2, 3], [3, null, 5, 6], id, id)).toBe("M 0.0 3.0 M 2.0 5.0 L 3.0 6.0");
    expect(seriesPath([0, 1, 50, 51], [1, 1, 2, 2], id, id, 10)).toBe("M 0.0 1.0 L 1.0 1.0 M 50.0 2.0 L 51.0 2.0");
  });
});

describe("gapThreshold", () => {
  it("is ten usual steps", () => {
    const xs = [...Array.from({ length: 100 }, (_, i) => i * 60), ...Array.from({ length: 100 }, (_, i) => 600_000 + i * 60)];
    expect(gapThreshold(xs)).toBe(600);
    expect(gapThreshold([0, 1])).toBe(Infinity);
  });
});
