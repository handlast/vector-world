// Play back only a short, confirmed section of the swept ground path. The
// server publishes ~60 Hz while the display may request 144 or 240 Hz.
// Neither extrapolation nor a camera spring is safe at a wall or a ledge.
const DELAY_MS = 20;
const GAP_MS = 55;
const MAX_OFFSET = .21;

// A walking delay translates the whole view. Check the actual *horizontal*
// near-plane footprint along that translation; treating every corner as a
// sphere in the worst possible direction artificially reset the camera
// between packets, especially when walking forward.
function directionalClearance(camera, radius, dx, dz) {
  radius -= .01;
  if (!(radius > 0)) return 0;
  const {x,y,z,w} = camera.quaternion;
  const h = camera.near * Math.tan(camera.fov * Math.PI / 360), wd = h * camera.aspect;
  const xx=1-2*(y*y+z*z), xy=2*(x*y-z*w), xz=2*(x*z+y*w);
  const zx=2*(x*z-y*w), zy=2*(y*z+x*w), zz=1-2*(x*x+y*y);
  let limit=Math.min(MAX_OFFSET,radius);
  for(let i=0;i<4;i++) {
    const u=i&1?wd:-wd, v=i&2?h:-h;
    const cx=xx*u+xy*v-xz*camera.near, cz=zx*u+zy*v-zz*camera.near;
    const rest=radius*radius-cx*cx-cz*cz;
    if (!(rest > 0)) return 0;
    const dot=cx*dx+cz*dz;
    limit=Math.min(limit,Math.sqrt(dot*dot+rest)-dot);
  }
  return limit;
}

export class FpsWalkEye {
  constructor() {
    this.samples = [];
    this.interrupted = false;
    this.clear();
  }

  clear() {
    this.samples.length = 0;
    this.cursor = -Infinity;
    this.paintX = this.paintZ = NaN;
  }

  // A cast or traversal may be queued between paints, followed by several
  // new snapshots. Keep the next actual paint at the authoritative eye.
  interrupt() {
    this.clear();
    this.interrupted = true;
  }

  // Called on committed snapshots, not on render: multiple packets can
  // arrive between frames. Never retain state across discontinuous movement.
  push(snapshot, actorId, now, { observing = false } = {}) {
    const actor = snapshot.actors.find(a => a.id === actorId);
    const motion = snapshot.director?.actor_actions?.[actorId];
    const time = Math.round(snapshot.server_time * 1000);
    if (!actor || (!observing && !actor.player_controlled) || snapshot.skill_ab
        || !["run", "walk", "idle"].includes(actor.pose) || actor.vertical_speed
        || actor.void_controlled || actor.void_control?.active
        || !["normal", "sprint"].includes(actor.locomotion_mode)
        || actor.slash_charge || actor.skill_windup || actor.skill_release || actor.blue_control
        || motion?.dashing || motion?.airborne
        || /^(?:hit|stun|cast|combo|dash)/.test(motion?.action)
        || !Number.isFinite(time)) return this.clear();

    const last = this.samples.at(-1);
    const [x, y, z] = actor.pos;
    const sprint = !observing && actor.locomotion_mode === "sprint";
    let fastSprint = false;
    if (last) {
      const dt = time - last.time;
      const step = Math.hypot(x-last.x, z-last.z);
      // A 30 Hz runner can legitimately advance 55 cm between snapshots.
      // Only two confirmed player sprint samples qualify, never a dash.
      fastSprint = sprint && last.sprint && step > .0145 * dt;
      const limit = fastSprint ? Math.min(.60, .0165 * dt + .04) : Math.min(.48, .016 * dt + .04);
      if (last.id !== actorId || last.scene !== snapshot.scene_id || snapshot.tick <= last.tick
          || y !== last.y || actor.eye_height !== last.eyeHeight
          || dt <= 0 || dt > GAP_MS || now - last.arrival > GAP_MS
          || step > limit) this.clear();
    }
    // Estimate the server-to-local clock offset from earliest delivery.
    // Let it drift slowly; do not replay jitter in packet arrival times.
    this.offset = this.samples.length ? Math.min(this.offset + .1, now - time) : now - time;
    this.samples.push({ id:actorId, scene:snapshot.scene_id, tick:snapshot.tick,
      x, y, z, sprint, fastSprint, eyeHeight:actor.eye_height, time, arrival:now });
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
    const previousX = this.paintX, previousZ = this.paintZ;
    this.paintX = camera.position.x;
    this.paintZ = camera.position.z;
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

    // Never leave the current capsule, even if the requested FOV is so
    // wide that its unshifted near plane already exceeds the body radius.
    const clearance = directionalClearance(camera, actor.body_radius ?? .34, dx/distance, dz/distance);
    if (!(clearance > 0)) return;
    let remaining = Math.min(1, (latest.time - this.cursor) / DELAY_MS);
    if (latest.fastSprint && remaining > 0) {
      // A fast step exceeds the eye's 21 cm budget. Start with all available
      // clearance on first paint (not packet arrival), then consume it in
      // two phases: catch up promptly and taper into the confirmed endpoint.
      // Neither the original expiry nor the swept path changes.
      latest.firstRemaining ??= remaining;
      const phase = remaining / latest.firstRemaining;
      remaining = Math.max(phase * .5, 1.5 * phase - .5);
    }
    let weight = Math.min(1, clearance * remaining / distance);
    // Capping the delay can put the painted eye ahead of the time cursor.
    // A new packet must not restart its delay behind that painted point.
    // Advance toward the current authority, not a remembered input direction:
    // a genuine turn/recoil can still reverse at once.
    if (Number.isFinite(previousX)) {
      const ax = latest.x-previousX, az = latest.z-previousZ;
      const length2 = ax*ax+az*az, retreat = -(dx*ax+dz*az);
      if (!length2) weight = 0;
      else if (retreat > 0) weight = Math.min(weight,length2/retreat);
    }
    camera.position.x += dx * weight;
    camera.position.z += dz * weight;
    this.paintX = camera.position.x;
    this.paintZ = camera.position.z;
  }
}
