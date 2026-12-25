import { describe, expect, it } from "vitest";
import { boundaryRingsBySize } from "./geoMeasure";

const square = (lat, lon, d) => [[lat, lon], [lat, lon + d], [lat + d, lon + d], [lat + d, lon]];

describe("boundaryRingsBySize", () => {
  it("takes a single ring as one block", () => {
    const rings = boundaryRingsBySize(square(35, 127, 0.01));
    expect(rings).toHaveLength(1);
    expect(rings[0].ring).toHaveLength(4);
    expect(rings[0].area).toBeGreaterThan(0);
  });

  it("lists the rings of a multi-block boundary largest first", () => {
    const small = square(35, 127, 0.005);
    const large = square(35.1, 127.1, 0.02);
    const rings = boundaryRingsBySize([small, large]);
    expect(rings.map((r) => r.ring)).toEqual([large, small]);
    expect(rings[0].area).toBeGreaterThan(rings[1].area * 10);
  });

  it("is empty for no boundary or a degenerate one", () => {
    expect(boundaryRingsBySize(null)).toEqual([]);
    expect(boundaryRingsBySize([])).toEqual([]);
    expect(boundaryRingsBySize([[35, 127], [35, 127.1]])).toEqual([]);
  });
});
