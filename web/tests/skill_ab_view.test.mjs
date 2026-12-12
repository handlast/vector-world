import test from 'node:test';
import assert from 'node:assert/strict';
import { comparisonView, laneGeometry, lanesForComparison, resolveComparisonRequest } from '../skill_ab_view.js';

const lane = (id, points, radius = 0.92) => ({ id, points, radius });
const center = lane('center', [[0, 1.4, 0], [0, 1.4, -20]]);
const left = lane('left', [[0, 1.4, 0], [-5.5, 1.4, -19]]);
const right = lane('right', [[0, 1.4, 0], [5.5, 1.4, -19]]);

function triples(values) {
  return Array.from({ length: values.length / 3 }, (_, index) => values.slice(index * 3, index * 3 + 3));
}

function containsPoint(geometry, x, z) {
  const triangles = triples(geometry.fill);
  for (let i = 0; i < triangles.length; i += 3) {
    const [a, b, c] = triangles.slice(i, i + 3);
    const area = ([ax, , az], [bx, , bz]) => (x - ax) * (bz - az) - (z - az) * (bx - ax);
    const signs = [area(a, b), area(b, c), area(c, a)];
    if (signs.every((sign) => sign >= 0) || signs.every((sign) => sign <= 0)) return true;
  }
  return false;
}

test('presentation consumes engine-provided lane count, vectors and width without inventing lanes', () => {
  assert.deepEqual(lanesForComparison([center]), [center]);
  assert.deepEqual(lanesForComparison([left, center, right]), [left, center, right]);
  assert.deepEqual(lanesForComparison([
    null, center, center, lane('no-width', left.points, 0), lane('invalid', [[1, 1, 1], null]),
    lane('vertical-only', [[0, 1, 0], [0, 2, 0]]), lane('infinite', [[0, 0, 0], [Infinity, 0, 0]]),
  ]), [center]);
});

test('floor preview follows each real path radius, not the entire sweep between branches', () => {
  const shapes = [left, center, right].map((path) => laneGeometry(path, 0.073));
  assert.deepEqual(shapes[1].track, [0, 0.073, 0, 0, 0.073, -20]);
  assert.ok(triples(shapes[1].fill).every(([, y]) => y === 0.073));
  assert.ok(containsPoint(shapes[1], 0.91, -10));
  assert.ok(!containsPoint(shapes[1], 0.93, -10));
  assert.ok(containsPoint(shapes[2], 5.5, -19));
  assert.ok(!shapes.some((shape) => containsPoint(shape, 2.7, -18)));
  assert.ok(containsPoint(shapes[1], 0, -20.5), 'the real capsule cap is not truncated to a segment');
});

test('same-direction subdivisions do not add false joins or seams', () => {
  const splitCenter = lane('center', [[0, 1.4, 0], [0, 1.2, -8], [0, 1.2, -8], [0, 1.4, -20]]);
  assert.deepEqual(laneGeometry(splitCenter), laneGeometry(center));
  const turn = lane('turn', [[0, 1.4, 0], [0, 1.4, -8], [5, 1.4, -8]]);
  assert.equal(laneGeometry(turn).track.length, 12);
});

test('comparison camera keeps the same angle and target after narrow-screen refit', () => {
  const view = { eye: [10.5, 23, 21], target: [0, 0.3, -4.2] };
  const wide = comparisonView(view, 16 / 9);
  const tall = comparisonView(view, 0.5);
  assert.deepEqual(wide.eye, view.eye);
  assert.deepEqual(wide.target, tall.target);
  for (let i = 0; i < 3; i += 1) {
    assert.ok(Math.abs((tall.eye[i] - tall.target[i]) / (wide.eye[i] - wide.target[i]) - 1.72) < 1e-12);
  }
  assert.equal(comparisonView({ eye: [10, 5, 10] }, 16 / 9), null);
});

test('setup waits for matching committed board; cast waits for authoritative phase; exit clears the fixture', () => {
  const ready = { variant: 'spread', phase: 'ready' };
  const request = { type: 'skill_ab_setup', variant: 'spread', boardCommitted: false };
  assert.equal(resolveComparisonRequest(request, ready, ready), false);
  assert.equal(resolveComparisonRequest({ ...request, boardCommitted: true }, ready, ready), true);
  assert.equal(resolveComparisonRequest({ ...request, variant: 'basic', boardCommitted: true }, ready, ready), false);
  assert.equal(resolveComparisonRequest({ type: 'skill_ab_cast' }, ready, ready), false);
  assert.equal(resolveComparisonRequest({ type: 'skill_ab_cast' }, ready, { ...ready, phase: 'windup' }), true);
  assert.equal(resolveComparisonRequest({ type: 'skill_ab_exit' }, ready, ready), false);
  assert.equal(resolveComparisonRequest({ type: 'skill_ab_exit' }, ready, null), true);
});

function nearVector(actual, expected, tolerance = 1e-9) {
  assert.equal(actual.length, expected.length);
  actual.forEach((value, i) => assert.ok(Math.abs(value - expected[i]) < tolerance,
    `component ${i}: ${value} != ${expected[i]}`));
}

test('the cutting edge samples the actual 3-D path by distance, including height and bends', async () => {
  const { compileSlashPath, sampleSlashPath } = await import('../skill_ab_view.js');
  const path = compileSlashPath([[0, 1, 0], [0, 1, 0], [0, 4, -4], [5, 4, -4]]);
  nearVector(sampleSlashPath(path, 0.25).center, [0, 2.5, -2]);
  nearVector(sampleSlashPath(path, 0.25).forward, [0, 0.6, -0.8]);
  nearVector(sampleSlashPath(path, 0.75).center, [2.5, 4, -4]);
  nearVector(sampleSlashPath(path, 0.75).forward, [1, 0, 0]);
  nearVector(sampleSlashPath(path, 1).center, [5, 4, -4]);
});

test('the traveling blade moves down each independent lane and clears after the short release', async () => {
  const { compileSlashPath, sampleSlashBlade, SLASH_BLADE_TRAVEL_MS, SLASH_BLADE_FADE_MS } =
    await import('../skill_ab_view.js');
  const frames = [left, center, right].map(({ points }) => {
    const path = compileSlashPath(points);
    const early = sampleSlashBlade(path, SLASH_BLADE_TRAVEL_MS * 0.2);
    const late = sampleSlashBlade(path, SLASH_BLADE_TRAVEL_MS * 0.7);
    assert.ok(early.progress < late.progress);
    assert.ok(early.center[2] > late.center[2]);
    assert.ok(late.trailProgress >= 0 && late.trailProgress < late.progress);
    assert.ok((late.progress - late.trailProgress) * path.length <= 1.2 + 1e-9);
    assert.ok(late.opacity > 0 && late.opacity <= 1);
    assert.equal(sampleSlashBlade(path, -1), null);
    assert.equal(sampleSlashBlade(path, SLASH_BLADE_TRAVEL_MS + SLASH_BLADE_FADE_MS + 1), null);
    return late;
  });
  assert.ok(frames[0].center[0] < frames[1].center[0]);
  assert.ok(frames[1].center[0] < frames[2].center[0]);
});

test('a slow render frame cannot time out the cut before a blade reaches the canvas', async () => {
  const { advanceSlashVisualTime, compileSlashPath, sampleSlashBlade } = await import('../skill_ab_view.js');
  const path = compileSlashPath(center.points);
  const firstAge = advanceSlashVisualTime(null, null, 1200);
  const stalledAge = advanceSlashVisualTime(firstAge, 1200, 1700);
  assert.ok(sampleSlashBlade(path, firstAge).opacity > 0);
  assert.ok(sampleSlashBlade(path, stalledAge).progress > sampleSlashBlade(path, firstAge).progress);
  assert.ok(sampleSlashBlade(path, stalledAge).progress < 0.5);
  assert.equal(advanceSlashVisualTime(firstAge, 1200, 1216), firstAge + 16);
});
