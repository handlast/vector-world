/**
 * Layered 3D Building Breach Destruction VFX (VW-032)
 *
 * Strictly aligned with authoritative backend `event.breach` payloads emitted by
 * `reversal_red` terrain breaches (`red_pierce` / `red_impact`). Never fakes
 * glass/wall/rubble on misses (`red_expire`) or ground-only impacts (`total == 0`).
 *
 * Five readable visual layers in <= 4 instanced draw calls total (0 draw calls when idle):
 *   1. Brief localized impact flash (85-125 ms) + directional pressure shock ring (zero fullscreen flash)
 *   2. Faceted specular glass shatter shards (ONLY when authoritative `breach.glass > 0`)
 *   3. Angular concrete/masonry fracture chunks & fast directional spall (ONLY when `breach.wall > 0`)
 *   4. Grounded, low-opacity rolling concrete dust billows around the breach rim (never obscures enemies)
 *   5. Bounded settled ground rubble + glinting glass chips resting at authoritative `floor_y`
 *
 * Strictly visual-only (never invents collision), strictly ring-buffered & bounded,
 * zero per-frame JS allocations, and cleanly disposed on reset/pagehide.
 */
import * as THREE from "three";
import { hash1 } from "./procedural_noise.js";

const MAX_FLASH = 8;
const MAX_FLYING_GLASS = 116;
const MAX_SETTLED_GLASS = 64;
const MAX_GLASS = MAX_FLYING_GLASS + MAX_SETTLED_GLASS; // 180
const MAX_FLYING_RUBBLE = 152;
const MAX_SETTLED_RUBBLE = 88;
const MAX_RUBBLE = MAX_FLYING_RUBBLE + MAX_SETTLED_RUBBLE; // 240
const MAX_DUST = 48;
const GRAVITY = 24.5;

const _mat4 = new THREE.Matrix4();
const _pos = new THREE.Vector3();
const _quat = new THREE.Quaternion();
const _euler = new THREE.Euler();
const _scale = new THREE.Vector3();
const _color = new THREE.Color();
const _tmpColor = new THREE.Color();
const _normal = new THREE.Vector3();
const _right = new THREE.Vector3();
const _up = new THREE.Vector3();
const _worldUp = new THREE.Vector3(0, 1, 0);
const _altUp = new THREE.Vector3(1, 0, 0);

const GLASS_PALETTE = [0xdaf4ff, 0xa8dcfa, 0xeefaff, 0x8cc4e4, 0xc3e9ff];
const WALL_PALETTE = [0x9e988e, 0x817b73, 0x6b665f, 0xb8b0a4, 0x55514c];

function createFlashGeometry() {
  const geo = new THREE.PlaneGeometry(2, 2, 1, 1);
  geo.setAttribute("aAge", new THREE.InstancedBufferAttribute(new Float32Array(MAX_FLASH), 1));
  geo.setAttribute("aSeed", new THREE.InstancedBufferAttribute(new Float32Array(MAX_FLASH), 1));
  geo.setAttribute("aMode", new THREE.InstancedBufferAttribute(new Float32Array(MAX_FLASH), 1));
  return geo;
}

function createFlashMaterial() {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    depthTest: true,
    toneMapped: false,
    side: THREE.DoubleSide,
    vertexShader: /* glsl */ `
      attribute float aAge;
      attribute float aSeed;
      attribute float aMode;
      varying vec2 vUv;
      varying float vAge;
      varying float vSeed;
      varying float vMode;
      void main() {
        vUv = position.xy;
        vAge = aAge;
        vSeed = aSeed;
        vMode = aMode;
        vec4 worldOrigin = modelMatrix * instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0);
        vec4 center = viewMatrix * worldOrigin;
        float radius = length((modelMatrix * instanceMatrix)[0].xyz);
        // Strictly localized: even at close FPS range, leave >= 66% of viewport clear.
        float width = min(radius, max(0.22, -center.z * 0.34));
        center.xy += position.xy * width;
        center.z += width * 0.08 * max(0.0, 1.0 - dot(position.xy, position.xy));
        gl_Position = projectionMatrix * center;
      }
    `,
    fragmentShader: /* glsl */ `
      varying vec2 vUv;
      varying float vAge;
      varying float vSeed;
      varying float vMode;
      void main() {
        float r = length(vUv);
        if (r > 1.0 || vAge <= 0.0 || vAge >= 1.0) discard;
        float t = clamp(vAge, 0.0, 1.0);
        float a = atan(vUv.y, vUv.x + 1e-6);
        float spin = a + vSeed * 6.2831;
        float jag = sin(11.0 * spin + 4.0 * t) * 0.045 + sin(23.0 * spin) * 0.022;

        // Crisp 90-125ms hot contact flash (decays rapidly after t=0.45)
        float flashEnv = smoothstep(0.0, 0.08, t) * pow(1.0 - t, 1.85);
        float coreR = mix(0.26, 0.08, t);
        float core = (1.0 - smoothstep(coreR * 0.35, coreR * 1.45, r)) * flashEnv;

        // Sharp expanding breach pressure ring
        float front = 0.16 + 0.78 * (1.0 - pow(1.0 - t, 3.0));
        float ringDist = abs(r - front * (1.0 + jag));
        float ring = (1.0 - smoothstep(0.012, 0.055, ringDist)) * (1.0 - smoothstep(0.35, 1.0, t));

        // High-contrast radial fracture rays around contact core
        float rayMask = pow(max(0.0, sin(spin * 9.0 + jag * 12.0)), 4.0);
        float rays = rayMask * smoothstep(0.08, 0.24, r) * (1.0 - smoothstep(0.30, front + 0.12, r)) * flashEnv * 0.75;

        float intensity = core * 1.05 + ring * 0.85 + rays;
        // Clamp below bloom threshold (~0.94) so zero fullscreen white-flash wash occurs.
        vec3 crimson = vec3(0.92, 0.11, 0.20);
        vec3 amber = vec3(0.94, 0.62, 0.38);
        vec3 hot = vec3(0.93, 0.91, 0.88);
        vec3 col = mix(crimson, amber, smoothstep(0.25, 0.72, intensity + vMode * 0.12));
        col = mix(col, hot, smoothstep(0.68, 1.08, core + ring * 0.45));
        float alpha = clamp(core * 0.92 + ring * 0.78 + rays * 0.65, 0.0, 0.90);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function createGlassShardGeometry() {
  // Sharp thin diamond-triangular glass prism (12 vertices, 8 triangles, crisp flat facets)
  const positions = new Float32Array([
    // Top face
    0.0, 0.018, 0.24,   -0.13, 0.014, -0.04,   0.04, 0.018, -0.18,
    0.0, 0.018, 0.24,    0.04, 0.018, -0.18,   0.14, 0.012,  0.03,
    // Bottom face
    0.0, -0.018, 0.24,   0.04, -0.018, -0.18, -0.13, -0.014, -0.04,
    0.0, -0.018, 0.24,   0.14, -0.012,  0.03,  0.04, -0.018, -0.18,
    // Bevel edges (2 crisp catch-light side strips)
    0.0, 0.018, 0.24,    0.14, 0.012, 0.03,    0.14, -0.012, 0.03,
    0.0, 0.018, 0.24,    0.14, -0.012, 0.03,   0.0, -0.018, 0.24,
    0.0, 0.018, 0.24,   -0.13, -0.014, -0.04, -0.13, 0.014, -0.04,
    0.0, 0.018, 0.24,    0.0, -0.018, 0.24,   -0.13, -0.014, -0.04,
  ]);
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geo.computeVertexNormals();
  geo.setAttribute("aAlpha", new THREE.InstancedBufferAttribute(new Float32Array(MAX_GLASS), 1));
  geo.setAttribute("aGlint", new THREE.InstancedBufferAttribute(new Float32Array(MAX_GLASS), 1));
  return geo;
}

function createGlassMaterial() {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    depthTest: true,
    side: THREE.DoubleSide,
    vertexShader: /* glsl */ `
      attribute float aAlpha;
      attribute float aGlint;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      varying vec3 vColor;
      varying float vAlpha;
      varying float vGlint;
      void main() {
        vAlpha = aAlpha;
        vGlint = aGlint;
        #ifdef USE_INSTANCING_COLOR
          vColor = instanceColor;
        #else
          vColor = vec3(0.78, 0.92, 1.0);
        #endif
        mat4 instWorld = modelMatrix * instanceMatrix;
        vec4 wp = instWorld * vec4(position, 1.0);
        vNormalW = normalize(mat3(instWorld) * normal);
        vViewDir = normalize(cameraPosition - wp.xyz);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      varying vec3 vColor;
      varying float vAlpha;
      varying float vGlint;
      void main() {
        if (vAlpha <= 0.01) discard;
        vec3 n = normalize(vNormalW);
        vec3 v = normalize(vViewDir);
        float ndotv = abs(dot(n, v));
        // Crisp glass Fresnel rim + directional city/sky specular flash on tumble
        float fresnel = pow(1.0 - ndotv, 2.2);
        vec3 keyDir = normalize(vec3(0.45, 0.82, 0.35));
        vec3 h = normalize(keyDir + v);
        float spec = pow(max(0.0, abs(dot(n, h))), 28.0);
        float pulse = 0.55 + 0.45 * sin(vGlint);
        vec3 tint = mix(vColor * 0.72, vec3(0.95, 0.99, 1.0), clamp(fresnel * 0.78 + spec * 1.15 * pulse, 0.0, 1.0));
        float alpha = clamp(vAlpha * (0.48 + 0.44 * fresnel + 0.38 * spec), 0.0, 0.92);
        gl_FragColor = vec4(tint, alpha);
      }
    `,
  });
}

function createRubbleGeometry() {
  // Irregular fractured concrete chunk (deterministic jagged vertex perturbation once at init)
  const geo = new THREE.DodecahedronGeometry(0.15, 0);
  const posAttr = geo.getAttribute("position");
  for (let i = 0; i < posAttr.count; i += 1) {
    const vx = posAttr.getX(i);
    const vy = posAttr.getY(i);
    const vz = posAttr.getZ(i);
    const h = hash1(Math.round(vx * 37 + vy * 53 + vz * 71), 409);
    const k = 0.78 + h * 0.44;
    posAttr.setXYZ(i, vx * k * 1.12, vy * k * 0.82, vz * k * 1.06);
  }
  geo.computeVertexNormals();
  return geo;
}

function createDustGeometry() {
  const geo = new THREE.PlaneGeometry(2.5, 2.5, 1, 1);
  geo.setAttribute("aProgress", new THREE.InstancedBufferAttribute(new Float32Array(MAX_DUST), 1));
  geo.setAttribute("aSeed", new THREE.InstancedBufferAttribute(new Float32Array(MAX_DUST), 1));
  geo.setAttribute("aMaxAlpha", new THREE.InstancedBufferAttribute(new Float32Array(MAX_DUST), 1));
  return geo;
}

function createDustMaterial() {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    depthTest: true,
    side: THREE.DoubleSide,
    vertexShader: /* glsl */ `
      attribute float aProgress;
      attribute float aSeed;
      attribute float aMaxAlpha;
      varying vec2 vUv;
      varying float vProgress;
      varying float vSeed;
      varying float vMaxAlpha;
      varying vec3 vTint;
      void main() {
        vUv = uv * 2.0 - 1.0;
        vProgress = aProgress;
        vSeed = aSeed;
        vMaxAlpha = aMaxAlpha;
        #ifdef USE_INSTANCING_COLOR
          vTint = instanceColor;
        #else
          vTint = vec3(0.75, 0.72, 0.67);
        #endif
        gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      varying vec2 vUv;
      varying float vProgress;
      varying float vSeed;
      varying float vMaxAlpha;
      varying vec3 vTint;
      float hash(vec2 p) {
        return fract(sin(dot(p, vec2(127.1, 311.7)) + vSeed * 57.3) * 43758.5453);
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
        float a = 0.54;
        for (int i = 0; i < 3; i++) {
          v += a * vnoise(p);
          p = p * 2.02 + vec2(2.3, -1.7);
          a *= 0.5;
        }
        return v;
      }
      void main() {
        float r = length(vUv);
        if (r > 1.0 || vProgress <= 0.0 || vProgress >= 1.0 || vMaxAlpha <= 0.005) discard;
        float n = fbm(vUv * 2.8 + vec2(vSeed * 13.0, -vProgress * 1.45));
        float edge = 1.0 - smoothstep(0.24, 0.96, r + (n - 0.5) * 0.42);
        float env = smoothstep(0.0, 0.14, vProgress) * pow(1.0 - vProgress, 1.45);
        // Hard-capped low opacity so breach silhouette and enemies stay 100% readable.
        float alpha = clamp(edge * env * (0.45 + 0.55 * n) * vMaxAlpha, 0.0, 0.40);
        vec3 col = mix(vTint * 0.62, vTint * 1.08, clamp(0.45 + vUv.y * 0.35 + (n - 0.5) * 0.35, 0.0, 1.0));
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

function buildTangentBasis(dx, dy, dz) {
  _normal.set(dx, dy, dz);
  if (_normal.lengthSq() < 1e-6) _normal.set(0, 0, -1);
  else _normal.normalize();
  const ref = Math.abs(_normal.y) > 0.92 ? _altUp : _worldUp;
  _right.crossVectors(_normal, ref).normalize();
  _up.crossVectors(_right, _normal).normalize();
}

export class BreachDestructionFx {
  constructor(scene, { resolveFloorY } = {}) {
    this.scene = scene;
    this.resolveFloorY = typeof resolveFloorY === "function" ? resolveFloorY : null;
    this._disposed = false;

    this.group = new THREE.Group();
    this.group.name = "breach-destruction-fx";
    scene.add(this.group);

    // 1. Brief localized breach impact flash (1 draw call, hidden when idle)
    this.flashGeo = createFlashGeometry();
    this.flashMat = createFlashMaterial();
    this.flashMesh = new THREE.InstancedMesh(this.flashGeo, this.flashMat, MAX_FLASH);
    this.flashMesh.name = "breach-impact-flash";
    this.flashMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.flashMesh.frustumCulled = false;
    this.flashMesh.renderOrder = 5;
    this.flashMesh.visible = false;
    this.group.add(this.flashMesh);
    this.flashes = Array.from({ length: MAX_FLASH }, () => ({
      active: false, x: 0, y: -99, z: 0, radius: 1, age: 0, life: 0.11, seed: 0, mode: 0,
    }));
    this.flashCursor = 0;

    // 2. Faceted specular glass shatter shards + settled floor chips (1 draw call)
    this.glassGeo = createGlassShardGeometry();
    this.glassMat = createGlassMaterial();
    this.glassMesh = new THREE.InstancedMesh(this.glassGeo, this.glassMat, MAX_GLASS);
    this.glassMesh.name = "breach-glass-shards";
    this.glassMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.glassMesh.frustumCulled = false;
    this.glassMesh.renderOrder = 4;
    this.glassMesh.visible = false;
    this.group.add(this.glassMesh);
    this.glass = Array.from({ length: MAX_GLASS }, (_, i) => ({
      active: false,
      settled: i >= MAX_FLYING_GLASS,
      x: 0, y: -99, z: 0,
      vx: 0, vy: 0, vz: 0,
      rx: 0, ry: 0, rz: 0,
      wx: 0, wy: 0, wz: 0,
      sx: 1, sy: 1, sz: 1,
      age: 0, life: 1.0, floorY: 0.02,
      glintPhase: 0, glintSpeed: 8,
      hex: 0xdaf4ff,
    }));
    this.flyingGlassCursor = 0;
    this.settledGlassCursor = 0;

    // 3. Angular wall fracture chunks, fine masonry spall & settled ground rubble (1 draw call)
    this.rubbleGeo = createRubbleGeometry();
    this.rubbleMat = new THREE.MeshLambertMaterial({ color: 0xffffff, flatShading: true });
    this.rubbleMesh = new THREE.InstancedMesh(this.rubbleGeo, this.rubbleMat, MAX_RUBBLE);
    this.rubbleMesh.name = "breach-wall-rubble";
    this.rubbleMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.rubbleMesh.frustumCulled = false;
    this.rubbleMesh.renderOrder = 2;
    this.rubbleMesh.visible = false;
    this.group.add(this.rubbleMesh);
    this.rubble = Array.from({ length: MAX_RUBBLE }, (_, i) => ({
      active: false,
      settled: i >= MAX_FLYING_RUBBLE,
      x: 0, y: -99, z: 0,
      vx: 0, vy: 0, vz: 0,
      rx: 0, ry: 0, rz: 0,
      wx: 0, wy: 0, wz: 0,
      sx: 1, sy: 1, sz: 1,
      age: 0, life: 1.0, floorY: 0.02,
      hex: 0x8e8880,
      canSettle: true,
    }));
    this.flyingRubbleCursor = 0;
    this.settledRubbleCursor = 0;

    // 4. Instanced grounded low-opacity concrete dust billows (1 draw call)
    this.dustGeo = createDustGeometry();
    this.dustMat = createDustMaterial();
    this.dustMesh = new THREE.InstancedMesh(this.dustGeo, this.dustMat, MAX_DUST);
    this.dustMesh.name = "breach-dust-plumes";
    this.dustMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.dustMesh.frustumCulled = false;
    this.dustMesh.renderOrder = 3;
    this.dustMesh.visible = false;
    this.group.add(this.dustMesh);
    this.dust = Array.from({ length: MAX_DUST }, () => ({
      active: false,
      x: 0, y: -99, z: 0,
      vx: 0, vy: 0, vz: 0,
      age: 0, life: 1.3,
      startScale: 0.9, endScale: 3.4,
      seed: 0, maxAlpha: 0.34,
    }));
    this.dustCursor = 0;

    // Initialize instanceColor buffers cleanly so shader `#ifdef USE_INSTANCING_COLOR` is active
    _color.setHex(0xffffff);
    for (let i = 0; i < MAX_GLASS; i += 1) this.glassMesh.setColorAt(i, _color);
    for (let i = 0; i < MAX_RUBBLE; i += 1) this.rubbleMesh.setColorAt(i, _color);
    for (let i = 0; i < MAX_DUST; i += 1) this.dustMesh.setColorAt(i, _color);

    this.activeCounts = {
      flash: 0, glass: 0, rubble: 0, dust: 0, settledRubble: 0, settledGlass: 0,
    };
    this.reset();
  }

  _hideAllInstances() {
    _mat4.makeScale(0, 0, 0);
    const fAge = this.flashGeo.getAttribute("aAge");
    for (let i = 0; i < MAX_FLASH; i += 1) {
      this.flashMesh.setMatrixAt(i, _mat4);
      fAge.setX(i, 0);
    }
    const gAlpha = this.glassGeo.getAttribute("aAlpha");
    for (let i = 0; i < MAX_GLASS; i += 1) {
      this.glassMesh.setMatrixAt(i, _mat4);
      gAlpha.setX(i, 0);
    }
    for (let i = 0; i < MAX_RUBBLE; i += 1) {
      this.rubbleMesh.setMatrixAt(i, _mat4);
    }
    const dProg = this.dustGeo.getAttribute("aProgress");
    for (let i = 0; i < MAX_DUST; i += 1) {
      this.dustMesh.setMatrixAt(i, _mat4);
      dProg.setX(i, 0);
    }
    this.flashMesh.instanceMatrix.needsUpdate = true;
    fAge.needsUpdate = true;
    this.glassMesh.instanceMatrix.needsUpdate = true;
    gAlpha.needsUpdate = true;
    this.rubbleMesh.instanceMatrix.needsUpdate = true;
    this.dustMesh.instanceMatrix.needsUpdate = true;
    dProg.needsUpdate = true;
    this.flashMesh.visible = false;
    this.glassMesh.visible = false;
    this.rubbleMesh.visible = false;
    this.dustMesh.visible = false;
  }

  reset(history = []) {
    this._awake = false;
    for (const f of this.flashes) f.active = false;
    for (const g of this.glass) g.active = false;
    for (const r of this.rubble) r.active = false;
    for (const d of this.dust) d.active = false;
    this.flashCursor = 0;
    this.flyingGlassCursor = 0;
    this.settledGlassCursor = 0;
    this.flyingRubbleCursor = 0;
    this.settledRubbleCursor = 0;
    this.dustCursor = 0;
    this.activeCounts = {
      flash: 0, glass: 0, rubble: 0, dust: 0, settledRubble: 0, settledGlass: 0,
    };
    this._hideAllInstances();

    this.seq = 0;
    for (const e of history ?? []) {
      if (Number.isInteger(e?.seq)) this.seq = Math.max(this.seq, e.seq);
    }
    this.counts = { breaches: 0, glassEvents: 0, wallEvents: 0 };
    this.last = null;
  }

  _floorAt(x, z, y, fallbackY) {
    if (Number.isFinite(fallbackY)) return fallbackY;
    if (this.resolveFloorY) {
      const f = this.resolveFloorY(x, z, y);
      if (Number.isFinite(f)) return f;
    }
    return 0.02;
  }

  _spawnFlash(cx, cy, cz, isImpact, seedInt) {
    const idx = this.flashCursor;
    this.flashCursor = (this.flashCursor + 1) % MAX_FLASH;
    const f = this.flashes[idx];
    f.active = true;
    // Slight offset back toward incoming side so depth test never z-fights wall face
    f.x = cx - _normal.x * 0.25;
    f.y = cy - _normal.y * 0.15;
    f.z = cz - _normal.z * 0.25;
    f.radius = isImpact ? 3.9 : 3.2;
    f.age = 0;
    f.life = isImpact ? 0.125 : 0.095; // Crisp 95-125ms brief impact flash
    f.seed = hash1(seedInt, 73);
    f.mode = isImpact ? 1.0 : 0.0;
    const aSeed = this.flashGeo.getAttribute("aSeed");
    const aMode = this.flashGeo.getAttribute("aMode");
    aSeed.setX(idx, f.seed);
    aMode.setX(idx, f.mode);
    aSeed.needsUpdate = true;
    aMode.needsUpdate = true;
    this.flashMesh.visible = true;
  }

  _spawnGlass(cx, cy, cz, glassCount, samples, floorY, seedInt, isPierce) {
    const burstCount = Math.min(40, 12 + Math.round(Math.sqrt(glassCount) * 4.5));
    const hasSamples = Array.isArray(samples) && samples.length > 0;
    const aAlpha = this.glassGeo.getAttribute("aAlpha");
    const aGlint = this.glassGeo.getAttribute("aGlint");
    for (let i = 0; i < burstCount; i += 1) {
      const idx = this.flyingGlassCursor;
      this.flyingGlassCursor = (this.flyingGlassCursor + 1) % MAX_FLYING_GLASS;
      const g = this.glass[idx];
      const h1 = hash1(i * 7 + 1, seedInt);
      const h2 = hash1(i * 7 + 2, seedInt);
      const h3 = hash1(i * 7 + 3, seedInt);
      const h4 = hash1(i * 7 + 4, seedInt);
      const sample = hasSamples ? samples[i % samples.length] : null;
      const sx = sample ? Number(sample[0]) : cx + (_right.x * (h1 - 0.5) + _up.x * (h2 - 0.5)) * 2.8;
      const sy = sample ? Number(sample[1]) : Math.max(floorY + 0.35, cy + (h2 - 0.4) * 2.2);
      const sz = sample ? Number(sample[2]) : cz + (_right.z * (h1 - 0.5) + _up.z * (h2 - 0.5)) * 2.8;
      const sampleHex = sample && Number.isFinite(sample[3]) ? (Number(sample[3]) >>> 0) & 0xffffff : null;

      // 55% burst outward back toward street/camera (spall), 45% punch forward through breach
      const outSign = (i % 9 < 5) ? -1.0 : (isPierce ? 1.15 : 0.75);
      const ang = h1 * Math.PI * 2;
      const cone = 0.25 + h2 * 0.95;
      const spd = 6.8 + h3 * 9.2;
      const spreadX = _right.x * Math.cos(ang) * cone + _up.x * Math.sin(ang) * cone;
      const spreadY = _right.y * Math.cos(ang) * cone + _up.y * Math.sin(ang) * cone;
      const spreadZ = _right.z * Math.cos(ang) * cone + _up.z * Math.sin(ang) * cone;

      g.active = true;
      g.settled = false;
      g.x = sx + (h4 - 0.5) * 0.45;
      g.y = Math.max(floorY + 0.12, sy + (h3 - 0.5) * 0.45);
      g.z = sz + (h1 - 0.5) * 0.45;
      g.vx = (_normal.x * outSign + spreadX) * spd;
      g.vy = (_normal.y * outSign + spreadY) * spd * 0.7 + 2.4 + h4 * 4.2;
      g.vz = (_normal.z * outSign + spreadZ) * spd;
      g.rx = h1 * 6.28;
      g.ry = h2 * 6.28;
      g.rz = h3 * 6.28;
      g.wx = (h1 - 0.5) * 18.0;
      g.wy = (h2 - 0.5) * 18.0;
      g.wz = (h3 - 0.5) * 18.0;
      // Graded sharp shards: some large dramatic panes + lots of sparkling fine slivers
      const big = h4 > 0.72;
      const szBase = big ? (1.35 + h2 * 1.15) : (0.55 + h2 * 0.75);
      g.sx = szBase * (0.75 + h1 * 0.65);
      g.sy = szBase * 0.85;
      g.sz = szBase * (0.95 + h3 * 0.75);
      g.age = 0;
      g.life = 1.15 + h4 * 0.95;
      g.floorY = floorY;
      g.glintPhase = h1 * 12.0;
      g.glintSpeed = 9.0 + h3 * 14.0;

      // Blend real building glass tint with crisp specular sky-cyan highlight
      const palHex = GLASS_PALETTE[i % GLASS_PALETTE.length];
      _color.setHex(sampleHex ?? palHex);
      if (sampleHex !== null) _color.lerp(_tmpColor.setHex(palHex), 0.48);
      g.hex = _color.getHex();
      this.glassMesh.setColorAt(idx, _color);
      aAlpha.setX(idx, 1.0);
      aGlint.setX(idx, g.glintPhase);
    }
    if (this.glassMesh.instanceColor) this.glassMesh.instanceColor.needsUpdate = true;
    aAlpha.needsUpdate = true;
    aGlint.needsUpdate = true;
    this.glassMesh.visible = true;
  }

  _spawnWallRubble(cx, cy, cz, wallCount, samples, dominantHex, floorY, seedInt, isPierce) {
    const burstCount = Math.min(52, 16 + Math.round(Math.sqrt(wallCount) * 5.2));
    const hasSamples = Array.isArray(samples) && samples.length > 0;
    const baseHex = Number.isFinite(dominantHex) ? (Number(dominantHex) >>> 0) & 0xffffff : WALL_PALETTE[0];
    for (let i = 0; i < burstCount; i += 1) {
      const idx = this.flyingRubbleCursor;
      this.flyingRubbleCursor = (this.flyingRubbleCursor + 1) % MAX_FLYING_RUBBLE;
      const r = this.rubble[idx];
      const h1 = hash1(i * 9 + 1, seedInt + 17);
      const h2 = hash1(i * 9 + 2, seedInt + 17);
      const h3 = hash1(i * 9 + 3, seedInt + 17);
      const h4 = hash1(i * 9 + 4, seedInt + 17);
      const sample = hasSamples ? samples[i % samples.length] : null;
      const sx = sample ? Number(sample[0]) : cx + (_right.x * (h1 - 0.5) + _up.x * (h2 - 0.5)) * 3.0;
      const sy = sample ? Number(sample[1]) : Math.max(floorY + 0.35, cy + (h2 - 0.35) * 2.2);
      const sz = sample ? Number(sample[2]) : cz + (_right.z * (h1 - 0.5) + _up.z * (h2 - 0.5)) * 3.0;
      const sampleHex = sample && Number.isFinite(sample[3]) ? (Number(sample[3]) >>> 0) & 0xffffff : baseHex;

      const isFineSpall = i % 3 === 0;
      // Directional ejecta: ~55% outward spall toward street/viewer, ~45% blasted through opening
      const outSign = (i % 10 < 5) ? -0.95 : (isPierce ? 1.25 : 0.72);
      const ang = h1 * Math.PI * 2;
      const cone = isFineSpall ? (0.28 + h2 * 0.95) : (0.18 + h2 * 0.72);
      const spd = isFineSpall ? (9.5 + h3 * 8.5) : (5.2 + h3 * 7.2);
      const spreadX = _right.x * Math.cos(ang) * cone + _up.x * Math.sin(ang) * cone;
      const spreadY = _right.y * Math.cos(ang) * cone + _up.y * Math.sin(ang) * cone;
      const spreadZ = _right.z * Math.cos(ang) * cone + _up.z * Math.sin(ang) * cone;

      r.active = true;
      r.settled = false;
      r.canSettle = !isFineSpall && (i % 2 === 0);
      r.x = sx + (h4 - 0.5) * 0.5;
      r.y = Math.max(floorY + 0.16, sy + (h3 - 0.5) * 0.5);
      r.z = sz + (h1 - 0.5) * 0.5;
      r.vx = (_normal.x * outSign + spreadX) * spd;
      r.vy = (_normal.y * outSign + spreadY) * spd * 0.65 + (isFineSpall ? 3.2 : 2.1) + h4 * 3.8;
      r.vz = (_normal.z * outSign + spreadZ) * spd;
      r.rx = h1 * 6.28;
      r.ry = h2 * 6.28;
      r.rz = h3 * 6.28;
      r.wx = (h1 - 0.5) * 13.0;
      r.wy = (h2 - 0.5) * 13.0;
      r.wz = (h3 - 0.5) * 13.0;
      const grade = isFineSpall ? (0.34 + h4 * 0.30) : (h4 > 0.72 ? (1.22 + h2 * 0.58) : (0.64 + h2 * 0.54));
      r.sx = grade * (0.8 + h1 * 0.55);
      r.sy = grade * (0.55 + h2 * 0.48);
      r.sz = grade * (0.8 + h3 * 0.55);
      r.age = 0;
      r.life = isFineSpall ? (0.75 + h4 * 0.45) : (1.55 + h4 * 0.85);
      r.floorY = floorY;

      _color.setHex(sampleHex);
      const shade = 0.76 + h2 * 0.34;
      _color.multiplyScalar(shade);
      r.hex = _color.getHex();
      this.rubbleMesh.setColorAt(idx, _color);
    }
    if (this.rubbleMesh.instanceColor) this.rubbleMesh.instanceColor.needsUpdate = true;
    this.rubbleMesh.visible = true;
  }

  _spawnDust(cx, cy, cz, wallCount, glassCount, dominantHex, floorY, seedInt) {
    // Grounded perimeter dust ring: keeps center sightline & enemy silhouette crystal clear
    const count = wallCount > 0 ? Math.min(9, 4 + Math.ceil(Math.sqrt(wallCount) * 0.75)) : 3;
    const isGlassOnly = wallCount <= 0;
    const aSeed = this.dustGeo.getAttribute("aSeed");
    const aMaxAlpha = this.dustGeo.getAttribute("aMaxAlpha");
    const aProg = this.dustGeo.getAttribute("aProgress");
    for (let i = 0; i < count; i += 1) {
      const idx = this.dustCursor;
      this.dustCursor = (this.dustCursor + 1) % MAX_DUST;
      const d = this.dust[idx];
      const h1 = hash1(i * 5 + 1, seedInt + 91);
      const h2 = hash1(i * 5 + 2, seedInt + 91);
      const h3 = hash1(i * 5 + 3, seedInt + 91);
      // Place puffs around the breach rim & floor threshold (never blocking center eye-level!)
      const rimAng = (i / count) * Math.PI * 2 + h1 * 0.55;
      const rimR = 0.85 + h2 * 1.45;
      const outPush = (i % 2 === 0 ? -1.0 : 0.75) * (0.65 + h3 * 0.85);

      d.active = true;
      d.x = cx + _right.x * Math.cos(rimAng) * rimR + _normal.x * outPush;
      d.y = Math.max(floorY + 0.55, Math.min(cy + 0.65, floorY + 0.65 + Math.abs(Math.sin(rimAng)) * 1.55));
      d.z = cz + _right.z * Math.cos(rimAng) * rimR + _normal.z * outPush;
      d.vx = _right.x * Math.cos(rimAng) * (1.5 + h1 * 1.8) + _normal.x * outPush * 2.1;
      d.vy = 0.45 + h2 * 0.95;
      d.vz = _right.z * Math.cos(rimAng) * (1.5 + h1 * 1.8) + _normal.z * outPush * 2.1;
      d.age = 0;
      d.life = isGlassOnly ? (0.85 + h3 * 0.35) : (1.50 + h3 * 0.65);
      d.startScale = isGlassOnly ? 0.65 : (1.05 + h1 * 0.45);
      d.endScale = isGlassOnly ? 2.1 : (3.4 + h2 * 1.45);
      d.seed = h1;
      d.maxAlpha = isGlassOnly ? 0.18 : Math.min(0.40, 0.32 + h2 * 0.08);

      if (isGlassOnly) {
        _color.setHex(0xd6e6f2);
      } else {
        _color.setHex(Number.isFinite(dominantHex) ? (Number(dominantHex) >>> 0) & 0xffffff : 0xb8b1a7);
        _color.lerp(_tmpColor.setHex(0xcbc4b8), 0.68);
      }
      this.dustMesh.setColorAt(idx, _color);
      aSeed.setX(idx, d.seed);
      aMaxAlpha.setX(idx, d.maxAlpha);
      aProg.setX(idx, 0.001);
    }
    if (this.dustMesh.instanceColor) this.dustMesh.instanceColor.needsUpdate = true;
    aSeed.needsUpdate = true;
    aMaxAlpha.needsUpdate = true;
    aProg.needsUpdate = true;
    this.dustMesh.visible = true;
  }

  _depositSettledRubble(src) {
    const idx = MAX_FLYING_RUBBLE + this.settledRubbleCursor;
    this.settledRubbleCursor = (this.settledRubbleCursor + 1) % MAX_SETTLED_RUBBLE;
    const dst = this.rubble[idx];
    dst.active = true;
    dst.settled = true;
    dst.x = src.x;
    dst.y = src.floorY + Math.max(0.03, src.sy * 0.075);
    dst.z = src.z;
    dst.vx = dst.vy = dst.vz = 0;
    dst.rx = (src.rx % 0.6) - 0.3;
    dst.ry = src.ry;
    dst.rz = (src.rz % 0.6) - 0.3;
    dst.sx = src.sx * 1.05;
    dst.sy = src.sy * 0.72;
    dst.sz = src.sz * 1.05;
    dst.age = 0;
    dst.life = 18.0;
    dst.floorY = src.floorY;
    dst.hex = src.hex;
    _color.setHex(dst.hex);
    this.rubbleMesh.setColorAt(idx, _color);
    if (this.rubbleMesh.instanceColor) this.rubbleMesh.instanceColor.needsUpdate = true;
  }

  _depositSettledGlass(src) {
    const idx = MAX_FLYING_GLASS + this.settledGlassCursor;
    this.settledGlassCursor = (this.settledGlassCursor + 1) % MAX_SETTLED_GLASS;
    const dst = this.glass[idx];
    dst.active = true;
    dst.settled = true;
    dst.x = src.x;
    dst.y = src.floorY + 0.025;
    dst.z = src.z;
    dst.vx = dst.vy = dst.vz = 0;
    dst.rx = ((src.rx * 13.7) % 0.14) - 0.07;
    dst.ry = src.ry;
    dst.rz = ((src.rz * 11.3) % 0.14) - 0.07;
    dst.sx = src.sx * 0.66;
    dst.sy = src.sy * 0.65;
    dst.sz = src.sz * 0.66;
    dst.age = 0;
    dst.life = 16.0;
    dst.floorY = src.floorY;
    dst.glintPhase = src.glintPhase;
    dst.glintSpeed = 2.4;
    dst.hex = src.hex;
    _color.setHex(dst.hex);
    this.glassMesh.setColorAt(idx, _color);
    if (this.glassMesh.instanceColor) this.glassMesh.instanceColor.needsUpdate = true;
  }

  sync(events) {
    if (this._disposed || !Array.isArray(events)) return;
    for (const e of events) {
      if (e?.skill !== "reversal_red" || !Number.isInteger(e.seq) || e.seq <= this.seq) continue;
      this.seq = e.seq;
      if (e.target_kind !== "terrain" || (e.kind !== "red_impact" && e.kind !== "red_pierce")) continue;
      if (!Array.isArray(e.point) || e.point.length !== 3 || !e.point.every(Number.isFinite)) continue;
      const b = e.breach;
      if (!b || typeof b !== "object") continue;
      const glassCount = Math.max(0, Number(b.glass) || 0);
      const wallCount = Math.max(0, Number(b.wall) || 0);
      const steelCount = Math.max(0, Number(b.steel) || 0);
      const neonCount = Math.max(0, Number(b.neon) || 0);
      const total = Math.max(glassCount + wallCount + steelCount + neonCount, Number(b.total) || 0);
      if (total <= 0 || (glassCount <= 0 && wallCount <= 0 && steelCount <= 0 && neonCount <= 0)) continue;

      const [cx, cy, cz] = e.point;
      const dir = Array.isArray(b.dir) && b.dir.length === 3 && b.dir.every(Number.isFinite)
        ? b.dir
        : [0, 0, -1];
      buildTangentBasis(dir[0], dir[1], dir[2]);
      const floorY = this._floorAt(cx, cz, cy, Number.isFinite(b.floor_y) ? Number(b.floor_y) : NaN);
      const seedInt = Math.floor(Math.abs(cx * 31 + cy * 17 + cz * 53) + e.seq * 197);
      const isPierce = e.kind === "red_pierce";

      this._awake = true;
      this.counts.breaches += 1;
      if (glassCount > 0) this.counts.glassEvents += 1;
      if (wallCount > 0 || steelCount > 0) this.counts.wallEvents += 1;
      this.last = {
        seq: e.seq,
        kind: e.kind,
        point: [cx, cy, cz],
        glass: glassCount,
        wall: wallCount,
        total,
        floorY,
      };

      // Layer 1: Brief localized impact flash
      this._spawnFlash(cx, cy, cz, !isPierce, seedInt);
      // Layer 2: Faceted specular glass shatter (ONLY when real glass voxels were destroyed)
      if (glassCount > 0) {
        this._spawnGlass(cx, cy, cz, glassCount, b.glass_samples, floorY, seedInt, isPierce);
      }
      // Layer 3: Angular wall fracture chunks & spall (ONLY when real wall/steel voxels were destroyed)
      const masonryCount = wallCount + steelCount;
      if (masonryCount > 0) {
        this._spawnWallRubble(cx, cy, cz, masonryCount, b.wall_samples, b.color, floorY, seedInt, isPierce);
      }
      // Layer 4: Grounded low-opacity perimeter dust plume
      this._spawnDust(cx, cy, cz, masonryCount, glassCount, b.color, floorY, seedInt);
    }
  }

  update(dt, camera) {
    if (this._disposed || !this._awake) return;
    const h = Math.min(0.05, Math.max(0, Number(dt) || 0));

    // 1. Update impact flashes
    let flashActive = 0;
    let flashDirty = false;
    const fAge = this.flashGeo.getAttribute("aAge");
    for (let i = 0; i < MAX_FLASH; i += 1) {
      const f = this.flashes[i];
      if (!f.active) continue;
      flashDirty = true;
      f.age += h;
      const t = f.age / f.life;
      if (t >= 1.0) {
        f.active = false;
        _mat4.makeScale(0, 0, 0);
        this.flashMesh.setMatrixAt(i, _mat4);
        fAge.setX(i, 0);
        continue;
      }
      flashActive += 1;
      _pos.set(f.x, f.y, f.z);
      _quat.identity();
      _scale.setScalar(f.radius);
      _mat4.compose(_pos, _quat, _scale);
      this.flashMesh.setMatrixAt(i, _mat4);
      fAge.setX(i, Math.max(0.001, t));
    }
    if (flashDirty) {
      this.flashMesh.instanceMatrix.needsUpdate = true;
      fAge.needsUpdate = true;
    }
    this.flashMesh.visible = flashActive > 0;

    // 2. Update flying + settled glass shards
    let glassActive = 0;
    let settledGlassActive = 0;
    let glassDirty = false;
    const gAlpha = this.glassGeo.getAttribute("aAlpha");
    const gGlint = this.glassGeo.getAttribute("aGlint");
    const glassDrag = Math.exp(-1.15 * h);
    for (let i = 0; i < MAX_GLASS; i += 1) {
      const g = this.glass[i];
      if (!g.active) continue;
      glassDirty = true;
      g.age += h;
      if (g.age >= g.life) {
        g.active = false;
        _mat4.makeScale(0, 0, 0);
        this.glassMesh.setMatrixAt(i, _mat4);
        gAlpha.setX(i, 0);
        continue;
      }
      g.glintPhase += g.glintSpeed * h;
      if (!g.settled) {
        g.vx *= glassDrag;
        g.vy = g.vy * glassDrag - GRAVITY * h;
        g.vz *= glassDrag;
        g.x += g.vx * h;
        g.y += g.vy * h;
        g.z += g.vz * h;
        g.rx += g.wx * h;
        g.ry += g.wy * h;
        g.rz += g.wz * h;
        const floor = g.floorY + 0.03;
        if (g.y <= floor) {
          g.y = floor;
          if (g.vy < -2.2) {
            g.vy = -g.vy * 0.34;
            g.vx *= 0.62;
            g.vz *= 0.62;
            g.wx *= 0.55;
            g.wy *= 0.55;
            g.wz *= 0.55;
          } else {
            // Transition cleanly into bounded settled glass chip ring
            this._depositSettledGlass(g);
            g.active = false;
            _mat4.makeScale(0, 0, 0);
            this.glassMesh.setMatrixAt(i, _mat4);
            gAlpha.setX(i, 0);
            continue;
          }
        }
        const fade = g.age > g.life * 0.72 ? Math.max(0, 1 - (g.age - g.life * 0.72) / (g.life * 0.28)) : 1;
        _pos.set(g.x, g.y, g.z);
        _euler.set(g.rx, g.ry, g.rz);
        _quat.setFromEuler(_euler);
        _scale.set(g.sx, g.sy, g.sz);
        _mat4.compose(_pos, _quat, _scale);
        this.glassMesh.setMatrixAt(i, _mat4);
        gAlpha.setX(i, fade);
        gGlint.setX(i, g.glintPhase);
        glassActive += 1;
      } else {
        const fade = g.age > g.life * 0.82 ? Math.max(0, 1 - (g.age - g.life * 0.82) / (g.life * 0.18)) : 0.88;
        _pos.set(g.x, g.y, g.z);
        _euler.set(g.rx, g.ry, g.rz);
        _quat.setFromEuler(_euler);
        _scale.set(g.sx, g.sy, g.sz);
        _mat4.compose(_pos, _quat, _scale);
        this.glassMesh.setMatrixAt(i, _mat4);
        gAlpha.setX(i, fade);
        gGlint.setX(i, g.glintPhase);
        glassActive += 1;
        settledGlassActive += 1;
      }
    }
    if (glassDirty) {
      this.glassMesh.instanceMatrix.needsUpdate = true;
      gAlpha.needsUpdate = true;
      gGlint.needsUpdate = true;
    }
    this.glassMesh.visible = glassActive > 0;

    // 3. Update flying wall chunks + settled concrete rubble
    let rubbleActive = 0;
    let settledRubbleActive = 0;
    let rubbleDirty = false;
    const rubbleDrag = Math.exp(-0.78 * h);
    for (let i = 0; i < MAX_RUBBLE; i += 1) {
      const r = this.rubble[i];
      if (!r.active) continue;
      rubbleDirty = true;
      r.age += h;
      if (r.age >= r.life) {
        r.active = false;
        _mat4.makeScale(0, 0, 0);
        this.rubbleMesh.setMatrixAt(i, _mat4);
        continue;
      }
      if (!r.settled) {
        r.vx *= rubbleDrag;
        r.vy = r.vy * rubbleDrag - GRAVITY * h;
        r.vz *= rubbleDrag;
        r.x += r.vx * h;
        r.y += r.vy * h;
        r.z += r.vz * h;
        r.rx += r.wx * h;
        r.ry += r.wy * h;
        r.rz += r.wz * h;
        const floor = r.floorY + Math.max(0.04, r.sy * 0.09);
        if (r.y <= floor) {
          r.y = floor;
          if (r.vy < -2.0) {
            r.vy = -r.vy * 0.28;
            r.vx *= 0.58;
            r.vz *= 0.58;
            r.wx *= 0.5;
            r.wy *= 0.5;
            r.wz *= 0.5;
          } else if (r.canSettle) {
            this._depositSettledRubble(r);
            r.active = false;
            _mat4.makeScale(0, 0, 0);
            this.rubbleMesh.setMatrixAt(i, _mat4);
            continue;
          } else {
            r.vy = 0;
            r.vx *= 0.72;
            r.vz *= 0.72;
          }
        }
        const shrink = r.age > r.life * 0.7 ? Math.max(0, 1 - (r.age - r.life * 0.7) / (r.life * 0.3)) : 1;
        _pos.set(r.x, r.y, r.z);
        _euler.set(r.rx, r.ry, r.rz);
        _quat.setFromEuler(_euler);
        _scale.set(r.sx * shrink, r.sy * shrink, r.sz * shrink);
        _mat4.compose(_pos, _quat, _scale);
        this.rubbleMesh.setMatrixAt(i, _mat4);
        rubbleActive += 1;
      } else {
        const shrink = r.age > r.life * 0.85 ? Math.max(0, 1 - (r.age - r.life * 0.85) / (r.life * 0.15)) : 1;
        _pos.set(r.x, r.y, r.z);
        _euler.set(r.rx, r.ry, r.rz);
        _quat.setFromEuler(_euler);
        _scale.set(r.sx * shrink, r.sy * shrink, r.sz * shrink);
        _mat4.compose(_pos, _quat, _scale);
        this.rubbleMesh.setMatrixAt(i, _mat4);
        rubbleActive += 1;
        settledRubbleActive += 1;
      }
    }
    if (rubbleDirty) this.rubbleMesh.instanceMatrix.needsUpdate = true;
    this.rubbleMesh.visible = rubbleActive > 0;

    // 4. Update grounded rolling concrete dust billows
    let dustActive = 0;
    let dustDirty = false;
    const dProg = this.dustGeo.getAttribute("aProgress");
    const dustDrag = Math.exp(-2.15 * h);
    for (let i = 0; i < MAX_DUST; i += 1) {
      const d = this.dust[i];
      if (!d.active) continue;
      dustDirty = true;
      d.age += h;
      const t = d.age / d.life;
      if (t >= 1.0) {
        d.active = false;
        _mat4.makeScale(0, 0, 0);
        this.dustMesh.setMatrixAt(i, _mat4);
        dProg.setX(i, 0);
        continue;
      }
      // Zero-allocation analytical divergence-free swirl drift for grounded dust billows
      const ph = d.seed * 6.283185 + d.age * 1.65;
      const cx = Math.sin(d.y * 0.85 + ph) * 0.72 + Math.cos(d.z * 0.45 - ph) * 0.42;
      const cy = Math.cos(d.x * 0.55 + ph) * 0.35 + 0.18;
      const cz = Math.cos(d.y * 0.85 - ph) * 0.72 - Math.sin(d.x * 0.45 + ph) * 0.42;
      d.vx *= dustDrag;
      d.vy *= dustDrag;
      d.vz *= dustDrag;
      d.x += (d.vx + cx * 0.75) * h;
      d.y += (d.vy + cy * 0.65) * h;
      d.z += (d.vz + cz * 0.75) * h;
      const sc = d.startScale + (d.endScale - d.startScale) * (1 - Math.pow(1 - t, 2.3));
      _pos.set(d.x, d.y, d.z);
      if (camera?.quaternion) _quat.copy(camera.quaternion);
      else _quat.identity();
      _scale.setScalar(sc);
      _mat4.compose(_pos, _quat, _scale);
      this.dustMesh.setMatrixAt(i, _mat4);
      dProg.setX(i, Math.max(0.001, t));
      dustActive += 1;
    }
    if (dustDirty) {
      this.dustMesh.instanceMatrix.needsUpdate = true;
      dProg.needsUpdate = true;
    }
    this.dustMesh.visible = dustActive > 0;

    this._awake = (flashActive + glassActive + rubbleActive + dustActive) > 0;
    this.activeCounts.flash = flashActive;
    this.activeCounts.glass = glassActive;
    this.activeCounts.rubble = rubbleActive;
    this.activeCounts.dust = dustActive;
    this.activeCounts.settledRubble = settledRubbleActive;
    this.activeCounts.settledGlass = settledGlassActive;
  }

  get diagnostics() {
    const drawCalls =
      (this.flashMesh.visible ? 1 : 0) +
      (this.glassMesh.visible ? 1 : 0) +
      (this.rubbleMesh.visible ? 1 : 0) +
      (this.dustMesh.visible ? 1 : 0);
    return {
      ...this.counts,
      active: { ...this.activeCounts },
      drawCalls,
      maxDrawCalls: 4,
      last: this.last,
    };
  }

  dispose() {
    if (this._disposed) return;
    this._disposed = true;
    this.reset();
    if (this.scene && this.group) this.scene.remove(this.group);
    this.flashGeo?.dispose();
    this.flashMat?.dispose();
    this.flashMesh?.dispose?.();
    this.glassGeo?.dispose();
    this.glassMat?.dispose();
    this.glassMesh?.dispose?.();
    this.rubbleGeo?.dispose();
    this.rubbleMat?.dispose();
    this.rubbleMesh?.dispose?.();
    this.dustGeo?.dispose();
    this.dustMat?.dispose();
    this.dustMesh?.dispose?.();
  }
}
