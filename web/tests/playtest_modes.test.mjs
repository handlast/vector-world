import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

let PLAYTEST_MODES, DIRECT_PREVIEWS, SCOPE_DISCLOSURE;
try {
  ({ PLAYTEST_MODES, DIRECT_PREVIEWS, SCOPE_DISCLOSURE } = await import("../playtest_modes.js"));
} catch {
  const code = readFileSync(new URL("../playtest_modes.js", import.meta.url), "utf8");
  ({ PLAYTEST_MODES, DIRECT_PREVIEWS, SCOPE_DISCLOSURE } = await import(
    `data:text/javascript;base64,${Buffer.from(code).toString("base64")}`
  ));
}

test("unified playtest hub exposes all 5 required modes with honest scope labels", () => {
  assert.equal(PLAYTEST_MODES.length, 5);
  const byId = new Map(PLAYTEST_MODES.map((m) => [m.id, m]));
  assert.equal(byId.get("shibuya_ward_fps")?.url, "/?scene=shibuya_ward_2025&play=1");
  assert.equal(byId.get("scramble_bvb_director")?.url, "/?scene=shibuya_scramble&play=0");
  assert.equal(byId.get("scramble_bvb_director")?.cameraRole, "spectator_director");
  assert.equal(byId.get("scramble_bvb_director")?.play, false);
  assert.equal(byId.get("yuta_rika_vs_sukuna")?.url, "/?scene=shibuya_scramble&fighter=yuta&play=1");
  assert.equal(byId.get("tokyo_10km_procedural")?.url, "/?scene=tokyo_10km&play=1");
  assert.equal(byId.get("rift_7km_dismantle")?.url, "/?scene=rift_7000&play=1");

  assert.match(SCOPE_DISCLOSURE, /程序生成都市/);
  assert.match(SCOPE_DISCLOSURE, /新宿全城/);
  assert.match(SCOPE_DISCLOSURE, /虎杖最终版/);
  assert.ok(DIRECT_PREVIEWS.length >= 3);
});
