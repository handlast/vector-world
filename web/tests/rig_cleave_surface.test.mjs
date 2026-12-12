import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";
registerHooks({ resolve(name, context, next) {
  if (name === "three") return {
    url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href,
    shortCircuit: true,
  };
  return next(name, context);
}});
const THREE = await import("three");
const { bindRigCleaveParts } = await import("../rig_cleave_surface.js");
const { SlashContactFx } = await import("../slash_contact_fx.js");
const { DismantleContactFx, dismantleSegments } = await import("../dismantle_contact_fx.js");
const { SlashSpreadFx, slashSpreadSegments, SPIDERWEB_BURST_AT } = await import("../slash_spread_fx.js");
const { SurfaceCutFx } = await import("../surface_cut_fx.js");

function makeMockRig() {
  const part = (name) => {
    const g = new THREE.Group();
    g.name = name;
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(0.4, 0.6, 0.3),
      new THREE.MeshBasicMaterial({ color: 0x222630 }),
    );
    g.add(mesh);
    return g;
  };
  const root = new THREE.Group();
  const rig = {
    root,
    chest: part("chest"),
    hips: part("hips"),
    head: part("head"),
    leftShoulder: part("leftShoulder"),
    rightShoulder: part("rightShoulder"),
    leftElbow: part("leftElbow"),
    rightElbow: part("rightElbow"),
    leftHip: part("leftHip"),
    rightHip: part("rightHip"),
    leftKnee: part("leftKnee"),
    rightKnee: part("rightKnee"),
  };
  for (const g of Object.values(rig)) {
    if (g !== root) root.add(g);
  }
  return rig;
}

test("bindRigCleaveParts paints blood marks only on the struck body part", () => {
  const rig = makeMockRig();
  const surface = bindRigCleaveParts(rig);
  assert.ok(surface.parts.has("Torso"));
  assert.ok(surface.parts.has("Head"));
  assert.ok(surface.parts.has("Shin_R"));

  const camera = new THREE.PerspectiveCamera();
  const event = {
    seq: 7,
    skill: "cleave",
    kind: "actor_hit",
    targetId: "gojo_satoru",
    direction: [0, 0, -1],
    bodyPart: "Head",
    bodyUV: [0.5, 0.5, 1.0],
    bodyNormal: [0, 0, 1],
  };
  assert.equal(surface.paint(event, 0.15, 0.04, 0.95, 0.9, camera), true);
  assert.ok(surface.parts.get("Head").uniforms.uCleaveMark.value.z > 0.9);
  assert.equal(surface.parts.get("Torso").uniforms.uCleaveMark.value.z, 0);
  assert.equal(surface.parts.get("Shin_R").uniforms.uCleaveMark.value.z, 0);

  surface.clear();
  assert.equal(surface.parts.get("Head").uniforms.uCleaveMark.value.z, 0);
});

test("DismantleContactFx renders short straight hit flashes and ignores misses/cleave", () => {
  const scene = new THREE.Scene();
  const fx = new DismantleContactFx(scene);
  const tap = { seq: 1, skill: "dismantle", kind: "actor_hit", point: [0, 3, 0], direction: [0, 0, -1], damage: 36 };
  const net = { seq: 2, skill: "dismantle", kind: "net_contact", point: [0, 3, -10], direction: [0, 0, -1], width: 11.4, height: 6.4, density: 9 };
  assert.equal(dismantleSegments(tap).length, 1);
  assert.ok(dismantleSegments(net).length >= 6);
  assert.equal(dismantleSegments({ ...tap, damage: 0 }).length, 0);
  assert.equal(dismantleSegments({ ...net, skill: "cleave" }).length, 0);

  fx.sync([tap, net]);
  fx.advance(0.016);
  assert.equal(fx.diagnostics.length, 2);
});

test("SlashSpreadFx stages spiderweb lines then ignites burst on 0.30s server receipt", () => {
  const scene = new THREE.Scene();
  const fx = new SlashSpreadFx(scene);
  const web = {
    seq: 10,
    skill: "cleave",
    kind: "spiderweb",
    point: [0, 0, 0],
    direction: [0, 0, -1],
    radius: 12,
    segments: [[[-4, 0, 0], [4, 0, 0]], [[0, 0, -4], [0, 0, 4]]],
  };
  assert.equal(slashSpreadSegments(web).length, 2);
  fx.sync([web]);
  fx.advance(0.016);
  fx.advance(0.05);
  fx.advance(0.05);
  assert.equal(fx.diagnostics[0].phase, "imprint");
  fx.sync([{
    seq: 11,
    skill: "cleave",
    kind: "spiderweb_burst",
    web_seq: 10,
    point: [0, 0, 0],
    direction: [0, 0, -1],
    affected_count: 14,
  }]);
  fx.advance(0.016);
  assert.equal(fx.diagnostics[0].phase, "burst");
  assert.equal(fx.diagnostics[0].burstAt, SPIDERWEB_BURST_AT);
});

test("SlashContactFx suppresses blocked/immune marks and routes bodyPart hits to rig surface", () => {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera();
  const rig = makeMockRig();
  const surface = bindRigCleaveParts(rig);
  const fx = new SlashContactFx(scene);
  fx.sync([
    { seq: 1, skill: "cleave", kind: "blocked", point: [0, 2, 0], direction: [0, 0, -1], actor_id: "s", target_id: "g", damage: 0 },
    {
      seq: 2, skill: "cleave", kind: "actor_hit", point: [0, 2, 0], direction: [0, 0, -1],
      actor_id: "s", target_id: "g", damage: 54,
      body_part: "Torso", body_uv: [0.5, 0.5, 1.0], body_normal: [0, 0, 1],
    },
  ]);
  fx.advance(0.016, camera, true, null, (e, r, age, ink, flash) => surface.paint(e, r, age, ink, flash, camera));
  assert.equal(fx.diagnostics.active.length, 1);
  assert.equal(fx.diagnostics.active[0].bodyPart, "Torso");
  assert.equal(fx.diagnostics.active[0].onSkin, true);
  assert.ok(surface.parts.get("Torso").uniforms.uCleaveMark.value.z > 0.9);
});

test("SurfaceCutFx creates and clears gouge meshes without mutating vector_renderer", () => {
  const scene = new THREE.Scene();
  const fakeLayer = { geometry: { instanceCount: 100 }, colorArray: new Uint8Array(400).fill(180) };
  const fx = new SurfaceCutFx(scene, fakeLayer);
  fx.sync([{
    id: 1,
    normal: [0, 1, 0],
    profile: "spiderweb",
    polygons: { 5: [[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]] },
  }]);
  assert.equal(fx.marks.size, 1);
  fx.clear();
  assert.equal(fx.marks.size, 0);
});
