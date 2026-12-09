import test from "node:test";
import assert from "node:assert/strict";
import { tenShadowsLabels } from "../ten_shadows_status.js";

test("the summon HUD renders thresholds and prerequisites reported by the server", () => {
  const pending = { mahoraga: { threshold: 0.42, state: "ready" },
    agito: { threshold: 0.36, state: "wait_mahoraga" } };
  assert.deepEqual(tenShadowsLabels(pending), ["<42% HP · 已满足", "<36% HP · 需先召魔虚罗"]);
  assert.deepEqual(tenShadowsLabels({ ...pending, mahoraga: { threshold: 0.51, state: "burnout" } }),
    ["<51% HP · 熔断中", "<36% HP · 需先召魔虚罗"]);
  assert.deepEqual(tenShadowsLabels(null), ["", ""]);
});
