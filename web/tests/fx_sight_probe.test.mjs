import test from "node:test";
import assert from "node:assert/strict";
import * as moduleNs from "node:module";

if (typeof moduleNs.registerHooks === "function") {
  moduleNs.registerHooks({
    resolve(specifier, context, next) {
      return specifier === "three"
        ? { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true }
        : next(specifier, context);
    },
  });
}

const THREE = await import("three");
const { captureFxSightProbe } = await import("../arena/fx_sight_probe.js");

function makeOccludedOverlapRig() {
  const camera = new THREE.PerspectiveCamera(60, 1, 0.1, 100);
  camera.position.set(0, 0, 0);
  camera.lookAt(0, 0, -5);
  camera.updateMatrixWorld(true);

  const redMesh = new THREE.Mesh(
    new THREE.BoxGeometry(2.2, 2.2, 0.1),
    new THREE.MeshBasicMaterial({ color: 0xff2020 }),
  );
  redMesh.position.set(0, 0, -4);

  const blueMesh = new THREE.Mesh(
    new THREE.BoxGeometry(2.2, 2.2, 0.1),
    new THREE.MeshBasicMaterial({ color: 0x2040ff }),
  );
  blueMesh.position.set(0, 0, -6);

  // Simulated framebuffer: red is closer to camera and completely occludes blue.
  let currentColor = [16, 16, 16];
  const renderFrame = () => {
    if (redMesh.visible) currentColor = [255, 32, 32];
    else if (blueMesh.visible) currentColor = [32, 64, 255];
    else currentColor = [16, 16, 16];
  };

  const gl = {
    drawingBufferWidth: 64,
    drawingBufferHeight: 64,
    RGBA: 6408,
    UNSIGNED_BYTE: 5121,
    readPixels(_x, _y, w, h, _fmt, _type, out) {
      for (let i = 0; i < w * h; i++) {
        out[i * 4] = currentColor[0];
        out[i * 4 + 1] = currentColor[1];
        out[i * 4 + 2] = currentColor[2];
        out[i * 4 + 3] = 255;
      }
    },
  };
  const renderer = {
    domElement: { width: 64, height: 64 },
    getContext: () => gl,
  };

  return { camera, redMesh, blueMesh, renderer, renderFrame };
}

test("overlapping FX A/B attribution is invariant to detection order", () => {
  const { camera, redMesh, blueMesh, renderer, renderFrame } = makeOccludedOverlapRig();

  const runOrder = (fxRoots) => {
    const out = captureFxSightProbe({
      renderer,
      camera,
      renderFrame,
      fxRoots,
      pixelProbe: true,
      pixelAb: true,
    });
    const byKind = {};
    for (const it of out.layer1_three_fx) {
      byKind[it.kind] = {
        attribution: it.attribution,
        confirmed: it.ab?.confirmed ?? null,
        delta_max: it.ab?.delta_max ?? null,
        rgb: it.px?.rgb ?? null,
      };
    }
    return byKind;
  };

  const blueOnly = runOrder([{ kind: "blue_back", root: blueMesh }]);
  const redThenBlue = runOrder([
    { kind: "red_front", root: redMesh },
    { kind: "blue_back", root: blueMesh },
  ]);
  const blueThenRed = runOrder([
    { kind: "blue_back", root: blueMesh },
    { kind: "red_front", root: redMesh },
  ]);

  assert.equal(blueOnly.blue_back.confirmed, false);
  assert.equal(blueOnly.blue_back.attribution, "no_pixel_change_occluded_or_invisible");
  assert.equal(blueOnly.blue_back.delta_max, 0);

  assert.equal(redThenBlue.red_front.confirmed, true);
  assert.equal(redThenBlue.red_front.attribution, "pixel_delta_confirmed");
  assert.equal(redThenBlue.blue_back.confirmed, false);
  assert.equal(redThenBlue.blue_back.attribution, "no_pixel_change_occluded_or_invisible");
  assert.equal(redThenBlue.blue_back.delta_max, 0);

  // Swapping detection order MUST produce identical results for both FX.
  assert.deepEqual(blueThenRed.red_front, redThenBlue.red_front);
  assert.deepEqual(blueThenRed.blue_back, redThenBlue.blue_back);
  assert.equal(redMesh.visible, true);
  assert.equal(blueMesh.visible, true);
});
