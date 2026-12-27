// Unified Tokyo streetscape generator in the exact same district world-meter coordinate frame.
// Produces:
//   - Static street geometry (asphalt roads, raised sidewalks, curbs, crosswalks, lane markings, tactile blocks)
//   - Shared instanced prop transforms (streetlights, traffic signals, street trees, left-hand Tokyo vehicles/taxis,
//     vending machines, corner bollards/guardrails)
//   - Semantic street emitters (streetlight pools, vehicle headlights/taillights, vending machine glow)
import { crossTreeX } from './art.mjs';
import { hash32, mulberry32 } from '../finish/rng.mjs';
import { DISTRICT, ROAD_Y, SIDEWALK_H } from './district.mjs';

function worldBox(id, role, color, x0, x1, y0, y1, z0, z1, lod = 'macro', meta = null) {
  if (x1 - x0 < 1e-4 || y1 - y0 < 1e-4 || z1 - z0 < 1e-4) return null;
  const cx = (x0 + x1) * 0.5, cz = (z0 + z1) * 0.5;
  const hw = (x1 - x0) * 0.5, hd = (z1 - z0) * 0.5;
  return {
    id,
    role,
    color,
    origin: [cx, cz],
    yaw: 0,
    poly: [[-hw, y0], [hw, y0], [hw, y1], [-hw, y1]],
    z: [-hd, hd],
    lod,
    emis: meta?.emis ?? 0,
    room: meta?.room ?? 0,
    seedVal: meta?.seedVal ?? null,
  };
}

export function buildStreetscape(district, seed = 11) {
  const rnd = mulberry32(hash32(`tokyo-street:${seed}`));
  const D = DISTRICT;
  const parts = [];
  const push = (p) => { if (p) parts.push(p); };
  const emitters = [];

  const instances = {
    streetlights: [],
    signals: [],
    trees: [],
    treeCanopies: [],
    vehicles: [],
    vending: [],
    bollards: [],
  };

  // ---- 1. CONTINUOUS ASPHALT ROAD SUBSTRATE (y = -0.25 .. 0.0) ----
  const R = D.extendReach;
  push(worldBox('street/asphalt/base', 'asphalt', 0x2a2d33, -R, R, -0.28, ROAD_Y, -R, R, 'macro'));

  // ---- 2. FOUR RAISED SIDEWALK BLOCK PLATFORMS + CURBS (y = 0.0 .. 0.16) ----
  const blocks = [
    { id: 'NW', x0: -D.blockOuterX, x1: -D.aveOuterX, z0: -D.blockOuterZ, z1: -D.crossOuterZ },
    { id: 'NE', x0: D.aveOuterX, x1: D.blockOuterX, z0: -D.blockOuterZ, z1: -D.crossOuterZ },
    { id: 'SW', x0: -D.blockOuterX, x1: -D.aveOuterX, z0: D.crossOuterZ, z1: D.blockOuterZ },
    { id: 'SE', x0: D.aveOuterX, x1: D.blockOuterX, z0: D.crossOuterZ, z1: D.blockOuterZ },
  ];

  // Each sidewalk extends right up to the roadway curb (aveRoadHalfW = 7, crossRoadHalfW = 5.5)
  const sidewalkRects = [
    { id: 'NW', x0: -D.blockOuterX, x1: -D.aveRoadHalfW, z0: -D.blockOuterZ, z1: -D.crossRoadHalfW, sx: 1, sz: 1 },
    { id: 'NE', x0: D.aveRoadHalfW, x1: D.blockOuterX, z0: -D.blockOuterZ, z1: -D.crossRoadHalfW, sx: -1, sz: 1 },
    { id: 'SW', x0: -D.blockOuterX, x1: -D.aveRoadHalfW, z0: D.crossRoadHalfW, z1: D.blockOuterZ, sx: 1, sz: -1 },
    { id: 'SE', x0: D.aveRoadHalfW, x1: D.blockOuterX, z0: D.crossRoadHalfW, z1: D.blockOuterZ, sx: -1, sz: -1 },
  ];

  for (const sw of sidewalkRects) {
    // Raised concrete sidewalk slab
    push(worldBox(`street/sidewalk/${sw.id}`, 'sidewalk', 0x7b7f84, sw.x0, sw.x1, ROAD_Y, SIDEWALK_H, sw.z0, sw.z1, 'macro'));

    // Granite curb strips along avenue edge & cross-street edge
    const curbW = 0.24;
    const aveCurbX0 = sw.sx > 0 ? sw.x1 - curbW : sw.x0;
    const aveCurbX1 = sw.sx > 0 ? sw.x1 : sw.x0 + curbW;
    push(worldBox(`street/curb/${sw.id}/ave`, 'curb', 0x93979c, aveCurbX0, aveCurbX1, ROAD_Y, SIDEWALK_H + 0.015, sw.z0, sw.z1, 'macro'));

    const crossCurbZ0 = sw.sz > 0 ? sw.z1 - curbW : sw.z0;
    const crossCurbZ1 = sw.sz > 0 ? sw.z1 : sw.z0 + curbW;
    push(worldBox(`street/curb/${sw.id}/cross`, 'curb', 0x93979c, sw.x0, sw.x1, ROAD_Y, SIDEWALK_H + 0.015, crossCurbZ0, crossCurbZ1, 'macro'));

    // Iconic Tokyo yellow tactile Braille paving blocks (点字ブロック) inset 1.05m from curb
    const tacW = 0.32;
    const tacY0 = SIDEWALK_H;
    const tacY1 = SIDEWALK_H + 0.012;
    const tacX = sw.sx > 0 ? sw.x1 - 1.15 : sw.x0 + 1.15;
    const tacZ = sw.sz > 0 ? sw.z1 - 1.15 : sw.z0 + 1.15;
    const zMinT = sw.sz > 0 ? sw.z0 + 2.0 : tacZ - tacW * 0.5;
    const zMaxT = sw.sz > 0 ? tacZ + tacW * 0.5 : sw.z1 - 2.0;
    push(worldBox(`street/tactile/${sw.id}/ave`, 'tactile', 0xe2b926, tacX - tacW * 0.5, tacX + tacW * 0.5, tacY0, tacY1, zMinT, zMaxT, 'detail'));

    const xMinT = sw.sx > 0 ? sw.x0 + 2.0 : tacX - tacW * 0.5;
    const xMaxT = sw.sx > 0 ? tacX + tacW * 0.5 : sw.x1 - 2.0;
    push(worldBox(`street/tactile/${sw.id}/cross`, 'tactile', 0xe2b926, xMinT, xMaxT, tacY0, tacY1, tacZ - tacW * 0.5, tacZ + tacW * 0.5, 'detail'));
  }

  // Outer perimeter distant sidewalk aprons so surrounding outer streets read cleanly
  const outMinX = D.blockOuterX + D.outerStreetW;
  const outMinZ = D.blockOuterZ + D.outerStreetW;
  push(worldBox('street/outer/W', 'sidewalk', 0x62666c, -R, -outMinX, ROAD_Y, SIDEWALK_H, -R, R, 'macro'));
  push(worldBox('street/outer/E', 'sidewalk', 0x62666c, outMinX, R, ROAD_Y, SIDEWALK_H, -R, R, 'macro'));
  push(worldBox('street/outer/N', 'sidewalk', 0x62666c, -outMinX, outMinX, ROAD_Y, SIDEWALK_H, -R, -outMinZ, 'macro'));
  push(worldBox('street/outer/S', 'sidewalk', 0x62666c, -outMinX, outMinX, ROAD_Y, SIDEWALK_H, outMinZ, R, 'macro'));

  // ---- 3. ROAD MARKINGS: ZEBRA CROSSWALKS, STOP BARS, LANE DASHES & CENTER LINES ----
  const mY0 = ROAD_Y;
  const mY1 = ROAD_Y + 0.010;
  const WHITE = 0xe4e6e8;
  const YELLOW = 0xebb02e;

  // Zebra crosswalks on all 4 legs of the central intersection
  const cwW = 3.2;
  // North & South legs across main avenue (x in [-6.3, +6.3])
  for (const sgn of [-1, 1]) {
    const zC = sgn * (D.crossRoadHalfW + 2.1);
    for (let x = -5.85; x <= 5.85; x += 1.05) {
      push(worldBox(`street/cw/ave_${sgn}_${x.toFixed(1)}`, 'paint', WHITE, x - 0.28, x + 0.28, mY0, mY1, zC - cwW * 0.5, zC + cwW * 0.5, 'macro'));
    }
    // Stop bar (left-hand traffic side only, plus full bar on both approaches)
    const stopZ = sgn * (D.crossRoadHalfW + 4.4);
    push(worldBox(`street/stop/ave_${sgn}`, 'paint', WHITE, sgn > 0 ? 0.35 : -6.6, sgn > 0 ? 6.6 : -0.35, mY0, mY1, stopZ - 0.22, stopZ + 0.22, 'macro'));
  }
  // West & East legs across cross street (z in [-4.8, +4.8])
  for (const sgn of [-1, 1]) {
    const xC = sgn * (D.aveRoadHalfW + 2.1);
    for (let z = -4.2; z <= 4.2; z += 1.05) {
      push(worldBox(`street/cw/cross_${sgn}_${z.toFixed(1)}`, 'paint', WHITE, xC - cwW * 0.5, xC + cwW * 0.5, mY0, mY1, z - 0.28, z + 0.28, 'macro'));
    }
    const stopX = sgn * (D.aveRoadHalfW + 4.4);
    push(worldBox(`street/stop/cross_${sgn}`, 'paint', WHITE, stopX - 0.22, stopX + 0.22, mY0, mY1, sgn > 0 ? -5.1 : 0.35, sgn > 0 ? -0.35 : 5.1, 'macro'));
  }

  // Main avenue double-yellow center line + dashed lane dividers (north & south of intersection)
  for (const sgn of [-1, 1]) {
    const zStart = sgn * (D.crossRoadHalfW + 5.2);
    const zEnd = sgn * (D.blockOuterZ + 38.0);
    const za = Math.min(zStart, zEnd), zb = Math.max(zStart, zEnd);
    push(worldBox(`street/center/ave_${sgn}_a`, 'paint', YELLOW, -0.18, -0.05, mY0, mY1, za, zb, 'macro'));
    push(worldBox(`street/center/ave_${sgn}_b`, 'paint', YELLOW, 0.05, 0.18, mY0, mY1, za, zb, 'macro'));
    // Dashed lane dividers at x = ±3.5m
    for (let z = za + 1.5; z < zb - 2.0; z += 7.0) {
      for (const lx of [-3.5, 3.5]) {
        push(worldBox(`street/dash/ave_${sgn}_${lx}_${z.toFixed(0)}`, 'paint', WHITE, lx - 0.08, lx + 0.08, mY0, mY1, z, z + 3.2, 'detail'));
      }
    }
  }
  // Cross street center yellow line (west & east of intersection)
  for (const sgn of [-1, 1]) {
    const xStart = sgn * (D.aveRoadHalfW + 5.2);
    const xEnd = sgn * (D.blockOuterX + 34.0);
    const xa = Math.min(xStart, xEnd), xb = Math.max(xStart, xEnd);
    push(worldBox(`street/center/cross_${sgn}`, 'paint', YELLOW, xa, xb, mY0, mY1, -0.09, 0.09, 'macro'));
  }

  // ---- 4. INSTANCED STREETLIGHTS (Tokyo sleek dark-grey LED poles + warm-white urban spill) ----
  const addLight = (x, z, yaw, warm = false) => {
    instances.streetlights.push({ pos: [x, SIDEWALK_H, z], yaw, scale: [1, 1, 1], seed: rnd() });
    // Outreach arm projects 1.8m along local +Z = [sin(yaw), 0, cos(yaw)]
    const lx = x + Math.sin(yaw) * 1.85;
    const lz = z + Math.cos(yaw) * 1.85;
    emitters.push({
      id: `street/lamp/${instances.streetlights.length}`,
      pos: [lx, 6.4, lz],
      out: [0, -1, 0],
      color: warm ? 0xffcf88 : 0xffe6c4,
      intensity: 1.55,
      radius: 17.5,
      kind: 3, // streetlight
    });
  };
  // Along Main Avenue (both curbs, every 15.5m)
  for (const z of [-44, -29, -14.5, 14.5, 29, 44]) {
    addLight(-D.aveRoadHalfW - 0.55, z, Math.PI * 0.5, false);
    addLight(D.aveRoadHalfW + 0.55, z, -Math.PI * 0.5, false);
  }
  // Along Cross Street (both curbs)
  for (const x of [-42, -26, 26, 42]) {
    addLight(x, -D.crossRoadHalfW - 0.55, 0, true);
    addLight(x, D.crossRoadHalfW + 0.55, Math.PI, true);
  }

  // ---- 5. CORNER TRAFFIC SIGNALS (4 intersection corners) ----
  const sigCorners = [
    { x: -D.aveRoadHalfW - 0.65, z: -D.crossRoadHalfW - 0.65, yaw: Math.PI * 0.5, state: 0 },
    { x: D.aveRoadHalfW + 0.65, z: -D.crossRoadHalfW - 0.65, yaw: 0, state: 1 },
    { x: -D.aveRoadHalfW - 0.65, z: D.crossRoadHalfW + 0.65, yaw: Math.PI, state: 1 },
    { x: D.aveRoadHalfW + 0.65, z: D.crossRoadHalfW + 0.65, yaw: -Math.PI * 0.5, state: 0 },
  ];
  for (const sc of sigCorners) {
    instances.signals.push({ pos: [sc.x, SIDEWALK_H, sc.z], yaw: sc.yaw, scale: [1, 1, 1], seed: sc.state });
  }

  // ---- 6. STREET TREES (Tokyo zelkova/ginkgo lined cleanly along sidewalks, clear of intersections) ----
  const addTree = (x, z) => {
    const s = 0.86 + rnd() * 0.34;
    const tyaw = rnd() * Math.PI * 2;
    // Recessed tree grate slab on sidewalk
    push(worldBox(`street/grate/${instances.trees.length}`, 'metal', 0x30353b, x - 0.65, x + 0.65, SIDEWALK_H, SIDEWALK_H + 0.015, z - 0.65, z + 0.65, 'detail'));
    instances.trees.push({ pos: [x, SIDEWALK_H, z], yaw: tyaw, scale: [s, s, s], seed: rnd() });
    // 3–4 stylized canopy clusters per tree (using finish-style soft volume instancing, modern urban deep olive/zelkova tones)
    const canopyBaseY = SIDEWALK_H + 3.4 * s;
    const crownCols = [[0.06, 0.14, 0.05], [0.08, 0.17, 0.06], [0.11, 0.16, 0.05]];
    const baseCol = crownCols[Math.floor(rnd() * crownCols.length)];
    for (let k = 0; k < 4; k++) {
      const a = tyaw + k * 1.6 + rnd() * 0.5;
      const rad = (k === 0 ? 0.15 : 0.78) * s;
      const ox = Math.cos(a) * rad, oz = Math.sin(a) * rad;
      const oy = (k === 0 ? 0.85 : 0.15 + rnd() * 0.45) * s;
      const r = (k === 0 ? 1.25 : 0.92 + rnd() * 0.25) * s;
      instances.treeCanopies.push({
        pos: [x + ox, canopyBaseY + oy, z + oz],
        radius: r,
        scale: [1.18, 0.82, 1.14],
        yaw: a,
        color: baseCol,
      });
    }
  };
  for (const z of [-36.5, -21.5, 21.5, 36.5]) {
    addTree(-D.aveRoadHalfW - 1.55, z);
    addTree(D.aveRoadHalfW + 1.55, z);
  }
  for (const x of [-34, -19.5, 19.5, 34]) {
    for (const z of [-D.crossRoadHalfW - 1.35, D.crossRoadHalfW + 1.35])
      addTree(crossTreeX(district, x, z), z);
  }

  // ---- 7. CORNER PEDESTRIAN GUARDRAILS / BOLLARDS ----
  const addBollardRun = (x0, z0, x1, z1, count) => {
    for (let i = 0; i < count; i++) {
      const t = count === 1 ? 0.5 : i / (count - 1);
      instances.bollards.push({
        pos: [x0 + (x1 - x0) * t, SIDEWALK_H, z0 + (z1 - z0) * t],
        yaw: 0,
        scale: [1, 1, 1],
        seed: rnd(),
      });
    }
  };
  // Protect the 4 intersection corners cleanly
  for (const sx of [-1, 1]) {
    for (const sz of [-1, 1]) {
      const cx = sx * (D.aveRoadHalfW + 0.45);
      const cz = sz * (D.crossRoadHalfW + 0.45);
      addBollardRun(cx, cz + sz * 3.8, cx, cz + sz * 7.4, 4);
      addBollardRun(cx + sx * 3.8, cz, cx + sx * 7.4, cz, 4);
    }
  }

  // ---- 8. ICONIC TOKYO VENDING MACHINES (自贩机, flush against active sidewalk lot frontages) ----
  const vendSlots = [
    { x: -D.aveOuterX + 0.48, z: -26.4, yaw: Math.PI * 0.5 },
    { x: -D.aveOuterX + 0.48, z: -39.2, yaw: Math.PI * 0.5 },
    { x: D.aveOuterX - 0.48, z: -25.0, yaw: -Math.PI * 0.5 },
    { x: D.aveOuterX - 0.48, z: 24.0, yaw: -Math.PI * 0.5 },
    { x: -28.4, z: -D.crossOuterZ + 0.48, yaw: 0 },
    { x: 28.0, z: -D.crossOuterZ + 0.48, yaw: 0 },
    { x: -28.0, z: D.crossOuterZ - 0.48, yaw: Math.PI },
    { x: 27.6, z: D.crossOuterZ - 0.48, yaw: Math.PI },
  ];
  const vendColors = [0xdc4437, 0x3b8ed6, 0xebeff2, 0x3ca874];
  for (const vs of vendSlots) {
    if (rnd() < 0.15) continue;
    const vCol = vendColors[Math.floor(rnd() * vendColors.length)];
    instances.vending.push({ pos: [vs.x, SIDEWALK_H, vs.z], yaw: vs.yaw, scale: [1, 1, 1], color: vCol, seed: rnd() });
    const fx = vs.x + Math.sin(vs.yaw) * 0.65, fz = vs.z + Math.cos(vs.yaw) * 0.65;
    emitters.push({
      id: `street/vend/${instances.vending.length}`,
      pos: [fx, SIDEWALK_H + 1.15, fz],
      out: [Math.sin(vs.yaw), 0, Math.cos(vs.yaw)],
      color: 0xeaf4ff,
      intensity: 0.65,
      radius: 7.5,
      kind: 2,
    });
  }

  // ---- 9. TOKYO VEHICLES & TAXIS (authentic LEFT-HAND TRAFFIC!) ----
  // Main avenue:
  //   Southbound (+Z): left side = x in [+1.75, +5.25] -> yaw = 0 (+Z)
  //   Northbound (-Z): left side = x in [-5.25, -1.75] -> yaw = Math.PI (-Z)
  // Cross street:
  //   Eastbound (+X): left side = z = -2.65 -> yaw = +PI/2 (+X)
  //   Westbound (-X): left side = z = +2.65 -> yaw = -PI/2 (-X)
  const carColors = [
    0x1e2228, // Tokyo black executive taxi / sedan
    0xdce0e5, // pearl white sedan / kei
    0x9ba2ab, // metallic silver
    0x274c3e, // classic Tokyo green taxi
    0xd9a834, // classic yellow Tokyo taxi
    0x2d3f58, // dark navy sedan
    0x7c2e2e, // burgundy compact
  ];
  const addCar = (x, z, yaw, speedClass = 1) => {
    const col = carColors[Math.floor(rnd() * carColors.length)];
    const lenS = 0.92 + rnd() * 0.22;
    const hS = 0.94 + rnd() * 0.22;
    instances.vehicles.push({ pos: [x, ROAD_Y, z], yaw, scale: [1, hS, lenS], color: col, seed: rnd(), speedClass });
    // Headlights forward (+local Z) & taillights rear (-local Z) emit into the urban night light field!
    const fx = Math.sin(yaw), fz = Math.cos(yaw);
    emitters.push({
      id: `street/car_head/${instances.vehicles.length}`,
      pos: [x + fx * 3.1, 0.75, z + fz * 3.1],
      out: [fx, -0.1, fz],
      color: 0xfff0d4,
      intensity: 0.85,
      radius: 10.0,
      kind: 2,
    });
    emitters.push({
      id: `street/car_tail/${instances.vehicles.length}`,
      pos: [x - fx * 2.4, 0.72, z - fz * 2.4],
      out: [-fx, 0, -fz],
      color: 0xf03828,
      intensity: 0.45,
      radius: 6.5,
      kind: 2,
    });
  };

  // Seeded traffic placement along main avenue & cross street (kept clear of crosswalks!)
  const aveNorthZ = [-38, -24, -13.5, 16.5, 31, 46];
  const aveSouthZ = [-44, -27, -15.5, 15.0, 28.5, 42];
  for (const z of aveNorthZ) {
    if (rnd() < 0.72) {
      const lane = rnd() < 0.55 ? -1.85 : -5.1;
      addCar(lane, z + (rnd() - 0.5) * 3.0, Math.PI);
    }
  }
  for (const z of aveSouthZ) {
    if (rnd() < 0.72) {
      const lane = rnd() < 0.55 ? 1.85 : 5.1;
      addCar(lane, z + (rnd() - 0.5) * 3.0, 0);
    }
  }
  for (const x of [-38, -21, 18.5, 35]) {
    if (rnd() < 0.68) addCar(x + (rnd() - 0.5) * 3.0, -2.65, Math.PI * 0.5);
    if (rnd() < 0.68) addCar(x + (rnd() - 0.5) * 3.0, 2.65, -Math.PI * 0.5);
  }

  return { parts, instances, emitters, blocks };
}
