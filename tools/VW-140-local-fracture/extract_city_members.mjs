// VW-140: Read-only extractor of 5 real urban structural member types
// from web/tw-buildings/city/ (planDistrict + generateBuilding).
import { writeFileSync } from 'node:fs';
import { planDistrict } from '../../web/tw-buildings/city/district.mjs';
import { generateBuilding } from '../../web/tw-buildings/city/grammar.mjs';

const SEED = 11;
const COUNT = 30;
const plan = planDistrict(SEED, COUNT);

const allMembers = [];
const buildingSummaries = [];

for (const lot of plan.lots) {
  const b = generateBuilding(lot, SEED);
  buildingSummaries.push({
    lot_id: lot.id,
    archetype: lot.archetype,
    part_count: b.parts.length,
    origin: lot.origin ?? b.parts[0]?.origin ?? [0, 0],
    yaw: lot.yaw ?? b.parts[0]?.yaw ?? 0,
  });
  for (const p of b.parts) {
    const xs = p.poly.map((v) => v[0]);
    const ys = p.poly.map((v) => v[1]);
    const x0 = Math.min(...xs);
    const x1 = Math.max(...xs);
    const y0 = Math.min(...ys);
    const y1 = Math.max(...ys);
    const z0 = p.z[0];
    const z1 = p.z[1];
    allMembers.push({
      id: p.id,
      lot_id: lot.id,
      archetype: lot.archetype,
      role: p.role,
      lod: p.lod,
      origin: p.origin,
      yaw: p.yaw,
      poly: p.poly,
      z: p.z,
      dims: {
        dx: Number((x1 - x0).toFixed(4)),
        dy: Number((y1 - y0).toFixed(4)),
        dz: Number((z1 - z0).toFixed(4)),
      },
      bounds: { x0, x1, y0, y1, z0, z1 },
    });
  }
}

function pickBest(filterFn, scoreFn, category) {
  const cands = allMembers.filter(filterFn);
  if (!cands.length) {
    throw new Error(`No candidate found for category: ${category}`);
  }
  cands.sort((a, b) => scoreFn(b) - scoreFn(a));
  const picked = cands[0];
  // Compute real adjacent parts in the same building (within 0.15m margin).
  const margin = 0.15;
  const neighbors = allMembers
    .filter((m) => m.lot_id === picked.lot_id && m.id !== picked.id)
    .filter((m) => {
      const b1 = picked.bounds;
      const b2 = m.bounds;
      return (
        b1.x0 - margin <= b2.x1 && b1.x1 + margin >= b2.x0 &&
        b1.y0 - margin <= b2.y1 && b1.y1 + margin >= b2.y0 &&
        b1.z0 - margin <= b2.z1 && b1.z1 + margin >= b2.z0
      );
    })
    .slice(0, 12)
    .map((m) => ({
      id: m.id,
      role: m.role,
      dims: m.dims,
      bounds: m.bounds,
    }));

  // Determine the 2D fracture plane axes from the member's thinnest axis.
  const { dx, dy, dz } = picked.dims;
  let plane_axes = ['x', 'y'];
  let thickness = dz;
  if (dy <= dx && dy <= dz) {
    plane_axes = ['x', 'z'];
    thickness = dy;
  } else if (dx <= dy && dx <= dz) {
    plane_axes = ['z', 'y'];
    thickness = dx;
  }

  return {
    category,
    source_module: 'web/tw-buildings/city/grammar.mjs',
    seed: SEED,
    member: picked,
    plane_axes,
    thickness: Number(thickness.toFixed(4)),
    neighbors,
  };
}

const samples = [
  pickBest(
    (m) =>
      ['cladding', 'tile', 'concrete', 'precast', 'spandrel'].includes(m.role) &&
      (m.id.includes('/wall') || m.id.includes('/spB') || m.id.includes('/spT')) &&
      Math.max(m.dims.dx, m.dims.dz) >= 3.0 &&
      m.dims.dy >= 0.8 &&
      Math.min(m.dims.dx, m.dims.dz) >= 0.12 &&
      Math.min(m.dims.dx, m.dims.dz) <= 0.8,
    (m) => Math.max(m.dims.dx, m.dims.dz) * m.dims.dy,
    'long_wall'
  ),
  pickBest(
    (m) =>
      ['frame', 'mullion'].includes(m.role) &&
      (m.id.includes('/sill') || m.id.includes('/head') || m.id.includes('/vmul')) && !m.id.includes('/media/') &&
      Math.max(m.dims.dx, m.dims.dy, m.dims.dz) >= 1.2,
    (m) => m.dims.dx * m.dims.dy + m.dims.dz * m.dims.dy,
    'window_edge'
  ),
  pickBest(
    (m) =>
      m.archetype === 'curtain_wall' &&
      m.role === 'glass' &&
      m.id.includes('/win') &&
      Math.max(m.dims.dx, m.dims.dz) >= 1.5 &&
      m.dims.dy >= 1.5,
    (m) => Math.max(m.dims.dx, m.dims.dz) * m.dims.dy,
    'glass_curtain_wall'
  ),
  pickBest(
    (m) =>
      (m.id.includes('/slab') || m.id.includes('/canopy') || m.id.includes('/balc') || m.id.includes('/roof') || m.role === 'roof') &&
      m.dims.dx >= 2.0 &&
      m.dims.dz >= 1.5 &&
      m.dims.dy <= 0.8 &&
      m.dims.dy >= 0.08,
    (m) => m.dims.dx * m.dims.dz,
    'floor_slab'
  ),
  pickBest(
    (m) =>
      (m.id.includes('/col') || m.id.includes('/pier')) &&
      m.dims.dy >= 2.5 &&
      m.dims.dx >= 0.2 &&
      m.dims.dz >= 0.2,
    (m) => m.dims.dy * (m.dims.dx + m.dims.dz),
    'column_pier'
  ),
];

const out = {
  task_id: 'VW-140',
  baseline_commit: '373b13d21ccd6fd33e913c68ecfb8be7726bcd3b',
  source: 'web/tw-buildings/city/{district,grammar}.mjs',
  seed: SEED,
  lot_count: plan.lots.length,
  total_parts_scanned: allMembers.length,
  sample_count: samples.length,
  samples,
};

const outPath = 'data/VW-140-city-members-sample.json';
writeFileSync(outPath, JSON.stringify(out, null, 2) + '\n', 'utf8');
console.log(`Extracted ${samples.length} real city members from ${allMembers.length} total parts -> ${outPath}`);
for (const s of samples) {
  console.log(`  - ${s.category}: ${s.member.id} (${s.member.archetype}/${s.member.role}) dims=${JSON.stringify(s.member.dims)} neighbors=${s.neighbors.length}`);
}
