import * as THREE from "three";

const CUT_ROWS = 128;
const finitePoint = (p) => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
const validPoly = (p) => Array.isArray(p) && p.length >= 3 && p.length <= 20 && p.every(finitePoint);
const DEPTH = 0.27;
const MOUTH_OFFSET = 0.016;

export function cutVertices(polygons) {
  const vertices = [];
  for (const polygon of Object.values(polygons ?? {}).slice(0, 24)) {
    if (!validPoly(polygon)) continue;
    for (let j = 1; j < polygon.length - 1; j++) vertices.push(...polygon[0], ...polygon[j], ...polygon[j + 1]);
  }
  return vertices;
}

export function buildGouge(polygon, normal, stone = new THREE.Color(0.48, 0.39, 0.26), shape = {}) {
  const n = new THREE.Vector3(...normal).normalize();
  const mouth = polygon.map((p) => new THREE.Vector3(...p).addScaledVector(n, MOUTH_OFFSET));
  const center = new THREE.Vector3();
  for (const p of mouth) center.add(p);
  center.multiplyScalar(1 / mouth.length);
  const round = shape.profile === "crater";
  const depth = Number.isFinite(shape.depth) ? THREE.MathUtils.clamp(shape.depth, 0.04, 0.75) : DEPTH;
  const floor = mouth.map((p) => p.clone().lerp(center, round ? 0.42 : 0.24).addScaledVector(n, -depth * 0.22));
  const positions = [];
  const colors = [];
  const floorColor = stone.clone().multiplyScalar(0.32).lerp(new THREE.Color(0.16, 0.09, 0.06), 0.38);
  const lip = stone.clone().multiplyScalar(1.15).lerp(new THREE.Color(0.95, 0.82, 0.65), 0.34);
  const light = new THREE.Vector3(0.46, 0.84, 0.29).normalize();
  const push = (p, c) => { positions.push(p.x, p.y, p.z); colors.push(c.r, c.g, c.b); };
  for (let j = 1; j + 1 < floor.length; j++) {
    push(floor[0], floorColor); push(floor[j], floorColor); push(floor[j + 1], floorColor);
  }
  for (let j = 0; j < mouth.length; j++) {
    const k = (j + 1) % mouth.length;
    const edgeNormal = mouth[k].clone().sub(mouth[j]).cross(n).normalize();
    const lit = Math.max(0, edgeNormal.dot(light));
    const edge = lip.clone().multiplyScalar(0.64 + 0.62 * lit);
    const inner = floorColor.clone().lerp(lip, 0.15 + 0.27 * lit);
    push(mouth[j], edge); push(mouth[k], edge); push(floor[k], inner);
    push(mouth[j], edge); push(floor[k], inner); push(floor[j], inner);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  return geometry;
}

export class SurfaceCutFx {
  constructor(scene, envLayer) {
    this.scene = scene;
    this.layer = envLayer;
    this.marks = new Map();
    this.signature = "";
    this.cuts = [];
  }

  refresh(cuts, now = performance.now()) {
    const layer = this.layer;
    const rows = [];
    const perCell = new Map();
    const signatureParts = [];
    for (const cut of (cuts ?? []).slice(-48).reverse()) {
      if (!Number.isSafeInteger(cut.id) || !finitePoint(cut.normal)) continue;
      for (const [idx, polygon] of Object.entries(cut.polygons ?? {}).slice(0, 24)) {
        const id = Number(idx);
        const maxCount = layer?.geometry?.instanceCount ?? Infinity;
        if (rows.length >= CUT_ROWS || !Number.isSafeInteger(id) || id < 0
          || id >= maxCount || (layer?.colorArray && layer.colorArray[id * 4 + 3] === 0)
          || !validPoly(polygon)) continue;
        const existing = perCell.get(id) ?? 0;
        if (existing >= 2) continue;
        perCell.set(id, existing + 1);
        rows.push({ cut, id, polygon });
        signatureParts.push(`${cut.id}:${id}`);
      }
    }
    const signature = signatureParts.join(",");
    if (this.signature === signature) return;
    this.signature = signature;
    const wanted = new Set();
    for (const { cut, id, polygon } of rows) {
      const key = `${cut.id}:${id}`;
      wanted.add(key);
      if (this.marks.has(key)) continue;
      const c = layer?.colorArray;
      const stone = c ? new THREE.Color(c[id * 4] / 255, c[id * 4 + 1] / 255, c[id * 4 + 2] / 255) : new THREE.Color(0.45, 0.39, 0.34);
      const mesh = new THREE.Mesh(buildGouge(polygon, cut.normal, stone, cut), new THREE.MeshBasicMaterial({
        vertexColors: true,
        side: THREE.DoubleSide,
        toneMapped: false,
        polygonOffset: true,
        polygonOffsetFactor: -2,
        polygonOffsetUnits: -2,
      }));
      mesh.name = cut.profile === "spiderweb" ? "spiderweb-surface-cut" : "dismantle-carved-wall-groove";
      mesh.renderOrder = 12;
      this.scene.add(mesh);
      this.marks.set(key, { mesh, born: now });
    }
    for (const key of this.marks.keys()) if (!wanted.has(key)) this.remove(key);
  }

  sync(cuts, now = performance.now()) {
    this.cuts = cuts ?? [];
    this.refresh(this.cuts, now);
  }

  update(now = performance.now()) {
    for (const { mesh, born } of this.marks.values()) {
      const flash = Math.max(0, 1 - (now - born) / 90) * 0.28;
      mesh.material.color.setRGB(1 + flash, 1 + flash * 0.55, 1 + flash * 0.3);
    }
  }

  remove(key) {
    const mark = this.marks.get(key);
    if (!mark) return;
    this.scene.remove(mark.mesh);
    mark.mesh.geometry.dispose();
    mark.mesh.material.dispose();
    this.marks.delete(key);
  }

  clear() { this.sync([]); }
}
