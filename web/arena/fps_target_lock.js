// Client-side aim assist. The server still owns attack range, movement and damage.
const ACQUIRE_RANGE_METERS = 36;
const RETAIN_RANGE_METERS = 52;
const ACQUIRE_COSINE = Math.cos(25 * Math.PI / 180);
const MAX_PITCH = 1.25;
// A contact or dash can move a target to the opposite side of the eye in
// one packet. Limit the angular velocity of auto-track, not manual aim.
const MAX_TURN_RATE = 8;

function aimTo(player, target) {
  if (!player?.pos || player.id === target?.id || !target?.pos
      || !player.faction || !target.faction || player.faction === target.faction
      || !(player.hp > 0 && target.hp > 0)) return null;
  const unit = Number.isFinite(player.body_height) ? 1 : 3;
  const x = target.pos[0] - player.pos[0];
  const y = target.pos[1] + (target.eye_height ?? 1.64 * unit) * .82
      - player.pos[1] - (player.eye_height ?? 1.64 * unit);
  const z = target.pos[2] - player.pos[2];
  const distance = Math.hypot(x, y, z);
  if (!Number.isFinite(distance) || distance < 1e-3) return null;
  return { x, y, z, distance, unit,
    yaw: Math.hypot(x, z) > 1e-3 ? Math.atan2(-x, -z) : null,
    pitch: Math.max(-MAX_PITCH, Math.min(MAX_PITCH, Math.atan2(y, Math.hypot(x, z)))) };
}

export function selectFpsLockTarget(player, actors, yaw, pitch) {
  const forward = [-Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch)];
  let best = null;
  let bestScore = -Infinity;
  for (const actor of actors) {
    const aim = aimTo(player, actor);
    if (!aim || aim.distance > ACQUIRE_RANGE_METERS * aim.unit) continue;
    const dot = (aim.x * forward[0] + aim.y * forward[1] + aim.z * forward[2]) / aim.distance;
    if (dot < ACQUIRE_COSINE) continue;
    const score = dot - .06 * aim.distance / (ACQUIRE_RANGE_METERS * aim.unit);
    if (score > bestScore || (score === bestScore && actor.id < best?.id)) {
      best = actor;
      bestScore = score;
    }
  }
  return best;
}

export function trackFpsLockTarget(player, target, yaw, pitch, dt) {
  const aim = aimTo(player, target);
  if (!aim || aim.distance > RETAIN_RANGE_METERS * aim.unit) return null;
  const delta = (aim.yaw ?? yaw) - yaw;
  const step = Math.max(0, Math.min(dt, .05));
  const blend = 1 - Math.exp(-15 * step);
  const limit = MAX_TURN_RATE * step;
  const turn = angle => Math.max(-limit, Math.min(limit, blend * angle));
  return {
    yaw: yaw + turn(Math.atan2(Math.sin(delta), Math.cos(delta))),
    pitch: pitch + turn(aim.pitch - pitch),
  };
}
