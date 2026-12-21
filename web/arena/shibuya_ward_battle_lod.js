export const SHIBUYA_WARD = "shibuya_ward_2025";

export class ShibuyaWardBattleLod {
  constructor(layer, renderer) {
    this.layer = layer;
    this.renderer = renderer;
    this.reset(null);
  }

  reset(wardPayload) {
    this.ownership = null;
    this.ownerByVoxel = null;
    this.original = null;
    this.parts = [];
    this.exposedSet = new Set();
    this.diagnostics = null;
    if (!wardPayload) {
      this.renderer.clear();
      return;
    }
    this.renderer.loadManifest(wardPayload);
    this._applyOwnership(wardPayload.battle_ownership);
    this.diagnostics = {
      ready: true,
      region: wardPayload.region,
      dataVersion: wardPayload.data_version,
      wardAreaKm2: wardPayload.ward_area_km2,
      focusChunk: wardPayload.focus_chunk,
      activeBattleChunks: wardPayload.active_battle_chunks || [],
      visualChunks: this.renderer.chunkGroups.size,
      skyline: (wardPayload.skyline || []).length,
      landmarks: (wardPayload.featured_landmarks || []).length,
      fallback3m: wardPayload.coverage?.fallback_3m_approximate_heights ?? 0,
      exposedBuildings: this.exposedSet.size,
      activeBuildings: this.parts.length,
      damagedLedger: Object.keys(wardPayload.damaged || {}).length,
    };
  }

  nearBoundary(x, z, margin = 15) {
    const ring = this.renderer.manifest?.ward_boundary_ring;
    if (!ring?.length) return false;
    let [ax, az] = ring.at(-1);
    for (const [bx, bz] of ring) {
      const dx = bx - ax, dz = bz - az;
      const t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz || 1)));
      if ((ax + t * dx - x) ** 2 + (az + t * dz - z) ** 2 < margin * margin) return true;
      ax = bx; az = bz;
    }
    return false;
  }

  applyDelta(delta) {
    if (!delta) return;
    this.renderer.applyDelta(delta);
    if (delta.battle_ownership) {
      this._applyOwnership(delta.battle_ownership);
      // Force baseline recapture on next full VEC1 packet
      this.original = null;
    }
    if (this.diagnostics) {
      this.diagnostics.focusChunk = delta.focus_chunk || this.diagnostics.focusChunk;
      this.diagnostics.activeBattleChunks = delta.active_battle_chunks || this.diagnostics.activeBattleChunks;
      this.diagnostics.visualChunks = this.renderer.chunkGroups.size;
      this.diagnostics.damagedLedger = this.renderer.damagedMap.size;
    }
  }

  _applyOwnership(ownership) {
    if (!ownership || !Array.isArray(ownership.parts)) return;
    this.ownership = ownership;
    this.parts = ownership.parts;
    const cap = ownership.pool_capacity || 92000;
    const owner = new Int32Array(cap).fill(-1);
    for (let pi = 0; pi < this.parts.length; pi += 1) {
      const p = this.parts[pi];
      owner.fill(pi, p.start, Math.min(p.stop, cap));
    }
    this.ownerByVoxel = owner;
    if (!this.layer.surveyCovered || this.layer.surveyCovered.length < cap) {
      this.layer.surveyCovered = new Uint8Array(Math.max(cap, this.layer.capacity || cap));
    } else {
      this.layer.surveyCovered.fill(0);
    }
    // Sync initial exposed/intact state from backend ledger
    const nextExposed = new Set();
    for (let pi = 0; pi < this.parts.length; pi += 1) {
      const p = this.parts[pi];
      // Outside the authored station, the OBBs are distant stand-ins.
      // Show actual VEC1 walls while active so the surface players aim at
      // has precisely the same position and dimensions as its collider.
      const isDestructible = p.tier ? p.tier === "destructible_entity" : true;
      if (isDestructible && (p.damaged || p.live_apertures || p.is_scramble === false)) {
        nextExposed.add(p.bldg_id);
        this.renderer.setBuildingExposed(p.bldg_id, true);
        this.layer.surveyCovered.fill(0, p.start, p.stop);
      } else {
        this.renderer.setBuildingExposed(p.bldg_id, false);
        this.layer.surveyCovered.fill(1, p.start, p.stop);
      }
    }
    // Mask intact Scramble ground tiles so Scramble curbs/crosswalks show cleanly
    if (ownership.floor_count > 0) {
      this.layer.surveyCovered.fill(1, 0, ownership.floor_count);
    }
    for (const id of this.exposedSet) {
      if (!nextExposed.has(id)) this.renderer.setBuildingExposed(id, false);
    }
    this.exposedSet = nextExposed;
    if (this.diagnostics) {
      this.diagnostics.exposedBuildings = this.exposedSet.size;
      this.diagnostics.activeBuildings = this.parts.length;
    }
    if (this.layer.posAttr) this.layer.posAttr.needsUpdate = true;
  }

  sync(packet,offset = 0) {
    if (!this.ownership || !this.ownerByVoxel) return;
    const header = new Uint32Array(packet, offset, 6);
    const full = (header[1] & 1) !== 0;
    const count = header[2];
    const layer = this.layer;
    const cap = Math.min(count, this.ownership.pool_capacity || count);

    if (full || !this.original) {
      this.original = {
        pos: layer.posArray.slice(0, cap * 3),
        color: new Uint32Array(layer.colorArray.buffer, 0, cap).slice(),
      };
      // Re-assert surveyCovered mask after full VEC1 snapshot
      this._applyOwnership(this.ownership);
      return;
    }

    const deltaCount = header[3];
    if (deltaCount <= 0) return;
    const deltaIdx = new Uint32Array(packet, offset + 24, deltaCount);
    const covered = layer.surveyCovered;
    const color = new Uint32Array(layer.colorArray.buffer);
    const origPos = this.original.pos;
    const origColor = this.original.color;
    const dirtyParts = new Set();

    for (let k = 0; k < deltaCount; k += 1) {
      const i = deltaIdx[k];
      if (i >= cap) continue;
      const p3 = i * 3;
      const changed =
        !layer.colorArray[4 * i + 3] ||
        color[i] !== origColor[i] ||
        Math.abs(layer.posArray[p3] - origPos[p3]) > 0.05 ||
        Math.abs(layer.posArray[p3 + 1] - origPos[p3 + 1]) > 0.05 ||
        Math.abs(layer.posArray[p3 + 2] - origPos[p3 + 2]) > 0.05;
      if (!changed) continue;
      if (i < this.ownership.floor_count) {
        covered[i] = 0;
        continue;
      }
      const pi = this.ownerByVoxel[i];
      if (pi >= 0) dirtyParts.add(pi);
    }

    if (dirtyParts.size > 0) {
      for (const pi of dirtyParts) {
        const p = this.parts[pi];
        if (!p || this.exposedSet.has(p.bldg_id)) continue;
        this.exposedSet.add(p.bldg_id);
        this.renderer.setBuildingExposed(p.bldg_id, true);
        covered.fill(0, p.start, p.stop);
      }
      if (this.diagnostics) {
        this.diagnostics.exposedBuildings = this.exposedSet.size;
      }
      layer.posAttr.needsUpdate = true;
    }
  }
}
