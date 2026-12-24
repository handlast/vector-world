// VW-142: Read-only exporter of real city district building components from
// web/tw-buildings/city/{district,grammar}.mjs into deterministic JSON.
// Does NOT modify any existing preview, shader, renderer, physics, or world_game.py file.
import fs from 'node:fs';
import path from 'node:path';
import { planDistrict } from '../web/tw-buildings/city/district.mjs';
import { generateBuilding } from '../web/tw-buildings/city/grammar.mjs';

function parseArgs(argv) {
  const args = { seed: 11, count: 30, out: null };
  for (let i = 2; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--seed' && argv[i + 1]) args.seed = Number(argv[++i]);
    else if (a === '--count' && argv[i + 1]) args.count = Number(argv[++i]);
    else if (a === '--out' && argv[i + 1]) args.out = argv[++i];
  }
  return args;
}

function partToLocalBox(part) {
  const xs = part.poly.map((p) => p[0]);
  const ys = part.poly.map((p) => p[1]);
  const x0 = Math.min(...xs);
  const x1 = Math.max(...xs);
  const y0 = Math.min(...ys);
  const y1 = Math.max(...ys);
  const z0 = Math.min(part.z[0], part.z[1]);
  const z1 = Math.max(part.z[0], part.z[1]);
  return {
    id: part.id,
    role: part.role,
    color: part.color,
    lod: part.lod,
    local_center: [(x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5],
    local_half_extents: [Math.max(1e-4, (x1 - x0) * 0.5), Math.max(1e-4, (y1 - y0) * 0.5), Math.max(1e-4, (z1 - z0) * 0.5)],
  };
}

function exportDistrict(seed, count) {
  const plan = planDistrict(seed, count);
  const buildings = plan.lots.map((lot) => {
    const b = generateBuilding(lot, seed);
    return {
      lot_id: lot.id,
      block: lot.block,
      archetype: lot.archetype,
      seed: lot.seed,
      district_seed: seed,
      origin_xz: [lot.cx, lot.cz],
      base_y: lot.baseY,
      yaw: lot.frontYaw,
      dimensions: {
        frontage_w: lot.frontageW,
        lot_depth: lot.lotDepth,
        total_h: b.spec.totalH,
        floors: b.spec.floors,
      },
      part_count: b.parts.length,
      parts: b.parts.map(partToLocalBox),
    };
  });
  return {
    schema: 'vw142-city-parts-v1',
    source: 'web/tw-buildings/city/{district,grammar}.mjs',
    district_seed: seed,
    building_count: buildings.length,
    total_parts: buildings.reduce((acc, b) => acc + b.part_count, 0),
    archetype_counts: plan.archetypeCounts,
    buildings,
  };
}

const args = parseArgs(process.argv);
const payload = exportDistrict(args.seed, args.count);
const text = JSON.stringify(payload);
if (args.out) {
  const outPath = path.resolve(args.out);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  fs.writeFileSync(outPath, text, 'utf8');
  console.log(JSON.stringify({
    wrote: outPath,
    bytes: Buffer.byteLength(text, 'utf8'),
    seed: payload.district_seed,
    buildings: payload.building_count,
    total_parts: payload.total_parts,
  }));
} else {
  process.stdout.write(text);
}
