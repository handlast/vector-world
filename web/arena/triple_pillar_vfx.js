/**
 * Triple-Pillar 3D Visual Effects (single-draw-call InstancedMesh ballistic debris,
 * 3D curl-noise billowing volumetric collapse dust plumes, and Apex directional
 * hit/shield-shatter sparks).
 *
 * Strictly visual-only (never pretends to have collision), strictly pooled & bounded,
 * and strictly localized in world space (zero fullscreen fog or crosshair occlusion).
 */
import * as THREE from "three";
import { curlDrift3D, hash1 } from "../procedural_noise.js";

const MAX_DEBRIS = 220;
const MAX_PLUMES = 28;
const MAX_SPARKS = 96;
const GRAVITY = 24.0;

const _mat4 = new THREE.Matrix4();
const _pos = new THREE.Vector3();
const _quat = new THREE.Quaternion();
const _euler = new THREE.Euler();
const _scale = new THREE.Vector3();
const _color = new THREE.Color();

function createPlumeMaterial() {
  return new THREE.ShaderMaterial({
    uniforms: {
      uProgress: { value: 0 },
      uSeed: { value: 0 },
      uTint: { value: new THREE.Color("#cfc6ba") },
    },
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    forceSinglePass: true,
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv * 2.0 - 1.0;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      varying vec2 vUv;
      uniform float uProgress;
      uniform float uSeed;
      uniform vec3 uTint;
      float hash(vec2 p) {
        return fract(sin(dot(p, vec2(127.1, 311.7)) + uSeed * 57.3) * 43758.5453);
      }
      float vnoise(vec2 p) {
        vec2 i = floor(p);
        vec2 f = fract(p);
        vec2 u = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
          mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
          u.y
        );
      }
      float fbm(vec2 p) {
        float v = 0.0;
        float a = 0.52;
        for (int i = 0; i < 3; i++) {
          v += a * vnoise(p);
          p = p * 2.05 + vec2(2.7, -1.9);
          a *= 0.5;
        }
        return v;
      }
      void main() {
        float r = length(vUv);
        if (r > 1.0) discard;
        float n = fbm(vUv * 3.1 + vec2(uSeed * 11.0, -uProgress * 1.9));
        float softEdge = 1.0 - smoothstep(0.28, 0.96, r + (n - 0.5) * 0.36);
        float fade = smoothstep(0.0, 0.14, uProgress) * pow(1.0 - uProgress, 1.35);
        float alpha = clamp(softEdge * fade * (0.42 + 0.38 * n), 0.0, 0.62);
        vec3 col = mix(uTint * 0.58, uTint * 1.12, clamp(0.5 + vUv.y * 0.35 + (n - 0.5) * 0.4, 0.0, 1.0));
        gl_FragColor = vec4(col, alpha);
      }`,
  });
}

export class TriplePillarVfx {
  constructor(root) {
    this.root = root;
    this._disposed = false;
    this.group = new THREE.Group();
    this.group.name = "triple-pillar-vfx";
    root.add(this.group);

    // 1. Single-draw-call 3D ballistic concrete/rebar debris pool
    const debrisGeo = new THREE.DodecahedronGeometry(0.16, 0);
    const debrisMat = new THREE.MeshLambertMaterial({ color: 0xffffff });
    this.debrisMesh = new THREE.InstancedMesh(debrisGeo, debrisMat, MAX_DEBRIS);
    this.debrisMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.debrisMesh.frustumCulled = false;
    this.group.add(this.debrisMesh);
    this.debris = Array.from({ length: MAX_DEBRIS }, () => ({
      active: false,
      x: 0, y: -99, z: 0,
      vx: 0, vy: 0, vz: 0,
      rx: 0, ry: 0, rz: 0,
      wx: 0, wy: 0, wz: 0,
      sx: 1, sy: 1, sz: 1,
      age: 0, life: 1.0, floorY: 0.08,
    }));
    this.debrisCursor = 0;

    // 2. 3D Volumetric Curl-Noise Dust Plumes (strictly localized <= 9.0 m)
    const plumeGeo = new THREE.PlaneGeometry(2.2, 2.2);
    this._plumeGeo = plumeGeo;
    this.plumes = Array.from({ length: MAX_PLUMES }, () => {
      const mat = createPlumeMaterial();
      const mesh = new THREE.Mesh(plumeGeo, mat);
      mesh.visible = false;
      this.group.add(mesh);
      return {
        mesh, mat, active: false,
        x: 0, y: 0, z: 0,
        vx: 0, vy: 0, vz: 0,
        age: 0, life: 1.1,
        startScale: 0.8, endScale: 3.6,
        seed: 0,
      };
    });
    this.plumeCursor = 0;

    // 3. Single-draw-call 3D Apex Hit Sparks & Shattering Shield Crystals
    const sparkGeo = new THREE.OctahedronGeometry(0.09, 0);
    const sparkMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.94 });
    this.sparkMesh = new THREE.InstancedMesh(sparkGeo, sparkMat, MAX_SPARKS);
    this.sparkMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.sparkMesh.frustumCulled = false;
    this.group.add(this.sparkMesh);
    this.sparks = Array.from({ length: MAX_SPARKS }, () => ({
      active: false,
      x: 0, y: -99, z: 0,
      vx: 0, vy: 0, vz: 0,
      rx: 0, ry: 0, rz: 0,
      sx: 1, sy: 1, sz: 1,
      age: 0, life: 0.35, gravity: 14.0,
    }));
    this.sparkCursor = 0;

    this._hideAllInstances();
  }

  _hideAllInstances() {
    _mat4.makeScale(0, 0, 0);
    for (let i = 0; i < MAX_DEBRIS; i += 1) this.debrisMesh.setMatrixAt(i, _mat4);
    for (let i = 0; i < MAX_SPARKS; i += 1) this.sparkMesh.setMatrixAt(i, _mat4);
    this.debrisMesh.instanceMatrix.needsUpdate = true;
    this.sparkMesh.instanceMatrix.needsUpdate = true;
  }

  clear() {
    for (const d of this.debris) d.active = false;
    for (const s of this.sparks) s.active = false;
    for (const p of this.plumes) { p.active = false; p.mesh.visible = false; }
    this._hideAllInstances();
  }

  /**
   * Spawn graded 3D ballistic rubble & volumetric curl-noise dust plumes for a
   * structural collapse stage ("tilt_start" | "shear_snap" | "heavy_impact").
   */
  spawnCollapseEvent(event) {
    if (!event || !Array.isArray(event.pos) || event.pos.length < 3) return;
    const [cx, cy, cz] = event.pos;
    const kind = event.kind || "heavy_impact";
    const mass = Math.max(8, Number(event.mass) || 35);
    const seedInt = Math.floor(((Number(event.seed) || 0.37) * 9973) + (event.seq || 1) * 131);

    const shardCount = kind === "tilt_start" ? 16 : kind === "shear_snap" ? 36 : Math.min(72, Math.round(34 + Math.sqrt(mass) * 3.5));
    const speedScale = kind === "tilt_start" ? 3.5 : kind === "shear_snap" ? 7.8 : Math.min(12.5, 6.2 + Math.sqrt(mass) * 0.42);
    const concretePalette = [0xa8a196, 0x8d867d, 0x6f6a63, 0xc4bcb0, 0x595550];

    for (let i = 0; i < shardCount; i += 1) {
      const idx = this.debrisCursor;
      this.debrisCursor = (this.debrisCursor + 1) % MAX_DEBRIS;
      const d = this.debris[idx];
      const a = hash1(i * 3 + 1, seedInt) * Math.PI * 2;
      const elev = 0.25 + hash1(i * 3 + 2, seedInt) * 0.95;
      const spd = speedScale * (0.45 + hash1(i * 3 + 3, seedInt) * 0.85);
      d.active = true;
      d.x = cx + (hash1(i * 5 + 1, seedInt) - 0.5) * 2.0;
      d.y = Math.max(0.25, cy + (hash1(i * 5 + 2, seedInt) - 0.3) * 1.4);
      d.z = cz + (hash1(i * 5 + 3, seedInt) - 0.5) * 2.0;
      d.vx = Math.cos(a) * spd;
      d.vy = Math.sin(elev) * spd * (kind === "tilt_start" ? 0.45 : 0.92);
      d.vz = Math.sin(a) * spd;
      d.rx = hash1(i + 7, seedInt) * 6.28;
      d.ry = hash1(i + 13, seedInt) * 6.28;
      d.rz = hash1(i + 19, seedInt) * 6.28;
      d.wx = (hash1(i + 23, seedInt) - 0.5) * 11;
      d.wy = (hash1(i + 29, seedInt) - 0.5) * 11;
      d.wz = (hash1(i + 31, seedInt) - 0.5) * 11;
      // Graded debris sizing: mix of chunky concrete pieces & fine chips
      const grade = hash1(i + 41, seedInt) > 0.72 ? (1.35 + hash1(i + 43, seedInt) * 1.25) : (0.45 + hash1(i + 47, seedInt) * 0.7);
      d.sx = grade * (0.75 + hash1(i + 53, seedInt) * 0.6);
      d.sy = grade * (0.55 + hash1(i + 59, seedInt) * 0.5);
      d.sz = grade * (0.75 + hash1(i + 61, seedInt) * 0.6);
      d.age = 0;
      d.life = (kind === "heavy_impact" ? 1.55 : 0.95) * (0.75 + hash1(i + 67, seedInt) * 0.55);
      d.floorY = Math.max(0.06, Math.min(cy, 0.12));
      _color.setHex(concretePalette[i % concretePalette.length]);
      this.debrisMesh.setColorAt(idx, _color);
    }
    if (this.debrisMesh.instanceColor) this.debrisMesh.instanceColor.needsUpdate = true;

    // Volumetric 3D billowing dust plumes (strictly localized within <= 9.0 m)
    const plumeCount = kind === "tilt_start" ? 3 : kind === "shear_snap" ? 5 : 8;
    const maxPlumeScale = kind === "tilt_start" ? 2.6 : kind === "shear_snap" ? 3.8 : Math.min(4.8, 3.0 + Math.sqrt(mass) * 0.18);
    for (let i = 0; i < plumeCount; i += 1) {
      const idx = this.plumeCursor;
      this.plumeCursor = (this.plumeCursor + 1) % MAX_PLUMES;
      const p = this.plumes[idx];
      const ang = (i / plumeCount) * Math.PI * 2 + hash1(i + 73, seedInt) * 0.8;
      const spreadR = (kind === "heavy_impact" ? 1.8 : 0.9) * (0.4 + hash1(i + 79, seedInt) * 0.9);
      p.active = true;
      p.x = cx + Math.cos(ang) * spreadR;
      p.y = Math.max(0.5, cy + 0.35 + hash1(i + 83, seedInt) * 0.8);
      p.z = cz + Math.sin(ang) * spreadR;
      p.vx = Math.cos(ang) * (1.8 + hash1(i + 89, seedInt) * 2.6);
      p.vy = 1.2 + hash1(i + 97, seedInt) * 2.1;
      p.vz = Math.sin(ang) * (1.8 + hash1(i + 101, seedInt) * 2.6);
      p.age = 0;
      p.life = (kind === "heavy_impact" ? 1.35 : 0.88) * (0.82 + hash1(i + 103, seedInt) * 0.36);
      p.startScale = 0.75 + hash1(i + 107, seedInt) * 0.45;
      p.endScale = maxPlumeScale * (0.78 + hash1(i + 109, seedInt) * 0.38);
      p.seed = hash1(i + 113, seedInt);
      p.mat.uniforms.uSeed.value = p.seed;
      p.mat.uniforms.uProgress.value = 0;
      p.mesh.visible = true;
    }
  }

  /**
   * Spawn Apex-style directional 3D impact sparks or shattering shield crystals
   * at a confirmed world-space actor hit.
   */
  spawnHitSpark(event) {
    if (!event || !Array.isArray(event.pos) || event.pos.length < 3) return;
    const [cx, cy, cz] = event.pos;
    const tier = event.tier || "light";
    const seedInt = Math.floor(((Number(event.seed) || 0.5) * 7919) + (event.seq || 1) * 97);
    const count = tier === "guard_break" ? 24 : tier === "kill" ? 22 : tier === "crit" ? 18 : tier === "guarded" ? 12 : tier === "heavy" ? 12 : 7;
    const hex = tier === "guard_break" ? 0x5cf4ff
      : tier === "guarded" ? 0xa9ecff
      : tier === "kill" ? 0xff4066
      : tier === "crit" ? 0xffc43d
      : tier === "heavy" ? 0xffe082
      : 0xffffff;
    const speedBase = tier === "guard_break" ? 9.5 : tier === "kill" ? 8.8 : tier === "guarded" ? 5.6 : 6.4;

    for (let i = 0; i < count; i += 1) {
      const idx = this.sparkCursor;
      this.sparkCursor = (this.sparkCursor + 1) % MAX_SPARKS;
      const s = this.sparks[idx];
      const a = hash1(i * 3 + 1, seedInt) * Math.PI * 2;
      const el = (hash1(i * 3 + 2, seedInt) - 0.32) * Math.PI * 0.85;
      const spd = speedBase * (0.55 + hash1(i * 3 + 3, seedInt) * 0.85);
      s.active = true;
      s.x = cx;
      s.y = cy;
      s.z = cz;
      s.vx = Math.cos(a) * Math.cos(el) * spd;
      s.vy = Math.sin(el) * spd + (tier === "guard_break" ? 2.4 : 1.4);
      s.vz = Math.sin(a) * Math.cos(el) * spd;
      s.rx = a;
      s.ry = el;
      s.rz = hash1(i + 17, seedInt) * 6.28;
      // Shield-break crystals are broader flat shards; HP sparks are sharp needles
      if (tier === "guard_break" || tier === "guarded") {
        const g = tier === "guard_break" ? (1.1 + hash1(i + 29, seedInt) * 0.9) : 0.75;
        s.sx = g * 1.25; s.sy = g * 0.35; s.sz = g * 1.1;
      } else {
        s.sx = 0.55; s.sy = 1.9; s.sz = 0.55;
      }
      s.age = 0;
      s.life = (tier === "guard_break" || tier === "kill" ? 0.52 : 0.30) * (0.75 + hash1(i + 37, seedInt) * 0.5);
      s.gravity = tier === "guarded" ? 9.0 : 16.0;
      _color.setHex(hex);
      this.sparkMesh.setColorAt(idx, _color);
    }
    if (this.sparkMesh.instanceColor) this.sparkMesh.instanceColor.needsUpdate = true;
  }

  update(dt, camera) {
    if (this._disposed) return;
    const h = Math.min(0.05, Math.max(0, dt));
    let debrisDirty = false;
    for (let i = 0; i < MAX_DEBRIS; i += 1) {
      const d = this.debris[i];
      if (!d.active) continue;
      debrisDirty = true;
      d.age += h;
      if (d.age >= d.life) {
        d.active = false;
        _mat4.makeScale(0, 0, 0);
        this.debrisMesh.setMatrixAt(i, _mat4);
        continue;
      }
      d.vy -= GRAVITY * h;
      d.x += d.vx * h;
      d.y += d.vy * h;
      d.z += d.vz * h;
      if (d.y < d.floorY) {
        d.y = d.floorY;
        if (d.vy < -1.4) {
          d.vy = -d.vy * 0.32;
          d.vx *= 0.64;
          d.vz *= 0.64;
          d.wx *= 0.6; d.wy *= 0.6; d.wz *= 0.6;
        } else {
          d.vy = 0; d.vx *= 0.85; d.vz *= 0.85;
        }
      }
      d.rx += d.wx * h; d.ry += d.wy * h; d.rz += d.wz * h;
      const fade = d.age > d.life * 0.72 ? Math.max(0, 1 - (d.age - d.life * 0.72) / (d.life * 0.28)) : 1;
      _pos.set(d.x, d.y, d.z);
      _euler.set(d.rx, d.ry, d.rz);
      _quat.setFromEuler(_euler);
      _scale.set(d.sx * fade, d.sy * fade, d.sz * fade);
      _mat4.compose(_pos, _quat, _scale);
      this.debrisMesh.setMatrixAt(i, _mat4);
    }
    if (debrisDirty) this.debrisMesh.instanceMatrix.needsUpdate = true;

    let sparksDirty = false;
    for (let i = 0; i < MAX_SPARKS; i += 1) {
      const s = this.sparks[i];
      if (!s.active) continue;
      sparksDirty = true;
      s.age += h;
      if (s.age >= s.life) {
        s.active = false;
        _mat4.makeScale(0, 0, 0);
        this.sparkMesh.setMatrixAt(i, _mat4);
        continue;
      }
      s.vy -= s.gravity * h;
      s.x += s.vx * h;
      s.y += s.vy * h;
      s.z += s.vz * h;
      s.rx += 6.0 * h; s.rz += 5.0 * h;
      const fade = 1 - s.age / s.life;
      _pos.set(s.x, s.y, s.z);
      _euler.set(s.rx, s.ry, s.rz);
      _quat.setFromEuler(_euler);
      _scale.set(s.sx * fade, s.sy * fade, s.sz * fade);
      _mat4.compose(_pos, _quat, _scale);
      this.sparkMesh.setMatrixAt(i, _mat4);
    }
    if (sparksDirty) this.sparkMesh.instanceMatrix.needsUpdate = true;

    for (const p of this.plumes) {
      if (!p.active) continue;
      p.age += h;
      if (p.age >= p.life) {
        p.active = false;
        p.mesh.visible = false;
        continue;
      }
      const t = p.age / p.life;
      const [cx, cy, cz] = curlDrift3D(p.x, p.y, p.z, p.age, Math.floor(p.seed * 1000));
      const drag = Math.exp(-1.9 * h);
      p.vx *= drag; p.vy *= drag; p.vz *= drag;
      p.x += (p.vx + cx * 1.1) * h;
      p.y += (p.vy + cy * 1.3) * h;
      p.z += (p.vz + cz * 1.1) * h;
      p.mesh.position.set(p.x, p.y, p.z);
      if (camera) p.mesh.quaternion.copy(camera.quaternion);
      const sc = p.startScale + (p.endScale - p.startScale) * (1 - Math.pow(1 - t, 2.2));
      p.mesh.scale.setScalar(sc);
      p.mat.uniforms.uProgress.value = t;
    }
  }

  dispose() {
    if (this._disposed) return;
    this._disposed = true;
    this.clear();
    if (this.root && this.group) this.root.remove(this.group);
    this.debrisMesh?.geometry?.dispose();
    this.debrisMesh?.material?.dispose();
    this.debrisMesh?.dispose?.();
    this.sparkMesh?.geometry?.dispose();
    this.sparkMesh?.material?.dispose();
    this.sparkMesh?.dispose?.();
    this._plumeGeo?.dispose();
    for (const p of this.plumes) {
      p.mat?.dispose();
    }
  }
}
