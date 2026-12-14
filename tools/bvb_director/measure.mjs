// Independent oracle: measure the camera that was presented, not planner
// scores or its intended eye. Test all live VEC1 shell boxes on each ray.
import { Box3, Ray, Vector3 } from "../../web/vendor/three/build/three.module.min.js";

const PRESETS = ["gojo_satoru", "ryomen_sukuna"];
const box = new Box3(), hit = new Vector3(), ray = new Ray();

export function blocked(eye, point, layer, manifest) {
  const { posArray: xyz, colorArray: rgba } = layer;
  const distance = eye.distanceTo(point);
  ray.set(eye, ray.direction.subVectors(point, eye).normalize());
  const loX = Math.min(eye.x, point.x), hiX = Math.max(eye.x, point.x);
  const loZ = Math.min(eye.z, point.z), hiZ = Math.max(eye.z, point.z);
  const loY = Math.min(eye.y, point.y), hiY = Math.max(eye.y, point.y);
  const end = manifest.parts.at(-1).stop;
  for (let i = manifest.floor_count; i < end; i++) {
    const h = rgba[4 * i + 3] * (6 / 510); // VEC1 full width maps 255 to 6 m
    const x = xyz[3*i], y = xyz[3*i+1], z = xyz[3*i+2];
    if (!h || x+h < loX || x-h > hiX || z+h < loZ || z-h > hiZ) continue;
    const hy = y > -.35 && y < .45 ? h * .28 : h; // renderer ground flatten
    if (y+hy < loY || y-hy > hiY) continue;
    box.min.set(x-h, y-hy, z-h);
    box.max.set(x+h, y+hy, z+h);
    if (box.containsPoint(eye) || (ray.intersectBox(box, hit) && hit.distanceTo(eye) < distance - .015)) return true;
  }
  return false;
}

const inView = p => Math.abs(p.x) <= 1 && Math.abs(p.y) <= 1 && Math.abs(p.z) <= 1;
const at = (a, unit) => new Vector3(a.pos[0], a.pos[1] + a.body_height * unit, a.pos[2]);

export function coverage(camera, actors) {
  const pair = PRESETS.map(k => actors.find(a => a.preset === k));
  const mid = at(pair[0], .5).lerp(at(pair[1], .5), .5);
  return camera.position.distanceTo(mid) * 2 * Math.tan(camera.fov * Math.PI / 360);
}

// A zoom on empty sky must not pass a collapse test. Count moved QFRONT
// vectors above shop height projected on screen. A geometry/frustum check,
// not a claim that every center is visible through front layers of debris.
export function displacedFacade(camera, layer, reference) {
  const { start, stop, origin } = reference;
  const { posArray: xyz, colorArray: rgba } = layer;
  const p = new Vector3();
  let count = 0;
  for (let i = start; i < stop; i++) {
    const k = i * 3;
    if (!rgba[i*4+3] || origin[k+1] < 8) continue;
    const dx = xyz[k] - origin[k], dy = xyz[k+1] - origin[k+1], dz = xyz[k+2] - origin[k+2];
    if (dx*dx + dy*dy + dz*dz >= .36 && inView(p.fromArray(xyz, k).project(camera))) count++;
  }
  return count;
}

export function sampleView(camera, state, layer, survey, reference) {
  camera.updateMatrixWorld();
  const pair = PRESETS.map(k => state.actors.find(a => a.preset === k));
  if (pair.some(a => !a?.body_height || a.player_controlled)) throw Error("Not an autonomous metric pair");
  const bodies = pair.map(a => {
    const base = at(a, 0).project(camera), head = at(a, 1).project(camera);
    const height = Math.abs(head.y - base.y) * .5;
    const occluded = [.25, .55, .87].filter(h => blocked(camera.position, at(a, h), layer, survey)).length;
    const framed = inView(base) && inView(head);
    return { preset: a.preset, pos: a.pos, framed, height, occluded, visible: framed && height >= .035 && occluded < 2 };
  });
  const contact = state.projectile_events?.find(e => e.kind === "red_pierce");
  return {
    eye: camera.position.toArray(), rotation: camera.quaternion.toArray(), fov: camera.fov, bodies,
    coverage: coverage(camera, pair),
    movedFacadeInFrame: reference ? displacedFacade(camera, layer, reference) : undefined,
    contactInFrame: contact ? inView(new Vector3(...contact.point).project(camera)) : undefined,
  };
}

// Use shortest quaternion distance: crossing +/-pi or q -> -q isn't a cut.
export function step(previous, current) {
  const dot = previous.rotation.reduce((s, v, i) => s + v * current.rotation[i], 0);
  const deg = Math.acos(Math.min(1, Math.abs(dot))) * 360 / Math.PI;
  const metres = Math.hypot(...previous.eye.map((v, i) => v - current.eye[i]));
  const lens = Math.abs(previous.fov - current.fov);
  return { deg, metres, lens, cut: deg > 12 || metres > 2.5 || lens > 7 };
}

export function distribution(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const at = p => sorted[Math.ceil(p * sorted.length) - 1];
  return { median: at(.5), p95: at(.95), max: at(1) };
}

const portion = (frames, test) => frames.filter(test).length / frames.length;
const pairVisible = f => f.bodies.every(b => b.visible);
const anyVisible = f => f.bodies.some(b => b.visible);

function longest(frames, test) {
  let now = 0, worst = 0;
  for (const f of frames) {
    now = test(f) ? now + f.dt : 0;
    worst = Math.max(worst, now);
  }
  return worst;
}

export function score(name, frames) {
  const failures = [];
  const require = (condition, message) => { if (!condition) failures.push(message); };
  if (!frames.length) throw Error("Missing camera observations");
  const timed = field => {
    const samples = frames.filter(f => Number.isFinite(f[field]));
    if (!samples.length) return null;
    const worst = samples.reduce((a,b) => a[field] >= b[field] ? a : b);
    return { ...distribution(samples.map(f => f[field])), worstAt: worst.t, tick: worst.tick };
  };
  const events = Object.fromEntries(frames.flatMap(f => f.events.map(e => [e, f.t])));
  const cuts = [];
  for (let i = 1; i < frames.length; ++i) {
    const f = frames[i];
    Object.assign(f, step(frames[i - 1], f));
    if (f.cut) cuts.push(f.t);
  }
  const result = {
    count: frames.length, events, failures, cuts,
    bothFramed: portion(frames, f => f.bodies.every(b => b.framed)),
    bothVisible: portion(frames, pairVisible), eitherVisible: portion(frames, anyVisible),
    obscured: portion(frames, f => f.bodies.some(b => b.occluded >= 2)),
    longestBothLostSec: longest(frames, f => !anyVisible(f)),
    deltaAngleDeg: timed("deg"), deltaEyeM: timed("metres"), deltaFovDeg: timed("lens"),
    simMs: timed("simMs"), wireMs: timed("wireMs"), rigMs: timed("rigMs"),
    sightMs: timed("sightMs"), renderCallbackMs: timed("renderMs"), browserIntervalMs: timed("intervalMs"),
  };
  // Headless browser cadence isn't 60 Hz. Large submitted-frame deltas are
  // still reported but the 60 Hz discontinuity gate only applies to replay.
  if (name === "live") return result;
  require(cuts.length === 0, "cut-like camera discontinuity");
  require(result.longestBothLostSec <= .15, "both fighters lost for >150ms");
  const band = (t, end = Infinity) => frames.filter(f => f.t >= t && f.t < end);
  if (name === "corner" || name === "tilt") {
    require(result.bothVisible >= .9, "two readable fighters below 90%");
  }
  if (name === "pursuit" || name === "red") {
    const returned = name === "pursuit" ? events.pair_back : events.lane_open;
    const after = band(returned);
    const stable = after.find((_, i) => i + 6 <= after.length && after.slice(i, i + 6).every(pairVisible));
    result.reacquireSec = stable ? stable.t - returned : null;
    require(stable && result.reacquireSec <= .55, "pair not stably reacquired in 550 ms");
    require(portion(band(returned + .55), pairVisible) >= .9, "pair lost again after reacquisition");
  }
  if (name === "red") {
    const impact = events.red_pierce;
    require(impact < events.lane_open && events.lane_open < events.crossed && events.crossed < events.rubble_cover,
      "expected a blocked wall, passage, then new cover");
    const arrival = band(impact, impact + .3);
    result.contactDwell = portion(arrival, f => f.contactInFrame);
    require(arrival[0]?.contactInFrame && result.contactDwell >= .8, "missed wall contact");
    // The actor moves back out of the breach. Compare an otherwise identical
    // replay without the cue, not a stationary eye or a hand-picked keyframe.
    const gain = f => f.coverage / f.noCueCoverage;
    const reaction = band(impact, impact + 1.5);
    result.cueWiden = {
      peak: Math.max(...reaction.map(gain)),
      sustainedSec: longest(reaction, f => gain(f) >= 1.05),
      final: distribution(frames.slice(-18).map(gain)).median,
    };
    require(result.cueWiden.sustainedSec >= .20, "no sustained 5% breach response over matched control");
    require(Math.abs(result.cueWiden.final - 1) <= .15, "did not return after the breach");
    require(portion(band(0, events.crossed), f => f.bodies[0].visible) >= .9, "shooter lost behind wall");
  }
  if (name === "tilt") {
    const t = events.tilt_topple;
    const median = fs => distribution(fs.map(f => f.coverage))?.median;
    const baseline = median(band(t - .5, t));
    const response = band(t, t + 1.65);
    result.widen = {
      peak: Math.max(...response.map(f => f.coverage / baseline)),
      sustainedSec: longest(response, f => f.coverage / baseline >= 1.10),
      withMovingFacadeSec: longest(response, f => f.coverage / baseline >= 1.10 && f.movedFacadeInFrame >= 20),
      final: median(band(events.settled + 1.0)) / baseline,
    };
    require(result.widen.sustainedSec >= .20, "no sustained 10% widening during tilt");
    require(result.widen.withMovingFacadeSec >= .20, "widened without framing displaced upper facade");
    require(Math.abs(result.widen.final - 1) <= .15, "not back to the exchange after settling");
  }
  return result;
}
