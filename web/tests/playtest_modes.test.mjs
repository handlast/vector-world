import test from "node:test";
import assert from "node:assert/strict";
import * as menu from "../playtest_modes.js";

test("every roster, player or director, enters the same real Ward", () => {
  for (const fighter of ["gojo", "sukuna", "yuta"]) for (const play of ["1","0"]) {
    const url = new URL(menu.wardMatchUrl(fighter, play, true), "https://arena.invalid");
    assert.equal(url.searchParams.get("scene"), "shibuya_ward_2025");
    assert.equal(url.searchParams.get("fighter"), fighter);
    assert.equal(url.searchParams.get("play"), play);
    assert.equal(url.searchParams.get("diag"), "1");
  }
});
test("developer links preserve old course, procedural city and both station-front routes", () => {
  const urls = menu.LAB_MODES.map(m=>m.url);
  for (const link of ["/?scene=tokyo_10km&play=1","/?scene=rift_7000&play=1","/?scene=shibuya_scramble&play=0","/?scene=shibuya_scramble&fighter=yuta&play=1"]) assert.ok(urls.includes(link));
});

test("ward launcher preserves explicit normal maps only on opt in", () => {
  for (const flag of [undefined,false,true]) for (const diag of [false,true]) {
    const url = new URL(menu.wardMatchUrl("yuta","0",diag,flag), "https://arena.invalid");
    assert.equal(url.searchParams.get("diag"),diag ? "1" : null);
    assert.equal(url.searchParams.get("surfaceNormals"),flag ? "1" : null);
  }
});
