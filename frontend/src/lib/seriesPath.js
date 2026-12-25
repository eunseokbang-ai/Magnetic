// Drawing a long record as an SVG path without choking the browser. No
// React here; tested in seriesPath.test.js.
//
// A base station logged at 1 Hz for a few days is several hundred thousand
// samples. Written out as one "L x y" per sample that is megabytes of path
// string, rebuilt on every render - and the 900-pixel chart cannot show
// more than a min and a max per pixel column anyway. `thinMinMax` keeps
// exactly those, so the drawn trace is the same to the pixel; spikes
// survive, which a plain every-n-th decimation would drop.

// Smallest and largest finite value, by a loop: Math.min(...array) throws
// "Maximum call stack size exceeded" past roughly a hundred thousand items.
export function finiteRange(...arrays) {
  let min = Infinity;
  let max = -Infinity;
  for (const values of arrays) {
    if (!values) continue;
    for (let i = 0; i < values.length; i++) {
      const v = values[i];
      if (v == null || !Number.isFinite(v)) continue;
      if (v < min) min = v;
      if (v > max) max = v;
    }
  }
  return min <= max ? [min, max] : [0, 1];
}

// xs ascending. At most about 2 x nBuckets points: per bucket of equal
// x-width, the lowest and the highest finite y, in the order they occur.
// A record already that short comes back as it is (minus non-finite y).
export function thinMinMax(xs, ys, nBuckets) {
  const n = Math.min(xs.length, ys.length);
  const outX = [];
  const outY = [];
  if (n === 0) return { xs: outX, ys: outY };
  const x0 = xs[0];
  const span = xs[n - 1] - x0;
  if (n <= 2 * nBuckets || !(span > 0)) {
    for (let i = 0; i < n; i++) {
      if (ys[i] != null && Number.isFinite(ys[i])) {
        outX.push(xs[i]);
        outY.push(ys[i]);
      }
    }
    return { xs: outX, ys: outY };
  }
  let bucket = -1;
  let lo = -1;
  let hi = -1;
  const flush = () => {
    if (lo < 0) return;
    const first = Math.min(lo, hi);
    const second = Math.max(lo, hi);
    outX.push(xs[first]);
    outY.push(ys[first]);
    if (second !== first) {
      outX.push(xs[second]);
      outY.push(ys[second]);
    }
  };
  for (let i = 0; i < n; i++) {
    const y = ys[i];
    if (y == null || !Number.isFinite(y)) continue;
    const b = Math.min(nBuckets - 1, Math.floor(((xs[i] - x0) / span) * nBuckets));
    if (b !== bucket) {
      flush();
      bucket = b;
      lo = i;
      hi = i;
    } else {
      if (y < ys[lo]) lo = i;
      if (y > ys[hi]) hi = i;
    }
  }
  flush();
  return { xs: outX, ys: outY };
}

// The "d" of an SVG path through the points. `breakAbove`: a step in x
// larger than this starts a new stroke instead of a line across it (a base
// record of two survey days a week apart is two traces, not one with a
// straight line through the week).
export function seriesPath(xs, ys, xScale, yScale, breakAbove = Infinity) {
  const parts = [];
  let pen = false;
  for (let i = 0; i < xs.length; i++) {
    const y = ys[i];
    if (y == null || !Number.isFinite(y)) {
      pen = false;
      continue;
    }
    const jump = pen && i > 0 && xs[i] - xs[i - 1] > breakAbove;
    parts.push(`${pen && !jump ? "L" : "M"} ${xScale(xs[i]).toFixed(1)} ${yScale(y).toFixed(1)}`);
    pen = true;
  }
  return parts.join(" ");
}

// A gap worth breaking the trace at: well above the usual step between
// samples (ten times the median), or Infinity for a record too short to say.
export function gapThreshold(xs) {
  if (xs.length < 3) return Infinity;
  const steps = [];
  const stride = Math.max(1, Math.floor(xs.length / 2000));   // a sample of the steps is enough
  for (let i = stride; i < xs.length; i += stride) steps.push((xs[i] - xs[i - stride]) / stride);
  steps.sort((a, b) => a - b);
  const median = steps[Math.floor(steps.length / 2)];
  return median > 0 ? 10 * median * stride : Infinity;
}
