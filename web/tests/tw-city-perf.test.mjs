import test from 'node:test';
import assert from 'node:assert/strict';
import { FramePerf } from '../tw-buildings/finish/perf.mjs';
import { CityFramePerf } from '../tw-buildings/city/perf.mjs';

function fakeRenderer({ timer = true } = {}) {
  const ext = { GPU_DISJOINT_EXT: 1, TIME_ELAPSED_EXT: 2 };
  const deleted = [];
  const queries = [];
  const gl = {
    QUERY_RESULT_AVAILABLE: 3, QUERY_RESULT: 4,
    getExtension: () => timer ? ext : null,
    createQuery() { const query = { available: false, result: 0 }; queries.push(query); return query; },
    beginQuery() {}, endQuery() {},
    getParameter: () => false,
    getQueryParameter(q, what) { return what === this.QUERY_RESULT_AVAILABLE ? q.available : q.result; },
    deleteQuery(q) { deleted.push(q); },
  };
  return { renderer: { getContext: () => gl, info: { render: { calls: 1, triangles: 9 } } }, deleted, queries };
}

test('city measurement cannot count a warm-up GPU timer carried over from a prior frame', () => {
  // Negative control: the previous production-independent shared implementation
  // crosses this exact window boundary when warm-up query availability is delayed.
  for (const [Perf, expectedResult] of [[FramePerf, [99, 2]], [CityFramePerf, [2]]]) {
    const { renderer, deleted, queries } = fakeRenderer();
    const perf = new Perf(renderer);
    perf.beginRender();
    perf.endRender();
    assert.equal(perf.pending.length, 1);
    perf.reset();
    Object.assign(queries[0], { available: true, result: 99e6 });

    perf.beginRender();
    Object.assign(queries[1], { available: true, result: 2e6 });
    perf.endRender();
    assert.equal(perf.report().cpu_render_ms.n, 1);
    assert.equal(perf.report().gpu_ms.n, expectedResult.length);
    assert.deepEqual(perf.raw().gpu_ms, expectedResult);
    assert.deepEqual(deleted, queries);
    assert.equal(perf.pending.length, 0);
  }
});

test('city window reset is valid without a GPU timer extension', () => {
  const { renderer, deleted, queries } = fakeRenderer({ timer: false });
  const perf = new CityFramePerf(renderer);
  perf.beginRender();
  perf.endRender();
  perf.reset();
  assert.match(perf.report().gpu_ms, /UNTESTED/);
  assert.equal(perf.report().cpu_render_ms.n, 0);
  assert.deepEqual(deleted, []);
  assert.deepEqual(queries, []);
});
