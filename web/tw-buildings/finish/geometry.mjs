// Finishing members. Everything here is ADDITIVE: the members produced by form/layout.mjs are never edited,
// and every added member is checked against the real opening volumes (see clearOfOpenings).
import { unit } from './rng.mjs';
import { EXTRA_COLOR } from './palette.mjs';

const rect = (x, y, w, h) => [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];
export const worldPt = (p, a, y, z) => { const co = Math.cos(p.yaw), si = Math.sin(p.yaw); return [p.origin[0] + co * a + si * z, y, p.origin[1] - si * a + co * z]; };
const sub = (a, b) => a.map((v, i) => v - b[i]);
const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
const norm = (a) => { const l = Math.hypot(...a); return a.map(v => v / l); };
function ccw(poly) { let s = 0; for (let i = 0; i < poly.length; i++) { const p = poly[i], q = poly[(i + 1) % poly.length]; s += p[0] * q[1] - q[0] * p[1]; } return s >= 0 ? poly : [...poly].reverse(); }

// ---- real openings, derived from the member ids the composer emitted (jamb pairs) ----
export function deriveOpenings(parts, src) {
  const by = new Map();
  for (const p of parts) {
    const m = /^(.*?)\/(level\/(\d+)\/(front|back|left|right))\/(.+)\/(jamb)\/(l|r)$/.exec(p.id);
    if (!m) continue;
    const key = m[2] + '/' + m[5];
    const o = by.get(key) ?? { key, face: m[2], level: +m[3], faceName: m[4], id: m[5], origin: p.origin, yaw: p.yaw };
    o[m[7]] = p; by.set(key, o);
  }
  const ids = new Set(parts.map(p => p.id));
  const out = [];
  for (const o of by.values()) {
    if (!o.l || !o.r) continue;
    const l = Math.min(...o.l.poly.map(q => q[0])), r = Math.max(...o.r.poly.map(q => q[0]));
    const b = Math.min(...o.l.poly.map(q => q[1])), top = Math.max(...o.l.poly.map(q => q[1]));
    const owner = o.l.id.slice(0, o.l.id.indexOf('/level/'));
    const door = !ids.has(owner + '/' + o.face + '/' + o.id + '/lintel');
    const c = (l + r) / 2, co = Math.cos(o.yaw), si = Math.sin(o.yaw);
    const layer = src.layers[o.level], y0 = layer.lo - .5;
    out.push({
      key: o.key, id: o.id, face: o.face, level: o.level, faceName: o.faceName, door, l, r, b, top, y0, c,
      origin: o.origin, yaw: o.yaw, width: r - l, height: top - b,
      center: [o.origin[0] + co * c, (top + b) / 2, o.origin[1] - si * c], out: [si, 0, co],
      source: !o.id.startsWith('inferred-'),
    });
  }
  return out.sort((a, b) => a.key < b.key ? -1 : 1);
}

export function rooms(src) {
  return src.layers.map((ly, i) => {
    const [xl, xr, zf, zb] = ly.bounds, t = .26;
    return { level: i, min: [xl - .35 + t, ly.lo - .5, zf - .35 + t], max: [xr + .35 - t, ly.hi + .5, zb + .35 - t] };
  });
}

// Axis aligned world box of a part (exact for the yaw we use; conservative otherwise).
export function partBox(p) {
  const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
  for (const q of p.poly) for (const z of p.z) { const w = worldPt(p, q[0], q[1], z); for (let i = 0; i < 3; i++) { lo[i] = Math.min(lo[i], w[i]); hi[i] = Math.max(hi[i], w[i]); } }
  return { lo, hi };
}
export function clearOfOpenings(p, openings, pad = .02) {
  const bx = partBox(p);
  for (const o of openings) {
    const co = Math.cos(o.yaw), si = Math.sin(o.yaw);
    // opening clear volume: inner width/height, from 0.3 m inside the wall to 1.2 m outside
    const pts = [];
    for (const a of [o.l + pad, o.r - pad]) for (const d of [-.3, 1.2]) pts.push([o.origin[0] + co * a + si * d, o.origin[1] - si * a + co * d]);
    const lo = [Math.min(...pts.map(q => q[0])), o.b + pad, Math.min(...pts.map(q => q[1]))], hi = [Math.max(...pts.map(q => q[0])), o.top - pad, Math.max(...pts.map(q => q[1]))];
    if (bx.lo[0] < hi[0] && bx.hi[0] > lo[0] && bx.lo[1] < hi[1] && bx.hi[1] > lo[1] && bx.lo[2] < hi[2] && bx.hi[2] > lo[2]) return false;
  }
  return true;
}

export const TILE_PITCH = .30;   // world metres along the slope; the shader uses the same constant

export function finishMembers(src, composed, openings) {
  const { owner, seed, parts } = composed;
  const geo = [], props = [], lanterns = [], planters = [], skipped = [];
  const colorOf = (role) => parts.find(p => p.role === role)?.color ?? EXTRA_COLOR[role] ?? 0x888888;
  const ids = new Set();
  const origin0 = [0, 0];
  const add = (list, id, role, poly, z0, z1, origin = origin0, yaw = 0, color) => {
    id = owner + '/finish/' + id;
    if (ids.has(id)) throw Error('dup ' + id);
    if (!(z1 > z0) || !poly.flat().every(Number.isFinite)) throw Error('bad finish part ' + id);
    const part = { id, role, color: color ?? colorOf(role), poly: ccw(poly), z: [z0, z1], origin: [...origin], yaw, finish: true };
    if (!clearOfOpenings(part, openings)) { skipped.push(id); return; }
    ids.add(id); list.push(part);
  };
  const box = (list, id, role, x, y, z, w, h, d, o, yaw, color) => { if (Math.min(w, h, d) > 0) add(list, id, role, rect(x, y, w, h), z, z + d, o, yaw, color); };

  // ---------- roof: real tile courses, fascia, verge boards, gutters ----------
  const slabs = parts.filter(p => /\/roof\/(front|back)$/.test(p.id));
  const layerTop = src.layers.at(-1), topY0 = layerTop.lo - .5;
  for (const p of slabs) {
    const k = p.id.endsWith('/front') ? 'front' : 'back';
    const T = [p.poly[3], p.poly[2]];                 // top surface line (profile u,y)
    const eaveIdx = T[0][1] < T[1][1] ? 0 : 1, E = T[eaveIdx], C = T[1 - eaveIdx];
    const [zs, ze] = p.z;
    const zm = (zs + ze) / 2, WE = worldPt(p, E[0], E[1], zm), WC = worldPt(p, C[0], C[1], zm);
    const V = norm(sub(WC, WE)), ve = dot(WE, V), vc = dot(WC, V);
    const len2 = Math.hypot(C[0] - E[0], C[1] - E[1]), dir = [(C[0] - E[0]) / len2, (C[1] - E[1]) / len2];
    let m = [-dir[1], dir[0]]; if (m[1] < 0) m = [-m[0], -m[1]];
    for (let vk = Math.ceil((ve + .10) / TILE_PITCH) * TILE_PITCH, n = 0; vk + TILE_PITCH <= vc - .03; vk += TILE_PITCH, n++) {
      const t = (vk - ve) / (vc - ve), S = [E[0] + (C[0] - E[0]) * t, E[1] + (C[1] - E[1]) * t];
      const q = (du, hm) => [S[0] + dir[0] * du + m[0] * hm, S[1] + dir[1] * du + m[1] * hm];
      add(geo, `${k}/course/${n}`, 'tile', [q(0, -.004), q(TILE_PITCH, -.004), q(TILE_PITCH, .006), q(0, .044)], zs, ze, p.origin, p.yaw, p.color);
    }
    // fascia + gutter on the eave end face
    const sgn = Math.sign(E[0] - C[0]) || 1, ex = E[0], ey = E[1];
    const x0f = sgn > 0 ? ex - .012 : ex - .036, fw = .048;
    add(geo, `${k}/fascia`, 'fascia', rect(x0f, ey - .075, fw, .385), zs - .03, ze + .03, p.origin, p.yaw);
    const gx = sgn > 0 ? ex + .036 : ex - .036 - .10, g = sgn > 0
      ? [[gx, ey - .05], [gx + .10, ey - .02], [gx + .10, ey + .115], [gx, ey + .115]]
      : [[gx + .10, ey - .05], [gx + .10, ey + .115], [gx, ey + .115], [gx, ey - .02]];
    add(geo, `${k}/gutter`, 'metal', g, zs + .04, ze - .04, p.origin, p.yaw);
    // verge (barge) boards on the gable rakes: slab profile lifted at the top, dropped at the bottom
    const P = p.poly, vp = [[P[0][0], P[0][1] - .075], [P[1][0], P[1][1] - .075], [P[2][0], P[2][1] + .05], [P[3][0], P[3][1] + .05]];
    add(geo, `${k}/verge/0`, 'fascia', vp, zs - .05, zs, p.origin, p.yaw);
    add(geo, `${k}/verge/1`, 'fascia', vp, ze, ze + .05, p.origin, p.yaw);

    // downspout from the front eave end (only the 'front' slab, nearest the street), on the building's low-x corner
    if (k === 'front') {
      const x0 = layerTop.bounds[0] - .35, z0 = layerTop.bounds[2] - .35;
      const lower = src.layers.every(ly => Math.abs(ly.bounds[2] - layerTop.bounds[2]) < 1e-6 && ly.bounds[0] <= layerTop.bounds[0] + 1e-6);
      if (lower) {
        const xp = x0 + .42, eaveOut = Math.abs(worldPt(p, E[0], E[1], zm)[2] - z0), yh = E[1] - .02, drop = eaveOut + .06;
        const pipeTop = yh - drop, groundTop = .48;
        // elbow: profile (a = distance out of wall, y), extruded along world +x; yaw = pi/2 maps local a -> -world z
        add(geo, 'downspout/elbow', 'metal', [[.09, pipeTop], [.16, pipeTop], [eaveOut + .10, yh + .02], [eaveOut + .03, yh + .02]], 0, .07, [xp - .035, z0], Math.PI / 2);
        box(geo, 'downspout/pipe', 'metal', .09, groundTop + .05, 0, .07, pipeTop - groundTop - .05 + .005, .07, [xp - .035, z0], Math.PI / 2);
        box(geo, 'downspout/shoe', 'metal', .075, groundTop - .01, -.0125, .10, .08, .095, [xp - .035, z0], Math.PI / 2);
        for (const yy of [groundTop + 1.0, pipeTop - .35]) if (yy > groundTop + .3) box(geo, 'downspout/strap/' + yy.toFixed(2), 'metal', 0, yy, .0175, .17, .03, .035, [xp - .035, z0], Math.PI / 2);
      }
    }
  }

  // ---------- door lanterns + step stones + planters ----------
  const byFace = new Map();
  for (const o of openings) (byFace.get(o.face) ?? byFace.set(o.face, []).get(o.face)).push(o);
  const len = (o) => { const f = src.layers[o.level].bounds; return (o.faceName === 'front' || o.faceName === 'back' ? (f[1] - f[0]) : (f[3] - f[2])) + .7; };
  for (const o of openings) {
    const L = len(o);
    if (o.door && o.level === 0) {
      const others = byFace.get(o.face).filter(q => q !== o);
      const free = (x) => x - .25 > -L / 2 + .2 && x + .25 < L / 2 - .2 && others.every(q => x + .12 < q.l - .13 - .1 || x - .12 > q.r + .13 + .1);
      const side = [o.c + o.width / 2 + .30 + .08, o.c - o.width / 2 - .30 - .08].find(free);
      if (side !== undefined) {
        const ya = o.top - .30, org = o.origin, yaw = o.yaw;
        box(geo, `lantern/${o.id}/arm`, 'metal', side - .018, ya, 0, .036, .036, .24, org, yaw);
        box(geo, `lantern/${o.id}/hang`, 'metal', side - .008, ya - .09, .205, .016, .09, .016, org, yaw);
        box(geo, `lantern/${o.id}/cap`, 'metal', side - .075, ya - .105, .13, .15, .03, .15, org, yaw);
        box(geo, `lantern/${o.id}/glass`, 'lantern', side - .055, ya - .275, .15, .11, .17, .11, org, yaw);
        box(geo, `lantern/${o.id}/base`, 'metal', side - .068, ya - .295, .137, .136, .02, .136, org, yaw);
        const co = Math.cos(yaw), si = Math.sin(yaw);
        lanterns.push({ id: `lantern/${o.id}`, pos: [org[0] + co * side + si * .205, ya - .19, org[1] - si * side + co * .205], out: o.out });
      }
      // stepping stones from the door, seeded; skipped later by env.mjs if the cell is not plain ground
      {
        for (let i = 0; i < 3; i++) {
          const d = .62 + i * .62 + (unit(owner, seed, o.id, 'sd', i) - .5) * .12, lat = (unit(owner, seed, o.id, 'sl', i) - .5) * .30;
          const w = .46 + unit(owner, seed, o.id, 'sw', i) * .16, h = .40 + unit(owner, seed, o.id, 'sh', i) * .12;
          const co = Math.cos(o.yaw), si = Math.sin(o.yaw);
          const px = o.origin[0] + co * (o.c + lat) + si * (d + .2), pz = o.origin[1] - si * (o.c + lat) + co * (d + .2);
          planters.push({ kind: 'step', id: `${o.id}/step/${i}`, pos: [px, pz], size: [w, h], yaw: o.yaw + (unit(owner, seed, o.id, 'sy', i) - .5) * .5 });
        }
      }
    } else if (!o.door && o.level === 0 && o.b - .60 > o.y0 + .15 && unit(owner, seed, o.id, 'box') > .30) {
      const x = o.l - .02, w = o.width + .04, y = o.b - .60;
      box(geo, `planter/${o.id}/box`, 'wood', x, y, .0, w, .27, .17, o.origin, o.yaw);
      box(geo, `planter/${o.id}/rim`, 'trim', x - .02, y + .24, -.0, w + .04, .035, .19, o.origin, o.yaw);
      planters.push({ kind: 'planter', id: `${o.id}/planter`, o, top: [o.c, y + .27, .09] });
    }
  }
  return { geo, props, lanterns, planters, skipped, V: null };
}
