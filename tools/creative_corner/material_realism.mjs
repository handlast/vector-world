// Independent 5-material surface realism contract & edit consumer (VW-431/434/671/659).
// Strictly enforces real source roles (wood, tile, concrete, metal, glass), validates
// construction vs surface finish separation, forbids panel fake seams on real sub-parts,
// and guarantees material/finish/color edits never mutate authoritative dimensions or IDs.

import {
  CREATIVE_ROLES,
  CREATIVE_ROLE_SET,
  SURFACE_FINISH_CATALOG,
  defaultSurfaceFinish,
  surfaceFinishOf,
  encodeSurfaceMode,
  decodeSurfaceMode,
  isTrueSubpartChild,
} from '../../web/tw-buildings/city/material_local.mjs';
import { previewMaterialChange } from '../../research/vw_659/manualMaterialThicknessConsumer.mjs';

export {
  CREATIVE_ROLES,
  CREATIVE_ROLE_SET,
  SURFACE_FINISH_CATALOG,
  defaultSurfaceFinish,
  surfaceFinishOf,
  encodeSurfaceMode,
  decodeSurfaceMode,
  isTrueSubpartChild,
};

export function assertCreativeRole(role) {
  if (typeof role !== 'string' || !CREATIVE_ROLE_SET.has(role)) {
    throw new Error(`UNSUPPORTED_CREATIVE_ROLE:${String(role)}`);
  }
}

export function listSurfaceFinishes(role) {
  assertCreativeRole(role);
  return Object.entries(SURFACE_FINISH_CATALOG[role]).map(([id, entry]) => ({
    id,
    idx: entry.idx,
    label: entry.label,
  }));
}

export function assertSurfaceFinishForRole(role, finish) {
  assertCreativeRole(role);
  const table = SURFACE_FINISH_CATALOG[role];
  if (typeof finish !== 'string' || !Object.hasOwn(table, finish)) {
    throw new Error(`UNKNOWN_SURFACE_FINISH:${role}:${String(finish)}`);
  }
  return table[finish];
}

/**
 * Preview a surface finish change (e.g., brushed vs polished metal, raw vs trowel vs satin paint concrete)
 * without altering physical dimensions, thickness, poly, origin, yaw, or parent ID.
 */
export function previewSurfaceFinishChange(board, id, finish, opts = {}) {
  if (!board || typeof board.previewControlledEdit !== 'function') {
    throw new Error('INVALID_TRANSACTION_BOARD');
  }
  const before = board.get(id);
  assertSurfaceFinishForRole(before.part.role, finish);
  return board.previewControlledEdit(id, {
    ...opts,
    op: 'surface_finish',
    transform: (part) => {
      assertSurfaceFinishForRole(part.role, finish);
      return { ...part, meta: { ...part.meta, surfaceFinish: finish } };
    },
  });
}

/**
 * Preview a material role and/or color change while cleanly aligning surfaceFinish so
 * incompatible old finishes (e.g., concrete paint_gloss -> wood) never leak across roles.
 * Geometry, dimensions, thickness, and ID remain bit-for-bit identical.
 */
export function previewCreativeMaterialChange(board, id, change = {}, opts = {}) {
  if (!board || typeof board.previewControlledEdit !== 'function') {
    throw new Error('INVALID_TRANSACTION_BOARD');
  }
  if (!change || typeof change !== 'object' || Array.isArray(change)) {
    throw new Error('INVALID_MATERIAL_CHANGE');
  }
  const allowed = new Set(['role', 'color', 'surfaceFinish']);
  const keys = Object.keys(change);
  if (!keys.length) throw new Error('EMPTY_MATERIAL_CHANGE');
  for (const k of keys) {
    if (!allowed.has(k)) throw new Error(`UNKNOWN_MATERIAL_FIELD:${k}`);
  }
  const before = board.get(id);
  const hasRole = Object.hasOwn(change, 'role');
  const targetRole = hasRole ? change.role : before.part.role;
  assertCreativeRole(targetRole);
  if (Object.hasOwn(change, 'color')) {
    if (typeof change.color !== 'number' || !Number.isInteger(change.color) || change.color < 0 || change.color > 0xffffff) {
      throw new Error(`INVALID_COLOR:${String(change.color)}`);
    }
  }
  let targetFinish = Object.hasOwn(change, 'surfaceFinish') ? change.surfaceFinish : undefined;
  if (Object.hasOwn(change, 'surfaceFinish')) {
    assertSurfaceFinishForRole(targetRole, targetFinish);
  } else if (hasRole && targetRole !== before.part.role) {
    // Role switched without explicit finish: reset to canonical default for the new role.
    targetFinish = defaultSurfaceFinish(targetRole, before.part.meta?.construction ?? 'solid');
  }
  // If only color changed (same role and no finish override), delegate directly to verified VW-659 port.
  if (!hasRole && targetFinish === undefined) {
    return previewMaterialChange(board, id, { color: change.color }, opts);
  }
  return board.previewControlledEdit(id, {
    ...opts,
    op: 'set_creative_material',
    transform: (part) => {
      const nextMeta = { ...part.meta };
      if (targetFinish !== undefined) nextMeta.surfaceFinish = targetFinish;
      // One ledger edit: a stone wall must never keep a stone recipe under another material.
      if(targetRole!=='stone'&&nextMeta.construction==='stoneWall')nextMeta.construction='solid';
      else if(targetRole==='stone'&&nextMeta.construction==='runningBond')nextMeta.construction='stoneWall';
      return {
        ...part,
        role: targetRole,
        color: change.color !== undefined ? change.color : part.color,
        meta: nextMeta,
      };
    },
  });
}

/**
 * Inspect material surface contract on a baked child list (diagnostic / acceptance helper).
 * Verifies every real derived sub-part encodes isSubpart=true and solidPattern=false
 * so solid-panel fake seams can never overlay real bricks, slats, or precast panels.
 */
export function auditMaterialSubpartContract(children) {
  if (!Array.isArray(children)) throw new Error('INVALID_CHILDREN_LIST');
  const violations = [];
  let subpartCount = 0;
  let solidCount = 0;
  for (const entry of children) {
    const part = entry?.part ?? entry;
    if (!part || !CREATIVE_ROLE_SET.has(part.role)) continue;
    const isSub = isTrueSubpartChild(part);
    const finish = surfaceFinishOf(part);
    const code = encodeSurfaceMode({
      role: part.role,
      finish,
      isSubpart: isSub,
      worldAnchor: part.meta?.uvAnchorMode === 'world',
      construction: part.meta?.construction ?? 'solid',
    });
    const decoded = decodeSurfaceMode(code);
    if (isSub) {
      subpartCount++;
      if (!decoded.isSubpart || decoded.solidPattern) {
        violations.push({ id: part.id, reason: 'SUBPART_SOLID_PATTERN_LEAK', code });
      }
    } else {
      solidCount++;
    }
  }
  return { ok: violations.length === 0, subpartCount, solidCount, violations };
}
