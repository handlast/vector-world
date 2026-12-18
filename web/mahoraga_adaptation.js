// A read-only projection of server-owned adaptation. Tags such as WHEEL 2/4
// from older servers cannot tell the browser which hit family changed.
export const MAHORAGA_STAGE_MAX = 4;
const TURN = Math.PI / 4;
const TURN_SECONDS = 0.30;
const SAFE_FAMILY_ID = /^[a-z][a-z0-9_-]{0,39}$/;
const FAMILY_LABELS = new Map(Object.entries({
  slash: ["飞行斩击", "#ffd395"],
  adaptive_cut: ["自适斩击", "#ffc4a0"],
  cutting: ["斩击", "#ffd395"],
  gravity: ["引力", "#9acdff"],
  force: ["斥力", "#ffaaa9"],
  fire: ["火焰", "#ffc087"],
  void: ["虚空", "#d9b8ff"],
  domain_void: ["无量空处", "#97dcff"],
  spatial_subdivision: ["无下限", "#a4ecec"],
  world_slash: ["世界斩", "#f0d2f8"],
  impact: ["冲击", "#ffd79c"],
  lightning: ["雷击", "#d1e1ff"],
  spatial: ["空间", "#a4ecec"],
  thermal: ["热能", "#ffc087"],
}));

export function readMahoragaAdaptation(actor) {
  const data = actor?.adaptation;
  if (actor?.preset !== "mahoraga" || typeof actor.id !== "string" || !actor.id || !data
    || !Number.isSafeInteger(data.turn_seq) || data.turn_seq < 0 || !Array.isArray(data.families)) return null;
  const families = [];
  const seen = new Set();
  for (const family of data.families) {
    if (typeof family?.id !== "string" || !SAFE_FAMILY_ID.test(family.id) || seen.has(family.id)
      || !Number.isInteger(family.stacks) || family.stacks < 0 || family.stacks > MAHORAGA_STAGE_MAX) continue;
    const { id, stacks } = family;
    const [label, color] = FAMILY_LABELS.get(id) ?? [id.replace(/[_-]/g, " "), "#ffd395"];
    families.push({ id, label, color, stacks, immune: family.immune === true });
    seen.add(id);
  }
  const lastFamily = seen.has(data.last_family) ? data.last_family : null;
  return {
    actorId: actor.id, turnSeq: data.turn_seq, families, lastFamily,
    repairing: data.repairing === true,
    focus: families.find(({ id }) => id === lastFamily) ?? null,
  };
}

export class AdaptationWheelMotion {
  constructor(reducedMotion = false) {
    this.reducedMotion = reducedMotion;
    this.reset();
  }

  reset() {
    this.actorId = null;
    this.turnSeq = 0;
    this.rotation = 0;
    this.from = 0;
    this.target = 0;
    this.pulse = 0;
    this.turning = false;
    this.elapsed = TURN_SECONDS;
  }

  sync(summary) {
    if (!summary) {
      if (this.actorId !== null) this.reset();
      return;
    }
    const { actorId, turnSeq } = summary;
    if (this.actorId !== actorId || turnSeq < this.turnSeq) {
      // A reload/reconnect can arrive with accumulated adaptations; don't
      // replay or guess an event from that first authoritative snapshot.
      this.reset();
      this.actorId = actorId;
      this.turnSeq = turnSeq;
      this.rotation = this.from = this.target = (turnSeq % 8) * TURN;
      return;
    }
    const delta = turnSeq - this.turnSeq;
    if (!delta) return;
    this.turnSeq = turnSeq;
    this.from = this.rotation;
    this.target += delta * TURN;
    if (delta > 3 || this.target - this.from > 3 * TURN) {
      // Many stages can be coalesced after connection latency. Show one cue
      // to the correct final wheel position, never a decorative fast spin.
      this.target = (turnSeq % 8) * TURN;
      this.from = this.target - TURN;
    }
    this.elapsed = 0;
    this.turning = !this.reducedMotion;
    if (this.reducedMotion) this.rotation = this.target;
  }

  step(dt) {
    if (this.elapsed >= TURN_SECONDS) return;
    this.elapsed = Math.min(TURN_SECONDS, this.elapsed + Math.max(0, Math.min(0.06, dt)));
    const t = this.elapsed / TURN_SECONDS;
    const e = 1 - Math.pow(1 - t, 2.4);
    this.rotation = this.reducedMotion ? this.target : this.from + (this.target - this.from) * e;
    this.pulse = t >= 1 ? 0 : Math.sin(Math.PI * t);
    this.turning = !this.reducedMotion && t < 1;
  }

  get diagnostics() {
    return { turnSeq: this.turnSeq, rotation: this.rotation, turning: this.turning, pulse: this.pulse };
  }
}
