import test from "node:test";
import assert from "node:assert/strict";
import { tenShadowsLabels } from "../ten_shadows_status.js";
test("the HUD reports adaptation, actual presence and opportunity without hard HP cutoffs", () => {
  const snap = {mahoraga: {state: "wait_pressure"}, agito: {state: "wait_mahoraga"},
    void_turns: 3, turns_required: 4};
  assert.deepEqual(tenShadowsLabels(snap), ["无量适应 3/4 · 等待战机", "需魔虚罗在场"]);
  assert.deepEqual(tenShadowsLabels({...snap, void_turns: 4, emergency: true}),
    ["无量适应 4/4 · 可迎击结界", "需魔虚罗在场"]);
  assert.deepEqual(tenShadowsLabels(null), ["", ""]);
});
