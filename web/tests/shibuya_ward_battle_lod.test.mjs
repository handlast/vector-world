import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
let ShibuyaWardBattleLod;
try {
  ({ ShibuyaWardBattleLod } = await import("../arena/shibuya_ward_battle_lod.js"));
} catch {
  const code = readFileSync(new URL("../arena/shibuya_ward_battle_lod.js", import.meta.url), "utf8");
  ({ ShibuyaWardBattleLod } = await import(`data:text/javascript;base64,${Buffer.from(code).toString("base64")}`));
}

function makeFakeLayer(cap = 64) {
  return {
    capacity: cap,
    posArray: new Float32Array(cap * 3),
    colorArray: new Uint8Array(cap * 4),
    posAttr: { needsUpdate: false },
    surveyCovered: null,
  };
}

function makeFakeRenderer() {
  const exposed = new Map();
  return {
    exposed,
    chunkGroups: new Map([["0,0", {}]]),
    damagedMap: new Map(),
    clear() { exposed.clear(); },
    loadManifest() {},
    applyDelta(d) {
      for (const [k, v] of Object.entries(d.damaged || {})) this.damagedMap.set(k, v);
    },
    setBuildingExposed(id, flag) {
      exposed.set(id, flag);
    },
  };
}

function makeVec1Packet(full, total, deltaIndices = []) {
  const buf = new ArrayBuffer(24 + deltaIndices.length * 4);
  const u32 = new Uint32Array(buf);
  u32[0] = 0x31434556;
  u32[1] = full ? 1 : 0;
  u32[2] = total;
  u32[3] = full ? total : deltaIndices.length;
  for (let i = 0; i < deltaIndices.length; i += 1) u32[6 + i] = deltaIndices[i];
  return buf;
}

test("ShibuyaWardBattleLod hides intact shell and unmasks VEC1 voxels on live damage & reload", () => {
  const layer = makeFakeLayer(40);
  // Mark all 40 voxels visible initially (alpha=255)
  for (let i = 0; i < 40; i += 1) layer.colorArray[i * 4 + 3] = 255;
  const renderer = makeFakeRenderer();
  const lod = new ShibuyaWardBattleLod(layer, renderer);

  lod.reset({
    region: "shibuya-ward-13113",
    data_version: "plateau-2025-n03-2025-v1",
    ward_area_km2: 15.11,
    focus_chunk: [0, 0],
    active_battle_chunks: ["0,0"],
    skyline: [],
    featured_landmarks: [],
    damaged: {},
    battle_ownership: {
      floor_count: 10,
      pool_capacity: 40,
      parts: [
        { bldg_id: "bldg_A", chunk_key: "0,0", start: 10, stop: 25, damaged: false },
        { bldg_id: "bldg_B", chunk_key: "0,0", start: 25, stop: 40, damaged: false },
      ],
    },
  });

  // Full VEC1 baseline sync: both buildings intact -> VEC1 masked (surveyCovered=1), shells shown (exposed=false)
  lod.sync(makeVec1Packet(true, 40));
  assert.equal(renderer.exposed.get("bldg_A"), false);
  assert.equal(renderer.exposed.get("bldg_B"), false);
  assert.equal(layer.surveyCovered[12], 1);
  assert.equal(layer.surveyCovered[30], 1);

  // Simulate live breach on voxel 12 inside bldg_A (alpha -> 0)
  layer.colorArray[12 * 4 + 3] = 0;
  lod.sync(makeVec1Packet(false, 40, [12]));
  assert.equal(renderer.exposed.get("bldg_A"), true, "Damaged building shell must hide immediately");
  assert.equal(layer.surveyCovered[12], 0, "Damaged building VEC1 voxels must unmask");
  assert.equal(renderer.exposed.get("bldg_B"), false, "Unaffected building shell must remain visible");
  assert.equal(layer.surveyCovered[30], 1);

  // Simulate chunk reload where backend ledger marks bldg_A as damaged: true
  lod.applyDelta({
    focus_chunk: [0, 0],
    active_battle_chunks: ["0,0"],
    damaged: { bldg_A: 0.25 },
    battle_ownership: {
      floor_count: 10,
      pool_capacity: 40,
      parts: [
        { bldg_id: "bldg_A", chunk_key: "0,0", start: 10, stop: 25, damaged: true },
        { bldg_id: "bldg_B", chunk_key: "0,0", start: 25, stop: 40, damaged: false },
      ],
    },
  });
  lod.sync(makeVec1Packet(true, 40));
  assert.equal(renderer.exposed.get("bldg_A"), true, "Reloaded damaged building must stay exposed, never healed");
  assert.equal(layer.surveyCovered[12], 0);
  assert.equal(renderer.exposed.get("bldg_B"), false);
});

test("active ward walls use real vectors and stale slots never hide a replacement building", () => {
  const layer = makeFakeLayer(32);
  const renderer = makeFakeRenderer();
  const lod = new ShibuyaWardBattleLod(layer, renderer);
  const ownership = id => ({ pool_capacity: 32, floor_count: 4, parts: [
    { bldg_id: id, is_scramble: false, start: 4, stop: 12, damaged: false },
    { bldg_id: "station", is_scramble: true, start: 12, stop: 16, damaged: false }
  ]});
  lod.reset({ battle_ownership: ownership("west") });
  lod.sync(makeVec1Packet(true, 32));
  assert.equal(renderer.exposed.get("west"), true);
  assert.equal(layer.surveyCovered[9], 0);
  assert.equal(layer.surveyCovered[12], 1);
  lod.applyDelta({ battle_ownership: ownership("east") });
  lod.sync(makeVec1Packet(true, 32));
  assert.equal(renderer.exposed.get("west"), false);
  assert.equal(renderer.exposed.get("east"), true);
  lod.reset(null);
  assert.equal(lod.diagnostics, null);
  assert.equal(renderer.exposed.size, 0);
});

test("ward boundary warning follows the real polygon, including its closing edge", () => {
  const renderer = makeFakeRenderer();
  const lod = new ShibuyaWardBattleLod(makeFakeLayer(), renderer);
  assert.equal(lod.nearBoundary(0, 0), false);
  renderer.manifest = { ward_boundary_ring: [[0,0], [200,0], [200,200], [0,200]] };
  assert.equal(lod.nearBoundary(5, 100), true);
  assert.equal(lod.nearBoundary(100, 196), true);
  assert.equal(lod.nearBoundary(100, 100), false);
});

test("a mounted open interior exposes live aperture geometry without damage", () => {
  const layer = makeFakeLayer(32);
  const renderer = makeFakeRenderer();
  const lod = new ShibuyaWardBattleLod(layer, renderer);
  lod.reset({ battle_ownership: { pool_capacity: 32, floor_count: 0, parts: [
    { bldg_id: "qfront", tier: "destructible_entity", is_scramble: true,
      live_apertures: true, start: 0, stop: 8, damaged: false },
    { bldg_id: "station", tier: "destructible_entity", is_scramble: true,
      start: 8, stop: 16, damaged: false },
  ] } });
  lod.sync(makeVec1Packet(true, 32));
  assert.equal(renderer.exposed.get("qfront"), true);
  assert.equal(layer.surveyCovered[3], 0);
  assert.equal(renderer.exposed.get("station"), false);
  lod.applyDelta({ battle_ownership: { pool_capacity: 32, floor_count: 0, parts: [
    { bldg_id: "station", tier: "destructible_entity", is_scramble: true,
      start: 0, stop: 8, damaged: false },
  ] } });
  lod.sync(makeVec1Packet(true, 32));
  assert.equal(renderer.exposed.get("qfront"), false);
  assert.equal(layer.surveyCovered[3], 1);
});
