// Environment rules. Pure functions of (real land cells, real layer footprints, real openings, real semantic voxels, seed).
// Same seed => byte-identical output. No Math.random.
import { unit, fbm2 } from './rng.mjs';
import { worldPt } from './geometry.mjs';

const rect = (x, y, w, h) => [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export const GROUND_TOP = .48, WATER_TOP = .28;
// True linear PBR foliage, blossom and river-stone albedos (calibrated for ACES filmic output).
const GREENS = [[.042, .105, .022], [.060, .132, .028], [.030, .082, .017], [.076, .142, .032], [.048, .108, .024]];
const FLOWER = [[.82, .68, .28], [.74, .22, .34], [.88, .58, .12], [.44, .32, .72], [.85, .80, .68]];
const ROCK = [[.11, .108, .098], [.145, .138, .122], [.088, .092, .088], [.165, .148, .126]];

export function buildEnv({ src, composed, openings, fin, voxels = [], seed }) {
  const owner = composed.owner;
  const R = (...k) => unit(owner, seed, ...k);
  const land = new Map(src.land.map(([x, z, r]) => [x + ',' + z, r]));
  const roleAt = (x, z) => land.get(Math.round(x) + ',' + Math.round(z));
  const earth = (x, z) => { const r = roleAt(x, z); return r === 'terrain' || r === 'terrain_moss'; };
  const xs = src.land.map(c => c[0]), zs = src.land.map(c => c[1]);
  const minX = Math.min(...xs), maxX = Math.max(...xs), minZ = Math.min(...zs), maxZ = Math.max(...zs);
  const foot = src.layers.map(l => [l.bounds[0] - .35, l.bounds[1] + .35, l.bounds[2] - .35, l.bounds[3] + .35]);
  const inFoot = (x, z, m) => foot.some(f => x > f[0] - m && x < f[1] + m && z > f[2] - m && z < f[3] + m);
  const doors = openings.filter(o => o.door && o.level === 0);
  const nearDoor = (x, z, w = .95, l = 3.6) => doors.some(o => {
    const dx = x - o.origin[0], dz = z - o.origin[1], co = Math.cos(o.yaw), si = Math.sin(o.yaw);
    const a = co * dx - si * dz, d = si * dx + co * dz;      // local lateral / outward
    return Math.abs(a - o.c) < w && d > -.3 && d < l;
  });
  const grass = [], blobs = [], propParts = [], casters = [], report = { grass: 0, bushes: 0, reeds: 0, flowers: 0, ivy: 0, rocks: 0, trees: 0, fencePosts: 0, steps: 0 };
  const pushGrass = (x, y, z, yaw, h, w, tint, type) => { grass.push(x, y, z, yaw, h, w, tint, type); };
  const pushBlob = (x, y, z, r, sx, sy, sz, yaw, cr, cg, cb, type, cast = false) => {
    blobs.push(x, y, z, r, sx, sy, sz, yaw, cr, cg, cb, type);
    if (cast) casters.push({ c: [x, y, z], r, s: [sx, sy, sz] });
  };
  const green = (k1, k2) => { const g = GREENS[Math.floor(R(k1, 'g') * GREENS.length)], j = .84 + .32 * R(k1, k2, 'j'); return [g[0] * j, g[1] * j, g[2] * j]; };

  // -------- meadow: seeded Poisson-ish stratified tufts with a low-frequency density field --------
  for (const [cx, cz, role] of src.land) {
    if (role !== 'terrain' && role !== 'terrain_moss') continue;
    const dens = clamp(fbm2(seed, cx * .31 + 5, cz * .31 - 3, 3) * 1.9 - .28, 0, 1);
    const N = 5;
    for (let i = 0; i < N; i++) for (let j = 0; j < N; j++) {
      const fx = (i + R(cx, cz, i, j, 'x') * .9 + .05) / N - .5, fz = (j + R(cx, cz, i, j, 'z') * .9 + .05) / N - .5;
      const x = cx + fx, z = cz + fz;
      if (inFoot(x, z, .22) || nearDoor(x, z)) continue;
      let d = .5;
      for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) if (!earth(cx + dx, cz + dz)) d = Math.min(d, .5 - (dx * fx + dz * fz));
      const edge = smooth(.04, .38, d);
      let wall = 1; for (const f of foot) { const dd = Math.max(f[0] - x, x - f[1], f[2] - z, z - f[3]); wall = Math.min(wall, smooth(.14, .82, dd)); }
      const p = (.16 + .64 * dens) * edge * wall;
      if (R(cx, cz, i, j, 'p') > p) continue;
      const h = (.09 + .21 * Math.pow(R(cx, cz, i, j, 'h'), 1.5)) * (.78 + .52 * dens);
      pushGrass(x, GROUND_TOP - .01, z, R(cx, cz, i, j, 'y') * 6.283, h, .58 + .60 * R(cx, cz, i, j, 'w'), R(cx, cz, i, j, 't'), 0);
      report.grass++;
    }
  }
  // -------- shore: reeds + river rocks on earth cells that touch water --------
  for (const [cx, cz, role] of src.land) {
    if (role !== 'terrain' && role !== 'terrain_moss') continue;
    for (const [dx, dz] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      if (roleAt(cx + dx, cz + dz) !== 'water') continue;
      const k = cx + ',' + cz + ',' + dx + ',' + dz;
      if (R(k, 'reed') > .52) {
        const n = 3 + Math.floor(R(k, 'n') * 4);
        for (let i = 0; i < n; i++) {
          const along = (R(k, i, 'a') - .5) * .9, back = .08 + R(k, i, 'b') * .30;
          const x = cx + dx * (.5 - back) + (dz ? along : 0), z = cz + dz * (.5 - back) + (dx ? along : 0);
          pushGrass(x, WATER_TOP + .02, z, R(k, i, 'y') * 6.283, .45 + .48 * R(k, i, 'h'), .55 + .30 * R(k, i, 'w'), R(k, i, 't'), 1);
          report.reeds++;
        }
      }
      if (R(k, 'rock') > .50) {
        const n = 1 + Math.floor(R(k, 'rn') * 2);
        for (let i = 0; i < n; i++) {
          const along = (R(k, i, 'ra') - .5) * .8, back = .06 + R(k, i, 'rb') * .22, r = .09 + .13 * R(k, i, 'rr'), c = ROCK[Math.floor(R(k, i, 'rc') * ROCK.length)];
          const x = cx + dx * (.5 - back) + (dz ? along : 0), z = cz + dz * (.5 - back) + (dx ? along : 0);
          pushBlob(x, GROUND_TOP + r * .20, z, r, 1.2 + .4 * R(k, i, 'sx'), .58, 1 + .4 * R(k, i, 'sz'), R(k, i, 'ry') * 6.283, c[0], c[1], c[2], 1, r > .15);
          report.rocks++;
        }
      }
    }
  }
  // -------- bushes at building corners and flanking doors (multi-puff organic clusters, never in a door corridor) --------
  const bushSpots = [];
  for (const f of foot) for (const [sx, sz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    const x = (sx < 0 ? f[0] : f[1]) + sx * .56, z = (sz < 0 ? f[2] : f[3]) + sz * .56;
    bushSpots.push([x, z]);
  }
  for (const o of doors) for (const s of [-1, 1]) {
    const lx = o.c + s * (o.width / 2 + 1.28), co = Math.cos(o.yaw), si = Math.sin(o.yaw);
    bushSpots.push([o.origin[0] + co * lx + si * .68, o.origin[1] - si * lx + co * .68]);
  }
  bushSpots.forEach(([x, z], i) => {
    if (!earth(x, z) || nearDoor(x, z, .82, 2.4) || R('bush', i) < .30) return;
    const base = .32 + .20 * R('bush', i, 'r');
    const n = 6 + Math.floor(R('bush', i, 'n') * 4);
    for (let k = 0; k < n; k++) {
      const a = (k / Math.max(1, n - 1)) * 6.283 + (R('bush', i, k, 'a') - .5) * .8;
      const rr = k === 0 ? 0 : base * (.48 + .52 * R('bush', i, k, 'd'));
      const r = base * (k === 0 ? .88 : (.42 + .36 * R('bush', i, k, 'q')));
      const lift = k === 0 ? r * .68 : r * (.52 + .42 * R('bush', i, k, 'ly'));
      const bx = x + Math.cos(a) * rr, bz = z + Math.sin(a) * rr, c = green(i, k);
      const tone = k === 0 ? .82 : (.92 + .22 * R('bush', i, k, 'tn'));
      pushBlob(bx, GROUND_TOP + lift, bz, r, 1.05, .82 + .18 * R('bush', i, k, 'sy'), 1.0, R('bush', i, k, 'y') * 6.283, c[0] * tone, c[1] * tone, c[2] * tone, 0, k < 3);
    }
    if (R('bush', i, 'fl') > .42) {
      const f = FLOWER[Math.floor(R('bush', i, 'fc') * FLOWER.length)];
      for (let k = 0; k < 6; k++) {
        const a = R('bush', i, k, 'fa') * 6.283, dist = base * (.65 + .45 * R('bush', i, k, 'fd'));
        pushBlob(x + Math.cos(a) * dist, GROUND_TOP + base * (.65 + .65 * R('bush', i, k, 'fh')), z + Math.sin(a) * dist, .036, 1, .9, 1, 0, f[0], f[1], f[2], 2);
        report.flowers++;
      }
    }
    report.bushes++;
  });
  // -------- flower meadows --------
  const patches = [];
  for (const [cx, cz, role] of src.land) if (role === 'terrain' && !inFoot(cx, cz, .8) && !nearDoor(cx, cz) && fbm2(seed, cx * .55 + 11, cz * .55 + 7, 2) > .64 && R(cx, cz, 'patch') > .5) patches.push([cx, cz]);
  patches.slice(0, 4).forEach(([cx, cz], pi) => {
    const f = FLOWER[Math.floor(R('patch', pi, 'c') * FLOWER.length)], f2 = FLOWER[Math.floor(R('patch', pi, 'c2') * FLOWER.length)];
    const n = 7 + Math.floor(R('patch', pi, 'n') * 6);
    for (let k = 0; k < n; k++) {
      const x = cx + (R('patch', pi, k, 'x') - .5) * .9, z = cz + (R('patch', pi, k, 'z') - .5) * .9, c = R('patch', pi, k, 'q') > .3 ? f : f2;
      if (!earth(x, z) || inFoot(x, z, .3)) continue;
      const h = .13 + .12 * R('patch', pi, k, 'h');
      pushGrass(x, GROUND_TOP - .01, z, R('patch', pi, k, 'y') * 6.283, h * .8, .55, R('patch', pi, k, 't'), 0);
      pushBlob(x, GROUND_TOP + h, z, .040 + .014 * R('patch', pi, k, 'r'), 1, .7, 1, 0, c[0], c[1], c[2], 2); report.flowers++;
    }
  });

  // -------- semantic voxels from the authored VEC1: fence, vine, flower. Positions are the real data. --------
  const lv0 = src.layers[0], g0 = lv0?.lo ?? -Infinity;   // ground-level voxel row
  const fence = voxels.filter(v => v.role === 'fence' && v.y === g0), fset = new Set(fence.map(v => v.x + ',' + v.z));
  for (const v of fence) {
    report.fencePosts++;
    const id = `fence/${v.x}/${v.z}`, col = v.rgb[0] << 16 | v.rgb[1] << 8 | v.rgb[2];
    const jit = (R(id, 'j') - .5) * .02, post = (list, sfx, x, y, w, h, z, d, role = 'wood') => list.push({ id: owner + '/finish/' + id + sfx, role, color: col, poly: rect(x, y, w, h), z: [z, z + d], origin: [0, 0], yaw: 0, finish: true });
    post(propParts, '/post', v.x - .05 + jit, GROUND_TOP - .03, .10, .98 + (R(id, 'ph') - .5) * .06, v.z - .05, .10);
    post(propParts, '/cap', v.x - .07 + jit, GROUND_TOP + .93, .14, .045, v.z - .07, .14, 'trim');
    for (const [dx, dz] of [[1, 0], [0, 1]]) if (fset.has((v.x + dx) + ',' + (v.z + dz))) for (const [k, y] of [['a', .60], ['b', .88]]) {
      if (dx) post(propParts, '/rail' + k, v.x + .05, GROUND_TOP + y, .90, .07, v.z - .022, .044);
      else post(propParts, '/rail' + k, v.x - .022, GROUND_TOP + y, .044, .07, v.z + .05, .90);
    }
  }
  const rect0 = foot[0];
  for (const v of voxels.filter(v => v.role === 'vine' || v.role === 'flower')) {
    const inZ = v.z >= rect0[2] && v.z <= rect0[3], inX = v.x >= rect0[0] && v.x <= rect0[1];
    const cand = [[v.x - rect0[0], 'x0', inZ], [rect0[1] - v.x, 'x1', inZ], [v.z - rect0[2], 'z0', inX], [rect0[3] - v.z, 'z1', inX]].filter(c => c[2] && c[0] >= 0).map(([a, k]) => [a, k]).sort((a, b) => a[0] - b[0]);
    const d = cand[0] && cand[0][0] <= 1.6 ? cand[0] : null;
    if (!d) continue;
    const ax = d[1][0], neg = d[1][1] === '0', fx = ax === 'x', plane = fx ? (neg ? rect0[0] : rect0[1]) : (neg ? rect0[2] : rect0[3]);
    const out = neg ? -1 : 1;
    const n = v.role === 'flower' ? 4 : 4;
    for (let k = 0; k < n; k++) {
      const u = (R('ivy', v.x, v.y, v.z, k, 'u') - .5) * .62, hgt = (R('ivy', v.x, v.y, v.z, k, 'h') - .5) * .62, r = .15 + .10 * R('ivy', v.x, v.y, v.z, k, 'r');
      const off = plane + out * (.06 + .05 * R('ivy', v.x, v.y, v.z, k, 'o'));
      const bx = fx ? off : v.x + u, bz = fx ? v.z + u : off, by = v.y + hgt;
      if (!blobClear(bx, by, bz, r, fx ? [.45, 1.15, 1.15] : [1.15, 1.15, .45], openings)) continue;
      if (v.role === 'flower') {
        const lin = (c) => Math.pow(c / 255, 2.2);
        const f = [lin(v.rgb[0]), lin(v.rgb[1]), lin(v.rgb[2])];
        pushBlob(bx, by, bz, r * .55, 1, 1, 1, 0, f[0], f[1], f[2], 2); report.flowers++;
      } else {
        const c = green('ivy', k);
        pushBlob(bx, by, bz, r, fx ? .48 : 1.2, 1.25, fx ? 1.2 : .48, 0, c[0] * .86, c[1] * .92, c[2] * .86, 4); report.ivy++;
      }
    }
  }
  // -------- planters (real boxes from geometry.mjs) get organic layered foliage + blossoms below the sill --------
  for (const p of fin.planters) {
    if (p.kind === 'planter') {
      const o = p.o, n = 8;
      const fc = FLOWER[Math.floor(R(p.id, 'fc') * FLOWER.length)];
      for (let k = 0; k < n; k++) {
        const u = (k + .20 + .60 * R(p.id, k, 'u')) / n;
        const lx = o.l + .02 + u * (o.width - .04);
        const w = worldPt({ origin: o.origin, yaw: o.yaw }, lx, p.top[1] + .02, .10 + (R(p.id, k, 'z') - .5) * .08);
        const c = green(p.id, k), r = .085 + .045 * R(p.id, k, 'r');
        const droop = R(p.id, k, 'dr') > .62 ? -.025 : .025;
        pushBlob(w[0], w[1] + r * .46 + droop, w[2], r, 1.15, .78 + .26 * R(p.id, k, 'sy'), 1.05, R(p.id, k, 'ry') * 6.283, c[0], c[1], c[2], 0);
        if (R(p.id, k, 'f') > .30) {
          const w2 = worldPt({ origin: o.origin, yaw: o.yaw }, lx + (R(p.id, k, 'fx') - .5) * .08, p.top[1] + .04 + r * 1.05, .13 + (R(p.id, k, 'fz') - .5) * .05);
          pushBlob(w2[0], w2[1], w2[2], .034 + .012 * R(p.id, k, 'fr'), 1, .9, 1, 0, fc[0], fc[1], fc[2], 2); report.flowers++;
        }
      }
    } else if (p.kind === 'step') {
      const [x, z] = p.pos;
      if (!earth(x, z) || inFoot(x, z, .0) || ![[1, 1], [1, -1], [-1, 1], [-1, -1]].every(([a, b]) => earth(x + a * p.size[0] * .35, z + b * p.size[0] * .35))) continue;
      propParts.push({ id: owner + '/finish/step/' + p.id, role: 'step', color: 0x9b9080, poly: rect(-p.size[0] / 2, GROUND_TOP - .035, p.size[0], .085), z: [-p.size[1] / 2, p.size[1] / 2], origin: [x, z], yaw: p.yaw, finish: true });
      report.steps++;
    }
  }
  // -------- one or two trees on tile corners with clean eave clearance & layered painterly canopy --------
  const corners = [[minX + .85, minZ + .85], [maxX - .85, minZ + .85], [minX + .85, maxZ - .85], [maxX - .85, maxZ - .85]]
    .filter(([x, z]) => earth(x, z) && !inFoot(x, z, 1.65)).sort((a, b) => R('tree', a[0], a[1]) - R('tree', b[0], b[1])).slice(0, 2);
  corners.forEach(([x, z], i) => {
    const jx = x + (R('tree', i, 'x') - .5) * .35, jz = z + (R('tree', i, 'z') - .5) * .35, h = 2.45 + .95 * R('tree', i, 'h'), tw = .18 + .05 * R('tree', i, 'w');
    propParts.push({ id: owner + '/finish/tree/' + i + '/trunk', role: 'wood', color: 0x563e2a, poly: [[-tw, GROUND_TOP - .05], [tw, GROUND_TOP - .05], [tw * .52, GROUND_TOP + h], [-tw * .52, GROUND_TOP + h]], z: [-tw, tw], origin: [jx, jz], yaw: R('tree', i, 'y') * 3, finish: true });
    const nb = 11 + Math.floor(R('tree', i, 'nb') * 4);
    for (let k = 0; k < nb; k++) {
      const a = (k / Math.max(1, nb - 1)) * 6.283 + (R('tree', i, k, 'a') - .5) * .6;
      const tier = k < 2 ? 0 : (k < 7 ? 1 : 2);
      const rr = tier === 0 ? .18 * R('tree', i, k, 'd') : (tier === 1 ? .62 + .42 * R('tree', i, k, 'd') : .32 + .35 * R('tree', i, k, 'd'));
      const r = tier === 0 ? (.90 + .22 * R('tree', i, k, 'r')) : (tier === 1 ? (.58 + .32 * R('tree', i, k, 'r')) : (.50 + .28 * R('tree', i, k, 'r')));
      const ay = tier === 0 ? .35 : (tier === 1 ? .22 + .45 * R('tree', i, k, 'ay') : .92 + .55 * R('tree', i, k, 'ay'));
      const c = green('tree' + i, k);
      const tone = tier === 0 ? .76 : (tier === 2 ? 1.15 : .96);
      pushBlob(jx + Math.cos(a) * rr * 1.1, GROUND_TOP + h + ay, jz + Math.sin(a) * rr * 1.1, r, 1.05, .86, 1.0, R('tree', i, k, 'y') * 6.28, c[0] * tone, c[1] * tone, c[2] * tone, 3, k < 7);
    }
    report.trees++;
  });

  // -------- land map texture (R water, G path stone, B foundation/paved, A drain grate) --------
  const w = maxX - minX + 1, h = maxZ - minZ + 1, data = new Uint8Array(w * h * 4);
  for (const [x, z, r] of src.land) {
    const o = ((z - minZ) * w + (x - minX)) * 4;
    if (r === 'water') data[o] = 255; else if (r === 'path_stone') data[o + 1] = 255; else if (r === 'foundation') data[o + 2] = 255; else if (r === 'drain_grate') data[o + 3] = 255;
  }
  return { grass: new Float32Array(grass), blobs: new Float32Array(blobs), propParts, casters, report, landTex: { data, w, h, minX: minX - .5, minZ: minZ - .5 } };
}

function blobClear(x, y, z, r, sc, openings) {
  const lo = [x - r * sc[0], y - r * sc[1], z - r * sc[2]], hi = [x + r * sc[0], y + r * sc[1], z + r * sc[2]];
  for (const o of openings) {
    const co = Math.cos(o.yaw), si = Math.sin(o.yaw), pts = [];
    for (const a of [o.l, o.r]) for (const d of [-.3, 1.2]) pts.push([o.origin[0] + co * a + si * d, o.origin[1] - si * a + co * d]);
    const ol = [Math.min(...pts.map(q => q[0])), o.b, Math.min(...pts.map(q => q[1]))], oh = [Math.max(...pts.map(q => q[0])), o.top, Math.max(...pts.map(q => q[1]))];
    if (lo[0] < oh[0] && hi[0] > ol[0] && lo[1] < oh[1] && hi[1] > ol[1] && lo[2] < oh[2] && hi[2] > ol[2]) return false;
  }
  return true;
}
