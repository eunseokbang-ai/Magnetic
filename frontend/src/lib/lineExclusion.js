// Which flight lines are switched off, read from the survey points
// themselves (each carries its line and whether it is excluded) - so the
// line list shows what is in force however a line got there: its own
// checkbox, a drawn area, a click on the map, the flight-path editor, a
// reset, a reopened project. No React here; tested in lineExclusion.test.js.

// { off, partial }: the ids of lines with every point excluded, and of
// lines with some - but not all - excluded. Points on no line (id < 0:
// turns, ramps, ferry legs) are not counted.
export function lineExclusionState(points) {
  const total = new Map();
  const excluded = new Map();
  for (const p of points || []) {
    const id = p.line_id;
    if (id == null || id < 0) continue;
    total.set(id, (total.get(id) || 0) + 1);
    if (p.excluded) excluded.set(id, (excluded.get(id) || 0) + 1);
  }
  const off = new Set();
  const partial = new Set();
  for (const [id, n] of total) {
    const nExcluded = excluded.get(id) || 0;
    if (nExcluded === n) off.add(id);
    else if (nExcluded > 0) partial.add(id);
  }
  return { off, partial };
}

// A line recorded twice over a stretch (stopped and resumed) uses one of
// the two records: `decision.kept` is the one in force, `overrides` what
// the user has asked for since. Returns the record a re-run would switch
// to, or null when nothing is waiting.
export function pendingOverlapChoice(decision, overrides) {
  if (!decision) return null;
  const wanted = overrides?.[decision.line_id];
  return wanted && wanted !== decision.kept ? wanted : null;
}

// What a click on the overlap badge asks for: the other record - or, when
// a change is already waiting, back to the one in force.
export function nextOverlapChoice(decision, overrides) {
  if (pendingOverlapChoice(decision, overrides)) return decision.kept;
  return decision.kept === "first" ? "second" : "first";
}
