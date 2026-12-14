// Accept both controlled packets and captured browser cameras. No DOM, WebGL or npm install.
import { createReadStream, existsSync, writeFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { createInterface } from "node:readline";
import { coverage, sampleView, score } from "./measure.mjs";

registerHooks({
  resolve(id, context, next) {
    return id === "three"
      ? { url: new URL("../../web/vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true }
      : next(id, context);
  },
});
const { PerspectiveCamera, Vector3, Scene } = await import("three");
const { VectorArenaRenderer } = await import("../../web/vector_renderer.js");
const { CinematicCameraRig } = await import("../../web/cinematic_camera_rig.js");
// The pre-director baseline has no street index. Do not substitute a test one.
const sightUrl = new URL("../../web/arena/scramble_director_sight.js", import.meta.url);
const Sight = existsSync(sightUrl) ? (await import(sightUrl)).ScrambleDirectorSight : null;
const world = new VectorArenaRenderer(new Scene());
const traces = {}, cases = {};
let survey, current, cameras, reference;

function createCamera(ratio) {
  const camera = new PerspectiveCamera(46, ratio, .1, 420);
  camera.position.set(.5, 7, 15);
  const target = new Vector3(0, 3.4, -4);
  camera.lookAt(target);
  const rig = new CinematicCameraRig(camera, {target});
  rig.hud = { top: .16, bottom: .84 };
  return { camera, rig, streetSight: Sight ? new Sight() : null };
}

const [, , output, ...files] = process.argv;
for (const file of files) {
  for await (const line of createInterface({ input: createReadStream(file), crlfDelay: Infinity })) {
    const { state, vec, case: name, view, events = [], t, dt, ...times } = JSON.parse(line);
    if (current !== name) {
      current = name;
      reference = null;
      world.clear();
      survey = state.survey_battle;
      if (!survey || !vec) throw Error("Replay must start with a full survey and VEC1 pair: " + name);
      cameras = name === "live" ? { browser: createCamera(1) }
        : { desktop: createCamera(16/9), portrait: createCamera(9/16) };
      if (name === "red") {
        for (const take of Object.values(cameras)) take.control = createCamera(take.camera.aspect);
      }
    }
    const packet = vec ? Uint8Array.from(Buffer.from(vec, "base64")).buffer : null;
    if (packet && !world.applyBinaryFrame(packet, state.scene_id)) throw Error("Invalid VEC1 frame");
    if (name === "tilt" && !reference) {
      const part = survey.parts.find(p => p.part_id === "shibuya2025-layout-v1:557eda346632");
      if (!part) throw Error("Missing QFRONT part in survey");
      reference = { ...part, origin: world.envLayer.posArray.slice() };
    }
    if (name === "live" && !view) continue; // packet between submitted frames
    for (const [format, { camera, rig, streetSight, control }] of Object.entries(cameras)) {
      const measured = { t, dt, tick: state.tick, events, ...times };
      if (view) {
        camera.position.fromArray(view.position);
        camera.quaternion.fromArray(view.rotation);
        camera.fov = view.fov;
        camera.aspect = view.aspect;
        camera.updateProjectionMatrix();
      } else {
        const before = performance.now();
        if (packet && streetSight) streetSight.sync(world.envLayer, survey, packet);
        const synced = performance.now();
        const updated = rig.update(dt, state, { now: t * 1000, cameraMode: "cinematic", streetSight });
        measured.rigMs = performance.now() - synced;
        measured.sightMs = synced - before;
        if (!updated) throw Error("BvB was not handled by the director");
        if (control) {
          const muted = { ...state, projectile_events: state.projectile_events.filter(e => e.kind !== "red_pierce") };
          control.rig.update(dt, muted, { now: t*1000, cameraMode: "cinematic", streetSight });
          measured.noCueCoverage = coverage(control.camera, state.actors);
        }
      }
      const trace = traces[name + "/" + format] ??= [];
      trace.push({ ...measured, ...sampleView(camera, state, world.envLayer, survey, reference) });
    }
  }
}
for (const [key, frames] of Object.entries(traces)) {
  cases[key] = score(key.split("/")[0], frames);
  const result = cases[key];
  console.log(key, frames.length, "pair", result.bothVisible.toFixed(3), "obscured", result.obscured.toFixed(3),
    "cuts", result.cuts.length, result.failures.length ? result.failures.join("; ") : "ok");
}
const json = x => JSON.stringify(x, (_, v) => typeof v === "number" ? +v.toFixed(6) : v, 2);
writeFileSync(output + "/trace.json", json(traces));
writeFileSync(output + "/metrics.json", json({ streetSightAvailable: !!Sight, cases }));
