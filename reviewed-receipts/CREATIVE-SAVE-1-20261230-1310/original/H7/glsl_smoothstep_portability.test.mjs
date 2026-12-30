import assert from 'node:assert/strict';
import test from 'node:test';
import {
  findReversedSmoothsteps,
  safeSmoothstepDescending,
  stripGlslComments,
} from './glsl_smoothstep_portability.mjs';

// ---- 8 POSITIVE TESTS ----
test('H7 POS-1: ordered smoothstep(0.0, 1.0, x) is portable', () => {
  const r = findReversedSmoothsteps('float a = smoothstep(0.0, 1.0, h);');
  assert.equal(r.portable, true);
  assert.equal(r.count, 0);
});

test('H7 POS-2: ordered negative-to-positive smoothstep(-0.5, 0.5, x) is portable', () => {
  const r = findReversedSmoothsteps('float a = smoothstep(-0.5, 0.5, v);');
  assert.equal(r.portable, true);
});

test('H7 POS-3: commented-out reversed smoothstep does not false-positive', () => {
  const r = findReversedSmoothsteps('// smoothstep(1.0, 0.0, h)\n/* smoothstep(0.8, 0.2, h) */\nfloat x = 1.0;');
  assert.equal(r.portable, true);
  assert.equal(r.count, 0);
});

test('H7 POS-4: safeSmoothstepDescending returns 1 at or below low edge', () => {
  assert.equal(safeSmoothstepDescending(0.2, 0.8, 0.2), 1);
  assert.equal(safeSmoothstepDescending(0.2, 0.8, -1.0), 1);
});

test('H7 POS-5: safeSmoothstepDescending returns 0 at or above high edge', () => {
  assert.equal(safeSmoothstepDescending(0.2, 0.8, 0.8), 0);
  assert.equal(safeSmoothstepDescending(0.2, 0.8, 2.0), 0);
});

test('H7 POS-6: safeSmoothstepDescending returns 0.5 at exact midpoint', () => {
  const v = safeSmoothstepDescending(0.2, 0.8, 0.5);
  assert.ok(Math.abs(v - 0.5) < 1e-12);
});

test('H7 POS-7: safeSmoothstepDescending is monotonically non-increasing across 100 samples', () => {
  let prev = safeSmoothstepDescending(0, 1, -0.1);
  for (let i = 0; i <= 100; i++) {
    const cur = safeSmoothstepDescending(0, 1, -0.1 + (1.2 * i) / 100);
    assert.ok(cur <= prev + 1e-12);
    prev = cur;
  }
});

test('H7 POS-8: stripGlslComments removes both line and block comments', () => {
  const out = stripGlslComments('a // b\n/* c\nd */ e');
  assert.ok(!out.includes('b') && !out.includes('c') && out.includes('a') && out.includes('e'));
});

// ---- 12 NEGATIVE TESTS ----
test('H7 NEG-1: detects smoothstep(1.0, 0.0, h) reversed edges', () => {
  const r = findReversedSmoothsteps('float a = smoothstep(1.0, 0.0, h);');
  assert.equal(r.portable, false);
  assert.equal(r.count, 1);
  assert.equal(r.findings[0].edge0, 1);
  assert.equal(r.findings[0].edge1, 0);
});

test('H7 NEG-2: detects equal edges smoothstep(0.5, 0.5, h)', () => {
  const r = findReversedSmoothsteps('float a = smoothstep(0.5, 0.5, h);');
  assert.equal(r.portable, false);
  assert.equal(r.count, 1);
});

test('H7 NEG-3: detects shorthand decimal reversed smoothstep(.9, .1, h)', () => {
  const r = findReversedSmoothsteps('float a = smoothstep(.9, .1, h);');
  assert.equal(r.portable, false);
  assert.equal(r.count, 1);
});

test('H7 NEG-4: detects all 5 reversed calls across multi-line shader', () => {
  const src = [
    'float a = smoothstep(1.0, 0.2, x);',
    'float b = smoothstep(0.8, 0.1, x);',
    'float c = smoothstep(0.5, 0.0, x);',
    'float d = smoothstep(0.9, 0.3, x);',
    'float e = smoothstep(0.7, 0.4, x);',
  ].join('\n');
  const r = findReversedSmoothsteps(src);
  assert.equal(r.portable, false);
  assert.equal(r.count, 5);
  assert.deepEqual(r.findings.map((f) => f.line), [1, 2, 3, 4, 5]);
});

test('H7 NEG-5: detects negative reversed edges smoothstep(-0.1, -0.5, x)', () => {
  const r = findReversedSmoothsteps('float a = smoothstep(-0.1, -0.5, x);');
  assert.equal(r.portable, false);
});

test('H7 NEG-6: safeSmoothstepDescending rejects edge0 > edge1', () => {
  assert.throws(() => safeSmoothstepDescending(1, 0, 0.5), /EDGES_NOT_STRICTLY_ORDERED/);
});

test('H7 NEG-7: safeSmoothstepDescending rejects equal edges', () => {
  assert.throws(() => safeSmoothstepDescending(0.5, 0.5, 0.5), /EDGES_NOT_STRICTLY_ORDERED/);
});

test('H7 NEG-8: safeSmoothstepDescending rejects NaN low', () => {
  assert.throws(() => safeSmoothstepDescending(NaN, 1, 0.5), /NON_FINITE_SMOOTHSTEP_ARG/);
});

test('H7 NEG-9: safeSmoothstepDescending rejects Infinity high', () => {
  assert.throws(() => safeSmoothstepDescending(0, Infinity, 0.5), /NON_FINITE_SMOOTHSTEP_ARG/);
});

test('H7 NEG-10: safeSmoothstepDescending rejects NaN x', () => {
  assert.throws(() => safeSmoothstepDescending(0, 1, NaN), /NON_FINITE_SMOOTHSTEP_ARG/);
});

test('H7 NEG-11: stripGlslComments rejects non-string input', () => {
  assert.throws(() => stripGlslComments(null), /INVALID_GLSL_SOURCE/);
});

test('H7 NEG-12: findReversedSmoothsteps rejects numeric input', () => {
  assert.throws(() => findReversedSmoothsteps(123), /INVALID_GLSL_SOURCE/);
});
