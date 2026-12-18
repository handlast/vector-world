import assert from "node:assert/strict";
import test from "node:test";
import { ClothVoxelController, evalClothDisplacement } from "../cloth_voxel_fx.js";

test("Rigid anchor (w=0) never moves; hem (w=1) trails opposite to dash velocity", () => {
  const anchorDisp = evalClothDisplacement({
    worldPos: [0, 1.5, 0],
    clothWeight: 0.0,
    actorVel: [12, 0, 0],
    time: 1.2,
  });
  assert.deepEqual(anchorDisp, [0, 0, 0]);

  const hemDisp = evalClothDisplacement({
    worldPos: [0, 0.3, 0],
    clothWeight: 1.0,
    actorVel: [12, 0, 0],
    time: 1.2,
  });
  // Moving +X -> cloth hem trails toward -X and lifts slightly +Y
  assert.ok(hemDisp[0] < -0.15, `Expected -X trailing, got ${hemDisp[0]}`);
  assert.ok(hemDisp[1] > 0.02, `Expected slight upward lift, got ${hemDisp[1]}`);
});

test("Extreme speed & shockwave stay clamped with zero NaN", () => {
  const ctrl = new ClothVoxelController();
  ctrl.triggerShockwave([0, 0.5, 1.0], 2.5);
  ctrl.updateActor("gojo", [0, 0, 0], 1 / 60);
  const vel = ctrl.updateActor("gojo", [50, 0, 0], 1 / 60); // extreme blink
  ctrl.step(1 / 60);

  const disp = evalClothDisplacement({
    worldPos: [0, 0.5, 0],
    clothWeight: 1.0,
    actorVel: vel,
    shockwave: ctrl.shockwave,
    time: ctrl.time,
  });
  const mag = Math.hypot(...disp);
  assert.ok(Number.isFinite(mag) && mag <= 0.451, `Expected clamped displacement <=0.45, got ${mag}`);
});
