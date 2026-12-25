// How Euler solutions are drawn on the map.
//
// A large survey gives thousands of solutions (GaSaDo, 3.6 x 4.4 km at a
// 10 m cell: 3,359), not the "few hundred" the layer was first drawn for.
// At radius 5 with a dark outline they covered the map they sit on, and
// with the colour scale stretched from the smallest to the largest depth
// one deep outlier turned every other marker the same dark colour.

// Marker size and outline by how many there are.
export function eulerMarkerStyle(count) {
  if (count > 800) return { radius: 3, weight: 0.5 };
  if (count > 200) return { radius: 4, weight: 0.75 };
  return { radius: 5, weight: 1 };
}

// The depth range the colours span: the 5th to 95th percentile, so the
// scale follows where the solutions are. Values outside it take the end
// colours. Falls back to the full range when there are too few to rank.
export function eulerDepthRange(depths) {
  const d = depths.filter((v) => Number.isFinite(v)).sort((a, b) => a - b);
  if (d.length === 0) return [0, 1];
  if (d.length < 20) return [d[0], d[d.length - 1] > d[0] ? d[d.length - 1] : d[0] + 1];
  const at = (q) => d[Math.min(d.length - 1, Math.max(0, Math.round(q * (d.length - 1))))];
  const lo = at(0.05);
  const hi = at(0.95);
  return [lo, hi > lo ? hi : lo + 1];
}
