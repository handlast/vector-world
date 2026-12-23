// VW-060: Budgeted, deterministic world-coordinate night light field.
// Independent module (default OFF): zero shader edits to vector_renderer.js
// outlines, zero extra PointLight instances, zero physics/collision impact.

export const NIGHT_LIGHT_DEFAULT_CELL_SIZE = 4.0;
export const NIGHT_LIGHT_TILE_CELLS = 32; // 32 * 4m = 128m per tile
export const NIGHT_LIGHT_MAX_TILES = 16; // bounded cache: max 16 * 32 * 32 * 4 = 64 KiB RGBA8
export const NIGHT_LIGHT_BASE_Y = 0.0;
export const NIGHT_LIGHT_HEIGHT_FALLOFF = 18.0;
export const NIGHT_LIGHT_MAX_INTENSITY = 1.35;

export const NIGHT_LIGHT_FIELD_GLSL = /* glsl */ `
uniform sampler2D uNightLightTex;
uniform vec4 uNightLightOriginSize; // xy = world min XZ, z = world span XZ, w = enabled (0 or 1)
uniform vec3 uNightLightFocus; // XZ focus, fade end (metres)
uniform vec4 uNightLightParams;     // x = strength, y = heightFalloff, z = maxIntensity, w = interiorSuppression

vec3 sampleNightLightField(vec3 worldPos, vec3 worldNormal, float isInterior) {
  if (uNightLightOriginSize.w < 0.5) return vec3(0.0);
  vec2 uv = (worldPos.xz - uNightLightOriginSize.xy) / uNightLightOriginSize.z;
  if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) return vec3(0.0);
  float r = length(worldPos.xz-uNightLightFocus.xy)/uNightLightFocus.z;
  if (r >= 1.) return vec3(0.);
  float coverage = 1. - smoothstep(.64,1.,r);
  vec4 texel = texture2D(uNightLightTex, uv);
  vec3 fieldColor = texel.rgb * (texel.a * uNightLightParams.z);
  float h = max(0.0, worldPos.y);
  float heightWeight = exp(-h / max(1.0, uNightLightParams.y));
  // Cheap orientation weight: road/roof catches overhead spill, facades catch warm horizontal bounce.
  float upWeight = 0.65 + 0.35 * clamp(worldNormal.y, -0.2, 1.0);
  float wallBoost = 0.80 + 0.25 * (1.0 - abs(worldNormal.y));
  float interiorMask = mix(1.0, 1.0 - clamp(uNightLightParams.w, 0.0, 1.0), clamp(isInterior, 0.0, 1.0));
  vec3 raw = fieldColor * coverage * heightWeight * min(upWeight, wallBoost) * uNightLightParams.x * interiorMask;
  // Soft shoulder to prevent blowing out already bright storefronts/skill VFX.
  return raw / (vec3(1.0) + raw * 0.35);
}
`;

/** Deterministic 32-bit integer hash (Mulberry-style mixer) for world cells. */
export function hashWorldCell(ix, iz, seed = 20261223) {
  let h = (Math.imul(ix | 0, 374761393) + Math.imul(iz | 0, 668265263) + Math.imul(seed | 0, 1442695041)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177) | 0;
  h = h ^ (h >>> 16);
  return (h >>> 0) / 4294967296;
}

/**
 * Infer deterministic warm/cool street emitters for a tile when real map
 * streetlight/storefront records are absent. Clearly marked non-survey.
 */
export function generateInferredTileEmitters(tileX, tileZ, options = {}) {
  const cellSize = options.cellSize ?? NIGHT_LIGHT_DEFAULT_CELL_SIZE;
  const tileCells = options.tileCells ?? NIGHT_LIGHT_TILE_CELLS;
  const tileWorld = tileCells * cellSize;
  const originX = tileX * tileWorld;
  const originZ = tileZ * tileWorld;
  const emitters = [];
  // Fixed 32m coarse grid inside each 128m tile => deterministic cross-tile continuity.
  const spacing = 32;
  const steps = Math.max(1, Math.floor(tileWorld / spacing));
  for (let gx = 0; gx < steps; gx++) {
    for (let gz = 0; gz < steps; gz++) {
      const wx = originX + gx * spacing + spacing * 0.5;
      const wz = originZ + gz * spacing + spacing * 0.5;
      const ci = Math.floor(wx / spacing);
      const cz = Math.floor(wz / spacing);
      const r0 = hashWorldCell(ci, cz, 101);
      if (r0 < 0.25) continue; // dark alleys remain moody
      const jx = (hashWorldCell(ci, cz, 202) - 0.5) * 10.0;
      const jz = (hashWorldCell(ci, cz, 303) - 0.5) * 10.0;
      const warm = hashWorldCell(ci, cz, 404) > 0.32;
      emitters.push({
        x: wx + jx,
        y: warm ? 6.5 : 8.5,
        z: wz + jz,
        // Warm sodium/amber storefront spill vs cool cyan/blue alley/crossing fill
        r: warm ? 1.0 : 0.42,
        g: warm ? 0.68 : 0.72,
        b: warm ? 0.36 : 1.0,
        radius: warm ? 24.0 : 28.0,
        intensity: 0.45 + 0.55 * hashWorldCell(ci, cz, 505),
        kind: warm ? "streetlight_or_storefront" : "cool_sign_fill",
        provenance: "inferred_non_survey",
      });
    }
  }
  return emitters;
}

export class NightLightField {
  constructor(options = {}) {
    this.layout = options.layout ?? null;
    this.focusX = this.focusZ = 0;
    this.enabled = Boolean(options.enabled ?? false);
    this.cellSize = Number(options.cellSize ?? NIGHT_LIGHT_DEFAULT_CELL_SIZE);
    this.tileCells = Number(options.tileCells ?? NIGHT_LIGHT_TILE_CELLS);
    this.maxTiles = Number(options.maxTiles ?? NIGHT_LIGHT_MAX_TILES);
    this.strength = Number(options.strength ?? 0.85);
    this.heightFalloff = Number(options.heightFalloff ?? NIGHT_LIGHT_HEIGHT_FALLOFF);
    this.maxIntensity = Number(options.maxIntensity ?? NIGHT_LIGHT_MAX_INTENSITY);
    this.interiorSuppression = Number(options.interiorSuppression ?? 0.85);
    if (!(Number.isFinite(this.cellSize) && this.cellSize >= 1 && this.cellSize <= 32 &&
          Number.isInteger(this.tileCells) && this.tileCells >= 4 && this.tileCells <= 128 &&
          Number.isInteger(this.maxTiles) && this.maxTiles >= 4 && this.maxTiles <= 64 &&
          Number.isFinite(this.maxIntensity) && this.maxIntensity > 0 &&
          Number.isFinite(this.strength) && this.strength >= 0 && Number.isFinite(this.heightFalloff) &&
          Number.isFinite(this.interiorSuppression) && this.interiorSuppression >= 0 && this.interiorSuppression <= 1)) throw new RangeError("Invalid light-field budget");
    this.reach = this.cellSize * this.tileCells * .48;
    this.sourceTiles = null;
    this.renderSources = Array.isArray(options.emitters) ? options.emitters : [];
    // When disabled, allocate zero tile caches or buffers.
    this.tiles = this.enabled ? new Map() : null;
    this.windowData = null;
    this.windowOriginX = 0;
    this.windowOriginZ = 0;
    this.windowGridSize = 0;
    this.windowVersion = 0;
    this.stats = {
      tileBuilds: 0,
      tileHits: 0,
      tileEvictions: 0,
      windowBlits: 0,
      drawCallsAdded: 0,
      pointLightsAdded: 0,
      memoryBytes: 0,
    };
  }

  setEnabled(flag) {
    const next = Boolean(flag);
    if (next === this.enabled) return;
    this.enabled = next;
    if (!next) {
      // Strictly release buffers on OFF so OFF/ON/OFF restores clean idle state.
      this.sourceTiles = null;
      this.occluders = null;
      this.tiles = null;
      this.windowData = null;
      this.windowGridSize = 0;
      this.stats.memoryBytes = 0;
      this.windowVersion++;
    } else {
      this.tiles = new Map();
    }
  }

  _tileKey(tx, tz) {
    return `${tx},${tz}`;
  }

  _ensureTile(tx, tz) {
    if (!this.enabled) return null;
    const key = this._tileKey(tx, tz);
    if (this.tiles.has(key)) {
      const existing = this.tiles.get(key);
      // LRU touch
      this.tiles.delete(key);
      this.tiles.set(key, existing);
      this.stats.tileHits++;
      return existing;
    }
    const n = this.tileCells;
    const data = new Uint8Array(n * n * 4);
    const tileWorld = n * this.cellSize;
    const ox = tx * tileWorld;
    const oz = tz * tileWorld;

    // Index static supplied lights once by footprint; never scan every city lamp per tile.
    if (!this.sourceTiles) {
      this.sourceTiles = new Map();
      for (const em of this.renderSources) {
        const r = boundedRadius(em);
        if (!Number.isFinite(em.x) || !Number.isFinite(em.z)) continue;
        for (let i=Math.floor((em.x-r)/tileWorld); i<=Math.floor((em.x+r)/tileWorld); i++)
          for (let j=Math.floor((em.z-r)/tileWorld); j<=Math.floor((em.z+r)/tileWorld); j++) {
            const k=this._tileKey(i,j);
            if (!this.sourceTiles.has(k)) this.sourceTiles.set(k,[]);
            this.sourceTiles.get(k).push(em);
          }
      }
    }
    // Gather emitters from this tile and immediate 1-tile ring for seamless borders.
    const emitters = [];
    for (let dx = -1; dx <= 1; dx++) {
      for (let dz = -1; dz <= 1; dz++) {
        emitters.push(
          ...generateInferredTileEmitters(tx + dx, tz + dz, {
            cellSize: this.cellSize,
            tileCells: this.tileCells,
          }).filter(em => !inBounds(this.layout?.bounds,em.x,em.z)),
        );
      }
    }
    for (const em of (this.sourceTiles.get(key) ?? [])) {
      emitters.push(em);
    }

    const rSum = new Float32Array(n * n);
    const gSum = new Float32Array(n * n);
    const bSum = new Float32Array(n * n);
    for (const em of emitters) {
      const rad = boundedRadius(em);
      const radSq = rad * rad;
      const inten = Math.max(0.0, Number(em.intensity ?? 1.0));
      const minX = Math.max(0, Math.floor((em.x - rad - ox) / this.cellSize));
      const maxX = Math.min(n - 1, Math.ceil((em.x + rad - ox) / this.cellSize));
      const minZ = Math.max(0, Math.floor((em.z - rad - oz) / this.cellSize));
      const maxZ = Math.min(n - 1, Math.ceil((em.z + rad - oz) / this.cellSize));
      if (minX > maxX || minZ > maxZ) continue;
      for (let cz = minZ; cz <= maxZ; cz++) {
        const wz = oz + (cz + 0.5) * this.cellSize;
        const dz = wz - em.z;
        const dzSq = dz * dz;
        const row = cz * n;
        for (let cx = minX; cx <= maxX; cx++) {
          const wx = ox + (cx + 0.5) * this.cellSize;
          const dx = wx - em.x;
          const dSq = dx * dx + dzSq;
          if (dSq >= radSq) continue;
          const t = 1.0 - Math.sqrt(dSq) / rad;
          const falloff = t * t * inten;
          const idx = row + cx;
          rSum[idx] += (em.r ?? 1.0) * falloff;
          gSum[idx] += (em.g ?? 0.7) * falloff;
          bSum[idx] += (em.b ?? 0.4) * falloff;
        }
      }
    }

    if (this.layout && !this.occluders) {
      this.occluders = (this.layout.buildings ?? []).flatMap(b => {
        const rings = b.rings, shell = rings?.[0]; if (!shell?.length) return [];
        const bounds = [Infinity,Infinity,-Infinity,-Infinity];
        for (const [x,z] of shell) {
          bounds[0]=Math.min(bounds[0],x); bounds[1]=Math.min(bounds[1],z);
          bounds[2]=Math.max(bounds[2],x); bounds[3]=Math.max(bounds[3],z);
        }
        return [{rings,bounds}];
      });
    }
    const localOccluders = this.occluders?.filter(({bounds:[a,b,c,d]}) =>
      c>=ox && a<=ox+tileWorld && d>=oz && b<=oz+tileWorld);
    const invMax = 1.0 / this.maxIntensity;
    for (let i = 0; i < n * n; i++) {
      // Soft compress into [0, maxIntensity] stored as RGB * normalized intensity A
      const rr = rSum[i];
      const gg = gSum[i];
      const bb = bSum[i];
      const peak = Math.max(rr, gg, bb, 0.0);
      if (peak <= 1e-5) continue;
      const compressed = (peak / (1.0 + peak * 0.45)) * this.maxIntensity;
      const wx=ox+(i%n+.5)*this.cellSize, wz=oz+(Math.floor(i/n)+.5)*this.cellSize;
      const attenuation=interiorGain(localOccluders,wx,wz,this.interiorSuppression);
      const normA = Math.min(1.0, compressed * invMax);
      const scale = compressed / peak;
      const base = i * 4;
      data[base] = Math.min(255, Math.round(rr * scale * 255 / Math.max(normA * this.maxIntensity, 1e-4)));
      data[base + 1] = Math.min(255, Math.round(gg * scale * 255 / Math.max(normA * this.maxIntensity, 1e-4)));
      data[base + 2] = Math.min(255, Math.round(bb * scale * 255 / Math.max(normA * this.maxIntensity, 1e-4)));
      data[base + 3] = Math.min(255, Math.round(normA * attenuation * 255));
    }

    if (this.tiles.size >= this.maxTiles) {
      const oldestKey = this.tiles.keys().next().value;
      this.tiles.delete(oldestKey);
      this.stats.tileEvictions++;
    }
    const tile = { tx, tz, ox, oz, data, bytes: data.byteLength };
    this.tiles.set(key, tile);
    this.stats.tileBuilds++;
    this._recomputeMemory();
    return tile;
  }

  _recomputeMemory() {
    let bytes = this.windowData ? this.windowData.byteLength : 0;
    if (this.tiles) {
      for (const t of this.tiles.values()) bytes += t.bytes;
    }
    this.stats.memoryBytes = bytes;
  }

  /**
   * Update the active 2x2 tile window centered near (focusX, focusZ).
   * Returns true only if the window texture changed and needs GPU re-upload.
   */
  updateFocus(focusX, focusZ) {
    if (!this.enabled) return false;
    const tileWorld = this.tileCells * this.cellSize;
    if (!Number.isFinite(focusX) || !Number.isFinite(focusZ)) return false;
    this.focusX = focusX; this.focusZ = focusZ;
    const baseTx = Math.floor(focusX / tileWorld - 0.5);
    const baseTz = Math.floor(focusZ / tileWorld - 0.5);
    const ox = baseTx * tileWorld;
    const oz = baseTz * tileWorld;
    if (this.windowData && ox === this.windowOriginX && oz === this.windowOriginZ) {
      return false;
    }
    const grid = this.tileCells * 2;
    if (!this.windowData || this.windowGridSize !== grid) {
      this.windowData = new Uint8Array(grid * grid * 4);
      this.windowGridSize = grid;
    }
    for (let dz = 0; dz < 2; dz++) {
      for (let dx = 0; dx < 2; dx++) {
        const tile = this._ensureTile(baseTx + dx, baseTz + dz);
        const dstX = dx * this.tileCells;
        const dstZ = dz * this.tileCells;
        for (let row = 0; row < this.tileCells; row++) {
          const srcOff = row * this.tileCells * 4;
          const dstOff = ((dstZ + row) * grid + dstX) * 4;
          this.windowData.set(tile.data.subarray(srcOff, srcOff + this.tileCells * 4), dstOff);
        }
      }
    }
    this.windowOriginX = ox;
    this.windowOriginZ = oz;
    this.windowVersion++;
    this.stats.windowBlits++;
    this._recomputeMemory();
    return true;
  }

  /** CPU bilinear sample matching NIGHT_LIGHT_FIELD_GLSL exactly for QA/diagnostics. */
  sampleWorld(x, y, z, normalY = 1.0, isInterior = 0.0) {
    if (!this.enabled || !this.windowData) return [0, 0, 0];
    const grid = this.windowGridSize;
    const span = grid * this.cellSize;
    const u = (x - this.windowOriginX) / span;
    const v = (z - this.windowOriginZ) / span;
    if (u < 0 || u > 1 || v < 0 || v > 1) return [0, 0, 0];

    // LINEAR + CLAMP_TO_EDGE filters four channels at texel centers; then decode alpha.
    const fx = Math.max(0, Math.min(grid-1,u*grid-.5)), fz=Math.max(0,Math.min(grid-1,v*grid-.5));
    const x0=Math.floor(fx), z0=Math.floor(fz);
    const x1=Math.min(grid-1,x0+1), z1=Math.min(grid-1,z0+1);
    const read=(ix,iz,c)=>this.windowData[4*(iz*grid+ix)+c]/255.;
    const channel=c => {
      const a=read(x0,z0,c)*(1-fx+x0)+read(x1,z0,c)*(fx-x0);
      const b=read(x0,z1,c)*(1-fx+x0)+read(x1,z1,c)*(fx-x0);
      return a*(1-fz+z0)+b*(fz-z0);
    };
    const alpha=channel(3)*this.maxIntensity;
    const r=Math.hypot(x-this.focusX,z-this.focusZ)/this.reach;
    const t=Math.max(0,Math.min(1,(r-.64)/.36));
    const coverage=1-t*t*(3-2*t);
    const h = Math.max(0, y);
    const heightWeight = Math.exp(-h / Math.max(1.0, this.heightFalloff));
    const upWeight = 0.65 + 0.35 * Math.max(-0.2, Math.min(1.0, normalY));
    const wallBoost = 0.80 + 0.25 * (1.0 - Math.abs(normalY));
    const interiorMask = 1.0 - Math.max(0, Math.min(1, isInterior)) * this.interiorSuppression;
    const gain = coverage * heightWeight * Math.min(upWeight, wallBoost) * this.strength * interiorMask;
    const out = [0, 0, 0];
    for (let c = 0; c < 3; c++) {
      const raw = channel(c)*alpha*gain;
      out[c] = raw / (1.0 + raw * 0.35);
    }
    return out;
  }

  getUniforms() {
    const span = this.windowGridSize * this.cellSize;
    return {
      uNightLightOriginSize: [this.windowOriginX, this.windowOriginZ, span, this.enabled && span > 0 ? 1.0 : 0.0],
      uNightLightFocus:[this.focusX,this.focusZ,this.reach],
      uNightLightParams: [this.strength, this.heightFalloff, this.maxIntensity, this.interiorSuppression],
    };
  }
}

// The map supplies footprints and crossings, not photometry or surveyed lamps.
// Darkness inside known buildings is static spill attenuation, not ray-traced shadows.
function boundedRadius(em) { return Math.max(.5, Math.min(64, Number(em.radius) || 20)); }
function inBounds(b,x,z) { return b && x>=b[0] && z>=b[1] && x<=b[2] && z<=b[3]; }
function inRing(ring,x,z) {
  let hit=false;
  for(let i=0,j=ring.length-1;i<ring.length;j=i++) {
    const [a,b]=ring[i],[c,d]=ring[j];
    if ((b>z)!=(d>z) && x<(c-a)*(z-b)/(d-b)+a) hit=!hit;
  }
  return hit;
}
function interiorGain(local,x,z,suppression) {
  if (!local) return 1;
  for (const {rings,bounds} of local) {
    if (!inBounds(bounds,x,z) || !inRing(rings[0],x,z)) continue;
    let courtyard=false;
    for(let i=1; i<rings.length; i++) if(inRing(rings[i],x,z)) {courtyard=true;break;}
    if(!courtyard) return 1-suppression;
  }
  return 1;
}
export function crossingSpillSources(layout) {
  const list=[];
  for(const m of layout?.marks??[]) {
    const p=m.points;
    if (!p || p.length!==4) continue;
    for(const [i,j] of [[0,1],[2,3]]) {
      const x=(p[i][0]+p[j][0])*.5,z=(p[i][1]+p[j][1])*.5;
      const warm=hashWorldCell(Math.floor(x),Math.floor(z),707)>.3;
      list.push({x,z,r:warm?1:.27,g:warm?.54:.6,b:warm?.21:1,
        radius:21,intensity:.82,provenance:"inferred_non_survey",kind:"crossing_spill"});
    }
  }
  return list;
}
