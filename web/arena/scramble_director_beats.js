// A short, grounded dolly on a *confirmed* change to the street. Never read
// AI intents or speculative windups. Stream sequences are unrelated; both
// histories persist across many snapshots and are already populated on entry.
const point3 = p => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
function ramp(value) {
  const x = clamp(value, 0, 1);
  return x * x * (3 - 2 * x);
}

export class ScrambleDirectorBeats {
  constructor() {
    this.projectileSeq = this.domainSeq = 0;
    this.hinges = new Set();
    this.age = Infinity;
    this.kind = null;
  }

  offer(kind, point, focus, skip) {
    if (skip || !point3(point)) return;
    // Ignore remote destruction. One tilt can launch many chunks, and a
    // single pressure shot can cross several walls during the same take.
    const distance = Math.hypot(point[0] - focus[0], point[1] - focus[1], point[2] - focus[2]);
    if (distance > 24 || (this.age < 1.15 && !(this.kind === "breach" && kind !== "breach"))) return;
    this.kind = kind;
    this.age = 0;
    this.point = point;
  }

  step(state, focus, dt, fresh, reducedMotion) {
    this.age += dt;
    const skip = fresh || reducedMotion;
    const shots = state?.projectile_events;
    if (shots?.at(-1)?.seq > this.projectileSeq) {
      for (const e of shots) {
        if (!(e.seq > this.projectileSeq)) continue;
        this.projectileSeq = e.seq;
        if (e.kind === "red_pierce" && e.target_kind === "terrain")
          this.offer("breach", e.point, focus, skip);
        if (e.kind === "purple_burst" && e.radius > 0)
          this.offer("burst", e.point, focus, skip);
      }
    }
    const domains = state?.domain_events;
    if (domains?.at(-1)?.seq > this.domainSeq) {
      for (const e of domains) {
        if (!(e.seq > this.domainSeq)) continue;
        this.domainSeq = e.seq;
        if (e.kind === "furnace_release" && e.terrain_radius > 0)
          this.offer("furnace", e.point, focus, skip);
      }
    }
    for (const block of state?.rigid_blocks ?? []) {
      if (!point3(block.tilt_pivot) || block.settled || !point3(block.pos) || !point3(block.size)) continue;
      const key = block.tilt_pivot.join(":");
      if (this.hinges.has(key)) continue;
      this.hinges.add(key);
      // The pivot can be at the far back of a deep building. Frame the near
      // edge of the falling section, not its distant centroid or roof.
      const edge = block.pos.map((c, i) => clamp(focus[i], c - block.size[i]/2, c + block.size[i]/2));
      this.offer("tilt", edge, focus, skip);
    }
    if (skip || this.age >= 1.35) {
      this.kind = null;
      this.age = Infinity;
      return 0;
    }
    const amount = ramp(this.age / .25) * ramp((1.35 - this.age) / .7);
    // Keep subjects dominant. A slightly lifted camera and a little lead
    // room show the new opening/cover without flying to an explosion centre.
    for (let i = 0; i < 3; i++) {
      const cap = i === 1 ? .45 : 1.4;
      focus[i] += amount * clamp((this.point[i] - focus[i]) * .18, -cap, cap);
    }
    return amount * (this.kind === "breach" ? .29 : .42);
  }
}
