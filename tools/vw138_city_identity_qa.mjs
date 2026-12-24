// VW-138 standalone city authoritative member identity oracle & QA suite.
// Strictly read-only against existing web/tw-buildings/city/ and engine/ production code.
// Usage:
//   node --no-warnings --experimental-loader ./tools/vw138_three_loader.mjs tools/vw138_city_identity_qa.mjs
// Optional: --json-out /tmp/vw138_evidence.json

import crypto from 'node:crypto';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import { pathToFileURL } from 'node:url';
import * as THREE from 'three';

import { planDistrict } from '../web/tw-buildings/city/district.mjs';
import { generateBuilding } from '../web/tw-buildings/city/grammar.mjs';
import { buildStreetscape } from '../web/tw-buildings/city/streetscape.mjs';
import { bakeSector, PROP_TEMPLATES } from '../web/tw-buildings/city/bake.mjs';
import { parseOff } from '../web/tw-buildings/city/flags.mjs';
import { createCity } from '../web/tw-buildings/city/render.mjs';

const SCHEMA_VERSION = 'vw138.member-identity.v1';
const BASELINE_COMMIT = '373b13d21ccd6fd33e913c68ecfb8be7726bcd3b';

function sha256(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

// Canonical cross-layer member UID:
// <district_id>:<seed>:<generation>:<layer>:<owner_id>:<local_id>
export function makeMemberUid({ districtId, seed, generation, layer, ownerId, localId }) {
  for (const [k, v] of Object.entries({ districtId, seed, generation, layer, ownerId, localId })) {
    if (v === undefined || v === null || String(v).trim() === '') {
      throw new Error(`INVALID_UID_FIELD:${k}`);
    }
  }
  return `${districtId}:${seed}:g${generation}:${layer}:${ownerId}:${localId}`;
}

// Minimal read-only identity & version oracle prototype for VW-138 verification.
export class CityMemberIdentityOracle {
  constructor({ districtId, seed, generation }) {
    this.districtId = districtId;
    this.seed = seed;
    this.generation = generation;
    this.schemaVersion = SCHEMA_VERSION;
    this.records = new Map();       // member_uid -> record
    this.byLocalKey = new Map();    // `${layer}:${ownerId}:${localId}` -> member_uid
    this.tombstoned = new Set();    // deleted generation keys
  }

  register(rec) {
    const uid = makeMemberUid({
      districtId: this.districtId,
      seed: this.seed,
      generation: this.generation,
      layer: rec.layer,
      ownerId: rec.ownerId,
      localId: rec.localId,
    });
    const localKey = `${rec.layer}:${rec.ownerId}:${rec.localId}`;
    if (this.records.has(uid) || this.byLocalKey.has(localKey)) {
      throw new Error(`DUPLICATE_MEMBER_ID:${localKey}`);
    }
    const entry = {
      member_uid: uid,
      schema_version: this.schemaVersion,
      district_id: this.districtId,
      seed: this.seed,
      generation: this.generation,
      layer: rec.layer,
      owner_id: rec.ownerId,
      local_id: rec.localId,
      lod_tier: rec.lodTier ?? 'always',
      role: rec.role ?? null,
      sem_id: rec.semId ?? null,
      authority_tier: rec.authorityTier ?? 'DISPLAY_ONLY',
      tri_range_tier: rec.triRangeTier ?? null,
      aabb: rec.aabb ?? null,
      yaw: rec.yaw ?? 0,
      dimensions: rec.dimensions ?? null,
      normal_ok: rec.normalOk ?? null,
      geometry_sha256: rec.geometrySha256 ?? null,
    };
    this.records.set(uid, entry);
    this.byLocalKey.set(localKey, uid);
    return entry;
  }

  lookupByUid(uid, { expectedGeneration = this.generation } = {}) {
    if (this.tombstoned.has(uid)) {
      return { ok: false, error: 'DELETED_GENERATION', uid };
    }
    const rec = this.records.get(uid);
    if (!rec) {
      // Detect generation mismatch explicitly if another generation exists for the same logical part
      const m = /^([^:]+):([^:]+):g(\d+):(.+)$/.exec(uid);
      if (m && Number(m[3]) !== expectedGeneration) {
        return { ok: false, error: 'STALE_GENERATION', uid, expectedGeneration, gotGeneration: Number(m[3]) };
      }
      if (m && Number(m[3]) !== this.generation) {
        return { ok: false, error: 'STALE_GENERATION', uid, expectedGeneration: this.generation, gotGeneration: Number(m[3]) };
      }
      return { ok: false, error: 'NOT_FOUND', uid };
    }
    if (rec.generation !== expectedGeneration) {
      return { ok: false, error: 'STALE_GENERATION', uid, expectedGeneration, gotGeneration: rec.generation };
    }
    return { ok: true, record: rec };
  }

  tombstoneAll() {
    for (const uid of this.records.keys()) {
      this.tombstoned.add(uid);
    }
    this.records.clear();
    this.byLocalKey.clear();
  }
}

// Recompute triangle face normals from baked position/index buffers and compare to stored normals.
function verifyBakedNormalsAndRanges(baked, tierOpts = { macro: true, detail: true }) {
  const pos = baked.geometry.getAttribute('position').array;
  const nor = baked.geometry.getAttribute('normal').array;
  const idx = baked.geometry.getIndex().array;
  const drawCount = baked.geometry.drawRange.count;

  let checkedTris = 0;
  let badNormals = 0;
  let degenerateTris = 0;
  let minDot = 1.0;

  for (let i = 0; i < drawCount; i += 3) {
    const i0 = idx[i] * 3, i1 = idx[i + 1] * 3, i2 = idx[i + 2] * 3;
    const ax = pos[i0], ay = pos[i0 + 1], az = pos[i0 + 2];
    const ex = pos[i1] - ax, ey = pos[i1 + 1] - ay, ez = pos[i1 + 2] - az;
    const fx = pos[i2] - ax, fy = pos[i2 + 1] - ay, fz = pos[i2 + 2] - az;
    const nx = ey * fz - ez * fy;
    const ny = ez * fx - ex * fz;
    const nz = ex * fy - ey * fx;
    const len = Math.hypot(nx, ny, nz);
    if (len < 1e-8) {
      degenerateTris++;
      continue;
    }
    const unx = nx / len, uny = ny / len, unz = nz / len;
    const dot = unx * nor[i0] + uny * nor[i0 + 1] + unz * nor[i0 + 2];
    if (dot < minDot) minDot = dot;
    if (dot < 0.999) badNormals++;
    checkedTris++;
  }

  // Verify range contiguity inside tier lists
  const tierSums = { macro: 0, detail: 0 };
  for (const r of baked.ranges) {
    const span = r.end - r.start;
    if (span < 0 || span % 3 !== 0) {
      throw new Error(`INVALID_TRI_RANGE:${r.id}:${r.start}-${r.end}`);
    }
    tierSums[r.tier] += span;
  }
  const contiguityOk =
    tierSums.macro === baked.lists.macro.length &&
    tierSums.detail === baked.lists.detail.length;

  return {
    checkedTris,
    badNormals,
    degenerateTris,
    minDot: Number(minDot.toFixed(6)),
    contiguityOk,
    tierTris: {
      macro: baked.lists.macro.length / 3,
      detail: baked.lists.detail.length / 3,
    },
    drawTris: drawCount / 3,
  };
}

// Ray vs oriented box (exact geometry) vs world AABB (coarse check) to prove AABB cannot substitute geometry.
function intersectRayAABB(origin, dir, min, max) {
  let tmin = -Infinity, tmax = Infinity;
  for (let i = 0; i < 3; i++) {
    if (Math.abs(dir[i]) < 1e-12) {
      if (origin[i] < min[i] || origin[i] > max[i]) return false;
    } else {
      let t1 = (min[i] - origin[i]) / dir[i];
      let t2 = (max[i] - origin[i]) / dir[i];
      if (t1 > t2) { const tmp = t1; t1 = t2; t2 = tmp; }
      tmin = Math.max(tmin, t1);
      tmax = Math.min(tmax, t2);
      if (tmin > tmax) return false;
    }
  }
  return tmax >= 0;
}

function runSeedAudit(seed, count = 30) {
  const t0 = performance.now();
  const city = createCity({ seed, count, on: parseOff(''), presetKey: 'night' });
  const buildMs = performance.now() - t0;
  const info = city.info();

  const tAudit0 = performance.now();
  const oracle = new CityMemberIdentityOracle({ districtId: 'tokyo_main', seed, generation: 1 });
  const blockAudits = {};
  let dupStaticBuilding = 0;
  const globalStaticIds = new Set();

  for (const bb of city.blockBatches) {
    const geomAudit = verifyBakedNormalsAndRanges(bb.baked);
    const localSeen = new Set();
    let localDups = 0;
    const posArr = bb.baked.geometry.getAttribute('position').array;
    const posDigest = sha256(Buffer.from(posArr.buffer, posArr.byteOffset, posArr.byteLength)).slice(0, 16);

    for (const r of bb.baked.ranges) {
      if (localSeen.has(r.id) || globalStaticIds.has(r.id)) localDups++;
      localSeen.add(r.id);
      globalStaticIds.add(r.id);
      oracle.register({
        layer: 'render_static',
        ownerId: `block-${bb.id}`,
        localId: r.id,
        lodTier: r.tier,
        semId: r.sem,
        authorityTier: 'DISPLAY_ONLY',
        triRangeTier: [r.start, r.end],
        normalOk: geomAudit.badNormals === 0,
        geometrySha256: posDigest,
      });
    }
    dupStaticBuilding += localDups;
    blockAudits[bb.id] = {
      ranges: bb.baked.ranges.length,
      localDups,
      posSha256Prefix16: posDigest,
      ...geomAudit,
    };
  }

  // Audit streetscape parts
  const streetSeen = new Set();
  let dupStreet = 0;
  for (const p of city.street.parts) {
    if (streetSeen.has(p.id)) dupStreet++;
    streetSeen.add(p.id);
    oracle.register({
      layer: 'street',
      ownerId: 'streetscape',
      localId: p.id,
      lodTier: p.lod ?? 'macro',
      role: p.role,
      authorityTier: 'DISPLAY_ONLY',
    });
  }

  // Audit occluders (known real defect: main & setback occluders share lot.id)
  const occCounts = new Map();
  let dupOccluders = 0;
  for (const b of city.buildings) {
    for (const o of b.occluders) {
      const prev = occCounts.get(o.id) ?? 0;
      if (prev > 0) dupOccluders++;
      occCounts.set(o.id, prev + 1);
    }
  }

  // Audit PROP_TEMPLATES (known real defect: duplicate tpl/<role> IDs & no per-instance ID)
  const propTemplateDupSummary = {};
  for (const [k, tpl] of Object.entries(PROP_TEMPLATES)) {
    const s = new Set();
    let d = 0;
    for (const p of tpl) {
      if (s.has(p.id)) d++;
      s.add(p.id);
    }
    if (d > 0) propTemplateDupSummary[k] = { boxes: tpl.length, duplicateIds: d };
  }
  const instancedTotalCount = Object.values(info.instances).reduce((a, b) => a + b, 0);

  const auditMs = performance.now() - tAudit0;
  city.dispose();

  return {
    seed,
    count,
    build_ms: Number(buildMs.toFixed(2)),
    audit_ms: Number(auditMs.toFixed(2)),
    blocksBuilt: info.blocksBuilt,
    buildingsParts: info.buildingsParts,
    streetParts: info.streetParts,
    occluderBoxes: info.occluderBoxes,
    emittersTotal: info.emittersTotal,
    instancedTotalCount,
    instances: info.instances,
    tris: info.tris,
    registeredMembers: oracle.records.size,
    dupStaticBuilding,
    dupStreet,
    dupOccluders,
    dupOccluderSamples: [...occCounts.entries()].filter(([, n]) => n > 1).slice(0, 6),
    propTemplateDupSummary,
    blockAudits,
  };
}

function runCounterexamples() {
  const results = {};

  // CE-1: Near/far LOD switch shifts compact triangle ranges & drops detail without re-uploading vertices.
  {
    const t0 = performance.now();
    const city = createCity({ seed: 11, count: 30, on: parseOff(''), presetKey: 'night' });
    const bb = city.blockBatches[0];
    const posAttr = bb.baked.geometry.getAttribute('position');
    const posVerBefore = posAttr.version;
    const macroTris = bb.baked.lists.macro.length / 3;
    const detailTris = bb.baked.lists.detail.length / 3;

    // Near state (detail included)
    bb.baked.apply({ macro: true, detail: true });
    const nearDraw = bb.baked.geometry.drawRange.count;
    // Probe a detail faceIndex near end of buffer
    const detailFaceIdx = Math.floor((nearDraw - 3) / 3);
    const idNear = bb.baked.memberAt({ faceIndex: detailFaceIdx });

    // Far state (detail removed)
    bb.baked.apply({ macro: true, detail: false });
    const farDraw = bb.baked.geometry.drawRange.count;
    const idFarSameFace = bb.baked.memberAt({ faceIndex: detailFaceIdx });

    // Restore near
    bb.baked.apply({ macro: true, detail: true });
    const idRestored = bb.baked.memberAt({ faceIndex: detailFaceIdx });

    assert.equal(posAttr.version, posVerBefore);
    assert.ok(idNear !== null && idNear.length > 0);
    assert.equal(idFarSameFace, null);
    assert.equal(idRestored, idNear);
    city.dispose();
    results.CE1_lod_switch_range_shift = {
      status: 'PASS',
      block: bb.id,
      macroTris,
      detailTris,
      posVersionUnchanged: true,
      staleDetailFaceNear: idNear,
      staleDetailFaceFar: idFarSameFace,
      elapsed_ms: Number((performance.now() - t0).toFixed(2)),
    };
  }

  // CE-2 & CE-3: Unloaded slot reuse & old generation deletion rejection.
  {
    const t0 = performance.now();
    const gen1 = new CityMemberIdentityOracle({ districtId: 'tokyo_main', seed: 11, generation: 1 });
    const rec1 = gen1.register({ layer: 'render_static', ownerId: 'block-NW', localId: 'nw_01/core/main', lodTier: 'macro' });
    const staleUid = rec1.member_uid;
    gen1.tombstoneAll();

    // New generation reuses the exact same logical slot (block-NW / nw_01/core/main)
    const gen2 = new CityMemberIdentityOracle({ districtId: 'tokyo_main', seed: 11, generation: 2 });
    const rec2 = gen2.register({ layer: 'render_static', ownerId: 'block-NW', localId: 'nw_01/core/main', lodTier: 'macro' });

    const qDeleted = gen1.lookupByUid(staleUid);
    const qStaleOnGen2 = gen2.lookupByUid(staleUid, { expectedGeneration: 2 });
    const qFresh = gen2.lookupByUid(rec2.member_uid, { expectedGeneration: 2 });

    assert.equal(qDeleted.ok, false);
    assert.equal(qDeleted.error, 'DELETED_GENERATION');
    assert.equal(qStaleOnGen2.ok, false);
    assert.equal(qStaleOnGen2.error, 'STALE_GENERATION');
    assert.equal(qFresh.ok, true);

    results.CE2_CE3_slot_reuse_and_old_gen_delete = {
      status: 'PASS',
      deletedLookup: qDeleted.error,
      staleLookupOnNewGen: qStaleOnGen2.error,
      freshLookupOk: qFresh.ok,
      elapsed_ms: Number((performance.now() - t0).toFixed(2)),
    };
  }

  // CE-4: Duplicate ID injection must be rejected.
  {
    const t0 = performance.now();
    const oracle = new CityMemberIdentityOracle({ districtId: 'tokyo_main', seed: 11, generation: 1 });
    oracle.register({ layer: 'render_static', ownerId: 'block-NW', localId: 'nw_01/dup', lodTier: 'macro' });
    let rejected = false;
    let errMsg = '';
    try {
      oracle.register({ layer: 'render_static', ownerId: 'block-NW', localId: 'nw_01/dup', lodTier: 'detail' });
    } catch (e) {
      rejected = true;
      errMsg = e.message;
    }
    assert.equal(rejected, true);
    results.CE4_duplicate_id_rejected = {
      status: 'PASS',
      rejected,
      error: errMsg,
      elapsed_ms: Number((performance.now() - t0).toFixed(2)),
    };
  }

  // CE-5: Cross-district same seed collides on raw IDs, zero collisions on namespaced member_uid.
  {
    const t0 = performance.now();
    const dA = planDistrict(11, 30);
    const dB = planDistrict(11, 30);
    const rawIdsA = new Set(dA.lots.map(l => l.id));
    const rawCollisions = dB.lots.filter(l => rawIdsA.has(l.id)).length;

    const uidsA = new Set(dA.lots.map(l => makeMemberUid({ districtId: 'tokyo_a', seed: 11, generation: 1, layer: 'lot', ownerId: l.block, localId: l.id })));
    const uidCollisions = dB.lots.filter(l => uidsA.has(makeMemberUid({ districtId: 'tokyo_b', seed: 11, generation: 1, layer: 'lot', ownerId: l.block, localId: l.id }))).length;

    assert.equal(rawCollisions, 30);
    assert.equal(uidCollisions, 0);
    results.CE5_cross_district_same_seed = {
      status: 'PASS',
      rawLotIdCollisions: rawCollisions,
      namespacedUidCollisions: uidCollisions,
      elapsed_ms: Number((performance.now() - t0).toFixed(2)),
    };
  }

  // CE-6: Moving camera across 76m / 84m LOD hysteresis boundary.
  {
    const t0 = performance.now();
    const city = createCity({ seed: 11, count: 30, on: parseOff(''), presetKey: 'night' });
    const cam = new THREE.PerspectiveCamera(46, 16 / 9, 0.25, 650);
    const bb = city.blockBatches.find(b => b.id === 'NW');
    const [cx, cy, cz] = bb.baked.center;
    const states = [];
    for (const dist of [50, 80, 85, 80, 75]) {
      cam.position.set(cx + dist, cy, cz);
      cam.lookAt(cx, cy, cz);
      cam.updateMatrixWorld(true);
      city.update(cam, 0);
      states.push({ dist, lodFar: bb.lodFar });
    }
    // Expected hysteresis: 50->false, 80->false (<=84), 85->true (>84), 80->true (>76), 75->false (<=76)
    assert.deepEqual(states.map(s => s.lodFar), [false, false, true, true, false]);
    city.dispose();
    results.CE6_moving_camera_hysteresis = {
      status: 'PASS',
      sequence: states,
      elapsed_ms: Number((performance.now() - t0).toFixed(2)),
    };
  }

  // CE-7: AABB coarse check vs actual rotated geometry (yaw = PI/4).
  {
    const t0 = performance.now();
    const part = {
      id: 'ce7/rotated_box',
      role: 'concrete',
      color: 0x808080,
      origin: [0, 0],
      yaw: Math.PI / 4,
      poly: [[-2, 0], [2, 0], [2, 4], [-2, 4]],
      z: [-2, 2],
      lod: 'macro',
    };
    const baked = bakeSector([part], { owner: 'ce7-test' });
    const mesh = new THREE.Mesh(baked.geometry, new THREE.MeshBasicMaterial());
    mesh.updateMatrixWorld(true);

    // Corner inside world AABB (approx [-2.83..2.83]) but outside rotated 4x4 diamond: (2.4, 2.0, 2.4)
    const rayOrigin = [2.4, 10.0, 2.4];
    const rayDir = [0, -1, 0];
    const aabbHit = intersectRayAABB(rayOrigin, rayDir, baked.aabb.lo, baked.aabb.hi);
    const rc = new THREE.Raycaster(new THREE.Vector3(...rayOrigin), new THREE.Vector3(...rayDir));
    const exactHits = rc.intersectObject(mesh, false);

    assert.equal(aabbHit, true);
    assert.equal(exactHits.length, 0);
    baked.geometry.dispose();
    mesh.material.dispose();
    results.CE7_aabb_vs_rotated_exact = {
      status: 'PASS',
      aabbCoarseHit: aabbHit,
      exactMeshHits: exactHits.length,
      conclusion: 'AABB_CANNOT_SUBSTITUTE_EXACT_GEOMETRY',
      elapsed_ms: Number((performance.now() - t0).toFixed(2)),
    };
  }

  // CE-8: Empty column (street hidden), occlusion visibility UNKNOWN, and instanced prop pickMember gap.
  {
    const t0 = performance.now();
    const on = parseOff('');
    const city = createCity({ seed: 11, count: 10, on, presetKey: 'night' });
    city.group.updateMatrixWorld(true);

    // 1. Intersection column with street hidden -> pickMember null => UNKNOWN (not proof of world emptiness)
    const rcDown = new THREE.Raycaster(new THREE.Vector3(0, 5, 0), new THREE.Vector3(0, -1, 0));
    const hitVisible = city.pickMember(rcDown);
    city.setFlags({ ...on, street: false });
    const hitHidden = city.pickMember(rcDown);
    city.setFlags(on);

    assert.equal(hitVisible, 'street/asphalt/base');
    assert.equal(hitHidden, null);

    // 2. Occluded ray toward NW corner building core from outside
    const nwLot = city.district.lots[0];
    const rcOccl = new THREE.Raycaster(
      new THREE.Vector3(nwLot.x1 + 5, 3.0, (nwLot.z0 + nwLot.z1) * 0.5),
      new THREE.Vector3(-1, 0, 0),
    );
    const frontHit = city.pickMember(rcOccl);

    // 3. Instanced meshes not covered by pickMember
    const propMeshNames = city.group.children
      .filter(ch => ch.name.startsWith('city-inst-') || ch.name === 'city-tree-canopies')
      .map(ch => ch.name);

    city.dispose();
    results.CE8_empty_column_occlusion_and_instanced_gap = {
      status: 'PASS',
      streetVisibleHit: hitVisible,
      streetHiddenHit: hitHidden,
      streetHiddenInterpretation: 'UNKNOWN',
      occludedRayFirstHit: frontHit,
      behindWallVisibility: 'UNKNOWN',
      unpickedInstancedMeshes: propMeshNames,
      elapsed_ms: Number((performance.now() - t0).toFixed(2)),
    };
  }

  return results;
}

// ---- Main ----
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const tTotal0 = performance.now();
  const jsonOutIdx = process.argv.indexOf('--json-out');
  const jsonOutPath = jsonOutIdx >= 0 ? process.argv[jsonOutIdx + 1] : null;

  const seedAudits = [11, 23, 47].map(s => runSeedAudit(s, 30));
  const counterexamples = runCounterexamples();
  const totalMs = Number((performance.now() - tTotal0).toFixed(2));

  const report = {
    task: 'VW-138',
    schema_version: SCHEMA_VERSION,
    baseline_commit: BASELINE_COMMIT,
    node_version: process.version,
    evidence_layers: {
      layer_a_city_static_js: 'PASS',
      layer_b_engine_vec1_positive_control: 'SEPARATE_PYTHON_RUN',
      layer_c_new_city_gameplay_bridge: 'WAIT_INPUT',
      layer_d_live_webgl2_gpu_and_input: 'UNKNOWN',
    },
    total_ms: totalMs,
    seedAudits,
    counterexamples,
  };

  if (jsonOutPath) {
    fs.writeFileSync(jsonOutPath, JSON.stringify(report, null, 2));
  }

  // Concise stdout summary (ms only, no FPS)
  console.log(`VW-138 QA complete in ${totalMs} ms (Node ${process.version}, baseline ${BASELINE_COMMIT.slice(0, 10)})`);
  for (const sa of seedAudits) {
    const totalBadNormals = Object.values(sa.blockAudits).reduce((a, b) => a + b.badNormals, 0);
    const allContiguous = Object.values(sa.blockAudits).every(b => b.contiguityOk);
    console.log(
      `  seed=${sa.seed}: build=${sa.build_ms} ms audit=${sa.audit_ms} ms ` +
      `parts=${sa.buildingsParts} street=${sa.streetParts} inst=${sa.instancedTotalCount} ` +
      `dupStatic=${sa.dupStaticBuilding} dupStreet=${sa.dupStreet} dupOcc=${sa.dupOccluders} ` +
      `badNormals=${totalBadNormals} contiguous=${allContiguous}`
    );
  }
  for (const [k, v] of Object.entries(counterexamples)) {
    console.log(`  ${k}: ${v.status} (${v.elapsed_ms} ms)`);
  }
}
