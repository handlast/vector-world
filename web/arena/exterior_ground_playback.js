import { exteriorGroundMode } from "./exterior_motion_authority.js";

// Presentation only. At high refresh rates the previous spring let a body
// trail its hitbox by several frames, while arms jumped once per packet.
// Sample a short confirmed section instead. Never extrapolate past the last
// known point, smooth across a teleport or ease a hit back onto its victim.
const WINDOW_MS = 18;

export class ExteriorGroundPlayback {
  samples = [];
  cursor = -Infinity;

  clear() {
    this.samples.length = 0;
    this.cursor = -Infinity;
  }

  push(actor, snapshot, arrived) {
    const time = Math.round(snapshot.server_time * 1000);
    const motion = snapshot.director?.actor_actions?.[actor.id];
    if (!Number.isFinite(time) || actor.vertical_speed
        || exteriorGroundMode(actor,motion?.action,{
          skillAB:snapshot.skill_ab,dashing:motion?.dashing,airborne:motion?.airborne,basic:motion?.motion,
        }) === "locked") return this.clear();
    const [x,y,z] = actor.pos;
    const last = this.samples.at(-1);
    if (last) {
      const gap = time-last.time;
      if (actor.id !== last.id || snapshot.scene_id !== last.scene || snapshot.tick <= last.tick
          || y !== last.y || gap <= 0 || gap > 55 || arrived-last.arrived > 55
          || Math.hypot(x-last.x,z-last.z) > Math.min(.65,.021*gap+.04)) this.clear();
    }
    this.offset = this.samples.length ? Math.min(this.offset+.1, arrived-time) : arrived-time;
    this.samples.push({x,y,z,time,arrived,id:actor.id,scene:snapshot.scene_id,tick:snapshot.tick});
    if (this.samples.length > 5) this.samples.shift();
  }

  present(out, actor, now) {
    out.fromArray(actor.pos);
    const last = this.samples.at(-1);
    if (!last || actor.id !== last.id || !Number.isFinite(now)) return;
    if (this.samples.length < 2 || now-last.arrived >= WINDOW_MS) {
      this.cursor = last.time;
      return;
    }
    this.cursor = Math.min(last.time,Math.max(this.cursor,now-this.offset-WINDOW_MS));
    let i = this.samples.length-1;
    while (i>1 && this.samples[i-1].time>this.cursor) --i;
    const a = this.samples[i-1], b = this.samples[i];
    const t = Math.max(0,(this.cursor-a.time)/(b.time-a.time));
    const dx = a.x+(b.x-a.x)*t-last.x, dz = a.z+(b.z-a.z)*t-last.z;
    const distance = Math.hypot(dx,dz);
    // Remain within the real body radius even on fast turns or a late packet.
    const cap = Math.min(.24, .75*(actor.body_radius ?? .34));
    if (distance>0) {
      const w = Math.min(1, cap*Math.min(1,(last.time-this.cursor)/WINDOW_MS)/distance);
      out.x += dx*w;
      out.z += dz*w;
    }
  }
}
