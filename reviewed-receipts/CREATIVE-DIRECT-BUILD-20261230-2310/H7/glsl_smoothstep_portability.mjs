// H7 (P1, a30265c): GLSL ES 3.00 Rev 6 §8.3 smoothstep portability guard.
// smoothstep(edge0, edge1, x) is undefined when edge0 >= edge1.
// Detects constant reversed-edge calls in shader source (after stripping comments)
// and provides a portable descending smoothstep helper with identical curve semantics.

export function stripGlslComments(src) {
  if (typeof src !== 'string') throw Error('INVALID_GLSL_SOURCE');
  return src
    .replace(/\/\*[\s\S]*?\*\//g, '')
    .replace(/\/\/[^\r\n]*/g, '');
}

/**
 * Find constant smoothstep(edge0, edge1, ...) calls where edge0 >= edge1.
 * Ignores comments and non-constant expressions (flagged separately if needed).
 */
export function findReversedSmoothsteps(src) {
  const clean = stripGlslComments(src);
  const re = /\bsmoothstep\s*\(\s*(-?(?:\d+\.?\d*|\.\d+))\s*,\s*(-?(?:\d+\.?\d*|\.\d+))\s*,/g;
  const findings = [];
  let m;
  while ((m = re.exec(clean)) !== null) {
    const edge0 = Number(m[1]);
    const edge1 = Number(m[2]);
    if (Number.isFinite(edge0) && Number.isFinite(edge1) && edge0 >= edge1) {
      const line = clean.slice(0, m.index).split('\n').length;
      findings.push({ edge0, edge1, line, match: m[0] });
    }
  }
  return {
    portable: findings.length === 0,
    count: findings.length,
    findings,
  };
}

/**
 * Portable descending smoothstep equivalent to 1.0 - smoothstep(low, high, x)
 * with strictly ordered low < high.
 */
export function safeSmoothstepDescending(low, high, x) {
  if (!Number.isFinite(low) || !Number.isFinite(high) || !Number.isFinite(x)) {
    throw Error('NON_FINITE_SMOOTHSTEP_ARG');
  }
  if (low >= high) {
    throw Error('EDGES_NOT_STRICTLY_ORDERED');
  }
  const t = Math.min(1, Math.max(0, (x - low) / (high - low)));
  return 1 - (t * t * (3 - 2 * t));
}
