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
