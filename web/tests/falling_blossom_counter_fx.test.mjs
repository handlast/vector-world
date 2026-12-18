import test from "node:test";
import assert from "node:assert/strict";
import {registerHooks} from "node:module";
registerHooks({resolve(s, c, next) {
  return s === "three"
    ? {url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true}
    : next(s, c);
}});
const { makeFallingBlossomAura, syncFallingBlossom, advanceFallingBlossom } =
  await import("../falling_blossom_counter_fx.js");

test("guard scales to actor dimensions in one draw and pulses only on a new live counter", () => {
  const aura=makeFallingBlossomAura();
  const actor={pos:[4,3,5],body_height:1.9};
  const {response}=aura.userData.uniforms;
  syncFallingBlossom(aura,actor,3);
  assert.equal(aura.children.length,1);
  assert.ok(aura.children[0].material.forceSinglePass);
  assert.deepEqual(aura.position.toArray(),actor.pos);
  assert.equal(aura.scale.x,.95);
  assert.equal(response.value,0);
  syncFallingBlossom(aura,{...actor,blossom_counter_at:1},3);
  assert.equal(response.value,0);
  syncFallingBlossom(aura,{...actor,blossom_counter_at:3},3);
  assert.equal(response.value,1);
  advanceFallingBlossom(aura,.22);
  syncFallingBlossom(aura,{...actor,blossom_counter_at:3},3.05);
  assert.equal(response.value,0);
});
