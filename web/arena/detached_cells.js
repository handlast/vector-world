import { Vector3 } from "three";
import { hash1 } from "../procedural_noise.js";

export function familyOf(slot) {
  if (!Number.isInteger(slot) || slot < 0) return null;
  if ((slot >= 8 && slot <= 12) || [65,90,97,106,114].includes(slot)) return "glass";
  if (slot <= 7 || [76,91,112].includes(slot)) return "concrete";
  return null;
}

// Split the unit glyph in local space. Keep oriented polygon loops until
// triangulation so the two sides of a cut share exactly the same cap.
function box() {
  const corners = Array.from({length:8}, (_, i) =>
    new Vector3((i&1)-.5, ((i>>1)&1)-.5, (i>>2)-.5));
  return [[0,4,6,2],[1,3,7,5],[0,1,5,4],[2,6,7,3],[0,2,3,1],[4,5,7,6]]
    .map(loop => ({cut:false, points:loop.map(i => corners[i])}));
}

function center(points) {
  return points.reduce((p,q) => p.add(q), new Vector3()).divideScalar(points.length);
}

function split(faces, normal, offset) {
  const halves = [[],[]], rim = [];
  for (const face of faces) {
    const loops = [[],[]];
    let a = face.points.at(-1), da = normal.dot(a) - offset;
    for (const b of face.points) {
      const db = normal.dot(b) - offset;
      // Near-vertex cuts can create unstable slivers. Keep the unsplit cell.
      if (Math.abs(db) < 1e-4) return null;
      if (da*db < 0) {
        const v = a.clone().lerp(b, da/(da-db));
        let hit = rim.find(p => p.distanceToSquared(v) < 1e-18);
        if (!hit) rim.push(hit = v);
        for (const loop of loops) loop.push(hit);
      }
      loops[Number(db > 0)].push(b);
      a = b;
      da = db;
    }
    loops.forEach((points, i) => {
      if (points.length >= 3) halves[i].push({cut:face.cut, points});
    });
  }
  if (rim.length < 3) return null;
  const c = center(rim), u = rim[0].clone().sub(c).normalize();
  const v = new Vector3().crossVectors(normal, u);
  const angle = p => Math.atan2(v.dot(p)-v.dot(c), u.dot(p)-u.dot(c));
  rim.sort((p,q) => angle(p)-angle(q));
  halves[0].push({cut:true, points:rim});
  halves[1].push({cut:true, points:rim.slice().reverse()});
  return halves;
}

export function fractureCells(seed, family) {
  const glass = family === "glass";
  let k = 0;
  const noise = () => hash1(++k,seed) * 2 - 1;
  // Glass has a dominant fracture direction. Aggregate fractures across
  // multiple axes. Independent of tick, slot allocation and camera order.
  const grain = new Vector3(noise(),noise(),noise()).normalize();
  let cells = [box()];
  for (let level=0; level<3; level++) {
    const next = [];
    for (const faces of cells) {
      const n = new Vector3(noise(),noise(),noise());
      if (glass) n.multiplyScalar(.48).add(grain);
      n.normalize();
      const points = faces.flatMap(f => f.points);
      const span = points.map(p => n.dot(p));
      const lo = Math.min(...span), hi = Math.max(...span);
      const offset = lo + (hi-lo) * (.5 + noise() * (glass ? .24 : .17));
      const pieces = level === 2 && !glass && noise() < 0 ? null : split(faces,n,offset);
      next.push(...(pieces ?? [faces]));
    }
    cells = next;
  }
  return cells;
}

// Separate visually inside each convex cell. An asymmetric corner chip and
// radial inset cannot put vertices outside the original cell.
export function drawCells(cells, seed, family) {
  return cells.map((faces, i) => {
    const points = [...new Set(faces.flatMap(f => f.points))];
    const c = center(points);
    const tip = points[Math.floor(hash1(i+100,seed)*points.length) % points.length];
    const n = tip.clone().sub(c).normalize();
    const depths = points.map(p => n.dot(p));
    const hi = Math.max(...depths), lo = Math.min(...depths);
    const chipped = split(faces,n,hi-(hi-lo)*(.12+.17*hash1(i+200,seed)));
    const skin = chipped?.[0] ?? faces;
    const vertices = [...new Set(skin.flatMap(f => f.points))];
    const inside = center(vertices);
    const inset = new Map();
    // One affine contraction per convex solid. Independent per-vertex erosion
    // bends planar faces and makes fan triangles fold into the displayed chip.
    // The cut plane already varies the contour, the inset only opens a seam.
    const loss = (family === "glass" ? .19 : .13) + .13*hash1(i+500,seed);
    for (const p of vertices) inset.set(p,p.clone().lerp(inside,loss));
    return skin.map(({cut,points}) => ({cut, points:points.map(p => inset.get(p))}));
  });
}
