// VW-659: Independent material role and geometric thickness consumer.
// Reuses FREE-BUILD-CLOSURE-1's ManualPartTransactionPort (previewControlledEdit /
// applyControlledEdit) without modifying ledger, shared transactions, or wall openings.
import { CITY_ROLE_SEM } from '../../web/tw-buildings/city/palette.mjs';
import { MAX_DIM_M } from '../vw_633_635_r5/manualVectorPartPort.mjs';
import { resizeManualMemberAxis } from '../vw_633_635_r5/manualMemberAxisResize.mjs';

// Interaction-only defaults used ONLY when a caller omits explicit depthM / color.
// Never overwrites an explicit player thickness or an existing member's z range.
export const DEFAULT_ROLE_THICKNESS_M = Object.freeze({
  concrete: 0.2,
  precast: 0.2,
  parapet: 0.2,
  cladding: 0.08,
  tile: 0.03,
  stone: 0.25,
  metal: 0.02,
  mullion: 0.04,
  railing: 0.04,
  frame: 0.05,
  glass: 0.02,
  storefront: 0.03,
  spandrel: 0.1,
  roof: 0.15,
  wood: 0.04,
});

export const DEFAULT_ROLE_COLOR = Object.freeze({
  concrete: 0x9aa2aa,
  precast: 0xaab0b6,
  parapet: 0x969da4,
  cladding: 0xb9b1a5,
  tile: 0xc2b9ac,
  stone: 0x9c968d,
  metal: 0x6f7780,
  mullion: 0x4f565e,
  railing: 0x525a62,
  frame: 0x4c5259,
  glass: 0x7ca2bd,
  storefront: 0x7499b5,
  spandrel: 0x5b646d,
  roof: 0x6d7074,
  wood: 0x9c7248,
});

const VALID_ANCHORS = new Set(['min', 'center']);
const MATERIAL_CHANGE_FIELDS = new Set(['role', 'color']);
const THICKNESS_CHANGE_FIELDS = new Set(['depthM', 'anchor']);

function assertAllowedFields(obj, allowlist, errPrefix) {
  for (const key of Object.keys(obj)) {
    if (!allowlist.has(key)) {
      throw new Error(`${errPrefix}:${key}`);
    }
  }
}

function assertRole(role) {
  if (typeof role !== 'string' || !Object.prototype.hasOwnProperty.call(CITY_ROLE_SEM, role)) {
    throw new Error(`UNKNOWN_ROLE:${String(role)}`);
  }
}

function assertColor(color) {
  if (typeof color !== 'number' || !Number.isFinite(color) || !Number.isInteger(color) ||
      color < 0 || color > 0xffffff) {
    throw new Error(`INVALID_COLOR:${String(color)}`);
  }
}

function assertDepthM(depthM) {
  if (typeof depthM !== 'number' || !Number.isFinite(depthM)) {
    throw new Error(`NON_FINITE_INPUT:depthM=${String(depthM)}`);
  }
  if (depthM <= 0 || depthM > MAX_DIM_M) {
    throw new Error(`INVALID_THICKNESS:depthM=${depthM}`);
  }
}

function assertAnchor(anchor) {
  if (!VALID_ANCHORS.has(anchor)) {
    throw new Error(`INVALID_ANCHOR:${String(anchor)}`);
  }
}

function assertTxPort(board) {
  if (!board || typeof board.previewControlledEdit !== 'function') {
    throw new Error('INVALID_TRANSACTION_PORT');
  }
}

/**
 * Create a manual part using interaction defaults ONLY when depthM/color are omitted.
 * Explicit player values are never overwritten by material defaults.
 */
export function createPartWithOptionalDefaults(board, rawSpec, opts = {}) {
  assertTxPort(board);
  if (!rawSpec || typeof rawSpec !== 'object' || Array.isArray(rawSpec)) {
    throw new Error('INVALID_SPEC');
  }
  const role = rawSpec.role ?? 'concrete';
  assertRole(role);
  const spec = { ...rawSpec, role };
  if (spec.depthM === undefined) {
    spec.depthM = DEFAULT_ROLE_THICKNESS_M[role] ?? 0.2;
  }
  if (spec.color === undefined) {
    spec.color = DEFAULT_ROLE_COLOR[role] ?? 0x9aa2aa;
  }
  assertDepthM(spec.depthM);
  assertColor(spec.color);
  return board.create(spec, opts);
}

/**
 * Preview a material role/color change on an existing member without changing geometry.
 * Position, poly, z, origin, yaw, lod, seedVal, and id remain bit-for-bit identical.
 */
export function previewMaterialChange(board, id, change = {}, opts = {}) {
  assertTxPort(board);
  if (!change || typeof change !== 'object' || Array.isArray(change)) {
    throw new Error('INVALID_MATERIAL_CHANGE');
  }
  assertAllowedFields(change, MATERIAL_CHANGE_FIELDS, 'UNKNOWN_MATERIAL_FIELD');
  const { role, color } = change;
  if (role === undefined && color === undefined) {
    throw new Error('EMPTY_MATERIAL_CHANGE');
  }
  if (role !== undefined) assertRole(role);
  if (color !== undefined) assertColor(color);
  const { expectedRevision, expectedVersion } = opts;
  return board.previewControlledEdit(id, {
    op: 'set_material',
    expectedRevision,
    expectedVersion,
    transform: (part) => {
      const nextRole = role ?? part.role;
      const nextColor = color !== undefined
        ? color
        : (role !== undefined && role !== part.role && DEFAULT_ROLE_COLOR[role] !== undefined
          ? DEFAULT_ROLE_COLOR[role]
          : part.color);
      return {
        ...part,
        role: nextRole,
        color: nextColor,
      };
    },
  });
}

export function applyMaterialChange(board, id, change, opts) {
  return previewMaterialChange(board, id, change, opts).commit();
}

/**
 * Preview an independent geometric thickness change on an existing member.
 * Preserves role, color, lod, seedVal, and id bit-for-bit.
 */
export function previewThicknessChange(board, id, change = {}, opts = {}) {
  assertTxPort(board);
  if (!change || typeof change !== 'object' || Array.isArray(change)) {
    throw new Error('INVALID_THICKNESS_CHANGE');
  }
  assertAllowedFields(change, THICKNESS_CHANGE_FIELDS, 'UNKNOWN_THICKNESS_FIELD');
  const { depthM, anchor = 'center' } = change;
  assertDepthM(depthM);
  assertAnchor(anchor);
  const { expectedRevision, expectedVersion } = opts;
  return board.previewControlledEdit(id, {
    op: 'set_thickness',
    expectedRevision,
    expectedVersion,
    transform: (part) => {
      const curDepth = part.z[1] - part.z[0];
      const deltaM = depthM - curDepth;
      const resized = resizeManualMemberAxis(part, { axis: 'z', deltaM, anchor });
      return {
        ...resized,
        role: part.role,
        color: part.color,
      };
    },
  });
}

export function applyThicknessChange(board, id, change, opts) {
  return previewThicknessChange(board, id, change, opts).commit();
}
