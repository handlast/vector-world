import assert from "node:assert/strict";
import { test } from "node:test";
import { registerHooks } from "node:module";

registerHooks({
  resolve(source, context, next) {
    if (source === "three") {
      return { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true };
    }
    if (source.startsWith("three/addons/")) {
      return { url: new URL("../vendor/three/examples/jsm/" + source.slice(13), import.meta.url).href, shortCircuit: true };
    }
    return next(source, context);
  },
});

const { PerspectiveCamera, Scene, Vector3 } = await import("three");
const { makeDismantleBlade, dismantleShape, isTravelingSlash, makeProjectileElementArt, projectileArtTraits, SlashContactCursor, SlashContactFx } =
  await import("../slash_contact_fx.js");
const { AnimeCombatRig } = await import("../anime_combat_rig.js");
const { FpsHandRig } = await import("../fps_hand_rig.js");
const contact = (data = {}) => ({
  seq: 1, skill: "dismantle", kind: "actor_hit", actor_id: "s", target_id: "g",
  point: [4, 2, 8], direction: [1, 0, 0], damage: 31, ...data,
});

test("解 has a compact forward cut and bounded wake; 捌 and World Slash do not use its flying mesh", () => {
  assert.ok(isTravelingSlash({ skill: "dismantle", pos: [14, 5, 0] }));
  assert.equal(isTravelingSlash({ skill: "cleave" }), false);
  assert.equal(isTravelingSlash({ skill: "world_cutting_slash", world_slash_lock: [] }), false);
  const blade = makeDismantleBlade(1.5, "#ff7888");
  assert.equal(blade.children.length, 3);
  assert.ok(blade.children.every((child) => child.isMesh));
  assert.equal(blade.getObjectByName("dismantle-aftercut").position.z, -.72);
  for (const child of blade.children) {
    child.geometry.computeBoundingBox();
    const size = child.geometry.boundingBox.getSize(new Vector3()).toArray();
    assert.ok(size[0] >= 1.55 && size[0] < 3.8, size);
    assert.ok(size[1] > 1.8 && size[1] < 3.5, size);
    assert.ok(size[2] <= .24, size);
  }
  const { vertices } = dismantleShape(1.5);
  assert.deepEqual(vertices.slice(0, 3), vertices.slice(3, 6)); // sharp tip
  assert.deepEqual(vertices.slice(-6, -3), vertices.slice(-3)); // sharp tip
  const midpoint = vertices.slice(9 * 6, 9 * 6 + 3);
  const chordY = (vertices[1] + vertices.at(-5)) / 2;
  assert.ok(midpoint[1] - chordY > .65); // a bowed edge, not a diagonal strip

});


test("thermal tongues and electrical forks are different local geometry from authoritative payloads", () => {
  assert.deepEqual(projectileArtTraits({color: "#f00",loadout:{payloads:[null, {attribute:"unsupported"}]}}), {fire:false,electric:false});
  assert.equal(makeProjectileElementArt(1.5, projectileArtTraits({}), true), null);
  const traits = projectileArtTraits({loadout:{payloads:[{attribute:"thermal"},{attribute:"electric"}]}});
  for (const blade of [false,true]) {
    const art = makeProjectileElementArt(1.5, traits, blade);
    assert.ok(art.getObjectByName("element-flame-tongues").isMesh);
    assert.ok(art.getObjectByName("element-electric-forks").isLineSegments);
    art.children.forEach(({ geometry }) => {
      geometry.computeBoundingBox();
      assert.ok(geometry.boundingBox.getSize(new Vector3()).z < 1);
    });
  }
});

test("event replay, malformed and zero-damage hits cannot fabricate a contact", () => {
  const cursor = new SlashContactCursor();
  assert.deepEqual(cursor.consume(undefined), []);
  assert.deepEqual(cursor.consume([contact({ damage: 0 }), contact({ seq: 4, point: [1, 2, NaN] })]), []);
  const real = contact({ seq: 2 });
  assert.equal(cursor.consume([real, real, null, contact()]).length, 2);
  assert.equal(cursor.consume([real, contact()]).length, 0);
  cursor.reset();
  assert.equal(cursor.consume([contact()]).length, 1);
});

test("the two skills each leave one mark; only a confirmed hit carries victim pose weight", () => {
  const fx = new SlashContactFx(new Scene());
  const view = new PerspectiveCamera();
  fx.sync([contact(), contact({ seq: 2, skill: "cleave", target_id: "other", point: [1, 5, -2] })]);
  fx.advance(1, view);
  assert.deepEqual(fx.diagnostics.active.map(({ skill, cuts, pos }) => [skill, cuts, pos]), [
    ["dismantle", 1, [4, 2, 8]],
    ["cleave", 1, [1, 5, -2]],
  ]);
  assert.equal(fx.impactFor("g").skill, "dismantle");
  assert.equal(fx.impactFor("other").skill, "cleave");
  assert.equal(fx.impactFor("s"), null);
  assert.equal(fx.followThroughFor("s").skill, "cleave");
  for (let i = 0; i < 5; i++) fx.advance(1, view);
  assert.equal(fx.diagnostics.active.length, 0);
  fx.sync([contact({ seq: 3, skill: "cleave", kind: "immune", damage: 0 })]);
  fx.advance(1/60, view);
  assert.equal(fx.diagnostics.active.length, 0);
  assert.equal(fx.followThroughFor("s"), null);
  assert.equal(fx.impactFor("g"), null);
  fx.sync([contact({ seq: 4, kind: "terrain_hit", target_id: undefined, damage: 0 })]);
  fx.advance(1/60, view);
  assert.equal(fx.impactFor("g"), null);
  fx.advance(1/60, view, false);
  assert.equal(fx.diagnostics.active.length, 0);
});

test("a victim mark can fit the visible body while keeping the wire collision and exact terrain point", () => {
  const fx = new SlashContactFx(new Scene());
  const camera = new PerspectiveCamera();
  fx.sync([contact(), contact({ seq: 2, kind: "terrain_hit", target_id: undefined, damage: 0 })]);
  fx.advance(1/60, camera, true, () => [1, 5, 7]);
  const [victim, terrain] = fx.diagnostics.active;
  assert.deepEqual(victim.point, [4, 2, 8]);
  assert.deepEqual(victim.pos, [1, 5, 7]);
  assert.deepEqual(terrain.pos, terrain.point);
  fx.advance(1/60, camera, true, () => false);
  assert.deepEqual(fx.diagnostics.active.map(({ kind }) => kind), ["terrain_hit"]);
});

test("Cleave rig loads an open hand by the shoulder, then chops across and down only upon release", () => {
  const rig = new AnimeCombatRig("ryomen_sukuna", new Scene());
  const state = { id: "s", pos: [0, 0, 0], yaw: 0, scale: 1, pose: "windup",
    skill_windup: { id: "s:1:cleave", skill: "cleave", duration: .40, remaining: .40 } };
  const rightTip = () => rig.root.worldToLocal(rig.cleaveKnifeHand.localToWorld(new Vector3(0, -.2, 0)));
  rig.update(state, null, 1/60);
  const early = rig.rightShoulder.rotation.x;
  rig.update({ ...state, skill_windup: { ...state.skill_windup, remaining: .02 } }, null, 1/60);
  const late = rig.rightShoulder.rotation.x;
  const loaded = rightTip();
  assert.ok(late < early - .6);
  assert.equal(rig.cleaveKnifeHand.visible, true);
  assert.equal(rig.rightHandDefault.visible, false);

  const idle = { ...state, skill_windup: null, pose: "idle" };
  rig.update(idle, null, 1/60);
  assert.equal(rig.cleaveKnifeHand.visible, false);
  assert.equal(rig.rightHandDefault.visible, true);

  const release = { ...idle, skill_release: { ...state.skill_windup, duration: .18, remaining: .07 } };
  // The animation can depict a committed miss without manufacturing a hit.
  rig.update(release, null, 1/60);
  const swept = rightTip();
  assert.ok(swept.x < loaded.x - .6 && swept.y < loaded.y - .45, { loaded, swept });
  assert.equal(rig.cleaveKnifeHand.visible, true);
  rig.update({ ...release, pose: "stun" }, null, 1/60);
  assert.equal(rig.cleaveKnifeHand.visible, false);
  rig.update(idle, null, 1/60, null, false, { followThrough: { skill: "cleave", progress: .4 } });
  assert.equal(rig.cleaveKnifeHand.visible, true);
  rig.dispose();
});

test("Cleave is one short readable score that outlasts the hit pose, not a flying blade or a large X", () => {
  const scene = new Scene();
  const camera = new PerspectiveCamera();
  const fx = new SlashContactFx(scene);
  fx.sync([contact({ skill: "cleave" })]);
  fx.advance(0, camera);
  const group = scene.children.find((child) => child.visible);
  const distinctCuts = group.children.filter((child) => child.visible && child.name !== "cleave-bite-flecks");
  assert.equal(distinctCuts.length, 2); // one short score, body and edge
  const { geometry, material } = distinctCuts[1];
  geometry.computeBoundingBox();
  const size = geometry.boundingBox.getSize(new Vector3());
  assert.ok(size.x > 1.75 && size.x < 2 && size.y < .2);
  const points = geometry.getAttribute("position");
  assert.equal(points.getX(8), 0);
  assert.ok(Math.abs(points.getY(8) + points.getY(9)) < 1e-6);
  const initialOpacity = material.opacity;
  fx.advance(.05, camera);
  assert.ok(material.opacity < initialOpacity);
  assert.ok(fx.impactFor("g").hold > 0);
  fx.advance(.06, camera);
  fx.advance(.04, camera);
  assert.equal(fx.diagnostics.active.length, 1);
  assert.equal(fx.followThroughFor("s"), null);
  assert.equal(fx.impactFor("g"), null);
  fx.advance(.06, camera);
  fx.advance(.03, camera);
  assert.equal(fx.diagnostics.active.length, 0);
});

test("successive confirmed Cleaves pivot once at the same point in four distinct headings", () => {
  const expected = [0, Math.PI / 2, Math.PI / 4, -Math.PI / 4, 0];
  const fx = new SlashContactFx(new Scene());
  const camera = new PerspectiveCamera();
  for (let i = 0; i < expected.length; i++) {
    const seq = 3 * i;
    const actual = contact({ seq: seq + 3, skill: "cleave" });
    fx.sync([
      contact({ seq: seq + 1, skill: "cleave", kind: "blocked", damage: 0 }),
      contact({ seq: seq + 2 }),
      actual, actual,
    ]);
    fx.advance(0, camera);
    const start = fx.diagnostics.active.find((v) => v.seq === actual.seq);
    assert.equal(start.baseHeading, expected[i]);
    assert.equal(start.cuts, 1);
    assert.notEqual(start.roll, start.baseHeading);
    fx.advance(.045, camera);
    fx.advance(.045, camera);
    const settled = fx.diagnostics.active.find((v) => v.seq === actual.seq);
    assert.equal(settled.roll, expected[i]);
    assert.equal(settled.cuts, 1);
    assert.deepEqual(settled.pos, start.pos);
    assert.deepEqual(settled.pos, actual.point);
    for (let n = 0; n < 4; n++) fx.advance(.061, camera);
  }
  fx.reset();
  fx.sync([contact({ skill: "cleave" })]);
  fx.advance(0, camera);
  assert.equal(fx.diagnostics.active[0].baseHeading, 0);
});

test("FPS open knife-hand rises at right then descends across the display without any skill props", () => {
  for (const aspect of [16/9, 9/16]) {
    const camera = new PerspectiveCamera(58, aspect, .05, 100);
    const hands = new FpsHandRig(camera);
    hands.setPreset("ryomen_sukuna");
    hands.setVisible(true);
    const middleTip = () => hands.right.fingers.middle.localToWorld(new Vector3(0, 0, -.102)).project(camera);
    hands.update(1/60, false, { name:"sign_cleave", stage:"windup", progress:.90 });
    assert.ok(middleTip().toArray().every((coordinate)=>Math.abs(coordinate)<1.0), [aspect, middleTip()]);
    const chamber = hands.handMeshes.right;
    hands.update(1/60, false, { name:"sign_cleave", stage:"release", progress:.62 });
    const chop = hands.handMeshes.right;
    assert.ok(chamber.visible && chop.visible, {aspect,chamber,chop});
    assert.ok(chop.mount[0] < chamber.mount[0] && chop.mount[1] < chamber.mount[1]);
    assert.ok(Object.entries(chop.fingerCurl).filter(([f])=>f!=="thumb").every(([,curl])=>curl<.1));
    assert.equal(hands.sealRing.visible, false);
    assert.equal(hands.bfSpark.visible, false);
    hands.update(1/60, false, null);
    assert.equal(hands.renderedGesture, "idle");
  }
});

test("Cleave mark draws above the victim wrist along the same projected ray", () => {
  const fx = new SlashContactFx(new Scene());
  const camera = new PerspectiveCamera(60, 1.7, .05, 180);
  camera.position.set(1, 2, 12);
  camera.lookAt(0, 2, 0);
  camera.updateMatrixWorld();
  const anchor = new Vector3(2, 3, 1);
  const c = contact({ skill:"cleave" });
  fx.sync([c]);
  fx.advance(0, camera, true, () => anchor.toArray());
  const active = fx.diagnostics.active[0];
  const rendered = new Vector3(...active.pos);
  assert.deepEqual(active.point, c.point);
  assert.ok(rendered.distanceTo(camera.position) < anchor.distanceTo(camera.position));
  const projection = rendered.project(camera).sub(anchor.project(camera));
  assert.ok(Math.hypot(projection.x, projection.y) < 1e-9);
});


test("Cleave uses one short contact snap and local edge flecks, then drops into a compact seam", () => {
  const fx = new SlashContactFx(new Scene());
  const camera = new PerspectiveCamera();
  fx.sync([contact({ skill: "cleave" })]);
  fx.advance(0, camera);
  const first = fx.diagnostics.active[0];
  assert.equal(first.cuts, 1);
  assert.equal(first.bite, true);
  assert.ok(fx.impactFor("g").hold > 1.3);
  fx.advance(.03, camera);
  const snap = fx.diagnostics.active[0];
  assert.ok(snap.edgeSpan > first.edgeSpan * 1.5 && snap.edgeSpan < 2);
  assert.deepEqual(snap.point, first.point);
  fx.advance(.05, camera);
  const tail = fx.diagnostics.active[0];
  assert.equal(tail.cuts, 1);
  assert.equal(tail.bite, false);
  assert.ok(tail.edgeOpacity < .38);
  assert.ok(tail.edgeSpan < snap.edgeSpan);
  assert.ok(fx.impactFor("g").hold < .7);
  fx.advance(.061, camera);
  fx.advance(.061, camera);
  assert.equal(fx.diagnostics.active.length, 0);

  fx.sync([contact({ seq: 2, skill: "cleave", kind: "blocked", damage: 0 })]);
  fx.advance(0, camera);
  assert.equal(fx.diagnostics.active.length, 0);
  assert.equal(fx.impactFor("g"), null);
});
