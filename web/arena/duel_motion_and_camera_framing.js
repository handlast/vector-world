import { streetObstructions } from "./scramble_director_sight.js";
import { ScrambleDirectorBeats } from "./scramble_director_beats.js";

// Presentation only. These two actors still move, decide and resolve entirely
// in Python; no client prediction of a read, hit or defense is made here.
const GOJO = "gojo_satoru";
const SUKUNA = "ryomen_sukuna";
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const mix = (a, b, t) => a + (b - a) * t;
const wrap = (angle) => Math.atan2(Math.sin(angle), Math.cos(angle));
const validPos = (pos) => Array.isArray(pos) && pos.length >= 3 && pos.slice(0, 3).every(Number.isFinite);

// Keep camera focus and the actual procedural model on the same display-space
// floor convention. Actor wire Y is not a chest or camera-height position.
export const duelRigGround = (actor) => actor.pos[1];

export function autonomousDuel(state) {
  if (state?.skill_ab || state?.winner || state?.actors?.length !== 2) return null;
  const gojo = state.actors.find((actor) => actor.preset === GOJO);
  const sukuna = state.actors.find((actor) => actor.preset === SUKUNA);
  if (!gojo || !sukuna || gojo.player_controlled || sukuna.player_controlled
      || !validPos(gojo.pos) || !validPos(sukuna.pos)
      || (gojo.target && gojo.target !== sukuna.id) || (sukuna.target && sukuna.target !== gojo.id)) return null;
  return [gojo, sukuna];
}

const MELEE = {
  arcane_impact: "strike",
  black_flash: "strike",
  domain_amplification: "strike",
  spatial_slash: "cleave",
  cleave: "cleave",
  dismantle: "project",
};

const KNOWN_CASTS = {
  hollow_purple: "cast_purple",
  unlimited_purple: "cast_purple",
  reversal_red: "cast_red",
  fuga_fire_arrow: "cast_fuga_bow",
  world_cutting_slash: "cast_world_slash",
  unlimited_void: "cast_void_seal",
  malevolent_shrine: "cast_shrine_seal",
  lapse_blue: "cast_blue",
};
const knownIntent = new Set(["probe", "read", "evade", "guard", "commit", "punish", "recovery"]);
const translatedLegacy = {
  evade_lateral: "evade",
  parry_guard: "guard",
  clash_counter: "guard",
  recovery_open: "recovery",
  brace_break: "recovery",
};

// Initialize new actions from the existing per-actor announced wind-up, never
// from the other fighter's director chant or a changed health number.
export class DuelMotionMemory {
  reset() {
    this.key = "";
    this.total = 0;
    this.intent = "";
    this.age = 0;
    this.footTravel = 0;
    this.lastX = undefined;
    this.leanSide = 1;
  }

  constructor() {
    this.reset();
  }

  motion(actor, actionInfo, dt) {
    const [x, , z] = actor.pos;
    let movingLateral = false;
    if (this.lastX !== undefined) {
      const xz = Math.hypot(x - this.lastX, z - this.lastZ);
      this.footTravel += Math.min(0.75, xz);
      if (xz > 0.025) {
        const yaw = actor.yaw || 0;
        const side = ((x - this.lastX) * Math.cos(yaw) - (z - this.lastZ) * Math.sin(yaw)) / xz;
        if (Math.abs(side) > 0.26) {
          this.leanSide = Math.sign(side);
          movingLateral = true;
        }
      }
    }
    this.lastX = x;
    this.lastZ = z;
    const supplied = actor.duel_intent;
    const kind = knownIntent.has(supplied?.kind) ? supplied.kind : translatedLegacy[actor.tactical_state] || "";
    const stateKey = kind ? `${supplied?.id ?? ""}:${kind}:${supplied?.released === true}` : "";
    if (stateKey !== this.intent) {
      this.intent = stateKey;
      this.age = 0;
    } else {
      this.age += dt;
    }
    const localProgress = clamp(this.age / 0.44, 0, 1);
    const stage = Number.isFinite(supplied?.progress) ? clamp(supplied.progress, 0, 1) : localProgress;
    if (kind === "evade" && Array.isArray(supplied?.direction) && supplied.direction.length >= 2) {
      const yaw = actor.yaw || 0;
      const side = supplied.direction[0] * Math.cos(yaw) - supplied.direction[1] * Math.sin(yaw);
      if (Math.abs(side) > .025) this.leanSide = Math.sign(side);
    }
    const windup = actor.skill_windup;
    const isDirectorMove = Boolean(actionInfo?.action && actionInfo.action !== "idle");
    if (actor.pose === "hit" || actor.pose === "stun") {
      this.key = "";
      return actionInfo?.action?.startsWith(actor.pose) ? actionInfo : { action: actor.pose, progress: 0.35 };
    }
    if (isDirectorMove && /^(?:hit|stun|launch|slam|cast_)/.test(actionInfo.action)) {
      this.key = "";
      return actionInfo;
    }
    if (windup?.id && Number.isFinite(windup.remaining) && windup.remaining > 0) {
      if (this.key !== windup.id) {
        this.key = windup.id;
        this.total = windup.remaining;
      }
      const progress = clamp(1 - windup.remaining / this.total, 0, 1);
      const existingPose = KNOWN_CASTS[windup.skill];
      return {
        action: existingPose || "duel_prepare",
        form: MELEE[windup.skill] ?? "technique",
        skill: windup.skill,
        progress,
        intent: kind,
      };
    }
    this.key = "";
    if (kind === "read" && actor.pose === "dash" && movingLateral) {
      return { action: "duel_evade", progress: 0.18, side: this.leanSide, intent: kind };
    }
    if (kind === "evade" || kind === "guard" || kind === "recovery" || kind === "read") {
      return { action: "duel_" + kind, progress: stage, side: this.leanSide, intent: kind };
    }
    // A finish must be a positive commit from the server. A pending windup
    // merely disappearing might be interrupted, out of reach, or canceled.
    if ((kind === "commit" || kind === "punish") && supplied?.released === true) {
      const cast = actor.preset===GOJO && ["lapse_blue","reversal_red","hollow_purple","unlimited_purple","unlimited_void"].includes(supplied.skill)
        ? KNOWN_CASTS[supplied.skill] : null;
      if (cast) return { action: cast+"_release", skill:supplied.skill, progress:localProgress, intent:kind };
      return { action: "duel_recover_strike", form: MELEE[supplied.skill] ?? "technique", progress: localProgress, intent: kind };
    }
    if (isDirectorMove) return actionInfo;
    if (actor.pose === "run" || actor.pose === "dash") {
      return { action: "duel_stride", progress: this.footTravel * 2.3, intent: kind };
    }
    return { action: actor.pose ?? "idle", intent: kind };
  }
}

function sightBlocked(from, to, buildings) {
  for (const building of buildings) {
    if (!validPos(building.pos) || !validPos(building.size) || building.integrity === 0) continue;
    const halfX = building.size[0] * 0.5 + 0.68;
    const halfZ = building.size[2] * 0.5 + 0.68;
    const min = [building.pos[0] - halfX, building.pos[1] + 0.20, building.pos[2] - halfZ];
    const max = [building.pos[0] + halfX, building.pos[1] + building.size[1] + 0.8, building.pos[2] + halfZ];
    let low = 0;
    let high = .99;
    // A fighter inside a building's proxy may be in an actual entrance, hole
    // or rooftop; don't make such a box occlude that fighter from all angles.
    if (to.every((value, i) => value > min[i] && value < max[i])) continue;
    for (let i = 0; i < 3; i++) {
      const delta = to[i] - from[i];
      if (Math.abs(delta) < 1e-6) {
        if (from[i] < min[i] || from[i] > max[i]) { high = -1; break; }
        continue;
      }
      const a = (min[i] - from[i]) / delta;
      const b = (max[i] - from[i]) / delta;
      low = Math.max(low, Math.min(a, b));
      high = Math.min(high, Math.max(a, b));
      if (low > high) break;
    }
    if (low <= high) return true;
  }
  return false;
}

export const isShibuyaStreet = id => id === "shibuya_scramble" || id === "shibuya_ward_2025";
export const DUEL_FOV_WIDE = 52;
export const DUEL_FOV_PORTRAIT = 63;

// Animation keeps its strict two-person predicate. A summon, a retarget or a
// wire-order change must not switch the camera to a different director.
export function cinematicSubjects(state) {
  const actors = state?.actors;
  if (state?.winner || state?.skill_ab || !actors || actors.length < 2 ||
      actors.some(a => a.player_controlled || !validPos(a.pos))) return null;
  if (!actors.every(a => Number.isFinite(a.body_height) && a.body_height > 0)) return autonomousDuel(state);
  const ordered = actors.slice().sort((a, b) => {
    const rank = actor => actor.preset === GOJO ? 0 : actor.preset === SUKUNA ? 1 : 2;
    return rank(a) - rank(b) || String(a.id).localeCompare(String(b.id));
  });
  return ordered;
}

// Choose and retain an unobtrusive side of the fight. A fighter can cross past
// the other without reversing screen direction on the next simulation packet.
export class DuelShotPlanner {
  constructor() {
    this.reset();
  }

  reset() {
    this.round = "";
    this.bearing = null;
    this.distance = 0;
    this.lastClearSide = 0;
    this.lastFrame = null;
    this.widen = 0;
    this.anchorId = null;
    this.single = false;
    this.splitAge = 0;
    this.streetBeat = null;
    this.avoidHold = this.lift = 0;
  }

  plan(pair, buildings, { dt, aspect, eye, sceneId, safe = { top: .1, bottom: .9 },
      domain = false, impact = false, reducedMotion = false, streetSight = null, state }) {
    const [a, b] = pair;
    const round = `${sceneId}:${a.id}:${b.id}`;
    const fresh = round !== this.round;
    if (fresh) this.reset();
    this.round = round;
    const metric = a.body_height > 0 && b.body_height > 0;
    const street = metric && isShibuyaStreet(sceneId);
    const ward = street && sceneId === "shibuya_ward_2025";
    const sight = street && streetSight;
    let routeWiden = 0;
    const floorA = duelRigGround(a), floorB = duelRigGround(b);
    const stature = Math.max(a.scale || 1, b.scale || 1);
    const dx = b.pos[0] - a.pos[0], dz = b.pos[2] - a.pos[2];
    const sep = Math.hypot(dx, dz);
    const focus = [(a.pos[0] + b.pos[0]) * .5, (floorA + floorB) * .5 + 2.15 * stature, (a.pos[2] + b.pos[2]) * .5];
    let subjects = [a, b];
    if (metric) {
      // Beyond readable range stay with one exchange. Hysteresis avoids
      // oscillation at the threshold, as does keeping the same lead actor.
      const unit = Math.max(a.body_height, b.body_height);
      // A 20m escape from close range still fits the shared street shot.
      // Across districts keep the existing single-lead hysteresis.
      const reach = unit * (street ? clamp(aspect * 12, 16, 22) : clamp(aspect * 6.8, 4.5, 14));
      const separation = Math.hypot(sep, floorB - floorA);
      // A brief excursion (a dash or knockback) should widen the current
      // two-shot, not cut to a lead and back as the next packet arrives.
      // A genuinely distant target still needs a readable lead right away.
      this.splitAge = separation > reach ? this.splitAge + dt : 0;
      this.single = this.single ? separation > reach * .8 :
        separation > reach && (!street || fresh || this.splitAge >= .9 || separation > reach * 1.45);
      if (!this.single) this.anchorId = null;
      const lead = [a, b].find(actor => actor.id === this.anchorId) ||
        [a, b].find(actor => actor.skill_windup) || a;
      if (this.single) {
        this.anchorId = lead.id;
        subjects = [lead];
      }
      // On a street, keep the axis and lens on the chase pair. A summon
      // crossing the frame must not pull either principal out of the shot.
      for (let i = 2; !street && i < pair.length; i++) {
        const actor = pair[i];
        if (subjects.every(other => Math.hypot(...actor.pos.map((v, i) => v - other.pos[i])) <= reach)) {
          subjects.push(actor);
        }
      }
      for (let i = 0; i < 3; i++) {
        const low = Math.min(...subjects.map(actor => actor.pos[i]));
        const high = Math.max(...subjects.map(actor => actor.pos[i] + (i === 1 ? actor.body_height : 0)));
        focus[i] = (low + high) / 2;
      }
      if (subjects.length === 1) {
        const ahead = (lead === a ? 1 : -1) * unit * .55 / Math.max(sep, unit);
        focus[0] += dx * ahead;
        focus[2] += dz * ahead;
      }
      // Preserve the lens and axis. Emphasize events by dollying only,
      // never by trying to fit a domain's entire simulation radius.
      if (street) {
        this.streetBeat ??= new ScrambleDirectorBeats();
        routeWiden = this.streetBeat.step(state, focus, dt, fresh, reducedMotion);
        this.avoidHold = Math.max(0, this.avoidHold - dt);
        if (!this.avoidHold) this.lift *= Math.exp(-3.5 * dt);
      }
      const target = reducedMotion ? 0 : street ? Math.max(routeWiden, domain ? .12 : 0)
        : domain ? .22 : impact ? -.07 : 0;
      this.widen = mix(this.widen, target, 1 - Math.exp(-6 * dt));
    }
    const initial = this.bearing ?? Math.atan2(eye[0] - focus[0], eye[2] - focus[2]);
    let sideAngle = initial;
    if (sep >= (metric ? 1.5 : 3.4)) {
      // Choose the nearest over-shoulder axis in the open ward. Keep
      // the tight authored station's established approach to its corners.
      const portrait = street && aspect < .85;
      const normal = Math.atan2(-dz, dx) + (ward && portrait ? -1.04 : 0);
      // Track whichever side is currently visible, not whichever fighter
      // happens to be first in the wire packet this frame.
      const alternate = normal + Math.PI;
      const side = Math.abs(wrap(normal - initial)) <= Math.abs(wrap(alternate - initial)) ? normal : alternate;
      // On a tall screen read the pursuit in depth, over one shoulder.
      // A side-on view would make both fighters tiny during a long dash.
      sideAngle = side + (portrait ? (ward ? 0 : -1.04) : metric ? .055 : .13);
    }
    // Hold the current shoulder through small aim/footwork reversals.
    // Outside the dead band, ease into a pan; obstruction rescue below
    // may still steer away immediately, independent of ordinary framing.
    const delta = wrap(sideAngle - initial);
    const turn = ward ? Math.sign(delta) * Math.max(0, Math.abs(delta) - .24) * (1 - Math.exp(-3 * dt)) : delta;
    const targetBearing = fresh ? sideAngle : this.avoidHold ? initial
      : initial + clamp(turn, -.95 * dt, .95 * dt);
    const fov = aspect < .85 ? DUEL_FOV_PORTRAIT : DUEL_FOV_WIDE;
    const tanHalf = Math.tan(fov * Math.PI / 360);
    const subjectIds = subjects.map(actor => actor.id);
    const pitchSlope = street ? .18 + routeWiden * .27 : .15;
    const frameAt = (bearing, lift = 0) => {
      const sin = Math.sin(bearing), cos = Math.cos(bearing);
      const side = Math.abs(dx * cos - dz * sin);
      const near = Math.abs(dx * sin + dz * cos) * 0.5;
      const fitWidth = (side * .5 + 2.6 * stature) / (tanHalf * Math.max(.33, aspect) * .82);
      const fitHeight = (Math.abs(floorA - floorB) * .5 + 3.3 * stature) / (tanHalf * .72);
      let pan = 0;
      let distance = Math.max(12.6 + 0.22 * sep, Math.max(fitWidth, fitHeight) + near);
      if (metric) {
        const band = Math.max(.17, safe.bottom - safe.top);
        distance = 0;
        for (const actor of subjects) {
          const x = actor.pos[0] - focus[0], y = actor.pos[1] - focus[1], z = actor.pos[2] - focus[2];
          const depth = x * sin + z * cos;
          const radius = Math.max(actor.body_radius || 0, .26 * actor.body_height);
          const width = (Math.abs(x * cos - z * sin) + radius) / (tanHalf * Math.max(.3, aspect) * .82);
          const height = (Math.max(-y, y + actor.body_height) + pitchSlope * Math.abs(depth)) / (tanHalf * band * .84);
          if (street && subjects.length === 2) {
            // Shift eye and aim laterally by screenOffset × depth / distance.
            // This balances perspective for the near/far runner rather than
            // backing up by the full depth and wasting half the portrait.
            distance = Math.max(distance, 3.05 * actor.body_height, width, height + depth, depth + 1.8 * actor.body_height);
            pan += (x * cos - z * sin) * depth * .5;
          } else distance = Math.max(distance, 3.05 * actor.body_height, Math.max(width, height) + depth);
        }
        distance *= 1 + this.widen;
      }
      const easedDistance = this.distance && !fresh ? Math.max(distance, mix(this.distance, distance, 1 - Math.exp(-2.5 * dt))) : distance;
      const height = (metric ? easedDistance * pitchSlope : Math.min(14, 3.1 + 0.13 * easedDistance)) + lift;
      const target = focus.slice();
      target[0] += cos * pan / easedDistance;
      target[2] -= sin * pan / easedDistance;
      if (metric) {
        // Project the subject midpoint to the visible band's centre, not
        // the canvas centre (the toolbar may occupy several rows).
        const pitch = Math.atan2(height, easedDistance);
        const center = 1 - safe.top - safe.bottom;
        let offset = Math.atan(center * tanHalf);
        if (routeWiden && this.streetBeat.kind === "tilt") {
          // Leave space above the fight for the falling facade, but never
          // trade a runner's feet for a glimpse of the roof behind them.
          const bottom = Math.atan((1 - 2 * safe.bottom + .05) * tanHalf);
          let raised = Math.atan((center - .6 * routeWiden) * tanHalf);
          for (const actor of subjects) {
            const [x, y, z] = actor.pos;
            const depth = easedDistance - (x - target[0]) * sin - (z - target[2]) * cos;
            raised = Math.max(raised, Math.atan2(focus[1] + height - y, depth) - pitch + bottom);
          }
          offset = Math.min(offset, raised);
        }
        target[1] += height - easedDistance * Math.tan(pitch + offset);
      }
      const position = [target[0] + sin * easedDistance, focus[1] + height, target[2] + cos * easedDistance];
      let blocked = 0;
      if (sight) {
        blocked = streetObstructions(sight, position, pair, subjectIds);
      } else if (buildings?.length) {
        for (const actor of subjects) {
          const ground = duelRigGround(actor);
          for (const height of metric ? [.28 * actor.body_height, .85 * actor.body_height] : [1.05, 3.7]) {
            if (sightBlocked(position, [actor.pos[0], ground + height, actor.pos[2]], buildings)) blocked++;
          }
        }
      }
      return { position, focus: target, fov, bearing, distance: easedDistance, blocked };
    };
    let frame = frameAt(targetBearing, this.lift);
    const firstBlocked = frame.blocked;
    if (firstBlocked && sight) {
      // Try the nearest clear vantage first. Retain a successful shoulder
      // temporarily instead of oscillating around the edge of a doorway.
      const prefer = this.lastClearSide || 1;
      const tryView = (turn, lift) => {
        const candidate = frameAt(targetBearing + turn, lift);
        if (candidate.blocked > frame.blocked) return;
        if (candidate.blocked === frame.blocked) {
          // Even when both actors are behind cover, avoid starting a shot
          // inside the wall. Never trade one safe, tied pose for another.
          if (frame.blocked < 2 * subjectIds.length || !sight.blocked(frame.position, ...frame.position) ||
              sight.blocked(candidate.position, ...candidate.position)) return;
        }
        frame = candidate;
        this.lift = lift;
        this.avoidHold = .48;
        if (turn) this.lastClearSide = Math.sign(turn);
      };
      tryView(0, 2);
      for (const arc of [.24, .52, .86, 1.21, 1.47, 1.79, 2.25, Math.PI]) {
        if (!frame.blocked) break;
        tryView(arc * prefer, 0);
        if (frame.blocked) tryView(-arc * prefer, 0);
      }
    } else if (firstBlocked) {
      // Prefer an equally readable same-side small lift/slide; use an
      // opposite-side cut only for initial acquisition when otherwise blind.
      const checks = [[0, 4], [this.lastClearSide || .42, 3], [-(this.lastClearSide || .42), 3], [0, 9]];
      if (fresh) checks.push([Math.PI, 0], [Math.PI, 5]);
      for (const [turn, lift] of checks) {
        const candidate = frameAt(targetBearing + turn, lift);
        if (candidate.blocked >= frame.blocked) continue;
        frame = candidate;
        if (candidate.blocked === 0) {
          if (Math.abs(turn) < 1) this.lastClearSide = turn;
          break;
        }
      }
    }
    if (sight && !fresh && frame.bearing !== targetBearing) {
      // A newly clear gap isn't a reason to cut across the entire street.
      const maxTurn = (firstBlocked >= 3 ? 3.5 : 1.7) * dt;
      frame = frameAt(initial + clamp(wrap(frame.bearing - initial), -maxTurn, maxTurn), this.lift);
    }
    this.bearing = frame.bearing;
    this.distance = frame.distance;
    this.lastFrame = { ...frame, fresh, subjectIds, routeBeat: this.streetBeat?.kind ?? null };
    return this.lastFrame;
  }
}
