// Independent creative material anchor & transaction consistency module (VW-187/393/430 consumer).
// Separates member-local metric UV anchors from world coordinates, enforces deterministic
// per-subpart seeds, fixes single-commit copy/undo for legacy parts without uvAnchor,
// and provides atomic preflight-validated batch restoration.

import {
  isCanonicalManualPart,
  isTrueSubpartChild,
  resolveAnchorMode,
  resolvePartLocalFrame,
  localFaceBasis,
  defaultGrainAxis,
  stableSubpartSeed,
  safeNormalize3,
} from '../../web/tw-buildings/city/material_local.mjs';
import { buildManualPartFromSpec } from '../../research/vw_636/manualPartTransaction.mjs';

export {
  isCanonicalManualPart,
  isTrueSubpartChild,
  resolveAnchorMode,
  resolvePartLocalFrame,
  localFaceBasis,
  defaultGrainAxis,
  stableSubpartSeed,
  safeNormalize3,
};

function assertBoard(board) {
  if (!board || typeof board.copy !== 'function' || typeof board.create !== 'function' || typeof board.get !== 'function') {
    throw new Error('INVALID_TRANSACTION_BOARD');
  }
}

/**
 * Copy an existing part (including legacy parts without explicit uvAnchorMode) in ONE
 * atomic board transaction so a single board.undo() completely removes the copy with
 * zero leftover duplicates and zero double-commit history pollution.
 */
export function copyPartWithMaterialAnchor(board, id, newId, offset = [0, 0], opts = {}) {
  assertBoard(board);
  if (typeof newId !== 'string' || !newId.trim() || newId === id) {
    throw new Error('INVALID_COPY_TARGET_ID');
  }
  if (!Array.isArray(offset) || offset.length !== 2 || !offset.every(v => typeof v === 'number' && Number.isFinite(v))) {
    throw new Error('INVALID_COPY_OFFSET');
  }
  const before = board.get(id);
  // Verify the source part has a finite, valid local anchor frame before copying.
  const anchorMode = resolveAnchorMode(before.part);
  if (anchorMode === 'local') {
    resolvePartLocalFrame(before.part);
  }
  // Single atomic copy transaction: revision increments by exactly 1, historyDepth by exactly 1.
  return board.copy(id, newId, offset, opts);
}

/**
 * Toggle or explicitly set a part's UV anchor mode ('local' | 'world') or grain axis ('x' | 'y')
 * without modifying authoritative geometry, dimensions, or ID.
 */
export function previewAnchorPolicyChange(board, id, change = {}, opts = {}) {
  assertBoard(board);
  if (!change || typeof change !== 'object' || Array.isArray(change)) {
    throw new Error('INVALID_ANCHOR_CHANGE');
  }
  const allowed = new Set(['uvAnchorMode', 'grainAxis']);
  const keys = Object.keys(change);
  if (!keys.length) throw new Error('EMPTY_ANCHOR_CHANGE');
  for (const k of keys) {
    if (!allowed.has(k)) throw new Error(`UNKNOWN_ANCHOR_FIELD:${k}`);
  }
  if (change.uvAnchorMode !== undefined && change.uvAnchorMode !== 'local' && change.uvAnchorMode !== 'world') {
    throw new Error(`UNKNOWN_UV_ANCHOR_MODE:${String(change.uvAnchorMode)}`);
  }
  if (change.grainAxis !== undefined && change.grainAxis !== 'x' && change.grainAxis !== 'y') {
    throw new Error(`UNKNOWN_GRAIN_AXIS:${String(change.grainAxis)}`);
  }
  return board.previewControlledEdit(id, {
    ...opts,
    op: 'anchor_policy',
    transform: (part) => {
      const nextMeta = { ...part.meta };
      if (change.uvAnchorMode !== undefined) nextMeta.uvAnchorMode = change.uvAnchorMode;
      if (change.grainAxis !== undefined) nextMeta.grainAxis = change.grainAxis;
      return { ...part, meta: nextMeta };
    },
  });
}

/**
 * Atomic all-or-nothing batch restore of manual part specs with material anchors.
 * Preflight validates every spec (including duplicate IDs, retired IDs, existing IDs,
 * and local-frame finiteness) BEFORE writing anything to the board.
 */
export function restoreMaterialAnchorBatch(board, specs, { expectedRevision } = {}) {
  assertBoard(board);
  if (!Array.isArray(specs) || specs.length === 0) {
    throw new Error('EMPTY_RESTORE_BATCH');
  }
  if (expectedRevision !== undefined && expectedRevision !== board.revision) {
    throw new Error('STALE_REVISION');
  }
  const seen = new Set();
  const validatedSpecs = [];
  for (let i = 0; i < specs.length; i++) {
    const raw = specs[i];
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
      throw new Error(`INVALID_RESTORE_ITEM:${i}`);
    }
    const built = buildManualPartFromSpec(raw);
    if (seen.has(built.id)) throw new Error(`DUPLICATE_RESTORE_ID:${built.id}`);
    if (board.has(built.id)) throw new Error(`EXISTING_INSTANCE_ID:${built.id}`);
    if (typeof board.isRetired === 'function' && board.isRetired(built.id)) {
      throw new Error(`RETIRED_INSTANCE_ID:${built.id}`);
    }
    const mode = resolveAnchorMode(built);
    if (mode === 'local') resolvePartLocalFrame(built);
    seen.add(built.id);
    validatedSpecs.push(raw);
  }
  const records = [];
  const rollbackCount = () => {
    while (records.length > 0) {
      records.pop();
      board.undo({ expectedRevision: board.revision, expectedHead: board.historyHead });
    }
  };
  try {
    for (const raw of validatedSpecs) {
      records.push(board.create(raw, { expectedRevision: board.revision }));
    }
  } catch (err) {
    rollbackCount();
    throw err;
  }
  return records;
}
