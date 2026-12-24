// VW-143: City Destruction Visual & Eye Consistency Audit (Read-Only QA Harness)
// Strictly read-only against production code. Separates:
//   (1) /tw-buildings/city/ appearance preview static contract audit (unconnected destruction -> WAIT_INPUT)
//   (2) Existing real destruction control: ShibuyaWardBattleLod (unit-level)
//   (3) Generic LOD / cross-zone / shadow / submission-vs-visibility oracle (positive + negative cases)
// Timing reported strictly in ms (never FPS).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';
let ShibuyaWardBattleLod;
try {
  ({ ShibuyaWardBattleLod } = await import('../web/arena/shibuya_ward_battle_lod.js'));
} catch {
  const code = fs.readFileSync(new URL('../web/arena/shibuya_ward_battle_lod.js', import.meta.url), 'utf8');
  ({ ShibuyaWardBattleLod } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`));
}

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const readText = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');

const DATA_PATH = 'tools/vw143_city_lod_consistency_data.json';
const fixture = JSON.parse(readText(DATA_PATH));

const results = [];
const record = (id, status, category, elapsedMs, detail) => {
  results.push({
    id,
    status,
    category,
    duration_ms: Number(elapsedMs.toFixed(3)),
    detail,
  });
};

// ---------------------------------------------------------------------------
// Section A: /tw-buildings/city/ static contract audit (unconnected preview)
// ---------------------------------------------------------------------------
{
  const t0 = performance.now();
  const cityRender = readText('web/tw-buildings/city/render.mjs');
  const cityBake = readText('web/tw-buildings/city/bake.mjs');
  const cityReadme = readText('web/tw-buildings/city/README.md');

  const hasHysteresis = cityRender.includes('dist > 76') && cityRender.includes('dist > 84');
  const staticShadowOnce =
    cityRender.includes('const aoBake = bakeDistrictAO(occluders') &&
    cityRender.includes('bakeDistrictSunDepth(occluders, P.sunDir, shadowSize)') &&
    !cityRender.includes('removeOccluder') &&
    !cityRender.includes('invalidateShadow');
  const unconditionalApply =
    cityBake.includes('index.set(arr, o)') &&
    !cityBake.includes('destroyedSet') &&
    !cityBake.includes('hiddenMembers');
  const hasMemberAt = cityBake.includes('const memberAt = (hit) =>');
  const readmeSaysPreviewOnly = cityReadme.includes('No interior floor plans, character collision, destruction, or combat hooks');

  assert.equal(hasHysteresis, true, 'expected 76m/84m LOD hysteresis in city/render.mjs');
  assert.equal(hasMemberAt, true, 'expected memberAt lookup in city/bake.mjs');
  assert.equal(readmeSaysPreviewOnly, true, 'expected README to declare preview-only scope');

  record(
    'city_preview_lod_contract',
    'PASS',
    'city_preview_static',
    performance.now() - t0,
    'Source markers for 76m/84m thresholds and memberAt are present. Actual CPU behavior is in vw143_independent_qa.test.mjs.',
  );
  record(
    'city_preview_real_destruction_hook',
    'WAIT_INPUT',
    'city_preview_static',
    0.0,
    'WAIT_INPUT: /tw-buildings/city/ is exterior preview only; README states no destruction/collision/combat hooks. Occluders, AO, and lightfield originate at creation. Shadow may rebake on preset change with the same static occluders.',
  );
  record(
    'city_preview_bake_sector_naive_lod_risk',
    staticShadowOnce && unconditionalApply ? 'PASS' : 'FAIL',
    'city_preview_static',
    0.0,
    'Verified baseline risk: bakeSector.apply() copies initial lists.macro/lists.detail without destroyed-member filtering, and occluders/shadow/AO have no per-member invalidation.',
  );
}

// ---------------------------------------------------------------------------
// Section B: typed_shape_eye.js static identity check
// ---------------------------------------------------------------------------
{
  const t0 = performance.now();
  const eyeSrc = readText('web/arena/typed_shape_eye.js');
  const fractureLocalOnly = eyeSrc.includes("owner:null,member:null,identity:'frame-local'");
  assert.equal(fractureLocalOnly, true, 'expected fracture records to explicitly mark frame-local identity');
  record(
    'typed_shape_eye_fracture_identity_honesty',
    'PASS',
    'eye_readout_static',
    performance.now() - t0,
    'typed_shape_eye.js marks fracture triangles as owner:null, member:null, identity:frame-local (no forged persistent member IDs).',
  );
}

// ---------------------------------------------------------------------------
// Section C: Real destruction control — ShibuyaWardBattleLod live unit checks
// ---------------------------------------------------------------------------
function makeMockRenderer() {
  return {
    manifest: null,
    chunkGroups: new Map(),
    damagedMap: new Map(),
    exposed: new Map(),
    clear() {
      this.chunkGroups.clear();
      this.damagedMap.clear();
      this.exposed.clear();
    },
    loadManifest(data) {
      this.clear();
      this.manifest = data;
      for (const [id, ratio] of Object.entries(data.damaged || {})) {
        this.damagedMap.set(id, Number(ratio));
      }
      for (const [k, v] of Object.entries(data.chunks || {})) {
        this.chunkGroups.set(k, v);
      }
    },
    applyDelta(delta) {
      if (!delta) return;
      if (delta.damaged) {
        for (const [id, ratio] of Object.entries(delta.damaged)) {
          this.damagedMap.set(id, Number(ratio));
          if (Number(ratio) >= 0.45) this.exposed.set(id, true);
        }
      }
      for (const k of delta.remove || []) this.chunkGroups.delete(k);
      for (const [k, v] of Object.entries(delta.add || {})) this.chunkGroups.set(k, v);
    },
    setBuildingExposed(id, flag) {
      this.exposed.set(id, Boolean(flag));
    },
  };
}

{
  const t0 = performance.now();
  const layer = {
    capacity: 32,
    posArray: new Float32Array(32 * 3),
    colorArray: new Uint8Array(32 * 4),
    posAttr: { needsUpdate: false },
  };
  const renderer = makeMockRenderer();
  const lod = new ShibuyaWardBattleLod(layer, renderer);
  lod.reset({
    region: 'shibuya_ward_2025',
    data_version: 'vw143-control',
    ward_area_km2: 15.11,
    focus_chunk: '0,0',
    active_battle_chunks: ['0,0'],
    chunks: { '0,0': { b: ['b_hit', 'b_unhit'] } },
    damaged: {},
    battle_ownership: {
      pool_capacity: 32,
      floor_count: 4,
      parts: [
        { bldg_id: 'b_hit', start: 4, stop: 12, tier: 'destructible_entity', damaged: false, is_scramble: true },
        { bldg_id: 'b_unhit', start: 12, stop: 20, tier: 'destructible_entity', damaged: false, is_scramble: true },
      ],
    },
  });

  // Initial intact state: both covered by outer shell
  assert.equal(layer.surveyCovered[4], 1);
  assert.equal(layer.surveyCovered[12], 1);

  // Damage b_hit only, evict chunk, reload chunk, verify b_hit stays exposed and b_unhit stays intact
  lod.applyDelta({
    remove: ['0,0'],
    add: { '0,0': { b: ['b_hit', 'b_unhit'] } },
    damaged: { b_hit: 0.65 },
    battle_ownership: {
      pool_capacity: 32,
      floor_count: 4,
      parts: [
        { bldg_id: 'b_hit', start: 4, stop: 12, tier: 'destructible_entity', damaged: true, is_scramble: true },
        { bldg_id: 'b_unhit', start: 12, stop: 20, tier: 'destructible_entity', damaged: false, is_scramble: true },
      ],
    },
  });

  assert.equal(renderer.exposed.get('b_hit'), true, 'damaged b_hit must stay exposed after zone reload');
  assert.equal(layer.surveyCovered[4], 0, 'damaged b_hit VEC1 voxels must be unmasked');
  assert.equal(renderer.exposed.get('b_unhit'), false, 'unhit neighbor must remain unexposed');
  assert.equal(layer.surveyCovered[12], 1, 'unhit neighbor must remain covered/intact');
  assert.equal(renderer.damagedMap.get('b_hit'), 0.65, 'damaged ledger must persist across chunk evict/reload');

  record(
    'control_shibuya_ward_lod_damage_reload',
    'PASS',
    'existing_ward_class_mock_inputs',
    performance.now() - t0,
    'ShibuyaWardBattleLod unit control using mock renderer and bundled remove/add delta: b_hit stays exposed & unmasked; b_unhit remains intact (CPU submission state only, not GPU pixels).',
  );
}

// ---------------------------------------------------------------------------
// Section D: Generic LOD/Shadow/Visibility Oracle (positive + negative cases)
// ---------------------------------------------------------------------------
function simulateConsistentSector(initialMembers, events, mode = 'consistent') {
  const members = new Map(initialMembers.map(m => [m.id, { ...m }]));
  assert.equal(members.size, initialMembers.length, 'duplicate member ID');
  assert.ok(members.size > 0, 'empty member list');
  const zones = new Set(initialMembers.map(m => m.id.split(':')[0]));
  const unloaded = new Set();
  const uniqueHits = new Set();
  const destroyed = new Set();
  const activeOccluders = new Set(initialMembers.filter(m => m.occluder).map(m => m.id));
  const debris = new Map();
  let lodFar = false;
  let visibleMacro = new Set(initialMembers.filter(m => m.tier === 'macro').map(m => m.id));
  let visibleDetail = new Set(initialMembers.filter(m => m.tier === 'detail').map(m => m.id));

  const recomputeDraw = () => {
    visibleMacro = new Set();
    visibleDetail = new Set();
    for (const [id, m] of members.entries()) {
      if (unloaded.has(id.split(':')[0])) continue;
      const skip = mode !== 'naive_unfiltered_lod' && destroyed.has(id);
      if (skip) continue;
      if (m.tier === 'macro') visibleMacro.add(id);
      if (m.tier === 'detail' && !lodFar) visibleDetail.add(id);
    }
  };

  for (const ev of events) {
    if (ev.type === 'hit') {
      const m = members.get(ev.member_id);
      assert.ok(m, `unknown hit member ${ev.member_id}`);
      assert.ok(!unloaded.has(ev.member_id.split(':')[0]), 'hit on unloaded fixture member');
      assert.equal(ev.next_state,'breach_opening','invalid hit outcome');
      uniqueHits.add(ev.member_id);
      {
        m.state = ev.next_state;
        destroyed.add(ev.member_id);
        if (mode !== 'static_occluder_bake') activeOccluders.delete(ev.member_id);
        if (mode === 'collateral_delete_neighbor') {
          for (const [oid, om] of members.entries()) {
            if (oid !== ev.member_id && om.state === 'unhit_neighbor') destroyed.add(oid);
          }
        }
        recomputeDraw();
      }
    } else if (ev.type === 'spawn_debris') {
      assert.ok(destroyed.has(ev.source_member_id), 'debris source not destroyed');
      assert.ok(!debris.has(ev.debris_id), 'duplicate debris ID');
      debris.set(ev.debris_id, { source_member_id: ev.source_member_id, state: 'falling_debris' });
    } else if (ev.type === 'lod_toggle') {
      assert.equal(typeof ev.tier_far,'boolean');
      lodFar = ev.tier_far;
      recomputeDraw();
    } else if (ev.type === 'camera_distance_m') {
      assert.ok(Number.isFinite(ev.value) && ev.value>=0, 'invalid camera distance');
      lodFar = lodFar ? ev.value > 76 : ev.value > 84;
      recomputeDraw();
    } else if (ev.type === 'zone_evict') {
      assert.ok(zones.has(ev.zone) && !unloaded.has(ev.zone),'invalid or repeated zone evict');
      unloaded.add(ev.zone);
      recomputeDraw();
    } else if (ev.type === 'zone_reload') {
      assert.ok(unloaded.delete(ev.zone),'reload without prior eviction');
      recomputeDraw();
    } else if (ev.type === 'camera_cut') {
      recomputeDraw();
    } else {
      assert.fail(`unexpected fixture event: ${ev.type}`);
    }
  }

  assert.ok(uniqueHits.size > 0, 'positive case must actually hit a member');
  assert.equal(unloaded.size,0,'no active zone restored at end of case');
  const farShellOccludesBreach = mode === 'far_shell_mask_over_breach' && destroyed.size > 0;
  const resurrected = [...destroyed].filter(id => visibleMacro.has(id) || visibleDetail.has(id));
  const staleShadows = [...destroyed].filter(id => activeOccluders.has(id));
  const deletedUnhit = [...members.values()]
    .filter(m => m.state === 'unhit_neighbor' && destroyed.has(m.id))
    .map(m => m.id);

  return {
    resurrected_members: resurrected,
    stale_shadow_occluders: staleShadows,
    deleted_unhit_neighbors: deletedUnhit,
    active_debris_linked: [...debris.values()].every(d => members.has(d.source_member_id)),
    far_shell_occludes_breach: farShellOccludesBreach,
  };
}

function validateEvidenceBoundary(ev) {
  // No frame readback is accepted by this offline tool; a supplied boolean must not upgrade it.
  if (ev.claimed_status === 'PIXEL_VISIBLE_PASS' || ev.actual_visible_verified === true) {
    return { ok: false, reason: 'offline_fixture_has_no_verifiable_pixel_readback' };
  }
  if (typeof ev.same_frame_submitted !== 'boolean' || ev.actual_visible_verified !== false) {
    return { ok: false, reason: 'invalid_evidence_boundary' };
  }
  return { ok: true, reason: 'bounded' };
}

for (const c of fixture.positive_cases) {
  const t0 = performance.now();
  const baseMembers = c.initial_members || fixture.positive_cases[0].initial_members;
  const out = simulateConsistentSector(baseMembers, c.events, 'consistent');
  assert.deepEqual(out.resurrected_members, c.expect.resurrected_members);
  assert.deepEqual(out.stale_shadow_occluders, c.expect.stale_shadow_occluders);
  assert.deepEqual(out.deleted_unhit_neighbors, c.expect.deleted_unhit_neighbors);
  assert.equal(out.far_shell_occludes_breach, false);
  if (c.expect.active_debris_linked !== undefined) {
    assert.equal(out.active_debris_linked, c.expect.active_debris_linked);
  }
  record(c.id, 'PASS', 'oracle_positive', performance.now() - t0, c.description);
}

for (const n of fixture.negative_cases) {
  const t0 = performance.now();
  if (n.must_fail_check === 'separate_submission_from_visibility') {
    const check = validateEvidenceBoundary(n.evidence);
    assert.equal(check.ok, false, 'submission-only evidence must fail visibility gate');
    record(n.id, 'PASS', 'oracle_negative_intercepted', performance.now() - t0, `Correctly rejected: ${check.reason}`);
    continue;
  }
  const baseMembers = fixture.positive_cases[0].initial_members;
  const events = fixture.positive_cases[0].events;
  const out = simulateConsistentSector(baseMembers, events, n.mode);
  const failedAsExpected =
    (n.must_fail_check === 'no_wall_resurrection' && out.resurrected_members.length > 0) ||
    (n.must_fail_check === 'no_stale_shadow' && out.stale_shadow_occluders.length > 0) ||
    (n.must_fail_check === 'no_far_shell_occlusion_fraud' && out.far_shell_occludes_breach) ||
    (n.must_fail_check === 'preserve_unhit_neighbors' && out.deleted_unhit_neighbors.length > 0);
  assert.equal(failedAsExpected, true, `negative case ${n.id} must trigger ${n.must_fail_check}`);
  record(n.id, 'PASS', 'oracle_negative_intercepted', performance.now() - t0, `Negative case intercepted by ${n.must_fail_check}`);
}

// Explicitly record unverified live browser / GPU / hardware pixel visibility
record('live_browser_webgl2_pixel_visibility', 'UNKNOWN', 'hardware_boundary', 0.0, 'UNKNOWN: Headless sandbox did not execute live interactive WebGL2 GPU frame readback with real player input.');

const totalMs = results.reduce((s, r) => s + r.duration_ms, 0);
const summary = {
  task_id: fixture.task_id,
  baseline_commit: fixture.baseline_commit,
  timing_unit: 'ms',
  total_cpu_check_ms: Number(totalMs.toFixed(3)),
  counts: results.reduce((acc, r) => {
    acc[r.status] = (acc[r.status] || 0) + 1;
    return acc;
  }, {}),
  results,
};

console.log(JSON.stringify(summary, null, 2));

if (summary.counts.FAIL) process.exitCode = 1;
else if (process.argv.includes('--require-runtime') && (summary.counts.WAIT_INPUT || summary.counts.UNKNOWN)) process.exitCode = 2;
