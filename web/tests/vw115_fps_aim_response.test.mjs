import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import { PerspectiveCamera, Vector3 } from "../vendor/three/build/three.module.min.js";
import { FpsControls, lookAfterDelta, fpsSight } from "../fps_controls.js";
import { wardMatchUrl } from "../playtest_modes.js";
import { FpsWalkEye } from "../arena/fps_walk_eye.js";
import {
  FPS_PITCH_LIMIT,
  normalizeYaw,
  shortestAngleDelta,
  resolveOptInFov,
  readFpsAimConfig,
  carryFpsAimOptions,
  applyLookDeltaSafe,
  reconcileReleasedKeys,
  FpsAimDiagnostics,
} from "../arena/fps_aim_response.js";

test("VW-115 config defaults OFF and clamps opt-in FOV/sensitivity safely", () => {
  const def = readFpsAimConfig("");
  assert.equal(def.enabled, false);
  assert.equal(def.diag, false);
  assert.equal(def.sensitivity, 1.0);
  assert.equal(def.fovDeg, null);
  assert.equal(def.invertY, false);
  assert.equal(def.fovScale, false);

  const playOnly = readFpsAimConfig("?play=1&scene=shibuya");
  assert.equal(playOnly.enabled, false);

  const custom = readFpsAimConfig("?fpsAim=1&fpsSens=1.8&fpsFov=92&fpsAimDiag=1&fpsInvertY=1&fpsFovScale=1");
  assert.equal(custom.enabled, true);
  assert.equal(custom.diag, true);
  assert.equal(custom.sensitivity, 1.8);
  assert.equal(custom.fovDeg, 92);
  assert.equal(custom.invertY, true);
  assert.equal(custom.fovScale, true);

  const clamped = readFpsAimConfig("?fpsAim=1&fpsSens=99&fpsFov=10");
  assert.equal(clamped.sensitivity, 5.0);
  assert.equal(clamped.fovDeg, 50);

  assert.equal(resolveOptInFov(59, null), 59);
  assert.equal(resolveOptInFov(59, "NaN"), 59);
  assert.equal(resolveOptInFov(59, 90), 90);
  assert.equal(resolveOptInFov(59, 200), 110);
});

test("COUNTEREXAMPLE 1: legacy lookAfterDelta accepts NaN/Infinity; applyLookDeltaSafe rejects it", () => {
  // Legacy behavior fails by poisoning yaw with NaN
  const [legacyYaw, legacyPitch] = lookAfterDelta(0.5, 0.1, NaN, 0);
  assert.ok(Number.isNaN(legacyYaw), "expected legacy lookAfterDelta to propagate NaN");
  assert.equal(legacyPitch, 0.1);

  // Candidate behavior rejects non-finite delta and preserves valid state
  const diag = new FpsAimDiagnostics({ enabled: true });
  for (const [dx, dy] of [[NaN, 0], [0, Infinity], [-Infinity, 5]]) {
    const res = applyLookDeltaSafe(0.5, 0.1, dx, dy);
    assert.equal(res.rejected, true);
    assert.equal(res.yaw, 0.5);
    assert.equal(res.pitch, 0.1);
    diag.recordLocalLook({ eventMs: 1, appliedMs: 1.1, ...res });
  }
  assert.equal(diag.summary().rejectedNonFiniteInputs, 3);
});

test("COUNTEREXAMPLE 2: yaw wrap at +-PI yields false 2*PI delta in legacy linear diff, exact shortest arc in candidate", () => {
  const from = Math.PI - 0.001;
  const to = -Math.PI + 0.001;
  const legacyLinearDiff = Math.abs(to - from);
  assert.ok(legacyLinearDiff > 6.2, `expected legacy wrap jump > 6.2, got ${legacyLinearDiff}`);

  const candidateArc = shortestAngleDelta(from, to);
  assert.ok(Math.abs(candidateArc - 0.002) < 1e-12, `expected 0.002 shortest arc, got ${candidateArc}`);
});

test("same cumulative mouse delta produces identical final yaw/pitch across 60Hz, 120Hz, 240Hz, and frame stalls", () => {
  const totalDx = 1309; // ~180 deg turn at 0.0024 rad/px
  const totalDy = -120;
  const schedules = {
    "60Hz": new Array(60).fill(1),
    "120Hz": new Array(120).fill(0.5),
    "240Hz": new Array(240).fill(0.25),
    "stall_burst": [0.1, 0.1, 0.0, 0.0, 0.0, 0.5, 0.2, 0.1],
  };
  const results = {};
  for (const [name, weights] of Object.entries(schedules)) {
    const sumW = weights.reduce((a, b) => a + b, 0);
    let yaw = 0.25, pitch = -0.05;
    for (const w of weights) {
      const next = applyLookDeltaSafe(yaw, pitch, (totalDx * w) / sumW, (totalDy * w) / sumW);
      assert.equal(next.rejected, false);
      yaw = next.yaw;
      pitch = next.pitch;
    }
    results[name] = { yaw, pitch };
  }
  const ref = results["60Hz"];
  for (const [name, res] of Object.entries(results)) {
    assert.ok(Math.abs(shortestAngleDelta(ref.yaw, res.yaw)) < 1e-11, `${name} yaw mismatch`);
    assert.ok(Math.abs(ref.pitch - res.pitch) < 1e-11, `${name} pitch mismatch`);
    assert.ok(Math.abs(res.yaw) <= Math.PI + 1e-12);
    assert.ok(Math.abs(res.pitch) <= FPS_PITCH_LIMIT);
  }
});

test("FOV and sensitivity adjust cleanly without altering pitch limits or sight payload contract", () => {
  const base = applyLookDeltaSafe(0, 0, 100, -100, { sensitivity: 1.0 });
  const fast = applyLookDeltaSafe(0, 0, 100, -100, { sensitivity: 2.0 });
  assert.ok(Math.abs(fast.yaw - base.yaw * 2) < 1e-12);
  assert.ok(Math.abs(fast.pitch - base.pitch * 2) < 1e-12);

  const inverted = applyLookDeltaSafe(0, 0, 0, -100, { invertY: true });
  assert.ok(Math.abs(inverted.pitch + base.pitch) < 1e-12);

  const fovScaled = applyLookDeltaSafe(0, 0, 100, 0, {
    fovScale: true,
    currentFov: 90,
    baseFov: 59,
  });
  assert.ok(Math.abs(fovScaled.yaw) > Math.abs(base.yaw), "wider FOV with fovScale should scale turn angle proportionally");

  // Sight payload contract stays strictly angles-only (no origin/hit/victim)
  const sight = fpsSight(fast.yaw, 99);
  assert.deepEqual(Object.keys(sight).sort(), ["pitch", "view", "yaw"]);
  assert.equal(sight.pitch, FPS_PITCH_LIMIT);
});

test("sticky key guard clears all held movement/cast keys atomically on focus loss", () => {
  const pressed = new Set(["w", "d", "shift", "1"]);
  const diag = new FpsAimDiagnostics({ enabled: true });
  const cleared = reconcileReleasedKeys(pressed);
  diag.recordInputClear(cleared);
  assert.equal(pressed.size, 0);
  assert.equal(cleared, 4);
  assert.equal(diag.summary().inputClears, 1);
  assert.equal(diag.summary().keysCleared, 4);
});

test("aim overwrite detection flags unauthorized yaw mutation without local mouse input", () => {
  const diag = new FpsAimDiagnostics({ enabled: true });
  diag.recordLocalLook({ eventMs: 10, appliedMs: 10.2, yaw: 0.4, pitch: -0.05 });
  assert.equal(diag.checkAimIntegrity(0.4, -0.05), false);
  assert.equal(diag.checkAimIntegrity(0.65, -0.05), true); // simulated server overwrite
  const s = diag.summary();
  assert.equal(s.aimOverwriteCount, 1);
  assert.ok(Math.abs(s.maxAimOverwriteGapRad - 0.25) < 1e-5);
});

test("simulation: strafe, 180 turn, cast-while-moving, wall-slide at 60/120Hz under jitter keep local aim uncorrupted", () => {
  for (const hz of [60, 120]) {
    const diag = new FpsAimDiagnostics({ enabled: true, capacity: 1024 });
    const eye = new FpsWalkEye();
    const ctl = new FpsControls();
    const cam = new PerspectiveCamera(resolveOptInFov(59, 90), 16 / 9, 0.1, 420);
    const dtMs = 1000 / hz;
    let yaw = 0, pitch = -0.04;
    let nextSnap = 0;
    let seq = 0;
    let authX = 0, authZ = 0;
    const jitterPattern = [0, 8, 22, 4, 35, 1, 14, 29]; // simulated packet delay ms

    for (let i = 0; i < hz * 2; i++) {
      const now = i * dtMs;
      // Mouse input: smooth 180-deg turn + micro corrections
      const dx = i < hz ? (1309 / hz) : -(650 / hz);
      const next = applyLookDeltaSafe(yaw, pitch, dx, i % 10 === 0 ? 1 : -1);
      yaw = next.yaw;
      pitch = next.pitch;
      diag.recordLocalLook({ eventMs: now, appliedMs: now + 0.05, ...next });

      // Apply local aim immediately to camera
      const dir = new Vector3(-Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch));
      cam.position.set(authX, 1.74, authZ);
      cam.lookAt(cam.position.clone().add(dir));
      const qBefore = cam.quaternion.clone();

      // Send command at FpsControls cadence (45ms)
      if (ctl.stepDue(now)) {
        seq++;
        diag.recordSend(seq, now);
        const rtt = 16 + jitterPattern[seq % jitterPattern.length];
        diag.recordAck(seq, now + rtt);
      }

      // Server snapshots arrive with jitter (simulating strafe + wall slide along z = 2.0)
      while (nextSnap <= now) {
        const speed = 0.008;
        authX = nextSnap * speed;
        authZ = Math.min(2.0, nextSnap * 0.003); // hits wall at z=2.0 and slides along X
        const casting = nextSnap >= 900 && nextSnap <= 1100;
        const snap = {
          actors: [{
            id: "p",
            player_controlled: true,
            pose: casting ? "cast" : "run",
            locomotion_mode: "normal",
            pos: [authX, 0, authZ],
            body_radius: 0.34,
            eye_height: 1.74,
          }],
          tick: nextSnap,
          scene_id: "shibuya_scramble",
          server_time: 1700000000 + nextSnap / 1000,
        };
        const arrival = nextSnap + jitterPattern[seq % jitterPattern.length];
        eye.push(snap, "p", arrival);
        if (casting) eye.interrupt();
        nextSnap += 17;
      }

      eye.present(cam, { id: "p", body_radius: 0.34 }, now);
      // Local camera orientation MUST remain completely uncorrupted by walk-eye presentation
      assert.ok(cam.quaternion.equals(qBefore), `aim altered by walk-eye at ${hz}Hz frame ${i}`);
      diag.checkAimIntegrity(yaw, pitch);
      diag.recordPresentationOffset([authX, 0, authZ], cam.position.x, cam.position.z);
    }

    const s = diag.summary();
    assert.equal(s.aimOverwriteCount, 0);
    assert.equal(s.rejectedNonFiniteInputs, 0);
    assert.ok(s.lookHandlerMs.count > 0 && s.lookHandlerMs.max < 1.0);
    assert.ok(s.ackRttMs.count > 0 && s.ackRttMs.p95 >= s.ackRttMs.p50);
    console.log(`[VW-115 SIM ${hz}Hz]`, JSON.stringify(s));
  }
});

test("actual menu submit retains opt-in while protecting roster and scene", () => {
  const html=fs.readFileSync(new URL("../playtest.html", import.meta.url), "utf8");
  const submit=html.match(/match\.addEventListener\("submit", ([\s\S]+?)\n    \}\);/)[1]+"\n    }";
  let url;
  const ctx={location:{origin:"http://localhost",assign(v){url=new URL(v);},search:""},URL,URLSearchParams,
    params:new URLSearchParams("fpsAim=1&fpsAimDiag=1&fpsSens=2&fpsFov=90&fpsInvertY=1&fpsFovScale=1&fighter=gojo&scene=not-ward&unused=1"),
    diag:false,surfaceNormals:false,match:{fighter:{value:"yuta"},play:{value:"1"}},wardMatchUrl,carryFpsAimOptions};
  vm.runInNewContext("("+submit+")({preventDefault(){}})",ctx);
  assert.deepEqual(Object.fromEntries(url.searchParams), {
    scene:"shibuya_ward_2025",fighter:"yuta",play:"1",fpsAim:"1",fpsAimDiag:"1",
    fpsSens:"2",fpsFov:"90",fpsInvertY:"1",fpsFovScale:"1"});
});
test("invalid raw deltas do not reach the real arena look handler's viewmodel state", () => {
  const arena = fs.readFileSync(new URL("../anime_arena.js", import.meta.url), "utf8");
  const fn=arena.match(/    look\(dx,dy,touch\) \{([\s\S]+?)\n    \},\n    attack: fpsPrimaryAttack/)[1];
  const calls=[];
  const ctx={applyLookDeltaSafe,resolveOptInFov,fpsAimDiag:new FpsAimDiagnostics({enabled:true}),fpsAimConfig:readFpsAimConfig("?fpsAim=1"),
    fpsLockTargetId:null,blueHold:null,performance,Number,firstPersonFov:()=>59,camera:{fov:59,aspect:16/9},
    fpsYaw:0.5,fpsPitch:0.1,fpsFeel:{onLookDelta(...a){calls.push(a);}}};
  vm.runInNewContext("(function(dx,dy,touch){"+fn+"})(NaN,0,false)",ctx);
  assert.deepEqual(calls,[]);
  assert.equal(ctx.fpsYaw,0.5);
  assert.equal(ctx.fpsPitch,0.1);
  assert.equal(ctx.fpsAimDiag.summary().rejectedNonFiniteInputs,1);
});
test("ordinary presentation offset is not reported as a server correction", () => {
  const diag=new FpsAimDiagnostics({enabled:true});
  diag.recordPresentationOffset([1,0,1],0.9,1);
  const summary=diag.summary();
  assert.deepEqual(summary.presentationOffsetM, {count:1,p50:0.1,p95:0.1,max:0.1});
  assert.ok(!("posCorrectionM" in summary));
  assert.ok(!("localResponseMs" in summary));
});
