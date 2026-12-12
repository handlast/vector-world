import assert from "node:assert/strict";
import test from "node:test";
import { AdaptationWheelMotion, readMahoragaAdaptation } from "../mahoraga_adaptation.js";

const mob = (turn_seq, last_family = "slash", families = [{ id: "slash", stacks: 1, immune: false }], id = "maho") => ({
  id, preset: "mahoraga", adaptation: { turn_seq, last_family, families },
});
const frame = (...args) => readMahoragaAdaptation(mob(...args));
const settle = (rig) => { for (let i = 0; i < 8; i += 1) rig.step(0.06); };

test("the adaptation display uses actual structured family and immunity, never guesses from a WHEEL tag", () => {
  assert.equal(readMahoragaAdaptation({ id: "older", preset: "mahoraga", tags: ["WHEEL 4/4"] }), null);
  assert.equal(readMahoragaAdaptation({ ...mob(1), preset: "colossus" }), null);
  assert.equal(frame(0, null, []).focus, null);
  const actual = frame(5, "world_slash", [
    { id: "slash", stacks: 4, immune: true },
    { id: "world_slash", stacks: 1, immune: false },
    { id: "unknown_force", stacks: 2, immune: false },
    { id: "not-valid<script>", stacks: 4, immune: true },
    { id: "gravity", stacks: 5, immune: false },
  ]);
  assert.equal(actual.focus.label, "世界斩");
  assert.equal(actual.focus.immune, false);
  assert.equal(actual.families[0].immune, true);
  assert.equal(actual.families[2].label, "unknown force");
  assert.equal(actual.families.length, 3);
});

test("a stage actually turns the wheel and highlights it once; repeated snapshots don't replay it", () => {
  const rig = new AdaptationWheelMotion();
  rig.sync(frame(0, null, []));
  const before = rig.diagnostics;
  rig.step(0.05);
  assert.deepEqual(rig.diagnostics, before);
  rig.sync(frame(1));
  assert.equal(rig.turning, true);
  rig.step(0.05);
  assert.ok(rig.rotation > 0 && rig.rotation < Math.PI / 4);
  assert.ok(rig.pulse > 0);
  for (let i = 0; i < 8; i += 1) { rig.sync(frame(1)); rig.step(0.05); }
  assert.equal(rig.rotation, Math.PI / 4);
  assert.equal(rig.pulse, 0);
  assert.equal(rig.turning, false);
  rig.sync(frame(1, "force", [{ id: "force", stacks: 1, immune: false }]));
  rig.step(0.05);
  assert.equal(rig.rotation, Math.PI / 4, "updating a HUD label is not a wheel event");
  assert.equal(rig.pulse, 0);
});

test("late join, round rollback and replacement actors seed a quiet wheel; reduced motion still communicates by light", () => {
  const rig = new AdaptationWheelMotion();
  rig.sync(frame(3));
  assert.equal(rig.rotation, 3 * Math.PI / 4);
  assert.equal(rig.pulse, 0);
  rig.sync(frame(0, null, []));
  assert.equal(rig.rotation, 0);
  assert.equal(rig.turning, false);
  rig.sync(frame(4, "slash", [{ id: "slash", stacks: 4, immune: true }], "replacement"));
  assert.equal(rig.rotation, Math.PI);
  assert.equal(rig.pulse, 0);
  rig.sync(null);
  assert.equal(rig.rotation, 0);

  const reduced = new AdaptationWheelMotion(true);
  reduced.sync(frame(0, null, []));
  reduced.sync(frame(1));
  assert.equal(reduced.rotation, Math.PI / 4);
  reduced.step(0.06);
  assert.equal(reduced.turning, false);
  assert.ok(reduced.pulse > 0);
  settle(reduced);
  assert.equal(reduced.pulse, 0);
});

test("Cleave has its own visible adaptation next to completed projected slashes", () => {
  const actual = frame(5, "adaptive_cut", [
    { id: "slash", stacks: 4, immune: true },
    { id: "adaptive_cut", stacks: 1, immune: false },
  ]);
  assert.equal(actual.focus.label, "自适斩击");
  assert.equal(actual.focus.stacks, 1);
  assert.equal(actual.focus.immune, false);
  assert.equal(actual.families[0].label, "飞行斩击");
  assert.equal(actual.families[0].immune, true);
});
