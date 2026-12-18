import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

registerHooks({ resolve(name, ctx, next) {
  return name === "three"
    ? { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true }
    : next(name, ctx);
}});
const { Scene } = await import("three");
const { BlueResolutionFx } = await import("../blue_resolution_fx.js");
const { makeBlueCompression } = await import("../blue_compression_fx.js");

const burst = { seq: 1, kind: "detonated", point: [-8, 1.6, 3], field_id: null, radius: 5.5, field_radius: 0 };
const expiry = { ...burst, kind: "expired", field_id: "blue-2", radius: 0, field_radius: 2.4 };

test("Blue tap pulls inward, snaps to a world-space shell once, never exceeds reported radius, retires", () => {
  const scene = new Scene(), fx = new BlueResolutionFx(scene);
  fx.sync([burst], new Map());
  const item = fx.active[0];
  assert.deepEqual(item.group.position.toArray(), burst.point);
  const start = item.flow.root.scale.x;
  fx.update(.08);
  assert.ok(item.flow.root.scale.x < start);
  assert.equal(item.front.visible, false);
  fx.update(.08);
  assert.equal(item.phase, "burst");
  assert.equal(item.flow.root.visible, false);
  assert.ok(item.front.visible && item.front.material.depthTest && !item.front.material.depthWrite);
  const radius = item.front.scale.x;
  fx.update(.08);
  assert.ok(item.front.scale.x > radius);
  let disposed = 0;
  item.shards.addEventListener("dispose", () => ++disposed);
  for (let i = 0; i < 20; ++i) {
    fx.sync([burst], new Map());
    fx.update(.04);
    assert.ok(item.front.scale.x <= burst.radius);
  }
  assert.equal(disposed, 1);
  assert.equal(scene.children.length, 0);
  assert.equal(fx.diagnostics.detonated, 1);
});

test("Blue expiry inherits actual field and contracts without a second explosion; reset allows a new round", () => {
  const scene = new Scene(), fx = new BlueResolutionFx(scene);
  const flow = makeBlueCompression(true);
  flow.root.position.set(3, 2, 1);
  scene.add(flow.root);
  const orbs = new Map([[expiry.field_id, { flow }]]);
  fx.sync([expiry], orbs);
  assert.equal(orbs.size, 0);
  assert.equal(scene.children.length, 1);
  assert.equal(fx.active[0].flow, flow);
  assert.deepEqual(flow.root.getWorldPosition(flow.root.position.clone()).toArray(), expiry.point);
  let scale = expiry.field_radius;
  for (let i = 0; i < 9; ++i) {
    fx.update(.04);
    assert.equal(fx.diagnostics.phase, "collapse");
    assert.ok(flow.root.scale.x < scale);
    assert.equal(fx.active[0].front, undefined);
    scale = flow.root.scale.x;
  }
  fx.update(.08);
  assert.equal(scene.children.length, 0);
  fx.clear();
  fx.sync([{ ...burst, field_id: expiry.field_id, field_radius: 2.85 }], orbs);
  assert.equal(fx.active[0].flow.root.scale.x, 2.85);
  fx.clear();
  assert.equal(scene.children.length, 0);
});

test("Blue never fabricates a burst from missing fields, fusion or malformed receipts", () => {
  const fx = new BlueResolutionFx(new Scene());
  const orbs = new Map([["blue-2", { flow: makeBlueCompression(true) }]]);
  fx.sync(undefined, orbs);
  fx.sync([{ ...burst, kind: "fusion" }, { ...burst, point: [0, NaN, 1] }, { ...burst, radius: 0 }], orbs);
  fx.sync([], new Map());
  assert.equal(orbs.size, 1);
  assert.equal(fx.diagnostics.active, 0);
});

test("carrier contact pops without detonating an anchor; pierce is smaller and never replayed", () => {
  const scene = new Scene(), fx = new BlueResolutionFx(scene);
  const flow = makeBlueCompression(true), orbs = new Map([["persist", {flow}]]);
  const hits = [{...burst,field_id:"persist",kind:"pierce"}, {...burst,seq:2,kind:"impact"}];
  fx.sync(hits,orbs);
  fx.sync(hits,orbs);
  assert.equal(fx.diagnostics.contacts,2);
  assert.equal(fx.diagnostics.detonated,0);
  assert.equal(orbs.get("persist").flow,flow);
  assert.equal(fx.lightPulse,null);
  fx.update(.075);
  assert.equal(fx.lightPulse,fx.active[1]);
  assert.ok(fx.active[0].radius < fx.active[1].radius);
  for (let i=0; i<12; ++i) fx.update(.08);
  assert.equal(fx.lightPulse,null);
  assert.equal(scene.children.length,0);
});
