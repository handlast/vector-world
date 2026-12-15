import { registerHooks } from "node:module";
import assert from "node:assert/strict";
import test from "node:test";

const hook = registerHooks({ resolve(specifier, context, nextResolve) {
  return nextResolve(specifier === "three"
    ? new URL("../vendor/three/build/three.module.min.js", import.meta.url).href
    : specifier, context);
} });
const THREE = await import("three");
const { FpsViewmodelPass } = await import("../arena/fps_viewmodel_pass.js");
hook.deregister();

test("player hands clear only depth; spectators retain the original camera attachment", () => {
  const camera = new THREE.PerspectiveCamera(52, 1.9, .1, 420);
  const root = new THREE.Group();
  camera.add(root);
  const pass = new FpsViewmodelPass(camera, root);
  const calls = [];
  const renderer = { autoClear: true,
    clearDepth() { calls.push("depth"); },
    render(scene, eye) {
      assert.equal(this.autoClear, false);
      assert.equal(scene, pass.scene);
      assert.equal(eye, pass.camera);
      assert.equal(eye.fov, 61);
      assert.equal(eye.aspect, 1.3);
      assert.ok(eye.near < camera.near);
      calls.push("draw");
    },
  };
  pass.render(renderer);
  assert.deepEqual(calls, []);
  pass.select(true);
  assert.equal(root.parent, pass.camera);
  camera.fov = 61;
  camera.aspect = 1.3;
  root.visible = false;
  pass.render(renderer);
  assert.deepEqual(calls, []);
  root.visible = true;
  pass.render(renderer);
  assert.deepEqual(calls, ["depth", "draw"]);
  assert.equal(renderer.autoClear, true);
  pass.select(false);
  assert.equal(root.parent, camera);
  pass.render(renderer);
  assert.equal(calls.length, 2);
});
