import test from "node:test";
import assert from "node:assert/strict";
import { firstPersonFov, orbitInputEnabled } from "../camera_mode_policy.js";

test("only orbit and cinematic accept free camera input", () => {
  for (const mode of ["fixed", "player", "spectate"]) assert.equal(orbitInputEnabled(mode), false);
  for (const mode of ["cinematic", "orbit"]) assert.equal(orbitInputEnabled(mode), true);
});

test("first-person lenses are stable per orientation", () => {
  assert.equal(firstPersonFov(16 / 9), 59);
  assert.equal(firstPersonFov(9 / 16), 66);
});
