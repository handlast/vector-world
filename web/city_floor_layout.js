// The two streamed scenes are both 320m flat-city blueprints. Their builder
// emits the entire ground grid first (scene_blueprint._add_flat_city_ground):
// one sample per 1.30m through |x|,|z|<=42m, then one every three cells per axis.
// Verify that complete ordered prefix instead of guessing from live y or color
// (terrain moves vertically and vertex colors change with lighting).
const CELL_STEP = 1.30;
const CORE_INDEX = 32;
const MAX_INDEX = 123;
const SEAM_OVERLAP = 0.002;
export const CITY_OUTER_CELL_WIDTH = CELL_STEP * 3 + SEAM_OVERLAP;
const TOLERANCE = 0.002;

export function classifyOuterCityFloor(positions, marks, count = marks.length) {
  marks.fill(0);
  const limit = Math.min(Math.floor(positions.length / 3), marks.length, count);
  let i = 0;
  let outerCount = 0;
  for (let x = -MAX_INDEX; x <= MAX_INDEX; x += 1) {
    for (let z = -MAX_INDEX; z <= MAX_INDEX; z += 1) {
      const outer = Math.abs(x) > CORE_INDEX || Math.abs(z) > CORE_INDEX;
      if (outer && (x % 3 !== 0 || z % 3 !== 0)) continue;
      if (i >= limit || !(Math.abs(positions[i * 3] - x * CELL_STEP) < TOLERANCE
        && Math.abs(positions[i * 3 + 2] - z * CELL_STEP) < TOLERANCE)) {
        // Unknown or truncated layout: fail closed, never widen arbitrary geometry.
        marks.fill(0, 0, i);
        return 0;
      }
      if (outer) {
        marks[i] = 1;
        outerCount += 1;
      }
      i += 1;
    }
  }
  return outerCount;
}

// Verify the authored 1 km terrain prefix. The occasional river guardrail
// immediately follows its lattice cell but must not widen with the pavement.
export function classifyMacroCityFloor(positions, marks, count = marks.length) {
  marks.fill(0);
  const limit = Math.min(Math.floor(positions.length / 3), marks.length, count);
  const n = Math.floor(500 / CELL_STEP);
  let index = 0;
  let widened = 0;
  for (let x = -n; x <= n; ++x) {
    for (let z = -n; z <= n; ++z) {
      const edge = Math.max(Math.abs(x), Math.abs(z)) * CELL_STEP;
      const stride = edge > 160 ? 9 : edge > 42 ? 3 : 1;
      if (x % stride || z % stride) continue;
      const sameXZ = i => i < limit && Math.abs(positions[3 * i] - x * CELL_STEP) < TOLERANCE
        && Math.abs(positions[3 * i + 2] - z * CELL_STEP) < TOLERANCE;
      if (!sameXZ(index)) {
        marks.fill(0, 0, index);
        return 0;
      }
      if (stride > 1) {
        marks[index] = stride === 9 ? 2 : 1;
        ++widened;
      }
      ++index;
      if (sameXZ(index)) ++index;
    }
  }
  return widened;
}
