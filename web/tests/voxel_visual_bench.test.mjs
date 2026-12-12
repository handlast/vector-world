import assert from "node:assert/strict";
import { registerHooks } from "node:module";

registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "three") {
      return { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true };
    }
    if (specifier.startsWith("three/addons/")) {
      return { url: new URL("../vendor/three/examples/jsm/" + specifier.slice("three/addons/".length), import.meta.url).href, shortCircuit: true };
    }
    return next(specifier, context);
  },
});
import test from "node:test";
const { Scene } = await import("three");
const { VectorArenaRenderer } = await import("../vector_renderer.js");
const { createScreenCavityAoPass, mountVoxelVisualBench } = await import("../voxel_visual_bench.js");

class Element {
  style = {};
  children = [];
  append(...children) { this.children.push(...children); }
  appendChild(child) { this.append(child); }
  addEventListener(event, fn) { this[event] = fn; }
}

test("F9 presets, interrupt and restore, four measured frame intervals", () => {
  globalThis.window = new Element();
  globalThis.document = { body: new Element(), createElement: () => new Element() };
  const vectorRenderer = new VectorArenaRenderer(new Scene());
  const bloom = {};
  const cavityAoPass = createScreenCavityAoPass();
  cavityAoPass.setSize(1600, 900);
  assert.deepEqual(cavityAoPass.uniforms.uResolution.value.toArray(), [1600, 900]);
  const bench = mountVoxelVisualBench({bloom, cavityAoPass, vectorRenderer});
  const panel = document.body.children[0].children[1];
  window.keydown({ key:"F9", preventDefault(){} });
  assert.equal(panel.style.display,"block");
  const [,buttons,start] = panel.children;
  start.click();
  assert.ok(start.disabled);
  assert.equal(bench.shouldUseComposer(false),false);
  for (const layer of [vectorRenderer.envLayer,vectorRenderer.actorLayer,vectorRenderer.cityLayer]) {
    assert.equal(layer.fillMaterial.uniforms.uVoxelBevelAo.value,0);
  }
  buttons.children[1].click();
  assert.equal(start.disabled,false);
  assert.equal(bloom.enabled,false);
  bench.startAutoBenchmark();
  document.hidden = true;
  for (let i=0;i<400;i++) bench.tick(16);
  assert.deepEqual(bench.getLastResults(),[]);
  document.hidden = false;
  for (const dt of [10,20,25,40]) {
    for (let i=0;i<18;i++) bench.tick(100);
    for (let i=0;i<2800/dt;i++) bench.tick(dt);
  }
  assert.deepEqual(bench.getLastResults().map(r=>[r.fps,r.p95Ms]),[[100,10],[50,20],[40,25],[25,40]]);
  assert.equal(bench.getActivePreset().id,"shader_ao_only");
  assert.equal(start.disabled,false);
  assert.equal(cavityAoPass.enabled,false);
  bench.applyPresetById("full_cavity_ao_bloom");
  assert.ok(cavityAoPass.enabled && bloom.enabled);
});
