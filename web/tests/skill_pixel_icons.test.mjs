import assert from "node:assert/strict";
import { test } from "node:test";
import { skillPixelIds, skillPixelMarkup } from "../skill_pixel_icons.js";

const geometry = id => [...skillPixelMarkup(id).matchAll(/ d="([^"]+)"/g)].map(m => m[1]).join("");

test("all player skills, built-in loadout choices, and domain states have recognizable pixel grids", () => {
  const surfaces = [
    "dismantle", "cleave", "lapse_blue", "reversal_red", "hollow_purple",
    "unlimited_purple", "black_flash", "fuga_flame", "unlimited_void",
    "malevolent_shrine", "world_cutting_slash", "rct", "basic_attack", "dash",
    "starfall_meteor", "merlin_fire_infusion", "electric_infusion", "multicast_split",
    "impact_push", "impact_pull", "block_chip", "expiry_signal", "domain_ready",
    "domain_active", "domain_burnout", "domain_recovery", "domain_strain",
    "cursed_energy", "nearly_infinite",
  ];
  const fallback = geometry("unknown");
  const unique = new Set();
  for (const id of surfaces) {
    assert.ok(skillPixelIds.includes(id), id);
    const shape = geometry(id);
    assert.ok(shape && shape !== fallback, id);
    assert.ok(!unique.has(shape), id); // distinct even before applying color
    unique.add(shape);
  }
});

test("pixel SVG uses a self-contained integer grid and safe accessible labels", () => {
  for (const id of skillPixelIds) {
    const markup = skillPixelMarkup(id);
    assert.match(markup, /viewBox="0 0 12 12".*shape-rendering="crispEdges"/);
    assert.match(markup, /aria-hidden="true"/);
    const dims = [...markup.matchAll(/M(\d+) (\d+)h(\d+)v1h-(\d+)z/g)];
    assert.ok(dims.length > 5, id);
    for (const [,x,y,width,back] of dims) {
      assert.ok(+x + +width <= 12 && +y < 12 && width === back, id);
    }
  }
  assert.equal(geometry("unknown-type"), geometry("unknown"));
  const label = skillPixelMarkup("unknown-type", { label: '未识别"><script>&' });
  assert.match(label, /role="img" aria-label="未识别&quot;&gt;&lt;script&gt;&amp;"/);
  assert.doesNotMatch(label, /<script>/);
});
