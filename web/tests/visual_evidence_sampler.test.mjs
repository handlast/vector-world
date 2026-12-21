import assert from "node:assert/strict";
import * as THREE from "three";
import { BondEffects } from "../arena/bond_effects.js";
import { RedResolutionFx } from "../red_resolution_fx.js";
import {
  EvidenceTargetRegistry,
  captureLockedFrameThreePass,
} from "../arena/visual_evidence_sampler.js";

function makeFakeRenderer(drawSceneCb) {
  let currentRt = null;
  let readCount = 0;
  let renderCount = 0;
  return {
    info:{render:{calls:0}},
    renderBufferDirect() { this.info.render.calls++; },
    get stats() {
      return { readCount, renderCount };
    },
    getRenderTarget() {
      return currentRt;
    },
    setRenderTarget(rt) {
      currentRt = rt;
    },
    render(scene, camera) {
      renderCount += 1;
      scene.traverseVisible(obj=>{
        if (obj.isMesh && obj.material.visible && obj.layers.test(camera.layers)) {
          this.renderBufferDirect(camera,scene,obj.geometry,obj.material,obj,null);
        }
      });
      if (currentRt) {
        currentRt._pixels = drawSceneCb(scene, camera, currentRt.width, currentRt.height);
      }
    },
    async readRenderTargetPixelsAsync(rt, x, y, w, h, buf) {
      readCount += 1;
      const src = rt._pixels || new Uint8Array(w * h * 4);
      buf.set(src.subarray(0, buf.length));
      return buf;
    },
  };
}

function paintRect(buf, w, h, x0, y0, x1, y1, rgba) {
  for (let y = y0; y < y1; y++) {
    for (let x = x0; x < x1; x++) {
      const i = (y * w + x) * 4;
      buf[i] = rgba[0];
      buf[i + 1] = rgba[1];
      buf[i + 2] = rgba[2];
      buf[i + 3] = rgba[3];
    }
  }
}

async function testBondEffectsIsolation() {
  const scene = new THREE.Scene();
  const bond = new BondEffects(scene);
  const stateOne = {
    domains: [
      {
        id: "authentic_mutual_love",
        owner: "yuta",
        center: [0, 1.5, 0],
        radius: 14,
        age: 1.0,
        remaining: 10.0,
        barrier_hp: 100,
        max_barrier_hp: 100,
        contacts: ["sukuna"],
      },
    ],
    actors: [
      { id: "yuta", pos: [0, 0, 0], pair: { swords: [[0, 1, 0, 1]], near: -1 } },
      { id: "sukuna", pos: [3, 0, -5] },
    ],
  };
  bond.update(stateOne, "yuta");
  const diag1 = bond.getJacobsLadderDiag();
  assert.ok(bond.mesh && bond.ladderMesh, "Both shared mesh and isolated ladderMesh must exist");
  assert.notEqual(bond.mesh, bond.ladderMesh, "ladderMesh must be separate from shared combat-strokes mesh");
  assert.equal(diag1.count, 7, "Single target ladder should draw 7 vertical pillars into ladderMesh");
  assert.equal(diag1.isolatedTargetOnly, true, "Single contact must be marked isolatedTargetOnly=true");
  assert.equal(bond.mesh.visible, true);
  assert.equal(bond.ladderMesh.visible, true);

  // Toggling ladderMesh must NOT hide shared domain barrier/swords mesh
  bond.ladderMesh.visible = false;
  assert.equal(bond.mesh.visible, true, "Hiding ladderMesh must keep shared mesh visible");
  bond.ladderMesh.visible = true;

  // Two simultaneous contacts -> shared ladderMesh is NOT single-target isolated!
  const stateTwo = {
    ...stateOne,
    domains: [{ ...stateOne.domains[0], contacts: ["sukuna", "gojo"] }],
    actors: [...stateOne.actors, { id: "gojo", pos: [-3, 0, -5] }],
  };
  bond.update(stateTwo, "yuta");
  const diag2 = bond.getJacobsLadderDiag();
  assert.equal(diag2.count, 14);
  assert.equal(diag2.isolatedTargetOnly, false, "Two contacts in shared InstancedMesh must fail-closed isolatedTargetOnly=false");
  console.log("PASS testBondEffectsIsolation");
}

async function testRedResolutionDistinctSlots() {
  const scene = new THREE.Scene();
  const redFx = new RedResolutionFx(scene);
  redFx.sync([
    { skill: "reversal_red", kind: "red_impact", seq: 101, id: "red_a", point: [2, 1.5, -8] },
    { skill: "reversal_red", kind: "red_impact", seq: 102, id: "red_b", point: [-2, 1.5, -9] },
  ]);
  const active = redFx.pool.filter((f) => f.mesh.visible);
  assert.equal(active.length, 2, "Two adjacent Red impacts must occupy two distinct pool slots");
  assert.notEqual(active[0].mesh, active[1].mesh, "Each Red impact must have its own isolated mesh");
  assert.equal(active[0].eventId, "red_a");
  assert.equal(active[1].eventId, "red_b");
  console.log("PASS testRedResolutionDistinctSlots");
}

async function testUnifiedThreePassAndFailClosed() {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(60, 16 / 9, 0.1, 100);
  camera.position.set(0, 1.6, 5);
  camera.lookAt(0, 1.6, -5);
  camera.updateMatrixWorld(true);

  const ladderNode = new THREE.Mesh(new THREE.BoxGeometry(1, 5, 1), new THREE.MeshBasicMaterial());
  ladderNode.position.set(1.5, 1.6, -5);
  scene.add(ladderNode);

  const redFlightNode = new THREE.Mesh(new THREE.BoxGeometry(0.6, 0.6, 0.6), new THREE.MeshBasicMaterial());
  redFlightNode.position.set(-1.5, 1.6, -5);
  scene.add(redFlightNode);

  const registry = new EvidenceTargetRegistry();
  registry.register({
    instanceId: "jacobs_ladder:sukuna",
    skill: "jacobs_ladder",
    phase: "active",
    sourceEventId: "event-1", owner:["cast-A","target-A"],
    node: ladderNode,
    isolatedTargetOnly: true,
    drawnInstances: 7,
  });
  registry.register({
    instanceId: "red_flight:red_1",
    skill: "reversal_red",
    phase: "flight",
    sourceEventId: "event-2", owner:["cast-B","target-B"],
    node: redFlightNode,
    isolatedTargetOnly: true,
    drawnInstances: 1,
  });
  registry.register({
    instanceId: "shared_unisolated:other",
    skill: "jacobs_ladder",
    phase: "active",
    node: ladderNode.clone(),
    sourceEventId: "event-3",
    isolatedTargetOnly: false,
    drawnInstances: 7,
  });

  // Quick observe check
  const qsnap = registry.snapshotQuickObserve(camera, {
    epoch: 1,
    state_seq: 10,
    render_frame_id: 42,
    rendered_terrain_version: 2,
  });
  assert.equal(qsnap.instances.length, 3);
  for (const inst of qsnap.instances) {
    assert.equal(inst.in_frustum_is_not_visible, true, "Must explicitly flag in_frustum_is_not_visible=true");
  }

  const renderer = makeFakeRenderer((sc, cam, w, h) => {
    const buf = new Uint8Array(w * h * 4);
    for (let i = 0; i < w * h; i++) {
      buf[i * 4] = 15;
      buf[i * 4 + 1] = 18;
      buf[i * 4 + 2] = 28;
      buf[i * 4 + 3] = 255;
    }
    if (ladderNode.visible) paintRect(buf, w, h, 80, 12, 92, 60, [255, 215, 110, 255]);
    if (redFlightNode.visible) paintRect(buf, w, h, 24, 28, 38, 42, [245, 50, 60, 255]);
    return buf;
  });

  const sceneMeta = {terrain_provenance:{status:"matched",scene_id:"probe",applied_state_seq:10},epoch:1,state_seq:10,render_frame_id:42,rendered_terrain_version:2};
  const receipts = registry.measureFrame(renderer,camera,scene,sceneMeta,()=>renderer.render(scene,camera));
  const origProjection = camera.projectionMatrix.clone();
  camera.projectionMatrix.elements[0] *= .98;
  assert.equal(registry.snapshotQuickObserve(camera,sceneMeta,receipts).instances[0].mesh_submitted,null);
  camera.projectionMatrix.copy(origProjection);
  const notObserved = registry.snapshotQuickObserve(camera,sceneMeta);
  assert.equal(notObserved.instances[0].mesh_submitted,null);
  assert.equal(registry.snapshotQuickObserve(camera,{...sceneMeta,state_seq:11},receipts).instances[0].mesh_submitted,null);
  assert.equal(registry.snapshotQuickObserve(camera,sceneMeta,receipts).instances[0].mesh_submitted,true);
  // 1. Refuse non-isolated target with ZERO renders and ZERO readbacks
  const capBad = await captureLockedFrameThreePass({
    renderer,
    camera,
    registry, receipts, instanceId: "shared_unisolated:other",
    frameMeta: { epoch: 1, state_seq: 10, render_frame_id: 42, rendered_terrain_version: 2 },
    renderExitToTarget: (rt) => {
      renderer.setRenderTarget(rt);
      renderer.render(scene, camera);
      return rt;
    },
  });
  assert.equal(capBad.pixels, null, "Non-isolated target must return null pixels");
  assert.equal(renderer.stats.renderCount, 1, "Non-isolated target must trigger 0 extra renders");
  assert.equal(renderer.stats.readCount, 0, "Non-isolated target must trigger 0 readbacks");

  // 2. Capture Jacob's Ladder via unified 3-pass
  const capLadder = await captureLockedFrameThreePass({
    renderer,
    camera,
    registry, receipts, instanceId: "jacobs_ladder:sukuna",
    frameMeta: { epoch: 1, state_seq: 10, render_frame_id: 42, rendered_terrain_version: 2 },
    useComposer: true,
    fpsViewmodelIncluded: true,
    renderExitToTarget: (rt) => {
      renderer.setRenderTarget(rt);
      renderer.render(scene, camera);
      return rt;
    },
  });
  assert.ok(capLadder.pixels?.on1_b64 && capLadder.pixels?.off_b64 && capLadder.pixels?.on2_b64);
  assert.equal(capLadder.pixels.on1_b64, capLadder.pixels.on2_b64, "Restore pass ON_2 must match ON_1");
  assert.notEqual(capLadder.pixels.on1_b64, capLadder.pixels.off_b64, "OFF pass must differ from ON_1");
  assert.equal(ladderNode.visible, true, "Node visibility must be restored after 3-pass");
  assert.equal(capLadder.readback_mode, "readRenderTargetPixelsAsync");

  // Same sampler creates origin hashes; the mocked renderer exercises wiring, not WebGL correctness.
  const {createHash} = await import("node:crypto");
  const expected = ["on1_b64","off_b64","on2_b64"].map(k=>createHash("sha256").update(Buffer.from(capLadder.pixels[k],"base64")).digest("hex"));
  assert.deepEqual(capLadder.draw_receipt.hashes,expected);
  assert.equal(capLadder.draw_receipt.identity.scene_id,"probe");
  assert.equal(capLadder.draw_receipt.identity.cast_id,"cast-A");
  assert.equal(capLadder.draw_receipt.identity.target_id,"target-A");
  assert.deepEqual(capLadder.draw_receipt.read_passes.map(x=>x.mode),Array(3).fill("readRenderTargetPixelsAsync"));
  // 3. Capture Reversal Red flight via the EXACT SAME unified 3-pass sampler
  const capRed = await captureLockedFrameThreePass({
    renderer,
    camera,
    registry, receipts, instanceId: "red_flight:red_1",
    frameMeta: { epoch: 1, state_seq: 10, render_frame_id: 42, rendered_terrain_version: 2 },
    useComposer: true,
    fpsViewmodelIncluded: true,
    renderExitToTarget: (rt) => {
      renderer.setRenderTarget(rt);
      renderer.render(scene, camera);
      return rt;
    },
  });
  assert.ok(capRed.pixels?.on1_b64);
  assert.notEqual(capRed.pixels.on1_b64, capRed.pixels.off_b64);
  assert.equal(capRed.pixels.on1_b64, capRed.pixels.on2_b64);
  assert.equal(redFlightNode.visible, true);

  const group = new THREE.Group();
  const child = new THREE.Mesh();
  group.add(child);
  scene.add(group);
  for (const [id, node] of [["a", group], ["b", child]]) {
    registry.register({instanceId:id, sourceEventId:id, node, isolatedTargetOnly:true});
  }
  for (const id of ["a", "b"]) {
    const reject = await captureLockedFrameThreePass({
      registry, instanceId:id, renderer, camera,
      renderExitToTarget: () => assert.fail("Shared node must never be toggled"),
    });
    assert.equal(reject.pixels, null);
  }
  // A duplicate ID must not erase its earlier ownership claim and allow a
  // later alias to capture a shared part.
  registry.clear();
  for (const [id, node] of [["x", child], ["x", redFlightNode], ["y", child]]) {
    registry.register({instanceId:id, sourceEventId:id, node, isolatedTargetOnly:true});
  }
  assert.equal(registry.get("y").isolatedTargetOnly, false);
  registry.clear();
  group.visible = false;
  registry.register({instanceId:"z", sourceEventId:"z", node:child, isolatedTargetOnly:true});
  const hiddenReceipt = registry.measureFrame(renderer,camera,scene,sceneMeta,()=>renderer.render(scene,camera));
  assert.equal(registry.snapshotQuickObserve(camera,sceneMeta,hiddenReceipt).instances[0].mesh_submitted,false);
  assert.equal(registry.snapshotQuickObserve(camera,sceneMeta,receipts).instances[0].mesh_submitted,null);
  child.add(new THREE.Mesh());
  assert.equal(registry.snapshotQuickObserve(camera,sceneMeta,hiddenReceipt).instances[0].mesh_submitted,null);
  child.remove(child.children[0]);
  const before = renderer.stats;
  const hidden = await captureLockedFrameThreePass({
    registry, instanceId:"z", renderer, camera, frameMeta:sceneMeta, receipts:hiddenReceipt,
    renderExitToTarget: () => assert.fail("Hidden ancestor prevents submission"),
  });
  assert.equal(hidden.mesh_submitted, false);
  assert.equal(hidden.pixels, null);
  assert.deepEqual(renderer.stats, before);
  console.log("PASS testUnifiedThreePassAndFailClosed");
}

await testBondEffectsIsolation();
await testRedResolutionDistinctSlots();
await testUnifiedThreePassAndFailClosed();
console.log("ALL_NODE_VISUAL_EVIDENCE_TESTS_PASSED");
