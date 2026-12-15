import test from "node:test";
import assert from "node:assert/strict";
import {registerHooks} from "node:module";

registerHooks({resolve(s, c, next) {
  return s === "three"
    ? {url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true}
    : next(s, c);
}});
const {Scene} = await import("three");
const {RedResolutionFx} = await import("../red_resolution_fx.js");

const hit = Object.freeze({seq: 9, id: "r1", skill: "reversal_red", kind: "red_impact",
  target_kind: "actor", point: Object.freeze([2,1,5])});

test("Red only fires once at an explicit server contact; reconnect never replays the deque", () => {
  const scene = new Scene(), fx = new RedResolutionFx(scene);
  fx.sync([{...hit, skill: "lapse_blue"}, {...hit, kind: "purple_fusion"}, {...hit, point: [2, NaN, 8]}]);
  assert.equal(fx.update(.02), null);
  fx.sync([hit]);
  const pulse = fx.update(.05);
  assert.deepEqual(pulse.mesh.position.toArray(), hit.point);
  assert.equal(pulse.mesh.material.depthTest, true);
  assert.equal(pulse.mesh.material.depthWrite, false);
  fx.sync([]);
  fx.sync([hit]);
  assert.equal(fx.diagnostics.impacts, 1);
  assert.equal(fx.update(.56), null);
  assert.equal(fx.diagnostics.active, 0);
  fx.reset([hit]);
  fx.sync([hit]);
  assert.equal(fx.diagnostics.impacts, 0);
  fx.reset();
  fx.sync([hit]);
  assert.equal(fx.diagnostics.impacts, 1);
});

test("Permeable wall vents once and expiry folds inward with no scene-light flash", () => {
  const scene = new Scene(), fx = new RedResolutionFx(scene);
  const wall = {...hit, target_kind: "terrain", kind: "red_pierce"};
  const spent = {...hit, seq: 10, target_kind: "lifetime", kind: "red_expire", point: [8,1,5]};
  fx.sync([wall]);
  assert.ok(fx.update(.03));
  fx.update(.4);
  fx.sync([wall, spent]);
  assert.equal(fx.update(.03), null);
  assert.equal(fx.diagnostics.expiries, 1);
  assert.equal(fx.diagnostics.pierces, 1);
  assert.equal(fx.diagnostics.impacts, 0);
  assert.equal(scene.children.length, 1);
  assert.deepEqual(scene.children[0].position.toArray(), spent.point);
  assert.equal(scene.children[0].material.uniforms.decay.value, true);
  fx.update(.5);
  assert.equal(fx.diagnostics.active, 0);
});

test("Concurrent releases reuse bounded shared geometry and disappear on round reset", () => {
  const scene = new Scene(), fx = new RedResolutionFx(scene);
  fx.sync(Array.from({length: 32}, (_, n) => ({...hit, seq: n+1, id: String(n)})));
  assert.equal(scene.children.length, 6);
  assert.equal(new Set(scene.children.map(m => m.geometry)).size, 1);
  assert.equal(fx.update(.01).seq, 32);
  fx.reset();
  assert.equal(fx.diagnostics.active, 0);
});

test("pressure fragments travel out of the contact face, never flare on a timeout", () => {
  const scene = new Scene(), fx = new RedResolutionFx(scene);
  fx.sync([hit]);
  const {shards} = fx.update(.04);
  const start = shards.scale.x;
  assert.ok(shards.isInstancedMesh && shards.visible && shards.material.depthTest);
  fx.update(.1);
  assert.ok(shards.scale.x > start && shards.scale.x <= 1);
  fx.update(.5);
  fx.sync([{...hit,seq:10,kind:"red_expire"}]);
  assert.equal(shards.visible,false);
});
