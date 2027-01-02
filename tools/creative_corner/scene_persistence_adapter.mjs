import {validateBookGroups,validateBooksClearance} from './desk_book.mjs';
import {validateFurnitureGroups,validateFurnitureClearance} from './furniture_table.mjs';
import {validateWindowSliderClearance} from './window_slider.mjs';
import {validateWindowSashClearance} from './window_sash.mjs';
import {validateFloorFitGroups,validateFloorFitClearance} from './floor_door_fit.mjs';
import {validateCeilingGroups,validateCeilingClearance} from './ceiling.mjs';
import {validateDoorLeafClearance} from './door_leaf.mjs';
import {validateStairGroups,validateStairClearance} from './direct_stair.mjs';
import {validateRoundFloorGroups} from './round_floor.mjs';
import {validateSharedOpeningGroups} from './round_aperture.mjs';
// B33-WIRE (H14/H15): Real scene persistence adapter wired directly to
// ManualPartTransactionPort and bakeCreativeParts. No separate store or schema.
import {validateBuildingMeta} from '../../research/vw_636/manualPartTransaction.mjs';
import {
  validateManualPartState,
} from '../../research/vw_636/manualPartTransaction.mjs';
import {
  bakeCreativeParts,
  constructionOf,
  deriveCreativeParts,
  MAX_BOARD_CHILDREN,
  MAX_PARENT_CHILDREN,
} from './creative_material_consumer.mjs';
import { manualTiltFrame } from './manual_tilt.mjs';

import {CREATIVE_ROLE_SET, surfaceFinishOf} from '../../web/tw-buildings/city/material_local.mjs';

export const SCENE_SCHEMA_VERSION = 2;
const ALLOWED_PACKET_KEYS = new Set(['schemaVersion', 'records', 'district', 'selectedId']);
const ALLOWED_RECORD_KEYS = new Set(['id', 'sourceId', 'part', 'generation', 'version']);
const FORBIDDEN_KEYS = new Set(['__proto__', 'constructor', 'prototype']);
export const MAX_PACKET_BYTES = 8 * 1024 * 1024; // 8 MiB safety guard

function hasForbiddenKey(value, seen = new WeakSet(), depth = 0) {
  if (depth > 12) return true;
  if (!value || typeof value !== 'object') return false;
  if (seen.has(value)) return true;
  seen.add(value);
  const keys = Object.keys(value);
  if (keys.length > (Array.isArray(value) ? MAX_BOARD_CHILDREN : 32)) return true;
  for (const key of keys) {
    if (FORBIDDEN_KEYS.has(key)) return true;
    if (hasForbiddenKey(value[key], seen, depth + 1)) return true;
  }
  return false;
}

function assertAllFinite(value, path = 'root', seen = new WeakSet()) {
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) throw new Error(`NON_FINITE_NUMBER:${path}`);
    return;
  }
  if (!value || typeof value !== 'object') return;
  if (seen.has(value)) throw new Error(`CIRCULAR_VALUE:${path}`);
  seen.add(value);
  if (Array.isArray(value)) {
    for (let i = 0; i < value.length; i++) {
      assertAllFinite(value[i], `${path}[${i}]`, seen);
    }
    return;
  }
  for (const key of Object.keys(value)) {
    assertAllFinite(value[key], `${path}.${key}`, seen);
  }
}

function isPlainObject(v) {
  return Boolean(v && typeof v === 'object' && !Array.isArray(v));
}

function clonePlain(v) {
  return JSON.parse(JSON.stringify(v));
}

function validateDistrictMeta(district) {
  if (district === undefined) return null;
  if (!isPlainObject(district)) throw new Error('INVALID_DISTRICT_META');
  const keys = Object.keys(district);
  for (const k of keys) {
    if (k !== 'seed' && k !== 'type' && k !== 'lighting') throw new Error(`UNKNOWN_DISTRICT_KEY:${k}`);
  }
  if (district.seed !== undefined && (!Number.isSafeInteger(district.seed) || district.seed < 1)) {
    throw new Error('INVALID_DISTRICT_SEED');
  }
  if (district.type !== undefined && (typeof district.type !== 'string' || !district.type.trim() || district.type.length > 64)) {
    throw new Error('INVALID_DISTRICT_TYPE');
  }
  if (district.lighting !== undefined && !['original','day','dusk','night','neutral_clear_day','warm_oblique_dusk'].includes(district.lighting)) throw Error('INVALID_LIGHTING');
  return {
    ...(district.lighting !== undefined ? { lighting: district.lighting } : {}),
    ...(district.seed !== undefined ? { seed: district.seed } : {}),
    ...(district.type !== undefined ? { type: district.type } : {}),
  };
}

/**
 * Validate a schemaVersion=2 scene packet strictly against the real
 * 6362b1f / creative_material_consumer contracts.
 * Rejects unknown construction recipes, invalid/self-intersecting tilt polygons,
 * duplicate IDs, cross-scope IDs, non-finite numbers, and child budget overflows.
 */
export function validateScenePacket(packet, { expectedHostScope = null, owner = 'persistence_preflight' } = {}) {
  const errors = [];
  if (!isPlainObject(packet)) {
    return { ok: false, errors: ['INVALID_PACKET_OBJECT'], records: [], district: null };
  }
  if (Array.isArray(packet.records) && packet.records.length > MAX_BOARD_CHILDREN)
    return {ok:false, errors:['CREATIVE_BOARD_CHILD_BUDGET'], records:[], district:null};
  if (hasForbiddenKey(packet)) {
    return { ok: false, errors: ['FORBIDDEN_KEY'], records: [], district: null };
  }
  for (const key of Object.keys(packet)) {
    if (!ALLOWED_PACKET_KEYS.has(key)) {
      errors.push(`UNKNOWN_PACKET_KEY:${key}`);
    }
  }
  if (packet.schemaVersion !== SCENE_SCHEMA_VERSION) {
    errors.push(`UNSUPPORTED_SCHEMA_VERSION:${String(packet.schemaVersion)}`);
  }
  if (!Array.isArray(packet.records)) {
    errors.push('RECORDS_MUST_BE_ARRAY');
    return { ok: false, errors, records: [], district: null };
  }

  let district = null;
  try {
    district = validateDistrictMeta(packet.district);
  } catch (err) {
    errors.push(err.message || String(err));
  }

  if (errors.length) return {ok:false, errors, records:[], district:null};
  const seenIds = new Set();
  const validatedRecords = [];
  let totalChildren = 0;

  for (let i = 0; i < packet.records.length; i++) {
    if (errors.length) break;
    const raw = packet.records[i];
    if (!isPlainObject(raw)) {
      errors.push(`RECORD_NOT_OBJECT@${i}`);
      continue;
    }
    for (const key of Object.keys(raw)) {
      if (!ALLOWED_RECORD_KEYS.has(key)) {
        errors.push(`UNKNOWN_RECORD_KEY@${i}:${key}`);
      }
    }
    try {
      assertAllFinite(raw, `records[${i}]`);
    } catch (err) {
      errors.push(err.message || String(err));
      continue;
    }
    if (typeof raw.id !== 'string' || !raw.id.trim()) {
      errors.push(`INVALID_RECORD_ID@${i}`);
      continue;
    }
    if (seenIds.has(raw.id)) {
      errors.push(`DUPLICATE_RECORD_ID:${raw.id}`);
      continue;
    }
    seenIds.add(raw.id);

    if (expectedHostScope !== null) {
      const prefix = `${expectedHostScope}/`;
      if (!raw.id.startsWith(prefix) || raw.id.length <= prefix.length) {
        errors.push(`CROSS_SCOPE_ID:${raw.id}`);
        continue;
      }
    }
    if (typeof raw.sourceId !== 'string' || !raw.sourceId.trim()) {
      errors.push(`INVALID_SOURCE_ID@${i}`);
      continue;
    }
    if (expectedHostScope !== null && (!raw.sourceId.startsWith(expectedHostScope+'/') || raw.sourceId.length<=expectedHostScope.length+1)) {
      errors.push('CROSS_SCOPE_SOURCE');continue;
    }
    if ([raw.id,raw.sourceId].some(id=>id.length>256 || id.includes('/derived/') || /[\u0000-\u001f]/.test(id))) {
      errors.push('INVALID_ID');continue;
    }
    if (!Number.isSafeInteger(raw.generation) || raw.generation < 1 || raw.generation > Number.MAX_SAFE_INTEGER - 65536) {
      errors.push(`INVALID_GENERATION@${i}`);
      continue;
    }
    if (!Number.isSafeInteger(raw.version) || raw.version < 1 || raw.version > Number.MAX_SAFE_INTEGER - 65536) {
      errors.push(`INVALID_VERSION@${i}`);
      continue;
    }
    if (!isPlainObject(raw.part)) {
      errors.push(`INVALID_PART@${i}`);
      continue;
    }
    if (raw.part.id !== raw.id) {
      errors.push(`PART_ID_MISMATCH:${raw.id}`);
      continue;
    }

    try {
      const p=raw.part,m=p.meta;
      if (!CREATIVE_ROLE_SET.has(p.role) || !isPlainObject(m) || !Number.isInteger(p.color) || p.color<0 || p.color>0xffffff)
        throw Error('INVALID_CREATIVE_PART');
      if (Object.keys(p).some(k=>!['id','role','color','poly','z','origin','yaw','lod','seedVal','meta'].includes(k)) ||
          Object.keys(m).some(k=>!['widthM','height','baseY','depthM','yawRad','origin','construction','surfaceFinish','grainAxis','uvAnchorMode','openings','roof','connections','roundFloor','stair','ceiling','floorFit','logJoint','floorShaft','furnitureHost','shaftRail','deskAnchor'].includes(k)))
        throw Error('UNKNOWN_PART_FIELD');
      if ('construction' in m && typeof m.construction!=='string') throw Error('UNKNOWN_CONSTRUCTION');
      if ('surfaceFinish' in m && typeof m.surfaceFinish!=='string') throw Error('INVALID_FINISH');
      surfaceFinishOf(p);
      const validatedPart = validateBuildingMeta(validateManualPartState(clonePlain(raw.part), { owner }));
      constructionOf(validatedPart);
      const {dimensions}=manualTiltFrame(validatedPart);
      const same=(a,b)=>Number.isFinite(a)&&Math.abs(a-b)<=1e-7*Math.max(1,Math.abs(b));
      if(!Object.keys(dimensions).every(k=>same(m[k],dimensions[k])) || !same(m.yawRad,p.yaw) ||
         !same(m.baseY,p.poly[0][1]) || !Array.isArray(m.origin) || m.origin.length!==2 ||
         !m.origin.every((a,j)=>same(a,p.origin[j]))) throw Error('INCONSISTENT_EDIT_DIMENSIONS');
      // A linked shed only has its true closure after the other authoritative
      // wall records have been validated. Count it in the contextual pass.
      if(validatedPart.meta?.roof?.style!=='shed'){
        const children = deriveCreativeParts(validatedPart);
        if (children.length > MAX_PARENT_CHILDREN) {
          throw new Error(`PARENT_CHILD_BUDGET_EXCEEDED:${raw.id}`);
        }
        totalChildren += children.length;
        if (totalChildren > MAX_BOARD_CHILDREN) {
          throw new Error('CREATIVE_BOARD_CHILD_BUDGET');
        }
      }
      validatedRecords.push({
        id: raw.id,
        sourceId: raw.sourceId,
        part: validatedPart,
        generation: raw.generation,
        version: raw.version,
      });
    } catch (err) {
      errors.push(`${raw.id}:${err.message || String(err)}`);
    }
  }

  if(!errors.length){try{validateBookGroups(validatedRecords);validateFurnitureGroups(validatedRecords);validateFloorFitGroups(validatedRecords);validateSharedOpeningGroups(validatedRecords);validateRoundFloorGroups(validatedRecords);validateStairGroups(validatedRecords);validateCeilingGroups(validatedRecords)}catch(e){errors.push(e.message||String(e));}}
  if(!errors.length){
    const contextParts=validatedRecords.map(r=>r.part);
    for(const rec of validatedRecords.filter(r=>r.part.meta?.roof?.style==='shed')){
      try{
        const n=deriveCreativeParts(rec.part,{contextParts}).length;
        if(n>MAX_PARENT_CHILDREN)throw Error(`PARENT_CHILD_BUDGET_EXCEEDED:${rec.id}`);
        totalChildren+=n;
        if(totalChildren>MAX_BOARD_CHILDREN)throw Error('CREATIVE_BOARD_CHILD_BUDGET');
      }catch(e){errors.push(`${rec.id}:${e.message||String(e)}`);}
    }
  }
  if (packet.selectedId !== undefined && !seenIds.has(packet.selectedId)) errors.push('INVALID_SELECTION');
  return {
    ok: errors.length === 0,
    errors,
    records: errors.length === 0 ? validatedRecords : [],
    district,
    totalChildren,
  };
}

/**
 * Export the real authoritative ManualPartTransactionPort state as canonical
 * schemaVersion=2 JSON without modifying the board.
 */
export function exportBoardState(board, { district = undefined, selectedId = undefined } = {}) {
  if (!board || typeof board.list !== 'function') {
    throw new Error('INVALID_BOARD_PORT');
  }
  const records = board.list().map(rec => ({
    id: rec.id,
    sourceId: rec.sourceId,
    part: clonePlain(rec.part),
    generation: rec.generation,
    version: rec.version,
  }));
  const packet = {
    schemaVersion: SCENE_SCHEMA_VERSION,
    records,
    ...(selectedId != null ? {selectedId} : {}),
    ...(district !== undefined ? { district: validateDistrictMeta(district) } : {}),
  };
  const check = validateScenePacket(packet, { expectedHostScope: board.hostScope ?? null });
  if (!check.ok) {
    return { ok: false, errors: check.errors, json: null, packet: null };
  }
  const json=JSON.stringify(packet);
  if(new TextEncoder().encode(json).byteLength>MAX_PACKET_BYTES)return {ok:false,errors:['PACKET_TOO_LARGE']};
  return { ok: true, errors: [], json, packet };
}

/**
 * Validate + preflight real bakeCreativeParts + atomically commit into the SAME
 * real ManualPartTransactionPort instance. On ANY failure, the original board
 * records, revision, history, and baked buffers remain completely untouched.
 */
export function importBoardState(board, jsonText, { expectedRevision, legacyManualUv = false, bevelMeters = 0, smoothWallLogs = true, handcraftA = false, preValidate = null, publish = null } = {}) {
  if (!board || typeof board.replaceSnapshot !== 'function') {
    throw new Error('BOARD_MISSING_ATOMIC_REPLACE');
  }
  if (typeof jsonText !== 'string') {
    return { ok: false, committed: false, errors: ['JSON_TEXT_REQUIRED'] };
  }
  if (jsonText.length > MAX_PACKET_BYTES || new TextEncoder().encode(jsonText).byteLength > MAX_PACKET_BYTES) {
    return { ok: false, committed: false, errors: ['PACKET_TOO_LARGE'] };
  }

  let parsed;
  try {
    parsed = JSON.parse(jsonText);
  } catch (err) {
    return { ok: false, committed: false, errors: [`INVALID_JSON:${err.message || String(err)}`] };
  }

  const check = validateScenePacket(parsed, {
    expectedHostScope: board.hostScope ?? null,
    owner: board.hostScope ?? 'corner',
  });
  if (!check.ok) {
    return { ok: false, committed: false, errors: check.errors };
  }

  // Real bakeCreativeParts preflight before mutating the authoritative board.
  let preflight = null;
  let preflightTriangles = 0,preflightChildren=0;
  try {
    preflight = bakeCreativeParts(check.records.map(r => r.part), {
      owner: board.hostScope ?? 'corner',
      legacyManualUv,
      bevelMeters, smoothWallLogs, handcraftA,
    });
    validateBooksClearance(check.records,preflight);validateFurnitureClearance(check.records,preflight);validateFloorFitClearance(check.records,preflight);validateStairClearance(check.records,preflight);validateDoorLeafClearance(check.records,preflight);validateWindowSashClearance(check.records,preflight);validateWindowSliderClearance(check.records,preflight);validateCeilingClearance(check.records,preflight);
    const g = preflight.geometry;
    const pos = g.attributes?.position?.array;
    const nrm = g.attributes?.normal?.array;
    const uv = g.attributes?.aUv?.array;
    const col = g.attributes?.aCol?.array;
    const sem = g.attributes?.aSem?.array;
    const idx = g.index?.array;
    if (!pos || !nrm || !uv || !col || !sem || !idx) {
      throw new Error('PREFLIGHT_MISSING_BUFFERS');
    }
    for (const [name, arr] of [['position', pos], ['normal', nrm], ['aUv', uv], ['aCol', col], ['aSem', sem]]) {
      for (let i = 0; i < arr.length; i++) {
        if (!Number.isFinite(arr[i])) throw new Error(`PREFLIGHT_NON_FINITE:${name}@${i}`);
      }
    }
    const vertexCount = pos.length / 3;
    for (let i = 0; i < idx.length; i++) {
      const vi = idx[i];
      if (!Number.isInteger(vi) || vi < 0 || vi >= vertexCount) {
        throw new Error(`PREFLIGHT_INVALID_INDEX@${i}`);
      }
    }
    preflightTriangles = idx.length / 3;
    preflightChildren = preflight.totalChildren;
  } catch (err) {
    preflight?.geometry?.dispose();
    return { ok: false, committed: false, errors: [`PREFLIGHT_BAKE_FAILED:${err.message || String(err)}`] };
  }

  // Atomic commit onto the single authoritative ManualPartTransactionPort.
  try {
    const receipt = board.replaceSnapshot(check.records, {
      expectedRevision,
      preValidate: preValidate ? snap=>preValidate(snap,check.district,preflight) : undefined,
      publish: publish ? ()=>publish(preflight,check.district,parsed.selectedId) : undefined,
    });
    if (publish) preflight=null; // the live mesh now owns this geometry
    return {
      ok: true,
      committed: true,
      errors: [],
      recordCount: check.records.length,
      totalChildren: check.records.some(r=>r.part.meta?.roof?.style==='shed')?preflightChildren:check.totalChildren,
      preflightTriangles,
      district: check.district,
      revision: receipt.revision,
    };
  } catch (err) {
    return {
      ok: false,
      committed: false,
      errors: [err.message || String(err)],
    };
  } finally {
    preflight?.geometry?.dispose();
  }
}
