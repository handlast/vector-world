import {normalizeWindowArch,archWallCornerChildren,archTrimChildren,normalizeWindowRound,roundWallCornerChildren,roundTrimChildren} from './window_arch.mjs';
import {normalizeWindowSlider,windowSliderChildren} from './window_slider.mjs';
import {normalizeWindowSash,windowSashChildren} from './window_sash.mjs';
import {normalizeWindowCraft,assertWindowCraftNeighbors,windowCraftChildren} from './window_craft.mjs';
import {normalizeDoorLeaf,doorLeafAssemblyChildren} from './door_leaf.mjs';
// Pillar B (VW-505-512/177/617/618/653/657/658):
// Genuine rectangular wall door/window openings integrated with the single
// ManualPartTransactionPort ledger, WALL-OPENING-1 (partitionWallRectOpenings),
// VW-657 (extractManualWallFrame, reanchorOpening), and all 5 material families.
// Zero fake transparent holes: solid & multi-piece families are geometrically
// partitioned/truncated into validated convex vector prisms.
import { partitionWallRectOpenings } from '../../web/tw-buildings/city/profile-opening/wallRectOpeningPartition.mjs';
import { extractManualWallFrame, reanchorOpening } from '../../research/vw_657/manualWallOpeningAdapter.mjs';
import { validateManualPartState, resizeManualMemberAxis } from '../../research/vw_636/manualPartTransaction.mjs';
import {defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
import { manualTiltFrame } from './manual_tilt.mjs';

const EPS = 1e-7;
const ALLOWED_KINDS = new Set(['window', 'door']);
const ALLOWED_FRAME_STYLES = new Set(['none', 'frame', 'glazed']);
const ALLOWED_OPENING_KEYS = new Set(['id', 'kind', 'u0', 'u1', 'v0', 'v1', 'frameStyle', 'frameWidthM', 'frameRole', 'frameColor', 'hostId', 'shared', 'leaf', 'craft', 'sash', 'slider', 'shape']);

const finite = v => typeof v === 'number' && Number.isFinite(v);

function rectsOverlapArea(a, b) {
  const ox = Math.min(a.u1, b.u1) - Math.max(a.u0, b.u0);
  const oy = Math.min(a.v1, b.v1) - Math.max(a.v0, b.v0);
  return (ox > EPS && oy > EPS) ? ox * oy : 0;
}

/**
 * Extract local rectangular basis (u in [0, w], v in [0, h]) for upright OR tilted wall parts.
 */
export function wallLocalBasis(part) {
  const frame = manualTiltFrame(part);
  const w = frame.dimensions.widthM;
  const h = frame.dimensions.height;
  const d = frame.dimensions.depthM;
  const [a, b, , c] = part.poly;
  const u = [(b[0] - a[0]) / w, (b[1] - a[1]) / w];
  const v = [(c[0] - a[0]) / h, (c[1] - a[1]) / h];
  const tilted = Math.abs(u[0] - 1) > 1e-9 || Math.abs(u[1]) > 1e-9 || Math.abs(v[0]) > 1e-9 || Math.abs(v[1] - 1) > 1e-9;
  return {
    originPoly: a,
    u,
    v,
    width: w,
    height: h,
    depth: d,
    tilted,
    frame,
    toLocalXY(uu, vv) {
      return [a[0] + uu * u[0] + vv * v[0], a[1] + uu * u[1] + vv * v[1]];
    },
  };
}

/**
 * Strictly validate openings against a real wall part's dimensions.
 * Rejects unknown fields, non-finite values, out-of-bounds, overlaps, duplicate IDs,
 * roof parts, and openings that annihilate 100% of wall area.
 */
export function validateOpeningsForPart(part, openings) {
  if (!part || typeof part !== 'object') throw new Error('OPENING_INVALID_PART');
  if(part.meta?.construction==='rawLog')throw new Error('RAWLOG_OPENING_UNSUPPORTED');
  if (part.meta?.roof) throw new Error('ROOF_OPENING_UNSUPPORTED');
  if (!Array.isArray(openings)) throw new Error('OPENINGS_ARRAY_REQUIRED');
  if(openings.length>24)throw new Error('OPENING_COUNT_LIMIT');
  const basis = wallLocalBasis(part);
  const seen = new Set();
  const normalized = [];
  let openingArea = 0;

  for (let i = 0; i < openings.length; i++) {
    const raw = openings[i];
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
      throw new Error(`OPENING_INVALID_ITEM:${i}`);
    }
    for (const k of Object.keys(raw)) {
      if (!ALLOWED_OPENING_KEYS.has(k)) throw new Error(`OPENING_UNKNOWN_FIELD:${k}`);
    }
    if (typeof raw.id !== 'string' || !raw.id.trim()) throw new Error(`OPENING_INVALID_ID:${i}`);
    if (seen.has(raw.id)) throw new Error(`OPENING_DUPLICATE_ID:${raw.id}`);
    seen.add(raw.id);

    if (raw.hostId !== undefined && raw.hostId !== part.id) {
      throw new Error(`OPENING_WRONG_HOST_ID:${raw.hostId}!=${part.id}`);
    }
    const kind = raw.kind ?? 'window';
    if (!ALLOWED_KINDS.has(kind)) throw new Error(`OPENING_INVALID_KIND:${String(kind)}`);
    const frameStyle = raw.frameStyle ?? 'none';
    if (!ALLOWED_FRAME_STYLES.has(frameStyle)) throw new Error(`OPENING_INVALID_FRAME_STYLE:${String(frameStyle)}`);

    const { u0, u1, v0, v1 } = raw;
    if (![u0, u1, v0, v1].every(finite)) throw new Error(`OPENING_NON_FINITE:${raw.id}`);
    if (!(u1 - u0 > 0.05 && v1 - v0 > 0.05)) throw new Error(`OPENING_TOO_SMALL_OR_DEGENERATE:${raw.id}`);
    if (u0 < -EPS || v0 < -EPS || u1 > basis.width + EPS || v1 > basis.height + EPS) {
      throw new Error(`OPENING_OUT_OF_BOUNDS:${raw.id}`);
    }
    const cu0 = Math.max(0, Math.min(basis.width, u0));
    const cu1 = Math.max(0, Math.min(basis.width, u1));
    const cv0 = Math.max(0, Math.min(basis.height, v0));
    const cv1 = Math.max(0, Math.min(basis.height, v1));
    if (kind === 'door' && cv0 > 0.02) {
      throw new Error(`OPENING_DOOR_NOT_GROUNDED:${raw.id}:v0=${cv0}`);
    }

    const frameWidthM = raw.frameWidthM ?? 0.045;
    if (!finite(frameWidthM) || frameWidthM <= 0 || frameWidthM >= Math.min(cu1 - cu0, cv1 - cv0) * 0.4) {
      throw new Error(`OPENING_INVALID_FRAME_WIDTH:${raw.id}`);
    }

    if(raw.frameRole!==undefined&&!['wood','tile','concrete','metal','glass'].includes(raw.frameRole))throw Error('OPENING_INVALID_FRAME_ROLE');
    if(raw.frameColor!==undefined&&(!Number.isInteger(raw.frameColor)||raw.frameColor<0||raw.frameColor>0xffffff))throw Error('OPENING_INVALID_FRAME_COLOR');
    let shared;
    if(raw.shared!==undefined){
      const g=raw.shared,e=1e-6,sc=part.id.split('/')[0]+'/';
      if(!g||typeof g!=='object'||Array.isArray(g)||Object.keys(g).some(k=>!['id','peerId','seam','netWidthM','nx','nz'].includes(k))||
       typeof g.id!=='string'||g.id!==raw.id||g.id.length>128||typeof g.peerId!=='string'||g.peerId===part.id||!g.peerId.startsWith(sc)||
       !['left','right'].includes(g.seam)||!finite(g.netWidthM)||g.netWidthM<.4||g.netWidthM>1.25||
       !finite(g.nx)||!finite(g.nz)||Math.abs(Math.hypot(g.nx,g.nz)-1)>e||Math.abs(g.nx)<.95||
       (g.seam==='left'?(g.nx>=0||cu0>e):(g.nx<=0||Math.abs(cu1-basis.width)>e))||
       basis.tilted||kind!=='door'||cv0>e||!['none','frame'].includes(frameStyle)||!['wood','metal'].includes(raw.frameRole)||!Number.isInteger(raw.frameColor))throw Error('INVALID_SHARED_DOOR_SLICE');
      shared=Object.freeze({...g});
    }
    const item = {
      id: raw.id,
      kind,
      u0: cu0,
      u1: cu1,
      v0: cv0,
      v1: cv1,
      frameStyle,
      frameWidthM,
      ...(raw.frameRole !== undefined ? { frameRole: raw.frameRole } : {}),
      ...(raw.frameColor !== undefined ? { frameColor: raw.frameColor } : {}),
      ...(shared?{shared}:{}),
    };
    if(raw.shape==='circle'){item.shape=normalizeWindowRound(part,item,basis,raw);item.v1=item.v0+(item.u1-item.u0);}else if(raw.shape!==undefined&&raw.shape!=='rect'){item.shape=normalizeWindowArch(part,item,basis,raw);}
    if(raw.craft!==undefined)item.craft=normalizeWindowCraft(part,item,basis,raw.craft);
    if(raw.leaf!==undefined)item.leaf=normalizeDoorLeaf(part,item,basis,raw.leaf);
    if(raw.sash!==undefined)item.sash=normalizeWindowSash(part,item,basis,raw.sash);
    if(raw.slider!==undefined)item.slider=normalizeWindowSlider(part,item,basis,raw.slider);
    for (const prev of normalized) {
      if (rectsOverlapArea(prev, item) > 0) {
        throw new Error(`OPENING_OVERLAP:${prev.id}:${item.id}`);
      }
    }
    openingArea += (cu1 - cu0) * (cv1 - cv0);
    normalized.push(Object.freeze(item));
  }

  assertWindowCraftNeighbors(normalized);
  const wallArea = basis.width * basis.height;
  if (normalized.length > 0 && wallArea - openingArea <= 1e-4) {
    throw new Error('EMPTY_WALL_AFTER_OPENINGS');
  }
  return Object.freeze(normalized);
}

/**
 * Subtract a list of disjoint openings in [0, w]x[0, h] from a single local UV rectangle.
 * Deterministic disjoint strip clipping: never leaves overlaps or floating artifacts.
 */
export function subtractOpeningsFromRect(rect, openings) {
  let pieces = [{ u0: rect.u0, u1: rect.u1, v0: rect.v0, v1: rect.v1, tag: rect.tag ?? 'whole' }];
  for (const op of openings) {
    const next = [];
    for (const p of pieces) {
      if (op.u0 >= p.u1 - EPS || op.u1 <= p.u0 + EPS || op.v0 >= p.v1 - EPS || op.v1 <= p.v0 + EPS) {
        next.push(p);
        continue;
      }
      const x0 = Math.max(p.u0, op.u0);
      const x1 = Math.min(p.u1, op.u1);
      const y0 = Math.max(p.v0, op.v0);
      const y1 = Math.min(p.v1, op.v1);
      if (x0 - p.u0 > EPS) next.push({ u0: p.u0, u1: x0, v0: p.v0, v1: p.v1, tag: `${p.tag}_l` });
      if (p.u1 - x1 > EPS) next.push({ u0: x1, u1: p.u1, v0: p.v0, v1: p.v1, tag: `${p.tag}_r` });
      if (y0 - p.v0 > EPS) next.push({ u0: x0, u1: x1, v0: p.v0, v1: y0, tag: `${p.tag}_b` });
      if (p.v1 - y1 > EPS) next.push({ u0: x0, u1: x1, v0: y1, v1: p.v1, tag: `${p.tag}_t` });
    }
    pieces = next;
  }
  // Filter out float32-sub-millimetre slivers that cannot form valid triangles
  return pieces.filter(p => (p.u1 - p.u0) > 1e-4 && (p.v1 - p.v0) > 1e-4);
}

/**
 * Build real optional perimeter trim & optional recessed glazing strips for an opening.
 * When frameStyle === 'none', returns [] (100% open raycastable void).
 */
export function buildOpeningTrimChildren(part, opening, basis, maxRemaining) {
  if(opening.shape==='arch')return archTrimChildren(part,opening,basis,maxRemaining);
  if(opening.shape==='circle')return roundTrimChildren(part,opening,basis,maxRemaining);
  if (opening.frameStyle === 'none') {const craft=windowCraftChildren(part,opening,basis,maxRemaining);return [...craft,...doorLeafAssemblyChildren(part,opening,maxRemaining-craft.length)];}
  const fw = opening.frameWidthM ?? 0.045;
  const { u0, u1, v0, v1 } = opening;
  const z0 = part.z[0], z1 = part.z[1];
  const zCenter = (z0 + z1) * 0.5;
  const frameDepth = Math.min(basis.depth, Math.max(0.04, basis.depth * 0.92));
  const fz = [zCenter - frameDepth * 0.5, zCenter + frameDepth * 0.5];
  const frameRole = opening.frameRole ?? (part.role === 'wood' ? 'wood' : 'metal');
  const frameColor = opening.frameColor ?? (frameRole === 'wood' ? 0x8f5d34 : 0x4b5359);

  let strips = [
    { name: 'jamb_l', u0, u1: u0 + fw, v0, v1, role: frameRole, color: frameColor, z: fz },
    { name: 'jamb_r', u0: u1 - fw, u1, v0, v1, role: frameRole, color: frameColor, z: fz },
    { name: 'head', u0: u0 + fw, u1: u1 - fw, v0: v1 - fw, v1, role: frameRole, color: frameColor, z: fz },
  ];
  if(opening.shared){
    const g=opening.shared,isLeft=g.seam==='left',head=strips[2];
    strips=strips.filter(st=>st.name!==(isLeft?'jamb_l':'jamb_r'));
    // Extend the head past the joint only enough for a true mitred cut.
    // The two head halves are clipped by opposite copies of one physical
    // shared plane; neither leaf includes a bogus middle jamb or glass.
    const extend=Math.abs(g.nz/g.nx)*frameDepth*.5+.002;
    if(isLeft)head.u0=u0-extend;else head.u1=u1+extend;
    const seamX=basis.toLocalXY(isLeft?u0:u1,v1)[0];
    head.trimPlane={n:[g.nx,0,g.nz],d:g.nx*seamX+g.nz*zCenter};
  }
  const hasSill = opening.kind !== 'door' && v0 > EPS;
  if (hasSill) {
    strips.push({ name: 'sill', u0: u0 + fw, u1: u1 - fw, v0, v1: v0 + fw, role: frameRole, color: frameColor, z: fz });
  }
  if (opening.frameStyle === 'glazed' && !opening.sash && !opening.slider) {
    const clearance = 0.004;
    const gu0 = u0 + fw + clearance, gu1 = u1 - fw - clearance;
    const gv0 = (hasSill ? v0 + fw : v0) + clearance, gv1 = v1 - fw - clearance;
    if (gu1 - gu0 > 0.02 && gv1 - gv0 > 0.02) {
      const glassDepth = Math.min(0.024, basis.depth * 0.42);
      strips.push({
        name: 'pane',
        u0: gu0,
        u1: gu1,
        v0: gv0,
        v1: gv1,
        role: 'glass',
        color: 0x7ca2bd,
        z: [zCenter - glassDepth * 0.5, zCenter + glassDepth * 0.5],
      });
    }
  }
  if (strips.length > maxRemaining) throw new Error('CREATIVE_PARENT_CHILD_BUDGET');

  const frameChildren=strips.map(st => {
    const poly = [
      basis.toLocalXY(st.u0, st.v0),
      basis.toLocalXY(st.u1, st.v0),
      basis.toLocalXY(st.u1, st.v1),
      basis.toLocalXY(st.u0, st.v1),
    ];
    const childId = `${part.id}/opening/${opening.id}/${st.name}`;
    const childPart = validateManualPartState({
      ...part,
      id: childId,
      role: st.role,
      color: st.color,
      poly,
      z: [...st.z],
      meta: {
        ...part.meta,
        construction:'solid',
        surfaceFinish:defaultSurfaceFinish(st.role),
        isSubpart:true,
        sourceId:part.id,
        grainAxis:st.name.startsWith('jamb')?'y':'x',
        widthM: st.u1 - st.u0,
        height: st.v1 - st.v0,
        depthM: st.z[1] - st.z[0],
        baseY: poly[0][1],
        yawRad: part.yaw,
        origin: [...part.origin],
      },
    }, { owner: 'creative_opening_trim' });
    return { sourceId: part.id, childId, openingId: opening.id, trimPart: st.name, part: childPart,...(opening.shared?{sharedDoorId:opening.shared.id}:{}),...(st.trimPlane?{openingTrimPlane:st.trimPlane}:{}) };
  });
  const craft=windowCraftChildren(part,opening,basis,maxRemaining-frameChildren.length);
  const leaf=doorLeafAssemblyChildren(part,opening,maxRemaining-frameChildren.length-craft.length);
  const remaining=maxRemaining-frameChildren.length-craft.length-leaf.length,sash=windowSashChildren(part,opening,remaining);
  return [...frameChildren,...craft,...leaf,...sash,...windowSliderChildren(part,opening,remaining-sash.length)];
}

/**
 * B1: Partition a SOLID wall with genuine rectangular openings using verified
 * WALL-OPENING-1 (`partitionWallRectOpenings`) in the wall's exact local frame.
 */
export function deriveSolidWallWithOpenings(part, { maxChildren = 256 } = {}) {
  const openings = validateOpeningsForPart(part, part.meta?.openings ?? []);
  if (!openings.length) return [{ sourceId: part.id, childId: part.id, part }];
  const basis = wallLocalBasis(part);

  // Delegate solid rectangle subtraction to the verified WALL-OPENING-1 module!
  const partitioned = partitionWallRectOpenings({
    hostId: part.id,
    width: basis.width,
    height: basis.height,
    thickness: basis.depth,
    role: part.role,
    color: part.color,
    lod: part.lod,
    origin: [...part.origin],
    yaw: part.yaw,
    baseY: 0,
  }, openings.map(o => ({ id: o.id, u0: o.u0, u1: o.u1, v0: o.v0, v1: o.v1 })));

  if (!partitioned.rects.length) throw new Error('EMPTY_WALL_AFTER_OPENINGS');
  if (partitioned.rects.length > maxChildren) throw new Error('CREATIVE_PARENT_CHILD_BUDGET');

  const out = partitioned.rects.map((r, idx) => {
    const poly = [
      basis.toLocalXY(r.u0, r.v0),
      basis.toLocalXY(r.u1, r.v0),
      basis.toLocalXY(r.u1, r.v1),
      basis.toLocalXY(r.u0, r.v1),
    ];
    const childId = `${part.id}/opening_solid/p${idx}`;
    const childPart = validateManualPartState({
      ...part,
      id: childId,
      poly,
      z: [...part.z],
      meta: {
        ...part.meta,
        uvFrameSource:{poly:part.poly,z:part.z,origin:part.origin,yaw:part.yaw,meta:{widthM:part.meta.widthM}},
        widthM: r.u1 - r.u0,
        height: r.v1 - r.v0,
        depthM: basis.depth,
        baseY: poly[0][1],
        yawRad: part.yaw,
        origin: [...part.origin],
      },
    }, { owner: 'creative_solid_opening_piece' });
    return { sourceId: part.id, childId, rect: r, part: childPart };
  });

  for (const op of openings) {
    out.push(...archWallCornerChildren(part,op,basis,maxChildren-out.length));
    out.push(...roundWallCornerChildren(part,op,basis,maxChildren-out.length));
    const trim = buildOpeningTrimChildren(part, op, basis, maxChildren - out.length);
    out.push(...trim);
  }
  return out;
}

/**
 * B3: Clip derived material-family children (wood slats, brick runningBond, precast,
 * thinRibs, openFrame, glazedFrame) against ALL real wall openings in local (u, v) space.
 * Zero phantom bars/bricks inside the opening void; every retained fragment validated.
 */
export function clipDerivedChildrenToOpenings(part, rawChildren, { maxChildren = 256 } = {}) {
  const openings = validateOpeningsForPart(part, part.meta?.openings ?? []);
  if (!openings.length) return rawChildren;
  const basis = wallLocalBasis(part);
  const out = [];

  for (let i = 0; i < rawChildren.length; i++) {
    const c = rawChildren[i];
    // Raw children are already in upright [0, w]x[0, h] if called before tilt back-map,
    // or in source local XY if upright. Extract their local (u, v) bounds via basis projection.
    const [p0, , p2] = c.part.poly;
    const du0 = (p0[0] - basis.originPoly[0]) * basis.u[0] + (p0[1] - basis.originPoly[1]) * basis.u[1];
    const dv0 = (p0[0] - basis.originPoly[0]) * basis.v[0] + (p0[1] - basis.originPoly[1]) * basis.v[1];
    const du1 = (p2[0] - basis.originPoly[0]) * basis.u[0] + (p2[1] - basis.originPoly[1]) * basis.u[1];
    const dv1 = (p2[0] - basis.originPoly[0]) * basis.v[0] + (p2[1] - basis.originPoly[1]) * basis.v[1];
    const rect = { u0: Math.min(du0, du1), u1: Math.max(du0, du1), v0: Math.min(dv0, dv1), v1: Math.max(dv0, dv1), tag: 'f' };
    const frags = subtractOpeningsFromRect(rect, openings);

    for (let k = 0; k < frags.length; k++) {
      if (out.length >= maxChildren) throw new Error('CREATIVE_PARENT_CHILD_BUDGET');
      const f = frags[k];
      const poly = [
        basis.toLocalXY(f.u0, f.v0),
        basis.toLocalXY(f.u1, f.v0),
        basis.toLocalXY(f.u1, f.v1),
        basis.toLocalXY(f.u0, f.v1),
      ];
      const childId = frags.length === 1 && Math.abs(f.u0 - rect.u0) < EPS && Math.abs(f.u1 - rect.u1) < EPS &&
        Math.abs(f.v0 - rect.v0) < EPS && Math.abs(f.v1 - rect.v1) < EPS
        ? c.childId
        : `${c.childId}/clip_${k}`;
      const nextPart = validateManualPartState({
        ...c.part,
        id: childId,
        poly,
        z: [...c.part.z],
        meta: {
          ...c.part.meta,
          uvFrameSource:{poly:c.part.poly,z:c.part.z,origin:c.part.origin,yaw:c.part.yaw,meta:{widthM:c.part.meta.widthM}},
          materialChildId:c.childId,
          widthM: f.u1 - f.u0,
          height: f.v1 - f.v0,
          depthM: c.part.z[1] - c.part.z[0],
          baseY: poly[0][1],
          yawRad: c.part.yaw,
          origin: [...c.part.origin],
        },
      }, { owner: 'creative_material_opening_clip' });
      out.push({ ...c, sourceId: part.id, childId, part: nextPart });
    }
  }

  if (!out.length) throw new Error('EMPTY_WALL_AFTER_OPENINGS');
  for (const op of openings) {
    const trim = buildOpeningTrimChildren(part, op, basis, maxChildren - out.length);
    out.push(...trim);
  }
  return out;
}

/**
 * B2: Resolve exact host wall & local (u, v) point from a real Three.js ray hit.
 * Overlapping walls never mis-bind: checks baked.memberAt(hit), board membership,
 * revision/version, and exact local wall containment.
 */
export function resolveOpeningHostFromHit(board, baked, rayHit, { expectedRevision } = {}) {
  if (!board || !baked || !rayHit || !rayHit.point) return null;
  if (expectedRevision !== undefined && board.revision !== expectedRevision) return null;
  const hostId = baked.memberAt(rayHit);
  if (!hostId || !board.has(hostId)) return null;
  const rec = board.get(hostId);
  if (rec.part.meta?.roof) return null;
  const basis = wallLocalBasis(rec.part);
  // Inverse world -> local (x, y, z) matching bake.mjs exact transform
  const co = Math.cos(rec.part.yaw), si = Math.sin(rec.part.yaw);
  const dx = rayHit.point.x - rec.part.origin[0];
  const dz = rayHit.point.z - rec.part.origin[1];
  const lx = co * dx - si * dz;
  const lz = si * dx + co * dz;
  const ly = rayHit.point.y;
  if (lz < rec.part.z[0] - 0.02 || lz > rec.part.z[1] + 0.02) return null;
  const u = (lx - basis.originPoly[0]) * basis.u[0] + (ly - basis.originPoly[1]) * basis.u[1];
  const v = (lx - basis.originPoly[0]) * basis.v[0] + (ly - basis.originPoly[1]) * basis.v[1];
  if (u < -0.01 || u > basis.width + 0.01 || v < -0.01 || v > basis.height + 0.01) return null;
  return Object.freeze({
    hostId: rec.id,
    version: rec.version,
    generation: rec.generation,
    revision: board.revision,
    u: Math.max(0, Math.min(basis.width, u)),
    v: Math.max(0, Math.min(basis.height, v)),
    wallWidth: basis.width,
    wallHeight: basis.height,
    wallDepth: basis.depth,
  });
}

/**
 * Helper to create a legal centered window or grounded door spec inside a real wall part.
 */
export function buildDefaultOpeningSpec(part, {
  kind = 'window',
  id = null,
  widthM = null,
  heightM = null,
  centerU = null,
  sillV = null,
  frameStyle = 'none',
} = {}) {
  const basis = wallLocalBasis(part);
  const existing = Array.isArray(part.meta?.openings) ? part.meta.openings : [];
  const opId = id ?? `${kind}_${existing.length + 1}`;
  if (kind === 'door') {
    const w = widthM ?? Math.min(0.95, Math.max(0.5, basis.width * 0.42));
    const h = heightM ?? Math.min(2.05, Math.max(0.8, basis.height * 0.78));
    const cu = centerU ?? basis.width * 0.5;
    return {
      id: opId,
      kind: 'door',
      u0: cu - w * 0.5,
      u1: cu + w * 0.5,
      v0: 0,
      v1: h,
      frameStyle,
    };
  }
  const w = widthM ?? Math.min(1.0, Math.max(0.45, basis.width * 0.46));
  const h = heightM ?? Math.min(0.95, Math.max(0.45, basis.height * 0.44));
  const cu = centerU ?? basis.width * 0.5;
  const v0 = sillV ?? Math.max(0.15, (basis.height - h) * 0.52);
  return {
    id: opId,
    kind: 'window',
    u0: cu - w * 0.5,
    u1: cu + w * 0.5,
    v0,
    v1: v0 + h,
    frameStyle,
  };
}

/**
 * Single-ledger atomic preview for adding an opening to an existing wall.
 */
export function previewAddOpening(board, hostId, openingSpec, opts = {}) {
  return board.previewControlledEdit(hostId, {
    ...opts,
    op: 'add_opening',
    transform: part => {
      const existing = Array.isArray(part.meta?.openings) ? part.meta.openings : [];
      const nextOpenings = validateOpeningsForPart(part, [...existing, openingSpec]);
      return { ...part, meta: { ...part.meta, openings: nextOpenings } };
    },
  });
}

/**
 * Single-ledger atomic preview for updating an existing opening (dimensions, position, frameStyle).
 */
export function previewUpdateOpening(board, hostId, openingId, patch, opts = {}) {
  return board.previewControlledEdit(hostId, {
    ...opts,
    op: 'update_opening',
    transform: part => {
      const existing = Array.isArray(part.meta?.openings) ? part.meta.openings : [];
      const idx = existing.findIndex(o => o.id === openingId);
      if (idx === -1) throw new Error(`OPENING_NOT_FOUND:${openingId}`);
      const updated = existing.map((o, i) => {if(i!==idx)return o;const q={...o,...patch,id:openingId};if(patch.craft===null)delete q.craft;return q;});
      const nextOpenings = validateOpeningsForPart(part, updated);
      return { ...part, meta: { ...part.meta, openings: nextOpenings } };
    },
  });
}

/**
 * Single-ledger atomic preview for removing an opening from a wall.
 */
export function previewRemoveOpening(board, hostId, openingId, opts = {}) {
  return board.previewControlledEdit(hostId, {
    ...opts,
    op: 'remove_opening',
    transform: part => {
      const existing = Array.isArray(part.meta?.openings) ? part.meta.openings : [];
      if (!existing.some(o => o.id === openingId)) throw new Error(`OPENING_NOT_FOUND:${openingId}`);
      const remaining = existing.filter(o => o.id !== openingId);
      const nextMeta = { ...part.meta };
      if (remaining.length) nextMeta.openings = remaining;
      else delete nextMeta.openings;
      return { ...part, meta: nextMeta };
    },
  });
}

/**
 * Resize a wall that owns openings using verified VW-657 `reanchorOpening` inside ONE
 * atomic `ManualPartTransactionPort` transaction. Rejects any resize that pushes an
 * opening out of bounds or causes overlaps, leaving board untouched.
 */
export function previewResizeWithOpenings(board, hostId, change, {
  anchorMode = 'fixed_center',
  anchorEdge = 'left',
  allowProportional = false,
  ...opts
} = {}) {
  return board.previewControlledEdit(hostId, {
    ...opts,
    op: 'resize_with_openings',
    transform: part => {
      const existing = Array.isArray(part.meta?.openings) ? part.meta.openings : [];
      const resized = resizeManualMemberAxis(part, change);
      if (!existing.length) return resized;
      // Depth (z) resize does not alter (u, v) opening spans
      if (change.axis === 'z') {
        validateOpeningsForPart(resized, existing);
        return resized;
      }
      // For upright walls, reuse verified VW-657 extractManualWallFrame + reanchorOpening
      const prevBasis = wallLocalBasis(part);
      const nextBasis = wallLocalBasis(resized);
      let reanchored;
      if (!prevBasis.tilted && !nextBasis.tilted) {
        const prevFrame = extractManualWallFrame(part);
        const nextFrame = extractManualWallFrame(resized);
        reanchored = existing.map(op => {
          const moved = reanchorOpening(
            { id: op.id, u0: op.u0, u1: op.u1, v0: op.v0, v1: op.v1 },
            prevFrame,
            nextFrame,
            { mode: anchorMode, edge: anchorEdge, allowProportional },
          );
          return { ...op, u0: moved.u0, u1: moved.u1, v0: moved.v0, v1: moved.v1 };
        });
      } else {
        // Tilted wall local resize: shift u/v consistently with min vs center anchor
        const dW = nextBasis.width - prevBasis.width;
        const dH = nextBasis.height - prevBasis.height;
        const shiftU = change.axis === 'x' && change.anchor === 'center' ? dW * 0.5 : 0;
        const shiftV = change.axis === 'y' && change.anchor === 'center' ? dH * 0.5 : 0;
        reanchored = existing.map(op => ({
          ...op,
          u0: op.u0 + shiftU,
          u1: op.u1 + shiftU,
          v0: op.v0 + shiftV,
          v1: op.v1 + shiftV,
        }));
      }
      const validated = validateOpeningsForPart(resized, reanchored);
      return { ...resized, meta: { ...resized.meta, openings: validated } };
    },
  });
}
