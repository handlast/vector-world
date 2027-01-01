// VW-657 thin adapter unifying MANUAL-PART-1 local coordinates and WALL-OPENING-1 panel frame.
// Offline static game geometry only. Does not modify MANUAL-PART-1 or WALL-OPENING-1 internals.
import { deepFreezeClone } from '../vw_633_635_r5/manualVectorPartPort.mjs';
import { bakeSector } from '../../web/tw-buildings/city/bake.mjs';
import { bakeLayeredWall } from '../../web/tw-buildings/city/profile-opening/layeredWallOpening.mjs';

export const VW657_ADAPTER_VERSION = 'vw-657-thin-adapter-v1';
export const ORTHO_LIMIT_NOTICE = 'ORTHOGONAL_UNTILTED_RECT_ONLY';
export const OPENING_ANCHOR_MODES = Object.freeze(['fixed_edge', 'fixed_center', 'proportional']);

const EPS = 1e-7;
const ORTHO_TOL = 1e-6;

function requireAdapter(ok, code, detail = '') {
  if (!ok) {
    throw new Error(`VW-657:${code}${detail ? `:${detail}` : ''}`);
  }
}

function isFiniteNum(v) {
  return typeof v === 'number' && Number.isFinite(v);
}

/**
 * Extract the exact WALL-OPENING-1 `panel` frame from an untilted orthogonal CCW
 * MANUAL-PART-1 part.
 *
 * MANUAL-PART-1 stores local depth in `part.z = [z0, z1]` (e.g. `[-t/2, +t/2]` when
 * created, or shifted after `min`-anchored Z resize) and local X in `[x0, x1]`
 * (not necessarily symmetric around 0 after `min`-anchored X resize).
 * WALL-OPENING-1 `panel` mode expects `z` starting at `0` and `x` centered at `0`.
 *
 * Using `bake.mjs`'s exact transform:
 *   world(x, y, z) = [ox + cos(yaw)*x + sin(yaw)*z, y, oz - sin(yaw)*x + cos(yaw)*z]
 * the panel origin is shifted by `(xCenter, zStart)` rotated by `yaw`.
 */
export function extractManualWallFrame(part) {
  requireAdapter(part && typeof part === 'object', 'INVALID_PART');
  requireAdapter(typeof part.id === 'string' && part.id.trim().length > 0, 'INVALID_HOST_ID');
  requireAdapter(Array.isArray(part.poly) && part.poly.length === 4, 'NON_ORTHOGONAL_RECT', 'poly_length');
  requireAdapter(Array.isArray(part.z) && part.z.length === 2, 'INVALID_Z_SPAN');
  requireAdapter(Array.isArray(part.origin) && part.origin.length === 2, 'INVALID_ORIGIN');
  requireAdapter(isFiniteNum(part.yaw), 'NON_FINITE_YAW');

  const [z0, z1] = part.z;
  requireAdapter(isFiniteNum(z0) && isFiniteNum(z1) && z1 - z0 > EPS, 'INVALID_Z_SPAN', `${z0},${z1}`);

  const [ox, oz] = part.origin;
  requireAdapter(isFiniteNum(ox) && isFiniteNum(oz), 'NON_FINITE_ORIGIN');

  for (let i = 0; i < 4; i++) {
    const pt = part.poly[i];
    requireAdapter(Array.isArray(pt) && pt.length === 2 && isFiniteNum(pt[0]) && isFiniteNum(pt[1]),
      'INVALID_POLY_POINT', String(i));
  }

  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = part.poly;

  // Reject tilted or skewed quads: bottom/top edges must be horizontal (+x), left/right vertical (+y).
  requireAdapter(Math.abs(y1 - y0) <= ORTHO_TOL, 'TILTED_PART_UNSUPPORTED', `dy_bottom=${y1 - y0}`);
  requireAdapter(Math.abs(y3 - y2) <= ORTHO_TOL, 'TILTED_PART_UNSUPPORTED', `dy_top=${y3 - y2}`);
  requireAdapter(Math.abs(x3 - x0) <= ORTHO_TOL, 'NON_ORTHOGONAL_RECT', `dx_left=${x3 - x0}`);
  requireAdapter(Math.abs(x2 - x1) <= ORTHO_TOL, 'NON_ORTHOGONAL_RECT', `dx_right=${x2 - x1}`);

  const width = x1 - x0;
  const height = y3 - y0;
  requireAdapter(width > EPS && height > EPS, 'NON_POSITIVE_OR_CW_RECT', `w=${width},h=${height}`);
  requireAdapter(Math.abs((x2 - x3) - width) <= ORTHO_TOL, 'NON_ORTHOGONAL_RECT', 'top_bottom_width_mismatch');
  requireAdapter(Math.abs((y2 - y1) - height) <= ORTHO_TOL, 'NON_ORTHOGONAL_RECT', 'left_right_height_mismatch');

  const xCenter = (x0 + x1) * 0.5;
  const zStart = z0;
  const thickness = z1 - z0;
  const co = Math.cos(part.yaw);
  const si = Math.sin(part.yaw);
  const panelOrigin = [
    ox + co * xCenter + si * zStart,
    oz - si * xCenter + co * zStart,
  ];

  return Object.freeze({
    hostId: part.id,
    origin: Object.freeze([ox, oz]),
    panelOrigin: Object.freeze(panelOrigin),
    yaw: part.yaw,
    baseY: y0,
    width,
    height,
    xSpan: Object.freeze([x0, x1]),
    ySpan: Object.freeze([y0, y2]),
    zSpan: Object.freeze([z0, z1]),
    xCenter,
    zStart,
    thickness,
    lod: part.lod,
    geometryLimit: ORTHO_LIMIT_NOTICE,
  });
}

function validateOpeningSpec(opening, index = 0) {
  requireAdapter(opening && typeof opening === 'object' && !Array.isArray(opening),
    'INVALID_OPENING', String(index));
  requireAdapter(typeof opening.id === 'string' && opening.id.trim().length > 0,
    'INVALID_OPENING_ID', String(index));
  const { u0, u1, v0, v1 } = opening;
  requireAdapter([u0, u1, v0, v1].every(isFiniteNum), 'NON_FINITE_OPENING', opening.id);
  requireAdapter(u1 > u0 && v1 > v0, 'DEGENERATE_OPENING', opening.id);
  return { id: opening.id, u0, u1, v0, v1 };
}

function assertUniqueOpeningIds(openings) {
  const seen = new Set();
  for (const o of openings) {
    requireAdapter(!seen.has(o.id), 'DUPLICATE_OPENING_ID', o.id);
    seen.add(o.id);
  }
}

/**
 * Re-anchor a single opening from `prevFrame` to `nextFrame` using an explicit policy.
 * - `fixed_center`: preserves world position along wall tangent & vertical axes.
 * - `fixed_edge`: preserves distance from `edge` ('left' or 'right') and bottom (`v`).
 * - `proportional`: scales opening proportionally ONLY when `allowProportional: true`.
 */
export function reanchorOpening(opening, prevFrame, nextFrame, options = {}) {
  const o = validateOpeningSpec(opening);
  requireAdapter(options && typeof options === 'object' && !Array.isArray(options), 'INVALID_ANCHOR_OPTIONS');
  const { mode = 'fixed_center', edge = 'left', allowProportional = false } = options;
  requireAdapter(OPENING_ANCHOR_MODES.includes(mode), 'UNKNOWN_OPENING_ANCHOR_MODE', String(mode));
  requireAdapter(Math.abs(nextFrame.yaw - prevFrame.yaw) <= ORTHO_TOL, 'YAW_CHANGE_UNSUPPORTED_FOR_REANCHOR');

  let u0, u1, v0, v1;
  if (mode === 'fixed_center') {
    const co = Math.cos(prevFrame.yaw);
    const si = Math.sin(prevFrame.yaw);
    const dox = nextFrame.origin[0] - prevFrame.origin[0];
    const doz = nextFrame.origin[1] - prevFrame.origin[1];
    // Projection of origin shift onto the wall's local X (tangent) axis: (cos(yaw), 0, -sin(yaw)).
    const dTangent = co * dox - si * doz;
    const prevLocalU0 = prevFrame.xCenter + (o.u0 - prevFrame.width * 0.5);
    const prevLocalU1 = prevFrame.xCenter + (o.u1 - prevFrame.width * 0.5);
    u0 = (prevLocalU0 - dTangent) - nextFrame.xCenter + nextFrame.width * 0.5;
    u1 = (prevLocalU1 - dTangent) - nextFrame.xCenter + nextFrame.width * 0.5;
    v0 = (prevFrame.baseY + o.v0) - nextFrame.baseY;
    v1 = (prevFrame.baseY + o.v1) - nextFrame.baseY;
  } else if (mode === 'fixed_edge') {
    requireAdapter(edge === 'left' || edge === 'right', 'INVALID_ANCHOR_EDGE', String(edge));
    if (edge === 'left') {
      u0 = o.u0;
      u1 = o.u1;
    } else {
      u0 = nextFrame.width - (prevFrame.width - o.u0);
      u1 = nextFrame.width - (prevFrame.width - o.u1);
    }
    v0 = o.v0;
    v1 = o.v1;
  } else {
    requireAdapter(allowProportional === true, 'PROPORTIONAL_OPT_IN_REQUIRED', o.id);
    const su = nextFrame.width / prevFrame.width;
    const sv = nextFrame.height / prevFrame.height;
    u0 = o.u0 * su;
    u1 = o.u1 * su;
    v0 = o.v0 * sv;
    v1 = o.v1 * sv;
  }

  requireAdapter([u0, u1, v0, v1].every(isFiniteNum), 'NON_FINITE_REANCHORED_OPENING', o.id);
  requireAdapter(u0 >= -EPS && v0 >= -EPS && u1 <= nextFrame.width + EPS && v1 <= nextFrame.height + EPS,
    'IMPOSSIBLE_OPENING_ANCHOR', `${o.id}:u=[${u0},${u1}] w=${nextFrame.width} v=[${v0},${v1}] h=${nextFrame.height}`);

  // Clamp tiny floating-point roundoff strictly within [0, width/height].
  const cu0 = Math.max(0, Math.min(nextFrame.width, u0));
  const cu1 = Math.max(0, Math.min(nextFrame.width, u1));
  const cv0 = Math.max(0, Math.min(nextFrame.height, v0));
  const cv1 = Math.max(0, Math.min(nextFrame.height, v1));
  requireAdapter(cu1 - cu0 > EPS && cv1 - cv0 > EPS, 'DEGENERATE_REANCHORED_OPENING', o.id);
  return { id: o.id, u0: cu0, u1: cu1, v0: cv0, v1: cv1 };
}

/**
 * Jointly bake one selected MANUAL-PART-1 wall through WALL-OPENING-1 using the unified
 * local frame, while preserving every unselected board member verbatim in the sector bake.
 * Zero silent fallbacks: stale version/revision, wrong host, depth conflicts, bad openings,
 * or non-orthogonal parts all throw immediately.
 */
export function bakeManualWallWithOpenings({
  board,
  hostId,
  expectedVersion,
  expectedRevision,
  openings,
  inner,
  outer,
  core,
  keyColors = null,
  owner = null,
  openingHostId = undefined,
} = {}) {
  requireAdapter(board && typeof board.get === 'function' && typeof board.list === 'function', 'INVALID_BOARD');
  requireAdapter(typeof hostId === 'string' && hostId.trim().length > 0, 'INVALID_HOST_ID');
  if (openingHostId !== undefined) {
    requireAdapter(openingHostId === hostId, 'WRONG_HOST_ID', `${openingHostId}!=${hostId}`);
  }
  requireAdapter(Array.isArray(openings), 'OPENINGS_ARRAY_REQUIRED');

  const rec = board.get(hostId);
  requireAdapter(rec && rec.id === hostId && rec.part, 'UNKNOWN_HOST', hostId);
  if (expectedVersion !== undefined) {
    requireAdapter(rec.version === expectedVersion, 'STALE_HOST_VERSION',
      `expected=${expectedVersion},actual=${rec.version}`);
  }
  if (expectedRevision !== undefined) {
    requireAdapter(board.revision === expectedRevision, 'STALE_BOARD_REVISION',
      `expected=${expectedRevision},actual=${board.revision}`);
  }

  const prepared = prepareWall(board, rec.part, openings, { inner, outer, core, keyColors, owner });
  return prepared.finish(rec, board.revision);
}

// Bake the proposed part against the actual board's other members. The part
// comes from a real draft or an immutable record saved by the same ledger.
function prepareWall(board, part, openings, { inner, outer, core, keyColors, owner }) {
  const hostId = part.id;
  const normalizedOpenings = openings.map((o, i) => validateOpeningSpec(o, i));
  assertUniqueOpeningIds(normalizedOpenings);

  const frame = extractManualWallFrame(part);
  const wall = bakeLayeredWall({
    source: {
      kind: 'panel',
      hostId,
      width: frame.width,
      height: frame.height,
      origin: [...frame.panelOrigin],
      yaw: frame.yaw,
      baseY: frame.baseY,
      lod: frame.lod,
    },
    hostId,
    thickness: frame.thickness,
    openings: normalizedOpenings,
    inner,
    outer,
    core,
  });

  let sector = null;
  try {
    const allRecords = board.list();
    const sectorParts = allRecords.flatMap(item => item.id === hostId ? wall.parts : [item.part]);
    sector = bakeSector(sectorParts, {
      keyColors,
      owner: owner ?? `vw657:${hostId}`,
    });
  } catch (err) {
    wall.baked.geometry.dispose();
    throw err;
  }

  function dispose() {
    wall.baked.geometry.dispose();
    sector.geometry.dispose();
  }

  // Only attach provenance from the live record after a successful commit.
  function finish(rec, revision) {
    const memberMetaById = new Map();
    for (const wp of wall.parts) {
      memberMetaById.set(wp.id, Object.freeze({
        id: wp.id,
        hostId,
        sourceId: rec.sourceId,
        sourceInstanceId: rec.id,
        sourceVersion: rec.version,
        sourceGeneration: rec.generation,
        sourceRevision: revision,
        openingIds: Object.freeze(normalizedOpenings.map(o => o.id)),
        pieceId: wp.pieceId,
        layer: wp.layer,
        frameOrigin: frame.panelOrigin,
        frameZSpan: frame.zSpan,
        geometryLimit: ORTHO_LIMIT_NOTICE,
      }));
    }

    const source = Object.freeze({
      instanceId: rec.id,
      sourceId: rec.sourceId,
      version: rec.version,
      generation: rec.generation,
      revision,
      geometryLimit: ORTHO_LIMIT_NOTICE,
    });

    return Object.freeze({
      adapterVersion: VW657_ADAPTER_VERSION,
      hostId,
      source,
      frame,
      openings: deepFreezeClone(normalizedOpenings),
      openingIds: Object.freeze(normalizedOpenings.map(o => o.id)),
      wall,
      sector,
      memberMetaById,
      dispose,
    });
  }
  return { finish, dispose };
}

export class ManualWallOpeningSession {
  #board;
  #hostId;
  #settings;
  #anchorOptions;
  #record;
  #current;
  // Opening coordinates belong to the exact committed record. No second
  // command stack. A board-level undo never consumes another session's data.
  #previous = new WeakMap();

  constructor({
    board, hostId, openings, inner, outer, core, keyColors = null,
    anchorOptions = { mode: 'fixed_center' }, expectedVersion, expectedRevision,
  }) {
    this.#board = board;
    this.#hostId = hostId;
    this.#settings = deepFreezeClone({ inner, outer, core, keyColors });
    this.#anchorOptions = deepFreezeClone(anchorOptions);
    this.#current = bakeManualWallWithOpenings({
      board, hostId, openings, ...this.#settings, expectedVersion, expectedRevision,
    });
    this.#record = board.get(hostId);
  }

  get current() { return this.#current; }
  get hostId() { return this.#hostId; }

  #check(expectedRevision, expectedVersion) {
    requireAdapter(this.#current, 'SESSION_DISPOSED');
    const board = this.#board;
    requireAdapter(expectedRevision === undefined || expectedRevision === board.revision, 'STALE_BOARD_REVISION');
    requireAdapter(expectedVersion === undefined || expectedVersion === this.#record.version, 'STALE_HOST_VERSION');
    requireAdapter(board.get(this.#hostId) === this.#record, 'STALE_SESSION_SNAPSHOT');
  }

  #publish(prepared) {
    const prev = this.#current;
    this.#record = this.#board.get(this.#hostId);
    this.#current = prepared.finish(this.#record, this.#board.revision);
    prev.dispose();
    return this.#current;
  }

  applyResize(change, { anchorOptions = this.#anchorOptions, expectedRevision, expectedVersion } = {}) {
    this.#check(expectedRevision, expectedVersion);
    const board = this.#board;
    const prev = this.#current;
    requireAdapter(board.revision === prev.source.revision, 'STALE_SESSION_SNAPSHOT');
    const draft = typeof board.previewResize === 'function'
      ? board.previewResize(this.#hostId, change, {
        expectedRevision: prev.source.revision, expectedVersion: this.#record.version,
      })
      : board.preview(this.#hostId, change); // MANUAL-PART-1 compatibility
    let prepared;
    let committed;
    try {
      const frame = extractManualWallFrame(draft.part);
      const openings = prev.openings.map(o => reanchorOpening(o, prev.frame, frame, anchorOptions));
      prepared = prepareWall(board, draft.part, openings, this.#settings);
      committed = draft.commit();
    } catch (err) {
      prepared?.dispose();
      draft.cancel();
      throw err;
    }
    this.#previous.set(committed, {
      head: board.historyHead, record: this.#record, openings: prev.openings,
    });
    return this.#publish(prepared);
  }

  undo({ expectedRevision, expectedVersion } = {}) {
    this.#check(expectedRevision, expectedVersion);
    const previous = this.#previous.get(this.#record);
    if (!previous) return null;
    const board = this.#board;
    const revision = board.revision;
    // MANUAL-PART-1 has no head receipt, so fail closed after any external write.
    requireAdapter(previous.head === undefined
      ? revision === this.#current.source.revision
      : previous.head === board.historyHead, 'STALE_SESSION_HISTORY');
    const prepared = prepareWall(board, previous.record.part, previous.openings, this.#settings);
    try {
      board.undo({ expectedRevision: revision, expectedHead: previous.head });
    } catch (err) {
      prepared.dispose();
      throw err;
    }
    this.#previous.delete(this.#record);
    return this.#publish(prepared);
  }

  dispose() {
    if (this.#current) {
      this.#current.dispose();
      this.#current = null;
    }
  }
}
