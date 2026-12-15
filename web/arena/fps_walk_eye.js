// Play back only a short, confirmed section of the swept horizontal path. The
// server publishes ~60 Hz while the display may request 144 or 240 Hz.
// Neither extrapolation nor a camera spring is safe at a wall or a ledge.
const DELAY_MS = 20;
const GAP_MS = 55;
const MAX_OFFSET = .16;

export class FpsWalkEye {
  constructor() {
    this.samples = [];
    this.interrupted = false;
    this.clear();
  }

  clear() {
    this.samples.length = 0;
    this.cursor = -Infinity;
  }

  // A cast or traversal may be queued between paints, followed by several
  // new snapshots. Keep the next actual paint at the authoritative eye.
  interrupt() {
    this.clear();
    this.interrupted = true;
  }

  // Called on committed snapshots, not on render: multiple packets can
  // arrive between frames. Never retain state across discontinuous movement.
  push(snapshot, playerId, now) {
    const actor = snapshot.actors.find(a => a.id === playerId);
    const time = Math.round(snapshot.server_time * 1000);
    const parkour = ["jump", "wall_run", "wall_jump", "slide"].includes(actor?.locomotion_mode);
    const eligible = parkour ? ["run", "jump", "idle"].includes(actor.pose)
      : actor?.pose === "run" && !actor.vertical_speed && ["normal", "sprint"].includes(actor.locomotion_mode);
    if (!actor?.player_controlled || !eligible
        || actor.slash_charge || actor.skill_windup || actor.skill_release || actor.blue_control
        || snapshot.director?.actor_actions?.[playerId]?.dashing
        || !Number.isFinite(time)) return this.clear();

    const last = this.samples.at(-1);
    const [x, y, z] = actor.pos;
    if (last) {
      const dt = time - last.time;
      if (last.id !== playerId || last.scene !== snapshot.scene_id || snapshot.tick <= last.tick
          || parkour !== last.parkour
          || (parkour ? Math.abs(y-last.y) + Math.abs(actor.eye_height-last.eyeHeight) > .32
                      : y !== last.y || actor.eye_height !== last.eyeHeight)
          || dt <= 0 || dt > GAP_MS || now - last.arrival > GAP_MS
          || Math.hypot(x-last.x, z-last.z) > Math.min(.48, (parkour ? .020 : .016) * dt + .04)) this.clear();
    }
    // Estimate the server-to-local clock offset from earliest delivery.
    // Let it drift slowly; do not replay jitter in packet arrival times.
    this.offset = this.samples.length ? Math.min(this.offset + .1, now - time) : now - time;
    this.samples.push({ id:playerId, scene:snapshot.scene_id, tick:snapshot.tick,
      x, y, z, parkour, eyeHeight:actor.eye_height, time, arrival:now });
    if (this.samples.length > 4) this.samples.shift();
  }

  // Start every frame at the actual eye. Never touch orientation, height,
  // actor state or command data. No interpolation while aiming a cast.
  present(camera, actor, now) {
    const latest = this.samples.at(-1);
    if (this.interrupted) {
      this.interrupted = false;
      return this.clear();
    }
    if (!latest || latest.id !== actor.id) return;
    if (this.samples.length < 2 || now - latest.arrival >= DELAY_MS) {
      this.cursor = latest.time;
      return;
    }
    this.cursor = Math.min(latest.time, Math.max(this.cursor, now - this.offset - DELAY_MS));
    let i = this.samples.length - 1;
    while (i > 1 && this.samples[i-1].time > this.cursor) --i;
    const a = this.samples[i-1], b = this.samples[i];
    const fraction = Math.max(0, (this.cursor - a.time) / (b.time - a.time));
    const dx = a.x + (b.x-a.x)*fraction - latest.x;
    const dz = a.z + (b.z-a.z)*fraction - latest.z;
    const distance = Math.hypot(dx, dz);
    if (!distance) return;

    // Keep even the near-plane corners inside the current body cylinder.
    // Use a conservative radius for legacy scenes without body_radius.
    const slope = Math.tan(camera.fov * Math.PI / 360);
    const corner = camera.near * Math.hypot(1, slope, slope * camera.aspect);
    const clearance = Math.min(MAX_OFFSET, (actor.body_radius ?? .34) - corner - .01);
    if (!(clearance > 0)) return;
    // Ease the clearance cap over the same playback window. A constant
    // cap would freeze the first few paints after each fast sprint packet.
    const remaining = Math.min(1, (latest.time - this.cursor) / DELAY_MS);
    const weight = Math.min(1, clearance * remaining / distance);
    camera.position.x += dx * weight;
    camera.position.z += dz * weight;
  }
}
