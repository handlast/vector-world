// One reusable stroke batch for motion accents, Yuta's separated gameplay vs
// decorative sword graveyard (with stress tremor & exit sinking transition),
// and 3-stage Jacob's Ladder sure-hit pillars with ground scorch decals.
// Priority order under budget pressure: combat -> jacobs_ladder -> gameplay_swords -> decor_swords
// so decorative swords degrade first without silently dropping shell/seam/ladder/gameplay swords.
import * as T from "three";
const MOVE = /^(?:arcane_impact|spatial_slash|adapted_shell_strike|agito_.*|rika_.*|iaido|return_cut|crescent|copied_cut|thin_ice|cursed_speech|pair_beam)$/;
const GOLD = 0xffc669, IVORY = 0xfffada, ROSE = 0xe52d63, BLUE = 0x65bfff, JADE = 0x69f6ca;
const AMETHYST = 0x9b66b8, STEEL = 0xd8dce8, DUSK_HILT = 0x4b2442;
const SCORCH_DARK = 0x1a0e1d, SCORCH_EMBER = 0xff9b42, SCORCH_ASH = 0x4c2d48;
const yAxis = new T.Vector3(0, 1, 0);

const DECOR_SWORD_COUNT = 72;
const DECOR_NEAR_LOD_M = 14.0;
const DECOR_EXIT_SINK_S = 0.42;
const LADDER_MANIFEST_S = 0.22;
const LADDER_DISSIPATE_S = 0.38;
const SCORCH_LINGER_S = 1.6;

function hashSeed(str) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h || 1;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export class BondEffects {
  constructor(scene, { capacity = 768 } = {}) {
    this.scene = scene;
    this.capacity = Math.max(16, Math.floor(capacity));
    this._allocatedCapacity = this.capacity;
    this.node = new T.Object3D();
    this.dir = new T.Vector3();
    this.color = new T.Color();
    this._bucket = "other";
    this._decorCache = new Map();
    this._ladderStates = new Map();
    this._scorchMarks = new Map();
    this._lastDecorSnapshot = null;
    this._exitSink = null;
    this._resetStats();
    this._lastDomainDiag = null;
  }
  clear() {
    this._decorCache.clear();
    this._ladderStates.clear();
    this._scorchMarks.clear();
    this._lastDecorSnapshot = null;
    this._exitSink = null;
    this._lastDomainDiag = null;
    this._resetStats();
    if (this.mesh) {
      this.mesh.count = 0;
      this.mesh.visible = false;
    }
  }
  setCapacity(nextCapacity) {
    const cap = Math.max(16, Math.floor(Number(nextCapacity) || 768));
    this.capacity = cap;
    if (this.mesh && cap > this._allocatedCapacity) {
      this.scene.remove(this.mesh);
      this.mesh.geometry?.dispose?.();
      this.mesh.material?.dispose?.();
      this.mesh = null;
      this._allocatedCapacity = cap;
      this.init();
    }
    this.stats.capacity = this.capacity;
    return this.capacity;
  }
  _resetStats() {
    this.stats = {
      capacity: this.capacity,
      requested: 0,
      drawn: 0,
      dropped: 0,
      buckets: {
        combat: { requested: 0, drawn: 0, dropped: 0 },
        jacobs_ladder: { requested: 0, drawn: 0, dropped: 0 },
        gameplay_swords: { requested: 0, drawn: 0, dropped: 0 },
        decor_swords: { requested: 0, drawn: 0, dropped: 0 },
        other: { requested: 0, drawn: 0, dropped: 0 },
      },
    };
  }
  getStats() {
    return {
      capacity: this.stats.capacity,
      requested: this.stats.requested,
      drawn: this.stats.drawn,
      dropped: this.stats.dropped,
      buckets: JSON.parse(JSON.stringify(this.stats.buckets)),
    };
  }
  getDomainDiagnostics() {
    return this._lastDomainDiag ? JSON.parse(JSON.stringify(this._lastDomainDiag)) : { manifestations: [] };
  }
  init() {
    this._allocatedCapacity = Math.max(this._allocatedCapacity, this.capacity);
    const mesh = this.mesh = new T.InstancedMesh(
      new T.BoxGeometry(),
      new T.MeshBasicMaterial({ toneMapped: false }),
      this._allocatedCapacity,
    );
    mesh.name = "combat-strokes";
    mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
    mesh.frustumCulled = false;
    this.scene.add(mesh);
  }
  line(a, b, width, tint) {
    const { mesh, node, dir } = this;
    if (width < 0.003) return false;
    dir.set(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
    const length = dir.length();
    if (length < 0.001) return false;
    const bkt = this.stats.buckets[this._bucket] || this.stats.buckets.other;
    this.stats.requested++;
    bkt.requested++;
    if (mesh.count >= this.capacity) {
      this.stats.dropped++;
      bkt.dropped++;
      return false;
    }
    node.position.set((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5, (a[2] + b[2]) * 0.5);
    node.quaternion.setFromUnitVectors(yAxis, dir.multiplyScalar(1 / length));
    node.scale.set(width, length + 0.003, width);
    node.updateMatrix();
    mesh.setMatrixAt(mesh.count, node.matrix);
    mesh.setColorAt(mesh.count++, this.color.setHex(tint));
    this.stats.drawn++;
    bkt.drawn++;
    return true;
  }
  circular(x, y, z, r, width, tint, start = 0, sweep = 2 * Math.PI, count = 30, slope = 0) {
    let prev;
    for (let i = 0; i <= count; i++) {
      const a = start + i * sweep / count;
      const next = [x + r * Math.cos(a), y + slope * Math.cos(a), z + r * Math.sin(a)];
      if (prev) this.line(prev, next, width, tint);
      prev = next;
    }
  }
  _getDecorLayout(instId, domain, gameplaySwords) {
    const cached = this._decorCache.get(instId);
    if (cached && Math.abs(cached.radius - domain.radius) < 0.25) return cached;
    const seed = hashSeed(`${instId}:decor_graveyard_v1`);
    const rand = mulberry32(seed);
    const [cx, cy, cz] = domain.center;
    const ground = cy - 1.5; // domain_shell_contact.ACTOR_POINT_HEIGHT
    const rMax = Math.max(6, Number(domain.radius) || 24);
    const swords = [];
    let attempts = 0;
    while (swords.length < DECOR_SWORD_COUNT && attempts < DECOR_SWORD_COUNT * 4) {
      attempts++;
      const angle = rand() * Math.PI * 2;
      const radialFrac = 0.16 + Math.sqrt(rand()) * 0.78;
      const dist = radialFrac * rMax;
      const sx = cx + Math.cos(angle) * dist;
      const sz = cz + Math.sin(angle) * dist;
      let tooClose = false;
      if (Array.isArray(gameplaySwords)) {
        for (const [, gx, , gz] of gameplaySwords) {
          const dx = sx - gx, dz = sz - gz;
          if (dx * dx + dz * dz < 1.35 * 1.35) {
            tooClose = true;
            break;
          }
        }
      }
      if (tooClose) continue;
      swords.push({
        id: swords.length,
        x: sx,
        y: ground,
        z: sz,
        tiltX: (rand() - 0.5) * 0.42,
        tiltZ: (rand() - 0.5) * 0.42,
        height: 0.92 + rand() * 0.48,
        tintBlade: rand() > 0.35 ? STEEL : IVORY,
        tintGuard: rand() > 0.5 ? AMETHYST : ROSE,
      });
    }
    const entry = { seed, radius: domain.radius, swords };
    this._decorCache.clear();
    this._decorCache.set(instId, entry);
    return entry;
  }
  _drawScorchDecals(instId, dt) {
    for (const [key, sc] of [...this._scorchMarks.entries()]) {
      if (!key.startsWith(`${instId}:`)) {
        this._scorchMarks.delete(key);
        continue;
      }
      if (!sc.activeThisFrame) sc.age += dt;
      sc.activeThisFrame = false;
      if (sc.age >= SCORCH_LINGER_S) {
        this._scorchMarks.delete(key);
        continue;
      }
      const cool = Math.min(1, sc.age / SCORCH_LINGER_S);
      const fade = Math.max(0.05, 1 - cool);
      const [sx, sy, sz] = sc.pos;
      const gy = sy + 0.03;
      // Charred obsidian-ash outer ring + radial fracture spokes
      this.circular(sx, gy, sz, 1.55 * (0.9 + 0.15 * cool), 0.095 * fade, SCORCH_DARK, 0, Math.PI * 2, 10);
      this.circular(sx, gy + 0.01, sz, 0.92, 0.07 * fade, cool < 0.45 ? SCORCH_EMBER : SCORCH_ASH, 0, Math.PI * 2, 8);
      for (let i = 0; i < 6; i++) {
        const a = i * (Math.PI / 3) + 0.25;
        const innerR = 0.22, outerR = 1.48 * (0.85 + 0.15 * fade);
        this.line(
          [sx + Math.cos(a) * innerR, gy + 0.015, sz + Math.sin(a) * innerR],
          [sx + Math.cos(a) * outerR, gy + 0.015, sz + Math.sin(a) * outerR],
          0.05 * fade,
          i % 2 === 0 && cool < 0.55 ? SCORCH_EMBER : SCORCH_DARK,
        );
      }
    }
  }
  _drawJacobsLadder(domain, instId, actors, dt) {
    this._bucket = "jacobs_ladder";
    const t = Number(domain.age) || 0;
    const activeTargetIds = new Set();
    if (!domain.clashing && Array.isArray(domain.contacts)) {
      for (const target of actors) {
        if (!domain.contacts.includes(target.id)) continue;
        activeTargetIds.add(target.id);
        const key = `${instId}:${target.id}`;
        let st = this._ladderStates.get(key);
        if (!st || st.stage === "dissipate") {
          st = { stage: "manifest", age: 0, pos: [...target.pos], targetId: target.id };
        } else {
          st.age += dt;
          st.pos = [...target.pos];
          st.stage = st.age < LADDER_MANIFEST_S ? "manifest" : "pillar";
        }
        this._ladderStates.set(key, st);
      }
    }
    for (const [key, st] of [...this._ladderStates.entries()]) {
      if (!key.startsWith(`${instId}:`)) {
        this._ladderStates.delete(key);
        continue;
      }
      if (!activeTargetIds.has(st.targetId)) {
        if (st.stage !== "dissipate") {
          st.stage = "dissipate";
          st.age = 0;
        } else {
          st.age += dt;
          if (st.age >= LADDER_DISSIPATE_S) {
            this._ladderStates.delete(key);
            continue;
          }
        }
      }
    }
    let primaryStage = "idle";
    const renderedTargets = [];
    for (const st of this._ladderStates.values()) {
      const [tx, ty, tz] = st.pos;
      renderedTargets.push(st.targetId);
      if (st.stage === "pillar") primaryStage = "pillar";
      else if (st.stage === "manifest" && primaryStage !== "pillar") primaryStage = "manifest";
      else if (st.stage === "dissipate" && primaryStage === "idle") primaryStage = "dissipate";

      if (st.stage === "manifest") {
        // Stage 1: High-altitude sigil ring & descending halo rays (no ground pillar yet).
        const p = Math.min(1, st.age / LADDER_MANIFEST_S);
        const crownY = ty + 13.5 - p * 1.2;
        const r = 1.6 + (1 - p) * 1.2;
        this.circular(tx, crownY, tz, r, 0.075, GOLD, t * 1.8, Math.PI * 2, 14);
        for (let i = 0; i < 6; i++) {
          const a = i * Math.PI / 3 + t * 2.2;
          this.line(
            [tx + Math.cos(a) * r, crownY, tz + Math.sin(a) * r],
            [tx + Math.cos(a) * (r * 0.45), crownY - 2.6 * p, tz + Math.sin(a) * (r * 0.45)],
            0.055,
            i % 2 ? IVORY : GOLD,
          );
        }
      } else if (st.stage === "pillar") {
        // Stage 2: Full descending main pillar + sigil crown + helical rays + ground ring + scorch stamp.
        const crownY = ty + 12.6;
        this.circular(tx, crownY, tz, 1.55, 0.085, GOLD, t * 2.0, Math.PI * 2, 16);
        this.line([tx, ty, tz], [tx, crownY, tz], 0.42, IVORY);
        for (let i = 0; i < 6; i++) {
          const d = t * 4.2 + i * (Math.PI / 3);
          const ox = Math.sin(d) * 0.72, oz = Math.cos(d) * 0.72;
          this.line([tx + ox, ty, tz + oz], [tx + ox * 0.85, crownY, tz + oz * 0.85], 0.068, i % 2 ? GOLD : IVORY);
        }
        this.circular(tx, ty + 0.08, tz, 1.35 + 0.12 * Math.sin(t * 7), 0.065, GOLD, -t * 1.5, Math.PI * 2, 14);
        const skey = `${instId}:${st.targetId}`;
        this._scorchMarks.set(skey, { pos: [tx, ty, tz], age: 0, activeThisFrame: true });
      } else if (st.stage === "dissipate") {
        // Stage 3: Pillar thins and disperses upward into golden-ivory wisps.
        const p = Math.min(1, st.age / LADDER_DISSIPATE_S);
        const fade = Math.max(0.01, 1 - p);
        this.circular(tx, ty + 12.6 + p * 1.6, tz, 1.55 + p * 1.4, 0.06 * fade, GOLD, t * 1.2, Math.PI * 2, 10);
        for (let i = 0; i < 5; i++) {
          const a = i * (Math.PI * 2 / 5) + p * 1.4;
          const r = 0.55 + p * 1.2;
          const base = ty + p * 4.5 + (i % 2) * 1.2;
          this.line(
            [tx + Math.cos(a) * r, base, tz + Math.sin(a) * r],
            [tx + Math.cos(a) * (r * 1.15), base + 3.2 * fade, tz + Math.sin(a) * (r * 1.15)],
            0.052 * fade,
            i % 2 ? IVORY : GOLD,
          );
        }
      }
    }
    this._drawScorchDecals(instId, dt);
    return { primaryStage, renderedTargets, scorchActive: this._scorchMarks.size };
  }
  _drawExitSink(camera, dt) {
    if (!this._exitSink) return;
    this._exitSink.age += dt;
    const p = this._exitSink.age / this._exitSink.duration;
    if (p >= 1) {
      this._exitSink = null;
      return;
    }
    this._bucket = "decor_swords";
    const remain = 1 - p;
    const camPos = camera?.position;
    const nearSq = DECOR_NEAR_LOD_M * DECOR_NEAR_LOD_M;
    for (const s of this._exitSink.swords) {
      const sinkY = p * s.height * 1.18;
      const visH = Math.max(0.05, s.height - sinkY);
      const tipX = s.x + s.tiltX * visH;
      const tipY = s.y + visH;
      const tipZ = s.z + s.tiltZ * visH;
      const dx = camPos ? s.x - camPos.x : 0;
      const dz = camPos ? s.z - camPos.z : 0;
      const isNear = camPos ? (dx * dx + dz * dz < nearSq) : false;
      this.line([s.x, s.y, s.z], [tipX, tipY, tipZ], 0.036 * remain, s.tintBlade);
      if (isNear && remain > 0.25) {
        this.line([tipX - 0.13, tipY, tipZ], [tipX + 0.13, tipY, tipZ], 0.038 * remain, s.tintGuard);
      }
    }
  }
  _drawDomainSwordsAndLadder(domain, owner, actors, camera, dt) {
    const t = Number(domain.age) || 0;
    const size = Math.min(1, 0.14 + t * 2.8, Math.max(0, Number(domain.remaining) || 0) * 4);
    const instId = `${domain.owner}:${domain.id}:${Number((domain.opened_at ?? 0).toFixed(4))}`;

    // Priority 2: Jacob's Ladder (only on real triggered sure-hit contacts) + ground scorch decals.
    const { primaryStage, renderedTargets, scorchActive } = this._drawJacobsLadder(domain, instId, actors, dt);

    // Priority 3: Gameplay swords (stable IDs, interactive, copied skills — never perturbed by decor tremor).
    this._bucket = "gameplay_swords";
    let gameplaySwordsDrawn = 0;
    const gpList = Array.isArray(owner?.pair?.swords) ? owner.pair.swords : [];
    for (const [i, sx, sy, sz] of gpList) {
      const before = this.stats.buckets.gameplay_swords.drawn;
      const hi = i === owner.pair.near;
      const u = Math.sin(i * 6.79) * 0.28, v = Math.cos(i * 13.37) * 0.19;
      const at = (f, d = 0) => [sx + f * u + d, sy + f * size, sz + f * v];
      this.line(at(0), at(1.16), hi ? 0.088 : 0.048, hi ? GOLD : IVORY);
      this.line(at(1.16, -0.18), at(1.16, 0.18), 0.052, hi ? GOLD : ROSE);
      this.line(at(1.18), at(1.52), 0.058, hi ? IVORY : DUSK_HILT);
      if (hi) this.circular(sx, sy + 0.045, sz, 0.48 + 0.035 * Math.sin(t * 5), 0.028, GOLD, 0, Math.PI * 2, 14);
      if (this.stats.buckets.gameplay_swords.drawn > before) gameplaySwordsDrawn++;
    }

    // Priority 4 (LOWEST): Fixed-seed decorative sword graveyard with HP/clash stress tremor.
    this._bucket = "decor_swords";
    const layout = this._getDecorLayout(instId, domain, gpList);
    this._lastDecorSnapshot = { instId, swords: layout.swords };
    this._exitSink = null;

    const maxHp = Math.max(1, Number(domain.max_barrier_hp) || 480);
    const hpRatio = Math.max(0, Math.min(1, (Number(domain.barrier_hp) || 0) / maxHp));
    const hpLoss = 1 - hpRatio;
    const clashSuppress = domain.clashing
      ? Math.max(0, Math.min(1, (50 - (Number(domain.clash_percent) ?? 50)) / 50))
      : 0;
    const stress = Math.max(0, Math.min(1, hpLoss * 0.75 + clashSuppress * 0.65));

    const camPos = camera?.position;
    const ordered = layout.swords.map((s) => {
      const dx = camPos ? s.x - camPos.x : s.x - domain.center[0];
      const dz = camPos ? s.z - camPos.z : s.z - domain.center[2];
      return { s, distSq: dx * dx + dz * dz };
    });
    ordered.sort((a, b) => a.distSq - b.distSq);
    const nearSq = DECOR_NEAR_LOD_M * DECOR_NEAR_LOD_M;
    let decorSwordsDrawn = 0;
    for (const { s, distSq } of ordered) {
      const before = this.stats.buckets.decor_swords.drawn;
      const h = s.height * size;
      let tx = s.tiltX, tz = s.tiltZ;
      if (stress > 0.02) {
        const freq = 26 + (s.id % 7) * 5;
        const amp = (0.015 + 0.055 * stress);
        tx += Math.sin(t * freq + s.id * 1.73) * amp;
        tz += Math.cos(t * (freq * 1.13) + s.id * 2.31) * amp;
      }
      const tipX = s.x + tx * h;
      const tipY = s.y + h;
      const tipZ = s.z + tz * h;
      if (distSq < nearSq) {
        // Near LOD: readable 3-part katana (blade + crossguard + hilt).
        this.line([s.x, s.y, s.z], [tipX, tipY, tipZ], 0.038, s.tintBlade);
        this.line([tipX - 0.14, tipY, tipZ], [tipX + 0.14, tipY, tipZ], 0.042, s.tintGuard);
        this.line([tipX, tipY, tipZ], [tipX + tx * 0.3, tipY + 0.28 * size, tipZ + tz * 0.3], 0.044, DUSK_HILT);
      } else {
        // Far LOD: single-stroke silhouette to conserve instance budget.
        this.line([s.x, s.y, s.z], [tipX + tx * 0.25, tipY + 0.24 * size, tipZ + tz * 0.25], 0.042, s.tintBlade);
      }
      if (this.stats.buckets.decor_swords.drawn > before) decorSwordsDrawn++;
    }

    const gpB = this.stats.buckets.gameplay_swords;
    const decB = this.stats.buckets.decor_swords;
    const ldB = this.stats.buckets.jacobs_ladder;
    const swReq = gpB.requested + decB.requested;
    const swDrawn = gpB.drawn + decB.drawn;
    const swDrop = gpB.dropped + decB.dropped;
    this._lastDomainDiag = {
      manifestations: [
        {
          domain_instance_id: instId,
          domain_id: domain.id,
          manifestation_type: "sword_field",
          present: swDrawn > 0,
          visible: swDrawn > 0,
          gameplay_swords_drawn: gameplaySwordsDrawn,
          gameplay_drawn: gpB.drawn,
          gameplay_dropped: gpB.dropped,
          decor_swords_drawn: decorSwordsDrawn,
          decor_drawn: decB.drawn,
          decor_dropped: decB.dropped,
          decor_seed: layout.seed,
          decor_stress: Number(stress.toFixed(3)),
          requested_instances: swReq,
          drawn_instances: swDrawn,
          dropped_instances: swDrop,
          capacity: this.capacity,
          shared_instanced: true,
        },
        {
          domain_instance_id: instId,
          domain_id: domain.id,
          manifestation_type: "jacobs_ladder",
          present: ldB.drawn > 0,
          visible: ldB.drawn > 0,
          active_targets: renderedTargets,
          ladder_stage: ldB.drawn > 0 ? primaryStage : "idle",
          scorch_marks_active: scorchActive,
          requested_instances: ldB.requested,
          drawn_instances: ldB.drawn,
          dropped_instances: ldB.dropped,
          capacity: this.capacity,
          shared_instanced: true,
        },
      ],
    };
  }
  accent(actor, owned) {
    const cue = actor.combat_motion;
    if (!cue || !MOVE.test(cue.skill)) return;
    const { skill: id, p, point, amount } = cue;
    const [x, y, z] = actor.pos, h = actor.body_height || 2, chest = y + h * 0.63;
    const yellow = id === "arcane_impact" || id === "spatial_slash" || id === "adapted_shell_strike";
    const heal = id === "agito_deer_rct", shock = id === "agito_nue_lightning";
    const color = yellow ? GOLD : heal ? JADE : shock || id === "thin_ice" ? BLUE : ROSE;
    if (yellow && actor.body_breaks?.includes("arm_right")) return;
    if (cue.stage === "windup" || heal || id === "rika_link") {
      if (!owned) this.circular(x, y + 0.11, z, h * (0.22 + 0.31 * p), 0.025, color, -p * 3, Math.PI * 1.7, 21);
      if (heal || shock || id === "rika_link") for (let i = 0; i < 8; i++) {
        const a = i * Math.PI / 4 + p * 2;
        const pt = f => [x + Math.sin(a + f) * h * 0.33, y + h * (p * 0.56 + f), z + Math.cos(a + f) * h * 0.33];
        this.line(pt(0), pt(0.23), 0.023, color);
      }
      return;
    }
    const dir = actor.yaw || 0, fade = (1 - p) ** 2;
    const ahead = (a, b, c) => [x + Math.cos(dir) * a + Math.sin(dir) * c, chest + b, z - Math.sin(dir) * a + Math.cos(dir) * c];
    if (id === "pair_beam" && point) {
      const origin = ahead(0.22 * h, 0, 0.4);
      const support = actor.preset === "rika";
      this.line(origin, point, (support ? 0.11 : 0.29) * fade, support ? GOLD : IVORY);
      for (let i = 0; i < 3; i++) {
        const arc = f => {
          const a = i * 2.1 + f * 9 + 5 * p;
          return [
            x + (point[0] - x) * f + 0.24 * Math.cos(a),
            chest + (point[1] - chest) * f + 0.24 * Math.sin(a),
            z + (point[2] - z) * f + 0.21 * Math.cos(a),
          ];
        };
        for (let j = 1; j < 15; j++) this.line(arc(j / 15), arc((j + 1) / 15), 0.055 * fade, ROSE);
      }
    } else if (id === "cursed_speech" && point) {
      for (let k = 1; k <= 3; k++) {
        const f = Math.min(1, p * 1.9 + k * 0.13);
        const circle = a => [
          x + (point[0] - x) * f + Math.cos(dir) * Math.cos(a) * f,
          chest + (point[1] - chest) * f + Math.sin(a) * f,
          z + (point[2] - z) * f - Math.sin(dir) * Math.cos(a) * f,
        ];
        for (let j = 0; j < 22; j++) this.line(circle(j * Math.PI / 11), circle((j + 1) * Math.PI / 11), 0.034 * fade, k === 2 ? ROSE : GOLD);
      }
    } else if (shock) {
      for (let i = 0; i < 2; i++) {
        let last = ahead((i ? 1 : -1) * 0.19 * h, 0.32 * h, 0);
        for (let n = 1; n < 10; n++) {
          const next = ahead((i ? 1 : -1) * (0.14 + 0.12 * Math.sin(n * 7 + p * 7)) * h, 0.27 * h + n * 0.21, 0.4 * n);
          this.line(last, next, 0.055 * fade, n % 2 ? BLUE : IVORY);
          last = next;
        }
      }
    } else if (!owned) {
      const count = id === "rika_claw" ? 3 : 1;
      for (let i = 0; i < count; i++) {
        let prev;
        for (let j = 0; j <= 16; j++) {
          const a = -1.09 + 2.18 * j / 16 + p * 0.59;
          const next = ahead(Math.sin(a) * h * 0.79, 0.17 * Math.sin(a) * h + i * 0.14, Math.cos(a) * h * 0.83);
          if (prev) this.line(prev, next, 0.032 * h * fade * Math.sin(Math.PI * j / 17), color);
          prev = next;
        }
      }
    }
    if (amount > 0 && point) for (let i = 0; i < 12; i++) {
      const a = i * 2.4;
      const hit = r => [point[0] + r * Math.sin(a), point[1] + r * Math.cos(a), point[2] + r * Math.sin(3 * a)];
      this.line(hit(0.15 + p * 0.83), hit(0.39 + p * 1.5), 0.047 * fade, i % 3 ? color : IVORY);
    }
  }
  lane(c) {
    const [x, y, z] = c.origin, [dx, dz] = c.direction;
    const slope = Number(c.slope) || 0;
    const at = (d, s = 0, h = 0) => [x + d * dx - s * dz, y + d * slope + h, z + d * dz + s * dx];
    if (c.age < 0.36) {
      const alpha = 1 - c.age / 0.36;
      for (const s of [-1, 1]) {
        this.line(at(2.1, s * 0.42, -0.22), at(c.reach, s * 0.52), 0.065 * alpha, ROSE);
        this.line(at(0.86, s * 0.46, -0.22), at(38, s * 0.08), 0.026 * alpha, IVORY);
        this.line(at(3, s * 0.5), at(13, s * 2.1, 0.16), 0.044 * alpha, GOLD);
      }
    }
    for (const [u, v, h, age] of c.recent) {
      const t = age / 0.23;
      for (let j = 0; j < 6; j++) {
        const a = j * Math.PI / 3 + 0.5;
        const tip = d => [u - dz * Math.cos(a) * d - dx * 1.36, h + Math.sin(a) * d, v + dx * Math.cos(a) * d - dz * 1.36];
        this.line(tip(t * 1.4), tip(0.88 + t * 1.55), 0.08 * (1 - t), j % 2 ? GOLD : IVORY);
      }
    }
  }
  update(state, viewId, camera = null, dt = 1 / 60) {
    this._resetStats();
    this._lastDomainDiag = null;
    const stepDt = Number.isFinite(dt) && dt > 0 ? Math.min(0.1, dt) : 1 / 60;
    const domain = state?.domains?.find(d => d.id === "authentic_mutual_love");
    if (!domain) {
      if (this._lastDecorSnapshot && !this._exitSink) {
        this._exitSink = { age: 0, duration: DECOR_EXIT_SINK_S, swords: this._lastDecorSnapshot.swords };
        this._lastDecorSnapshot = null;
      }
      this._decorCache.clear();
      this._ladderStates.clear();
      this._scorchMarks.clear();
    }
    const c = state?.course, lane = c?.origin && (c.age < 0.36 || c.recent.length);
    const hasAccent = state?.actors?.some(a => MOVE.test(a.combat_motion?.skill));
    if (!lane && !domain && !hasAccent && !this._exitSink) {
      if (this.mesh) {
        this.mesh.count = 0;
        this.mesh.visible = false;
      }
      return;
    }
    if (!this.mesh) this.init();
    this.mesh.count = 0;

    // Priority 1: Combat accents & lanes.
    this._bucket = "combat";
    if (lane) this.lane(c);
    for (const actor of state.actors || []) this.accent(actor, actor.id === viewId);

    // Priority 2..4: Jacob's Ladder + Scorch -> Gameplay Swords -> Decorative Sword Graveyard (or exit sink).
    const owner = domain && (state.actors || []).find(a => a.id === domain.owner);
    if (domain && owner?.pair) {
      this._drawDomainSwordsAndLadder(domain, owner, state.actors || [], camera, stepDt);
    } else if (this._exitSink) {
      this._drawExitSink(camera, stepDt);
    }

    this._bucket = "other";
    this.mesh.visible = !!this.mesh.count;
    this.mesh.instanceMatrix.needsUpdate = true;
    if (this.mesh.instanceColor) this.mesh.instanceColor.needsUpdate = true;
  }
}
