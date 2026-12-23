// Spectator-only VEC1 sight tests. The survey intentionally sends no building
// boxes: the same wall can be intact, breached, tilting or lying in the street.
// Keep one linked bucket per *live* building slot. Moving or disappearing
// rubble touches only its own bucket; camera rays never scan the whole city.
const BIN = 3;
const EYE_CLEARANCE = .12; // Camera near plane is .1m; sight lines use a tighter margin.
const HALF_SCALE = 6 / 510; // VEC1 environment alpha × ENV_MAX_SCALE / 255 / 2
const hash = (x, y, z) => (x & 63) | ((z & 63) << 6) | ((y & 31) << 12);

export class ScrambleDirectorSight {
  sync(layer, manifest, packet = null) {
    const count = manifest.parts.at(-1).stop;
    const header = packet && new Uint32Array(packet, 0, 6);
    // Ward ownership is re-published on damage too. Only the slot range,
    // not manifest identity, defines the spatial index. Real pool swaps
    // arrive as a full frame; sparse packets carry changed slot numbers.
    const keys=layer.frameKeys, bases=keys && layer.fillMaterial.uniforms.uBuildingFrame.value;
    const changedFrames=keys!==this.keys || bases!==this.bases;
    this.keys=keys; this.bases=bases;
    const full = changedFrames || !header || (header[1] & 1) || this.pos !== layer.posArray ||
      this.rgba !== layer.colorArray || this.floorCount !== manifest.floor_count || this.next?.length !== count;
    if (full) {
      this.floorCount = manifest.floor_count;
      this.pos = layer.posArray;
      this.rgba = layer.colorArray;
      this.head ??= new Int32Array(64 * 64 * 32);
      this.head.fill(-1);
      if (this.next?.length !== count) {
        this.next = new Int32Array(count);
        this.prev = new Int32Array(count);
        this.bucket = new Int32Array(count);
      }
      this.bucket.fill(-1);
      this.maxHalf = 0;
      for (let i = manifest.floor_count; i < count; i++) this.updateSlot(i);
    } else if (header[3]) {
      const dirty = new Uint32Array(packet, 24, header[3]);
      for (let j = 0; j < dirty.length; j++) {
        const i = dirty[j];
        if (i >= manifest.floor_count && i < count) this.updateSlot(i);
      }
    }
  }

  updateSlot(i) {
    const { pos, bucket, head, next, prev } = this;
    const k = 3 * i, half = this.rgba[4 * i + 3] * HALF_SCALE;
    const frame=this.keys?.[i], b=this.bases, j=frame*9;
    this.maxHalf = Math.max(frame ? half*(Math.abs(b[j])+Math.abs(b[j+2])) : half, this.maxHalf);
    const key = half ? hash(Math.floor(pos[k] / BIN), Math.floor(pos[k+1] / BIN),
      Math.floor(pos[k+2] / BIN)) : -1;
    const old = bucket[i];
    if (key === old) return;
    if (old !== -1) {
      if (prev[i] !== -1) next[prev[i]] = next[i];
      else head[old] = next[i];
      if (next[i] !== -1) prev[next[i]] = prev[i];
    }
    bucket[i] = key;
    if (key !== -1) {
      prev[i] = -1;
      next[i] = head[key];
      if (head[key] !== -1) prev[head[key]] = i;
      head[key] = i;
    }
  }

  blocked(eye, x, y, z, clearance = .035) {
    const { pos, rgba, head, next } = this;
    const ox = eye[0], oy = eye[1], oz = eye[2];
    const dx = x - ox, dy = y - oy, dz = z - oz;
    const ix = 1 / (dx || 1e-12), iy = 1 / (dy || 1e-12), iz = 1 / (dz || 1e-12);
    // Enclose each short slice of the ray, then test the full segment exactly.
    // Hash wrapping only introduces extra candidates, never a wrapped wall.
    const slices = Math.max(1, Math.ceil(Math.max(Math.abs(dx), Math.abs(dy), Math.abs(dz)) / BIN));
    const margin = this.maxHalf + (this.keys ? clearance*Math.SQRT2 : clearance);
    const rx = (.5 * Math.abs(dx) / slices + margin) / BIN;
    const ry = (.5 * Math.abs(dy) / slices + margin) / BIN;
    const rz = (.5 * Math.abs(dz) / slices + margin) / BIN;
    for (let j = 0; j < slices; j++) {
      const t = (j + .5) / slices;
      const u = (ox + t * dx) / BIN, v = (oy + t * dy) / BIN, w = (oz + t * dz) / BIN;
      for (let a = Math.floor(u - rx); a <= u + rx; a++)
        for (let b = Math.floor(v - ry); b <= v + ry; b++)
          for (let c = Math.floor(w - rz); c <= w + rz; c++) {
            for (let i = head[hash(a, b, c)]; i !== -1; i = next[i]) {
              const k = 3 * i, h = rgba[4 * i + 3] * HALF_SCALE + clearance;
              const px = pos[k] - ox, py = pos[k+1] - oy, pz = pos[k+2] - oz;
              const frame=this.keys?.[i];
              if (frame) {
                // The shader stores the axes as matrix columns. Transform
                // eye-to-centre and segment direction to that same local basis.
                const b=this.bases,j=9*frame;
                const u=px*b[j]+pz*b[j+2], v=px*b[j+6]+pz*b[j+8];
                const du=dx*b[j]+dz*b[j+2], dv=dx*b[j+6]+dz*b[j+8];
                const hy=pos[k+1]>-.35 && pos[k+1]<.45 ? h*.28 : h;
                let lo=0, hi=1;
                if (!du) {if(Math.abs(u)>h)continue;} else {
                  const a=(u-h)/du,c=(u+h)/du;lo=Math.max(lo,Math.min(a,c));hi=Math.min(hi,Math.max(a,c));}
                if (!dv) {if(Math.abs(v)>h)continue;} else {
                  const a=(v-h)/dv,c=(v+h)/dv;lo=Math.max(lo,Math.min(a,c));hi=Math.min(hi,Math.max(a,c));}
                if (!dy) {if(Math.abs(py)>hy)continue;} else {
                  const a=(py-hy)/dy,c=(py+hy)/dy;lo=Math.max(lo,Math.min(a,c));hi=Math.min(hi,Math.max(a,c));}
                if(lo<=hi)return true;
                continue;
              }
              let low = Math.max(0, (ix > 0 ? px - h : px + h) * ix);
              let high = Math.min(1, (ix > 0 ? px + h : px - h) * ix);
              if (low > high) continue;
              const hy = pos[k+1] > -.35 && pos[k+1] < .45 ? h * .28 : h;
              low = Math.max(low, (iy > 0 ? py - hy : py + hy) * iy);
              high = Math.min(high, (iy > 0 ? py + hy : py - hy) * iy);
              if (low > high) continue;
              low = Math.max(low, (iz > 0 ? pz - h : pz + h) * iz);
              high = Math.min(high, (iz > 0 ? pz + h : pz - h) * iz);
              if (low <= high) return true;
            }
          }
    }
    return false;
  }
}

// Test body samples on both sides of the chase, not the midpoint: the
// midpoint itself may be a wall. The rig uses this same test after damping.
export function streetObstructions(sight, eye, pair, subjectIds) {
  let blocked = 0;
  for (let i = 0; i < 2; i++) {
    const actor = pair[i], p = actor.pos;
    if (subjectIds && !subjectIds.includes(actor.id)) continue;
    if (sight.blocked(eye, p[0], p[1] + actor.body_height * .28, p[2])) blocked++;
    if (sight.blocked(eye, p[0], p[1] + actor.body_height * .85, p[2])) blocked++;
  }
  return blocked;
}

// A clear planned pose is not enough: the damped chord to the next eye
// can pass through cover. Slide along the free axis or take a small local
// step; if sealed in, hold the last free eye and keep tracking the action.
export function slideStreetEye(sight, start, eye, pair, ids, dt) {
  const blocked = streetObstructions(sight, eye, pair, ids);
  const wasFree = !sight.blocked(start, start[0], start[1], start[2], EYE_CLEARANCE);
  // Moving cover can overtake the last safe point. In that case escape it
  // locally; checking a segment from inside would reject every candidate.
  const crosses = sight.blocked(wasFree ? start : eye, eye[0], eye[1], eye[2], EYE_CLEARANCE);
  if (!crosses && blocked <= ids.length) return blocked;

  let best = crosses ? Infinity : blocked;
  const test = (x, y, z) => {
    const sample = [start[0] + x, start[1] + y, start[2] + z];
    if (sight.blocked(wasFree ? start : sample, sample[0], sample[1], sample[2], EYE_CLEARANCE)) return false;
    const score = streetObstructions(sight, sample, pair, ids);
    if (score >= best) return false;
    best = score;
    eye[0] = sample[0]; eye[1] = sample[1]; eye[2] = sample[2];
    return best <= ids.length;
  };
  const dx = eye[0] - start[0], dy = eye[1] - start[1], dz = eye[2] - start[2];
  const scale = Math.min(1, dt * 55 / Math.max(.01, Math.hypot(dx, dy, dz)));
  const x = dx * scale, y = dy * scale, z = dz * scale;
  const step = wasFree ? Math.min(.95, dt * 55) : .95;
  test(dx, dy, 0) || test(0, dy, dz) || test(x, y + step, z)
    || test(x + step, y, z) || test(x - step, y, z)
    || test(x, y, z + step) || test(x, y, z - step) || test(0, 0, 0);
  return Number.isFinite(best) ? best : blocked;
}
