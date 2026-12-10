// Authoritative surface cuts + omnipresent 3D Malevolent Shrine slash storm
// spanning the active Shrine radius (strictly outside any rival closed Void barrier).
import * as THREE from "three";
const valid = p => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
const LIFE = 0.55;
const STORM_SLICE_COUNT = 36;

function createSlashStorm(radius) {
  const geometry = new THREE.PlaneGeometry(1, 1);
  const opacity = new THREE.InstancedBufferAttribute(new Float32Array(STORM_SLICE_COUNT), 1);
  opacity.setUsage(THREE.DynamicDrawUsage);
  geometry.setAttribute("sliceOpacity", opacity);
  const material = new THREE.ShaderMaterial({
    transparent: true, side: THREE.DoubleSide, forceSinglePass: true,
    depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `
      attribute float sliceOpacity;
      varying vec2 bladeUv;
      varying float bladeOpacity;
      void main() {
        bladeUv = uv;
        bladeOpacity = sliceOpacity;
        gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.);
      }`,
    fragmentShader: `
      varying vec2 bladeUv;
      varying float bladeOpacity;
      void main() {
        float t = bladeUv.x;
        float taper = sin(3.141593 * t);
        float edge = abs(2. * bladeUv.y - 1. - .24 * sin(t * 9.));
        float ink = 1. - smoothstep(.18, .82, edge / max(.04, taper));
        float glare = 1. - smoothstep(.03, .19, edge / max(.04, taper));
        gl_FragColor = vec4(mix(vec3(.93,.015,.08), vec3(1.,.67,.63), glare), ink * bladeOpacity);
      }`,
  });
  const storm = new THREE.InstancedMesh(geometry, material, STORM_SLICE_COUNT);
  storm.name = "shrine-slash-storm";
  storm.renderOrder = 5;
  storm.frustumCulled = false;
  storm.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  const slices = Array.from({length: STORM_SLICE_COUNT}, (_, index) => ({
    phase: (index / STORM_SLICE_COUNT) * .34,
    duration: .16 + (index % 5) * .035,
    seed: index * 1.6180339 + .37,
    length: 3.1 + (index % 6) * 1.12,
    width: index % 3 ? .18 : .12,
    placed: false,
    position: new THREE.Vector3(),
    rotation: new THREE.Euler(),
    outsideVoid: true,
  }));
  storm.userData = { slices, radius, opacity, voidCenter: null, voidRadius: 0 };
  return storm;
}

function placeSlice(transform, radius, seed, voidCenter, voidRadius) {
  // Deterministic hash-like pseudo-random placement inside Shrine cylinder, outside Void dome
  const h = n => {
    const s = Math.sin(seed * 127.1 + n * 311.7) * 43758.5453;
    return s - Math.floor(s);
  };
  let px = 0, py = 2, pz = 0;
  for (let attempt = 0; attempt < 6; attempt++) {
    const ang = h(1 + attempt * 4) * Math.PI * 2;
    const r = Math.sqrt(0.06 + 0.92 * h(2 + attempt * 4)) * radius;
    px = Math.cos(ang) * r;
    pz = Math.sin(ang) * r;
    py = 0.8 + h(3 + attempt * 4) * 18.5;
    if (!voidCenter || voidRadius <= 0) break;
    const dx = px - voidCenter[0], dy = py - voidCenter[1], dz = pz - voidCenter[2];
    if (dx * dx + dy * dy + dz * dz > (voidRadius + 1.2) * (voidRadius + 1.2)) break;
  }
  transform.position.set(px, py, pz);
  transform.rotation.set(
    (h(11) - 0.5) * 2.2,
    h(12) * Math.PI * 2,
    (h(13) - 0.5) * 2.8,
  );
  return !voidCenter || Math.hypot(px - voidCenter[0], py - voidCenter[1], pz - voidCenter[2]) > voidRadius + 1.2;
}

export class ShrineCutMarks {
  constructor(root) {
    this.root = root;
    this.owners = new Map();
    this.storms = new Map();
    this.voidPosition = new THREE.Vector3();
    this.sliceTransform = new THREE.Object3D();
    this.seen = new Map();
  }
  drop(key) {
    const view = this.owners.get(key);
    if (!view) return;
    view.removeFromParent();
    view.geometry.dispose();
    view.material.dispose();
    this.owners.delete(key);
  }
  dropStorm(key) {
    const storm = this.storms.get(key);
    if (!storm) return;
    storm.removeFromParent();
    storm.geometry.dispose();
    storm.material.dispose();
    storm.dispose();
    this.storms.delete(key);
  }
  sync(items) {
    const list = Array.isArray(items) ? items : [];
    const voidDom = list.find(d => d?.id === "unlimited_void" && valid(d.center) && d.remaining > 0);
    const live = new Set();
    for (const d of list) {
      if (d?.id !== "malevolent_shrine" || !valid(d.center) || !(d.remaining > 0)) continue;
      const k = d.owner + ":" + d.opened_at;
      live.add(k);

      // 1. Omnipresent 3D slash storm across the active Shrine radius
      let storm = this.storms.get(k);
      if (!storm) {
        storm = createSlashStorm(d.radius || 42);
        this.root.add(storm);
        this.storms.set(k, storm);
      }
      storm.position.set(d.center[0], 0, d.center[2]);
      storm.userData.radius = d.radius || 42;
      if (voidDom) {
        storm.userData.voidCenter = [
          voidDom.center[0] - d.center[0],
          voidDom.center[1],
          voidDom.center[2] - d.center[2],
        ];
        storm.userData.voidRadius = voidDom.radius || 26;
      } else {
        storm.userData.voidCenter = null;
        storm.userData.voidRadius = 0;
      }

      // 2. Authoritative surface-contact X-crosshatch cleave marks
      const e = d.environment_cut, first = !this.seen.has(k), last = this.seen.get(k) || 0;
      this.seen.set(k, last);
      if (!e || !Number.isSafeInteger(e.pulse) || e.pulse <= last) continue;
      this.seen.set(k, e.pulse);
      if (first || !Number.isFinite(e.at) || !Number.isFinite(d.age) || !Number.isFinite(d.opened_at)
          || d.opened_at + d.age - e.at > LIFE || !Array.isArray(e.contacts)) continue;
      this.drop(k);
      const points = [], colors = [];
      const add = (v, c) => { points.push(...v); colors.push(...c); };
      for (const [i, p] of e.contacts.filter(valid).slice(0, 4).entries()) {
        for (const cross of [0, 1]) {
          const a = i * 1.738 + e.pulse * 2.39996 + cross * 1.48;
          const x = Math.cos(a), z = Math.sin(a), y = (cross ? -0.45 : 0.48) + 0.25 * (i % 2);
          const P = (l, w) => [p[0] + l * x - w * z, p[1] + 0.15 + l * y + w * 0.42, p[2] + l * z + w * x];
          const tris = [[-2.6, 0], [0, 0.34], [2.7, 0], [-2.6, 0], [2.7, 0], [0, -0.14]];
          for (let j = 0; j < tris.length; j++) add(P(...tris[j]), j < 3 ? [0.95, 0.12, 0.22] : [1.0, 0.92, 0.94]);
        }
      }
      if (!points.length || this.owners.size >= 4) continue;
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
      g.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
      const v = new THREE.Mesh(g, new THREE.MeshBasicMaterial({
        vertexColors: true, side: THREE.DoubleSide,
        transparent: true, depthWrite: false, depthTest: true,
        blending: THREE.AdditiveBlending,
        polygonOffset: true, polygonOffsetFactor: -1,
      }));
      v.name = "authoritative-shrine-surface-cuts";
      v.userData.age = 0;
      this.root.add(v);
      this.owners.set(k, v);
    }
    for (const key of this.seen.keys()) if (!live.has(key)) { this.seen.delete(key); this.drop(key); }
    for (const key of this.storms.keys()) if (!live.has(key)) this.dropStorm(key);
  }
  update(dt) {
    const step = Math.min(0.12, Math.max(0, Number(dt) || 0));
    for (const [k, v] of this.owners) {
      v.userData.age += step;
      v.material.opacity = Math.max(0, 1 - v.userData.age / LIFE);
      if (v.userData.age >= LIFE) this.drop(k);
    }
    for (const storm of this.storms.values()) {
      const {slices, radius, opacity, voidCenter, voidRadius} = storm.userData;
      const transform = this.sliceTransform;
      for (const [index, slice] of slices.entries()) {
        slice.phase += step;
        const renewed = slice.phase >= slice.duration;
        if (renewed) {
          slice.phase %= slice.duration;
          slice.seed += 7.131;
        }
        if (!slice.placed || renewed) {
          slice.outsideVoid = placeSlice(transform, radius, slice.seed, voidCenter, voidRadius);
          slice.position.copy(transform.position);
          slice.rotation.copy(transform.rotation);
          slice.placed = true;
        }
        transform.position.copy(slice.position);
        transform.rotation.copy(slice.rotation);
        const entersVoid = voidCenter && transform.position.distanceTo(
          this.voidPosition.fromArray(voidCenter)) <= voidRadius + 1.2;
        const t = slice.phase / slice.duration;
        const flash = t < .22 ? t / .22 : ((1 - t) / .78) ** 1.6;
        opacity.setX(index, slice.outsideVoid && !entersVoid ? flash * .78 : 0);
        transform.scale.set(slice.length * (.55 + .75 * t), slice.width, 1);
        transform.updateMatrix();
        storm.setMatrixAt(index, transform.matrix);
      }
      opacity.needsUpdate = true;
      storm.instanceMatrix.needsUpdate = true;
    }
  }
  clear() {
    for (const k of this.owners.keys()) this.drop(k);
    for (const k of this.storms.keys()) this.dropStorm(k);
    this.seen.clear();
  }
}
