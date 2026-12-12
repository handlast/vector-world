import * as THREE from "three";
import { MIN_VOXEL_TIER, MAX_VOXEL_TIER, pickSteppedSize } from "./voxel_scale_tiers.js";

const DEFAULT_CAPACITY = 3200;
const GRAVITY = 26.0;
const GROUND_Y = 0.08;

function _hasInstancedSupport() {
  return (
    typeof THREE.InstancedMesh === "function" &&
    typeof THREE.BoxGeometry === "function" &&
    typeof THREE.MeshStandardMaterial === "function" &&
    typeof THREE.Object3D === "function" &&
    typeof THREE.Color === "function"
  );
}

/**
 * Pooled micro-voxel fragments. Default bursts sample T1 through T4.
 *
 * Replaces abrupt "pop-out" voxel erasure during Malevolent Shrine cuts and
 * structural crush impacts with real-colored sub-voxel fragments that burst,
 * tumble, bounce, and smoothly shrink into dust.
 */
export class MicroVoxelPool {
  constructor(capacity = DEFAULT_CAPACITY) {
    this.capacity = Number.isSafeInteger(capacity) && capacity > 0 ? capacity : DEFAULT_CAPACITY;
    this.supported = _hasInstancedSupport();
    this.cursor = 0;
    this.activeCount = 0;

    // Flat typed arrays for zero per-frame allocations
    this.pos = new Float32Array(this.capacity * 3);
    this.vel = new Float32Array(this.capacity * 3);
    this.rot = new Float32Array(this.capacity * 3);
    this.ang = new Float32Array(this.capacity * 3);
    this.baseScale = new Float32Array(this.capacity * 3);
    this.age = new Float32Array(this.capacity);
    this.life = new Float32Array(this.capacity);
    this.vectors = [this.pos, this.vel, this.rot, this.ang, this.baseScale];

    this._dummy = this.supported ? new THREE.Object3D() : null;
    this._color = this.supported ? new THREE.Color() : null;
    this.mesh = null;

    if (this.supported) {
      const geo = new THREE.BoxGeometry(1, 1, 1);
      const mat = new THREE.MeshStandardMaterial({
        color: 0xffffff,
        roughness: 0.78,
        metalness: 0.14,
      });
      this.mesh = new THREE.InstancedMesh(geo, mat, this.capacity);
      this.mesh.frustumCulled = false;
      this.mesh.count = 0;
      if (this.mesh.instanceMatrix && typeof THREE.DynamicDrawUsage !== "undefined") {
        this.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      }
    }
  }

  /**
   * Emit a burst of micro-voxel fragments at `(x, y, z)` inheriting the real
   * erased voxel RGB hex color.
   */
  emitBurst(x, y, z, hexColor = 0x8e95a3, origin = null, count = 8, minTier = 1, maxTier = 4) {
    if (!this.supported || !this.mesh) return 0;
    if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) return 0;

    let outX = 0;
    let outZ = 0;
    if (origin && Number.isFinite(origin[0]) && Number.isFinite(origin[2])) {
      outX = x - Number(origin[0] || 0);
      outZ = z - Number(origin[2] || 0);
      const len = Math.hypot(outX, outZ);
      if (len > 1e-3) {
        outX /= len;
        outZ /= len;
      }
    }

    const colorInt = Number.isFinite(hexColor) ? (hexColor >>> 0) & 0xffffff : 0x8e95a3;
    count = Math.min(this.capacity, Math.floor(count));
    let spawned = 0;
    for (let k = 0; k < count; k++) {
      const full = this.activeCount === this.capacity;
      const i = full ? this.cursor : this.activeCount++;
      if (full) this.cursor = (this.cursor + 1) % this.capacity;
      const i3 = i * 3;

      // Seeded deterministic-ish jitter so bursts fan out cleanly without clumping
      const h1 = Math.sin((x * 12.9898 + y * 78.233 + z * 37.719 + k * 19.19) * 1.13) * 43758.5453;
      const r1 = h1 - Math.floor(h1);
      const h2 = Math.sin((x * 39.346 + y * 11.135 + z * 83.155 + k * 41.73) * 1.27) * 24634.6345;
      const r2 = h2 - Math.floor(h2);
      const h3 = Math.sin((x * 73.156 + y * 52.235 + z * 17.891 + k * 67.31) * 1.41) * 19283.7465;
      const r3 = h3 - Math.floor(h3);

      const angle = r1 * Math.PI * 2.0;
      const spread = 0.25 + r2 * 0.85;
      this.pos[i3] = x + Math.cos(angle) * spread;
      this.pos[i3 + 1] = Math.max(GROUND_Y + 0.12, y + (r3 - 0.35) * 1.1);
      this.pos[i3 + 2] = z + Math.sin(angle) * spread;

      // Tangential slash whip + radial burst + upward pop
      const speed = 5.5 + r2 * 11.5;
      const tangX = -outZ;
      const tangZ = outX;
      const whip = (r1 - 0.5) * 12.0;
      this.vel[i3] = Math.cos(angle) * speed * 0.65 + outX * (3.5 + r3 * 6.0) + tangX * whip;
      this.vel[i3 + 1] = 2.5 + r3 * 8.5;
      this.vel[i3 + 2] = Math.sin(angle) * speed * 0.65 + outZ * (3.5 + r3 * 6.0) + tangZ * whip;

      this.rot[i3] = r1 * Math.PI;
      this.rot[i3 + 1] = r2 * Math.PI;
      this.rot[i3 + 2] = r3 * Math.PI;

      this.ang[i3] = (r1 - 0.5) * 14.0;
      this.ang[i3 + 1] = (r2 - 0.5) * 14.0;
      this.ang[i3 + 2] = (r3 - 0.5) * 14.0;

      // Standardized 2x geometric scale tier (T0 0.02m actor-pixel -> T7 2.56m mega block)
      const base = pickSteppedSize(r3, minTier, maxTier);
      const cubic = minTier === maxTier || base <= 0.08;
      this.baseScale[i3] = cubic ? base : base * (0.78 + r1 * 0.44);
      this.baseScale[i3 + 1] = cubic ? base : base * (0.68 + r2 * 0.54);
      this.baseScale[i3 + 2] = cubic ? base : base * (0.78 + (1.0 - r1) * 0.44);

      this.age[i] = 0.0;
      this.life[i] = 0.85 + r2 * 1.05;
      // Slightly vary shade per shard for crisp silhouette contrast
      this._color.setHex(colorInt);
      const shade = 0.82 + r2 * 0.28;
      this._color.multiplyScalar(shade);
      this.mesh.setColorAt(i, this._color);
      spawned += 1;
    }

    if (this.mesh.instanceColor) this.mesh.instanceColor.needsUpdate = true;

    return spawned;
  }

  /**
   * Emit bursts quantized to explicit scale tiers (`0=0.02m` actor pixel .. `7=2.56m` mega block).
   */
  emitTieredBurst(x, y, z, hexColor = 0x8e95a3, opts = {}) {
    const minT = Number.isFinite(opts.minTier) ? opts.minTier : MIN_VOXEL_TIER;
    const maxT = Number.isFinite(opts.maxTier) ? opts.maxTier : MAX_VOXEL_TIER;
    const count = Number.isFinite(opts.count) ? opts.count : 8;
    return this.emitBurst(x, y, z, hexColor, opts.origin ?? null, count, minT, maxT);
  }

  /**
   * Batch emit from backend `shatter_samples` (`[[x, y, z, hexColor], ...]`)
   * or legacy `dust_samples` (`[[x, y, z], ...]`).
   */
  emitSamples(samples, origin = null, perSample = 8) {
    if (!Array.isArray(samples) || !samples.length || !this.supported) return 0;
    let total = 0;
    for (const s of samples) {
      if (!Array.isArray(s) || s.length < 3) continue;
      const color = s.length >= 4 && Number.isFinite(s[3]) ? s[3] : 0x8e95a3;
      total += this.emitBurst(s[0], s[1], s[2], color, origin, Math.min(perSample, this.capacity - total));
      if (total === this.capacity) break;
    }
    return total;
  }

  update(dt) {
    if (!this.supported || !this.mesh || this.activeCount <= 0) return;
    const step = Math.min(0.08, Math.max(0, Number(dt) || 0));
    if (step <= 0) return;

    const drag = Math.exp(-0.85 * step);
    const dummy = this._dummy;
    const previous = this.activeCount;
    for (let i = 0; i < this.activeCount; i++) {
      const nextAge = (this.age[i] += step);
      const maxLife = this.life[i];
      const i3 = i * 3;
      if (nextAge >= maxLife) {
        // Fill the gap from the unprocessed tail, including the instance tint.
        const last = --this.activeCount;
        if (last !== i) {
          this.age[i] = this.age[last];
          this.life[i] = this.life[last];
          for (const vector of this.vectors) vector.copyWithin(i3, last * 3, last * 3 + 3);
          this.mesh.instanceColor.array.copyWithin(i3, last * 3, last * 3 + 3);
          i--;
        }
        continue;
      }

      this.vel[i3] *= drag;
      this.vel[i3 + 1] = this.vel[i3 + 1] * drag - GRAVITY * step;
      this.vel[i3 + 2] *= drag;

      let px = (this.pos[i3] += this.vel[i3] * step);
      let py = (this.pos[i3 + 1] += this.vel[i3 + 1] * step);
      let pz = (this.pos[i3 + 2] += this.vel[i3 + 2] * step);

      this.rot[i3] += this.ang[i3] * step;
      this.rot[i3 + 1] += this.ang[i3 + 1] * step;
      this.rot[i3 + 2] += this.ang[i3 + 2] * step;

      // Hold crisp micro-voxel silhouette for first 45%, then smoothly crumble to dust
      const t = nextAge / maxLife;
      const shrink = t < 0.45 ? 1.0 : Math.max(0.0, 1.0 - (t - 0.45) / 0.55);
      const eased = shrink * shrink;

      dummy.position.set(px, py, pz);
      dummy.rotation.set(this.rot[i3], this.rot[i3 + 1], this.rot[i3 + 2]);
      dummy.scale.set(
        this.baseScale[i3] * eased,
        this.baseScale[i3 + 1] * eased,
        this.baseScale[i3 + 2] * eased
      );
      dummy.updateMatrix();
      // The rotated box projects all three local axes onto world Y.
      const m = dummy.matrix.elements;
      const floor = GROUND_Y + 0.5 * (Math.abs(m[1]) + Math.abs(m[5]) + Math.abs(m[9]));
      if (py < floor) {
        py = floor;
        m[13] = floor;
        this.pos[i3 + 1] = py;
        if (this.vel[i3 + 1] < -1.2) {
          this.vel[i3 + 1] = -this.vel[i3 + 1] * 0.28;
          this.vel[i3] *= 0.68;
          this.vel[i3 + 2] *= 0.68;
          this.ang[i3] *= 0.65;
          this.ang[i3 + 1] *= 0.65;
          this.ang[i3 + 2] *= 0.65;
        } else {
          this.vel[i3 + 1] = 0;
          this.vel[i3] *= 0.78;
          this.vel[i3 + 2] *= 0.78;
        }
      }

      this.mesh.setMatrixAt(i, dummy.matrix);
    }

    if (this.activeCount !== previous) this.mesh.instanceColor.needsUpdate = true;
    this.mesh.count = this.activeCount;
    if (!this.activeCount) this.mesh.removeFromParent();
    this.mesh.instanceMatrix.needsUpdate = true;
  }

  clear() {

    this.activeCount = 0;
    this.cursor = 0;
    if (this.mesh) {
      this.mesh.count = 0;
      this.mesh.removeFromParent();
    }
  }
}
