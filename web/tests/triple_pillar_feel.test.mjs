import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const WEB_DIR = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");

// Load procedural_noise.js & fps_feel_rig.js cleanly on both Node 18 and Node 22+
const noiseSrc = fs.readFileSync(path.join(WEB_DIR, "procedural_noise.js"), "utf-8");
const noiseUrl = "data:text/javascript;base64," + Buffer.from(noiseSrc).toString("base64");
const noise = await import(noiseUrl);

const rigSrc = fs.readFileSync(path.join(WEB_DIR, "fps_feel_rig.js"), "utf-8")
  .replace("./procedural_noise.js", noiseUrl);
const {
  ApexOwFeelRig,
  computeWallRunRollRad,
  parkourFovBoost,
  valueNoise1D,
} = await import("data:text/javascript;base64," + Buffer.from(rigSrc).toString("base64"));

test("noise: procedural_noise.js provides deterministic 1D/2D fBm, curlDrift3D, and organicJitter", () => {
  const s1 = [0.2, 1.3, 2.8, 4.5, 7.1].map((t) => valueNoise1D(t, 7));
  for (const v of s1) assert.ok(v >= -1 && v <= 1);
  assert.ok(new Set(s1.map((v) => v.toFixed(4))).size >= 4);
  assert.equal(valueNoise1D(2.8, 7), valueNoise1D(2.8, 7));

  const f = noise.fbm2D(1.7, -2.3, { octaves: 3, seed: 19 });
  assert.ok(f >= -1 && f <= 1);
  assert.equal(f, noise.fbm2D(1.7, -2.3, { octaves: 3, seed: 19 }));

  const [cx, cy, cz] = noise.curlDrift3D(3.0, 1.5, -4.0, 0.4, 11);
  assert.ok(cy >= 0.35, "curlDrift3D must carry upward dust buoyancy");
  assert.ok(Math.abs(cx) <= 1 && Math.abs(cz) <= 1);

  const j = noise.organicJitter(5, 0.08, 13);
  assert.ok(j >= 0.92 && j <= 1.08);
});

test("pillar1: Titanfall wall-run roll, FOV surge, foley dedup, and Pilot HUD/speed lines", () => {
  assert.ok(Math.abs(computeWallRunRollRad(0, [1, 0]) - 0.17) < 1e-6);
  assert.ok(Math.abs(computeWallRunRollRad(0, [-1, 0]) + 0.17) < 1e-6);
  assert.ok(Math.abs(computeWallRunRollRad(0, [1, 0], { reducedMotion: true }) - 0.035) < 1e-6);
  assert.equal(computeWallRunRollRad(0, null), 0);

  assert.ok(parkourFovBoost("wall_jump", false, 1) > parkourFovBoost("wall_run", false, 1));
  assert.ok(parkourFovBoost("wall_run", false, 1) > parkourFovBoost("slide", false, 1));

  const foleyCalls = [];
  const rig = new ApexOwFeelRig({
    audio: { playParkourFoley: (kind) => foleyCalls.push(kind) },
    reducedMotionQuery: { matches: false },
  });
  let rotatedZ = 0;
  const camera = { fov: 75, updateProjectionMatrix() {}, rotateZ(r) { rotatedZ += r; } };
  const classes = new Set();
  const pilotHudEl = {
    textContent: "",
    classList: { toggle(k, v) { if (v) classes.add(k); else classes.delete(k); } },
  };
  const speedLinesEl = { style: { opacity: "0" } };
  const actor = {
    locomotion_mode: "wall_run",
    parkour_wall: [1, 0],
    parkour_speed: 19.2,
    parkour_chain: 2,
    parkour_event: { seq: 1, kind: "wall_run" },
    vertical_speed: 0,
  };
  rig.update({ dt: 0.016, camera, baseFov: 75, actor, axes: { forward: 1, strafe: 0 }, yaw: 0, speedLinesEl, pilotHudEl });
  rig.update({ dt: 0.016, camera, baseFov: 75, actor, axes: { forward: 1, strafe: 0 }, yaw: 0, speedLinesEl, pilotHudEl });
  assert.deepEqual(foleyCalls, ["wall_run"]);
  assert.ok(rotatedZ > 0);
  assert.ok(camera.fov > 75);
  assert.ok(classes.has("active") && classes.has("overdrive"));
  assert.match(pilotHudEl.textContent, /19\.2 m\/s.*贴墙跑.*x2/);
  assert.ok(Number(speedLinesEl.style.opacity) > 0.2);
});

test("pillar2: Apex 6-tier hit confirmation, SVG multi-shape hitmarker, and micro-tags", () => {
  const audioHits = [];
  const rig = new ApexOwFeelRig({
    audio: { playFpsHit: (tier, combo) => audioHits.push({ tier, combo }) },
    reducedMotionQuery: { matches: false },
  });
  rig.onHitConfirm("guarded");
  assert.equal(rig.hitstopRemaining, 0);
  rig.onHitConfirm("guard_break");
  assert.ok(rig.hitstopRemaining >= 0.038);
  rig.onHitConfirm("kill");
  assert.ok(rig.hitstopRemaining >= 0.045);
  assert.deepEqual(audioHits.map((h) => h.tier), ["guarded", "guard_break", "kill"]);

  const html = fs.readFileSync(path.join(WEB_DIR, "index.html"), "utf-8");
  const css = fs.readFileSync(path.join(WEB_DIR, "styles.css"), "utf-8");
  const arena = fs.readFileSync(path.join(WEB_DIR, "anime_arena.js"), "utf-8");
  assert.match(html, /class="hm-shield"/);
  assert.match(html, /class="hm-shatter"/);
  assert.match(html, /class="hm-kill"/);
  assert.match(html, /id="fps-speed-lines"/);
  assert.match(html, /id="fps-pilot-hud"/);
  assert.match(css, /#fps-hitmarker\[data-tier="guard_break"\] \.hm-shatter/);
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
  assert.match(arena, /guard_break:\s*\{[^}]*label:\s*"破防"/);
});

test("pillar3: 3D InstancedMesh debris, curl-noise plumes, hit sparks, and collapse audio are wired", () => {
  const vfx = fs.readFileSync(path.join(WEB_DIR, "arena/triple_pillar_vfx.js"), "utf-8");
  const audio = fs.readFileSync(path.join(WEB_DIR, "anime_audio.js"), "utf-8");
  const arena = fs.readFileSync(path.join(WEB_DIR, "anime_arena.js"), "utf-8");

  assert.match(vfx, /InstancedMesh/);
  assert.match(vfx, /curlDrift3D/);
  assert.match(vfx, /spawnCollapseEvent/);
  assert.match(vfx, /spawnHitSpark/);
  assert.match(audio, /playCollapseEvent\s*\(/);
  assert.match(audio, /playParkourFoley\s*\(/);
  assert.match(arena, /new TriplePillarVfx\(scene\)/);
  assert.match(arena, /triplePillarVfx\.spawnCollapseEvent/);
  assert.match(arena, /triplePillarVfx\.spawnHitSpark/);
  assert.match(arena, /triplePillarVfx\.update\(dt, camera\)/);
  assert.match(vfx, /dispose\(\)\s*\{/);
  assert.match(arena, /triplePillarVfx\.dispose\(\)/);
});
