import assert from "node:assert/strict";
import test from "node:test";
import * as moduleNs from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

// Node 22+ supports registerHooks natively; Node 18 uses --experimental-loader.
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
if (typeof moduleNs.registerHooks === "function") {
  moduleNs.registerHooks({
    resolve(specifier, context, next) {
      if (specifier === "three") {
        return { url: pathToFileURL(path.join(root, "web/vendor/three/build/three.module.min.js")).href, shortCircuit: true };
      }
      if (specifier.startsWith("three/addons/")) {
        return { url: pathToFileURL(path.join(root, "web/vendor/three/examples/jsm/", specifier.slice(13))).href, shortCircuit: true };
      }
      return next(specifier, context);
    },
  });
}

const THREE = await import("three");
const { DomainClashVfx } = await import("../domain_clash_vfx.js");
const { BondEffects } = await import("../arena/bond_effects.js");
const { createAnimeSkyDome } = await import("../anime_shaders.js");
const { captureFxSightProbe } = await import("../arena/fx_sight_probe.js");

function makeSwords(count = 21, cx = -7, cz = 0) {
  const out = [];
  for (let i = 0; i < count; i++) {
    const a = (i / count) * Math.PI * 2;
    const r = 4.5 + (i % 4) * 3.2;
    out.push([i, cx + Math.cos(a) * r, 0, cz + Math.sin(a) * r]);
  }
  return out;
}

function makeYutaState({ clashing = false, contacts = [], domains = null, events = [] } = {}) {
  const yutaId = "yuta_okkotsu-test1";
  const sukunaId = "ryomen_sukuna-test2";
  const defaultDomains = domains ?? [
    {
      id: "authentic_mutual_love",
      owner: yutaId,
      center: [-7, 1.5, 0],
      radius: 24,
      age: 2.0,
      remaining: 10.0,
      opened_at: 0.05,
      barrier_hp: clashing ? 352 : 480,
      max_barrier_hp: 480,
      maintain_hp: 400,
      max_maintain_hp: 400,
      clashing,
      clash_percent: clashing ? 37 : 100,
      contacts: clashing ? [] : contacts,
    },
    ...(clashing ? [{
      id: "malevolent_shrine",
      owner: sukunaId,
      center: [-2, 1.5, 0],
      radius: 200,
      age: 2.0,
      remaining: 10.0,
      opened_at: 0.05,
      barrier_hp: 520,
      max_barrier_hp: 520,
      maintain_hp: 520,
      max_maintain_hp: 520,
      clashing: true,
      clash_percent: 63,
      contacts: [],
    }] : []),
  ];
  return {
    tick: 120,
    world_time: 2.05,
    domain_time: 2.05,
    domains: defaultDomains,
    domain_events: events,
    actors: [
      {
        id: yutaId,
        preset: "yuta_okkotsu",
        pos: [-7, 0, 0],
        yaw: 0,
        body_height: 1.85,
        pair: {
          swords: defaultDomains.some(d => d.id === "authentic_mutual_love") ? makeSwords(21, -7, 0) : [],
          near: 0,
        },
      },
      {
        id: sukunaId,
        preset: "ryomen_sukuna",
        pos: [-2, 0, 0],
        yaw: Math.PI,
        body_height: 2.0,
      },
    ],
  };
}

test("Check A: Yuta solo domain distinguishes inside vs outside shell/otherworld and separates gameplay vs seeded decor swords", () => {
  const scene = new THREE.Scene();
  const vfx = new DomainClashVfx(scene);
  const bond = new BondEffects(scene);
  const sky = createAnimeSkyDome().material;
  const st = makeYutaState({ clashing: false, contacts: [] });

  const camIn = new THREE.PerspectiveCamera(60, 16 / 9, 0.1, 400);
  camIn.position.set(-10, 2.2, 3.5);
  camIn.lookAt(-7, 1.5, 0);

  vfx.sync(st.domains, { authoritative: true, events: [], actors: st.actors, domainTime: st.domain_time });
  for (let i = 0; i < 6; i++) vfx.update(0.2, camIn, sky, null);
  bond.update(st, "", camIn, 1 / 60);

  const diagIn = vfx.getDiagnostics();
  const shellIn = diagIn.manifestations.find(m => m.domain_id === "authentic_mutual_love" && m.manifestation_type === "shell");
  assert.ok(shellIn && shellIn.present && shellIn.visible);
  assert.equal(shellIn.interior, 1);
  assert.ok(sky.uniforms.uLoveWeight.value > 0.5, "Inside camera must activate love twilight sky");

  const bDiag1 = bond.getDomainDiagnostics();
  const sw1 = bDiag1.manifestations.find(m => m.manifestation_type === "sword_field");
  assert.equal(sw1.gameplay_swords_drawn, 21);
  assert.equal(sw1.gameplay_dropped, 0);
  assert.equal(sw1.decor_swords_drawn, 72);
  assert.equal(sw1.decor_dropped, 0);
  assert.ok(sw1.decor_seed > 0);

  // Outside camera: interior flips to 0, decor seed stays deterministic
  const camOut = new THREE.PerspectiveCamera(60, 16 / 9, 0.1, 400);
  camOut.position.set(-42, 12, 14);
  camOut.lookAt(-7, 1.5, 0);
  for (let i = 0; i < 12; i++) vfx.update(0.25, camOut, sky, null);
  bond.update(st, "", camOut, 1 / 60);

  const shellOut = vfx.getDiagnostics().manifestations.find(m => m.domain_id === "authentic_mutual_love" && m.manifestation_type === "shell");
  assert.equal(shellOut.interior, 0);
  assert.ok(sky.uniforms.uLoveWeight.value < 0.05, "Outside camera should not stay in inner otherworld sky");
  const sw2 = bond.getDomainDiagnostics().manifestations.find(m => m.manifestation_type === "sword_field");
  assert.equal(sw2.decor_seed, sw1.decor_seed, "Decor sword graveyard seed must remain fixed per domain instance");
});

test("Check B: Yuta vs Sukuna clash seam matches backend & suppresses Jacob's Ladder; positive contact runs 3-stage ladder", () => {
  const scene = new THREE.Scene();
  const vfx = new DomainClashVfx(scene);
  const bond = new BondEffects(scene);
  const sky = createAnimeSkyDome().material;
  const cam = new THREE.PerspectiveCamera(60, 16 / 9, 0.1, 400);
  cam.position.set(-10, 2.2, 3.5);
  cam.lookAt(-2, 1.5, 0);

  // 1) Clash state: seam present, Jacob's Ladder NOT rendered
  const clashSt = makeYutaState({ clashing: true, contacts: ["ryomen_sukuna-test2"] });
  vfx.sync(clashSt.domains, { authoritative: true, events: [], actors: clashSt.actors, domainTime: clashSt.domain_time });
  vfx.update(0.25, cam, sky, null);
  bond.update(clashSt, "", cam, 1 / 60);

  const vDiag = vfx.getDiagnostics();
  const seams = vDiag.manifestations.filter(m => m.manifestation_type === "clash_seam" && m.present);
  assert.equal(seams.length, 2);
  assert.equal(seams[0].balance, 0.37);
  const swClash = bond.getDomainDiagnostics().manifestations.find(m => m.manifestation_type === "sword_field");
  assert.ok(swClash.decor_stress > 0.1, "Decor sword graveyard must reflect HP/clash stress tremor");
  const ladderClash = bond.getDomainDiagnostics().manifestations.find(m => m.manifestation_type === "jacobs_ladder");
  assert.equal(ladderClash.present, false);
  assert.equal(ladderClash.ladder_stage, "idle");
  assert.equal(ladderClash.drawn_instances, 0);

  // 2) Positive solo trigger: manifest -> pillar -> dissipate -> idle
  const soloHit = makeYutaState({ clashing: false, contacts: ["ryomen_sukuna-test2"] });
  bond.update(soloHit, "", cam, 0.05);
  assert.equal(bond.getDomainDiagnostics().manifestations.find(m => m.manifestation_type === "jacobs_ladder").ladder_stage, "manifest");

  for (let i = 0; i < 6; i++) bond.update(soloHit, "", cam, 0.06);
  const ladderPillar = bond.getDomainDiagnostics().manifestations.find(m => m.manifestation_type === "jacobs_ladder");
  assert.equal(ladderPillar.present, true);
  assert.equal(ladderPillar.ladder_stage, "pillar");
  assert.ok(ladderPillar.scorch_marks_active >= 1, "Pillar impact must stamp ground scorch decal");
  assert.deepEqual(ladderPillar.active_targets, ["ryomen_sukuna-test2"]);

  const soloClear = makeYutaState({ clashing: false, contacts: [] });
  bond.update(soloClear, "", cam, 0.06);
  const ladderDiss = bond.getDomainDiagnostics().manifestations.find(m => m.manifestation_type === "jacobs_ladder");
  assert.equal(ladderDiss.ladder_stage, "dissipate");
  assert.ok(ladderDiss.scorch_marks_active >= 1, "Ground scorch decal must linger & cool during dissipate");

  for (let i = 0; i < 8; i++) bond.update(soloClear, "", cam, 0.06);
  assert.equal(bond.getDomainDiagnostics().manifestations.find(m => m.manifestation_type === "jacobs_ladder").ladder_stage, "idle");
});

test("Check C: Forced shell break shatters vs natural expiry fades; sky restored and zero residual swords", () => {
  const cam = new THREE.PerspectiveCamera(60, 16 / 9, 0.1, 400);
  cam.position.set(-10, 2.2, 3.5);
  cam.lookAt(-7, 1.5, 0);

  // 1) Forced break
  {
    const scene = new THREE.Scene();
    const vfx = new DomainClashVfx(scene);
    const bond = new BondEffects(scene);
    const sky = createAnimeSkyDome().material;
    const activeSt = makeYutaState();
    vfx.sync(activeSt.domains, { authoritative: true, events: [], actors: activeSt.actors, domainTime: 2.0 });
    for (let i = 0; i < 5; i++) vfx.update(0.2, cam, sky, null);
    bond.update(activeSt, "", cam, 0.05);
    assert.ok(sky.uniforms.uLoveWeight.value > 0.5);

    const endSt = makeYutaState({
      domains: [],
      events: [{
        seq: 9,
        kind: "collapse",
        at: 2.1,
        owner: "yuta_okkotsu-test1",
        target: "ryomen_sukuna-test2",
        point: [17, 4.9, 0],
        reason: "shell_broken",
        shell_id: "authentic_mutual_love",
        shell_center: [-7, 1.5, 0],
        shell_radius: 24,
        shell_opened_at: 0.05,
      }],
    });
    vfx.sync(endSt.domains, { authoritative: true, events: endSt.domain_events, actors: endSt.actors, domainTime: 2.1 });
    vfx.update(0.1, cam, sky, null);
    bond.update(endSt, "", cam, 0.1);
    const tails = vfx.getDiagnostics().break_tails;
    assert.ok(tails.length > 0 && tails[0].broken === true, "Forced break must produce shatter break tail");
    // Gameplay swords clear immediately; decorative swords briefly sink into the ground then vanish cleanly.
    assert.equal(bond.getStats().buckets.gameplay_swords.drawn, 0, "Gameplay swords must clear immediately on domain exit");
    assert.ok(bond.getStats().buckets.decor_swords.drawn > 0, "Decor swords should animate sinking transition on exit");

    for (let i = 0; i < 8; i++) bond.update(endSt, "", cam, 0.08);
    assert.equal(bond.mesh.visible, false, "Decor swords must vanish cleanly after exit sinking completes");
    assert.equal(bond.mesh.count, 0);

    for (let i = 0; i < 30; i++) vfx.update(0.2, cam, sky, null);
    assert.ok(sky.uniforms.uLoveWeight.value < 0.01, "Sky must restore cleanly after forced break");
  }

  // 2) Natural expiry
  {
    const scene = new THREE.Scene();
    const vfx = new DomainClashVfx(scene);
    const sky = createAnimeSkyDome().material;
    const activeSt = makeYutaState();
    vfx.sync(activeSt.domains, { authoritative: true, events: [], actors: activeSt.actors, domainTime: 2.0 });
    vfx.update(0.5, cam, sky, null);
    const endSt = makeYutaState({
      domains: [],
      events: [{
        seq: 10,
        kind: "collapse",
        at: 12.0,
        owner: "yuta_okkotsu-test1",
        reason: "expired",
        shell_id: "authentic_mutual_love",
        shell_center: [-7, 1.5, 0],
        shell_radius: 24,
        shell_opened_at: 0.05,
      }],
    });
    vfx.sync(endSt.domains, { authoritative: true, events: endSt.domain_events, actors: endSt.actors, domainTime: 12.0 });
    vfx.update(0.1, cam, sky, null);
    const tails = vfx.getDiagnostics().break_tails;
    assert.ok(tails.every(t => !t.broken), "Natural expiry must not emit violent shell shatter");
    for (let i = 0; i < 30; i++) vfx.update(0.2, cam, sky, null);
    assert.ok(sky.uniforms.uLoveWeight.value < 0.01, "Sky must restore cleanly after natural expiry");
  }
});

test("Check D: Instance over-budget drops decor swords first while preserving ladder/gameplay/shell, and Gojo vs Sukuna does not regress", () => {
  const scene = new THREE.Scene();
  const vfx = new DomainClashVfx(scene);
  const bond = new BondEffects(scene, { capacity: 160 });
  const sky = createAnimeSkyDome().material;
  const cam = new THREE.PerspectiveCamera(60, 16 / 9, 0.1, 400);
  cam.position.set(-10, 2.2, 3.5);
  cam.lookAt(-7, 1.5, 0);

  const st = makeYutaState({ clashing: false, contacts: ["ryomen_sukuna-test2"] });
  vfx.sync(st.domains, { authoritative: true, events: [], actors: st.actors, domainTime: 2.0 });
  vfx.update(0.25, cam, sky, null);
  for (let i = 0; i < 5; i++) bond.update(st, "", cam, 0.06);

  const stats = bond.getStats();
  assert.equal(stats.capacity, 160);
  assert.equal(stats.buckets.jacobs_ladder.dropped, 0, "Jacob's Ladder must not be dropped before decor");
  assert.equal(stats.buckets.gameplay_swords.dropped, 0, "Gameplay swords must not be dropped before decor");
  assert.ok(stats.buckets.decor_swords.dropped > 0, "Decorative swords must absorb budget overflow first");
  assert.equal(vfx.getDiagnostics().manifestations[0].present, true, "Closed shell remains intact under stroke budget cap");

  // Gojo vs Sukuna non-regression
  const gScene = new THREE.Scene();
  const gVfx = new DomainClashVfx(gScene);
  const gSky = createAnimeSkyDome().material;
  const gDomains = [
    { id: "unlimited_void", owner: "gojo-1", center: [-7, 1.5, 0], radius: 24, age: 2.0, remaining: 10.0, opened_at: 0.1, barrier_hp: 480, max_barrier_hp: 480, clashing: true, clash_percent: 50 },
    { id: "malevolent_shrine", owner: "sukuna-1", center: [5, 1.5, 0], radius: 200, age: 2.0, remaining: 10.0, opened_at: 0.1, barrier_hp: 520, max_barrier_hp: 520, clashing: true, clash_percent: 50 },
  ];
  gVfx.sync(gDomains, { authoritative: true, events: [], actors: [], domainTime: 2.1 });
  for (let i = 0; i < 5; i++) gVfx.update(0.2, cam, gSky, null);
  const gDiag = gVfx.getDiagnostics();
  assert.equal(gDiag.active_count, 2);
  assert.ok(gDiag.weights.void > 0.4, "Gojo unlimited_void weight must remain active");
  assert.equal(gDiag.weights.love, 0, "Gojo vs Sukuna must not leak love weight");
  assert.equal(gSky.uniforms.uLoveWeight.value, 0);
  assert.ok(gDiag.manifestations.some(m => m.domain_id === "unlimited_void" && m.manifestation_type === "clash_seam" && m.present));
});

test("Check E: Shared InstancedMesh flags prevent single-entity attribution & overlapping FX A/B is order-invariant", () => {
  const cam = new THREE.PerspectiveCamera(60, 16 / 9, 0.1, 400);
  cam.position.set(0, 1.7, 5);
  cam.lookAt(0, 1.7, 0);
  cam.updateMatrixWorld(true);
  cam.updateProjectionMatrix();

  const red = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ color: 0xff2222 }));
  red.position.set(0, 1.7, 0);
  red.updateMatrixWorld(true);
  const blue = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ color: 0x2244ff }));
  blue.position.set(0, 1.7, -2);
  blue.updateMatrixWorld(true);

  const mockRenderer = {
    domElement: { width: 64, height: 64 },
    getContext() {
      return {
        RGBA: 6408,
        UNSIGNED_BYTE: 5121,
        readPixels(_x, _y, w, h, _f, _t, buf) {
          // Red occludes blue completely when red is visible; blue only shows if red is hidden AND blue is visible.
          const [r, g, b] = red.visible ? [240, 30, 30] : blue.visible ? [30, 60, 240] : [18, 20, 26];
          for (let i = 0; i < w * h * 4; i += 4) {
            buf[i] = r; buf[i + 1] = g; buf[i + 2] = b; buf[i + 3] = 255;
          }
        },
      };
    },
  };

  const run = (roots) => captureFxSightProbe({
    renderer: mockRenderer,
    camera: cam,
    renderFrame: () => {},
    fxRoots: roots,
    pixelProbe: true,
    pixelAb: true,
  });

  const r1 = run([{ kind: "red_front", root: red }, { kind: "blue_occluded", root: blue }]);
  const r2 = run([{ kind: "blue_occluded", root: blue }, { kind: "red_front", root: red }]);

  const byKind = (res) => Object.fromEntries(res.layer1_three_fx.map(x => [x.kind, x.ab.confirmed]));
  assert.deepEqual(byKind(r1), { red_front: true, blue_occluded: false });
  assert.deepEqual(byKind(r2), { red_front: true, blue_occluded: false });

  // Shared InstancedMesh metadata preserved when pixelAb is off
  const inst = new THREE.InstancedMesh(new THREE.BoxGeometry(), new THREE.MeshBasicMaterial(), 16);
  inst.count = 4;
  inst.updateMatrixWorld(true);
  const rShared = captureFxSightProbe({
    renderer: mockRenderer,
    camera: cam,
    renderFrame: () => {},
    fxRoots: [{ kind: "bond_effects", root: inst, sharedInstanced: true, instanceStats: { capacity: 16, requested: 4, drawn: 4, dropped: 0 } }],
    pixelProbe: false,
    pixelAb: false,
  });
  const bondEntry = rShared.layer1_three_fx.find(x => x.kind === "bond_effects");
  assert.equal(bondEntry.shared_instanced, true);
  assert.equal(bondEntry.per_entity_pixel_attribution, false);
});
