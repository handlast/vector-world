// Independent bounded non-intersecting glass sorting & CPU sorted-over reference (VW-340/341/347).
// Strictly separates real transparent glass panes from opaque frames and solid walls,
// ensures camera-depth back-to-front ordering independent of insertion order, shares ONE
// ShaderMaterial across all glass panes (zero per-pane full Material objects), and explicitly
// reports intersecting/crossing panes as WAIT rather than faking physical OIT/refraction.

import * as THREE from 'three';

const EPS = 1e-6;

function finiteVec3(v, err) {
  if (!Array.isArray(v) || v.length !== 3 || !v.every(n => typeof n === 'number' && Number.isFinite(n))) {
    throw new Error(err);
  }
}

/**
 * Extract independent glass pane descriptors directly from a bakeCreativeParts result.
 * Non-glass parts (frames, bricks, wood, concrete, metal) are strictly excluded.
 */
export function extractGlassPaneDescriptors(baked) {
  if (!baked || !baked.geometry || !Array.isArray(baked.children)) {
    throw new Error('INVALID_BAKED_RESULT');
  }
  const g = baked.geometry;
  const posAttr = g.attributes.position;
  const idxAttr = g.index;
  if (!posAttr || !idxAttr) throw new Error('MISSING_GEOMETRY_BUFFERS');

  const paneMap = new Map();
  const triCount = Math.floor(g.drawRange.count / 3);
  for (let t = 0; t < triCount; t++) {
    const child = baked.childAt({ faceIndex: t });
    if (!child || child.part.role !== 'glass') continue;
    let entry = paneMap.get(child.childId);
    if (!entry) {
      entry = {
        childId: child.childId,
        sourceId: child.sourceId,
        color: child.part.color,
        finish: child.part.meta?.surfaceFinish ?? 'clear_arch',
        triangles: [],
        lo: [Infinity, Infinity, Infinity],
        hi: [-Infinity, -Infinity, -Infinity],
      };
      paneMap.set(child.childId, entry);
    }
    const i0 = idxAttr.getX(t * 3);
    const i1 = idxAttr.getX(t * 3 + 1);
    const i2 = idxAttr.getX(t * 3 + 2);
    entry.triangles.push(i0, i1, i2);
    for (const vi of [i0, i1, i2]) {
      const x = posAttr.getX(vi), y = posAttr.getY(vi), z = posAttr.getZ(vi);
      if (x < entry.lo[0]) entry.lo[0] = x;
      if (y < entry.lo[1]) entry.lo[1] = y;
      if (z < entry.lo[2]) entry.lo[2] = z;
      if (x > entry.hi[0]) entry.hi[0] = x;
      if (y > entry.hi[1]) entry.hi[1] = y;
      if (z > entry.hi[2]) entry.hi[2] = z;
    }
  }

  const panes = [];
  for (const entry of paneMap.values()) {
    const center = [
      (entry.lo[0] + entry.hi[0]) * 0.5,
      (entry.lo[1] + entry.hi[1]) * 0.5,
      (entry.lo[2] + entry.hi[2]) * 0.5,
    ];
    const radius = Math.hypot(
      (entry.hi[0] - entry.lo[0]) * 0.5,
      (entry.hi[1] - entry.lo[1]) * 0.5,
      (entry.hi[2] - entry.lo[2]) * 0.5
    );
    panes.push({
      childId: entry.childId,
      sourceId: entry.sourceId,
      color: entry.color,
      finish: entry.finish,
      center,
      radius,
      aabb: { lo: entry.lo, hi: entry.hi },
      triangleIndices: entry.triangles,
      triangleCount: entry.triangles.length / 3,
    });
  }
  return panes;
}

/**
 * Deterministic back-to-front depth sort for independent non-intersecting glass panes.
 * Uses exact squared distance or projection along camera forward direction with stable
 * childId tie-breaking, independent of board insertion order.
 */
export function sortGlassPanesBackToFront(panes, cameraPos, viewDir = null) {
  if (!Array.isArray(panes)) throw new Error('INVALID_PANES_ARRAY');
  finiteVec3(cameraPos, 'INVALID_CAMERA_POS');
  let dir = null;
  if (viewDir !== null) {
    finiteVec3(viewDir, 'INVALID_VIEW_DIR');
    const len = Math.hypot(viewDir[0], viewDir[1], viewDir[2]);
    if (len < 1e-12) throw new Error('ZERO_VIEW_DIR');
    dir = [viewDir[0] / len, viewDir[1] / len, viewDir[2] / len];
  }
  const scored = panes.map((pane) => {
    finiteVec3(pane?.center, 'INVALID_PANE_CENTER');
    const dx = pane.center[0] - cameraPos[0];
    const dy = pane.center[1] - cameraPos[1];
    const dz = pane.center[2] - cameraPos[2];
    const depth = dir ? (dx * dir[0] + dy * dir[1] + dz * dir[2]) : Math.hypot(dx, dy, dz);
    return { pane, depth };
  });
  scored.sort((a, b) => {
    const diff = b.depth - a.depth;
    if (Math.abs(diff) > EPS) return diff;
    return String(a.pane.childId).localeCompare(String(b.pane.childId));
  });
  return scored;
}

/**
 * Honest intersection boundary check: detects AABB-penetrating glass pane pairs.
 * Non-intersecting panes are supported for sorted-over alpha; intersecting panes
 * are explicitly flagged as WAIT (requires per-fragment OIT / VW-342..346, not faked).
 */
export function classifyGlassPaneIntersections(panes) {
  if (!Array.isArray(panes)) throw new Error('INVALID_PANES_ARRAY');
  const intersectingPairs = [];
  for (let i = 0; i < panes.length; i++) {
    for (let j = i + 1; j < panes.length; j++) {
      const a = panes[i].aabb, b = panes[j].aabb;
      const ox = Math.min(a.hi[0], b.hi[0]) - Math.max(a.lo[0], b.lo[0]);
      const oy = Math.min(a.hi[1], b.hi[1]) - Math.max(a.lo[1], b.lo[1]);
      const oz = Math.min(a.hi[2], b.hi[2]) - Math.max(a.lo[2], b.lo[2]);
      if (ox > 1e-4 && oy > 1e-4 && oz > 1e-4) {
        intersectingPairs.push({
          a: panes[i].childId,
          b: panes[j].childId,
          status: 'WAIT_INTERSECTING_GLASS_OIT',
        });
      }
    }
  }
  return {
    supported: intersectingPairs.length === 0,
    status: intersectingPairs.length === 0 ? 'SUPPORTED_NON_INTERSECTING' : 'WAIT_INTERSECTING_GLASS_OIT',
    intersectingPairs,
  };
}

/**
 * Pure CPU sorted-over reference compositor (VW-341 contract) in linear light space.
 * Accepts background RGB [0..1] and layers [{ depth, rgb: [r,g,b], alpha, id, opaqueDepth? }].
 * Layers occluded by opaqueDepth (depth >= opaqueDepth) are clipped before compositing.
 */
export function compositeSortedOverCPU(backgroundRGB, layers, { opaqueDepth = Infinity } = {}) {
  finiteVec3(backgroundRGB, 'INVALID_BACKGROUND_RGB');
  if (!Array.isArray(layers)) throw new Error('INVALID_LAYERS');
  if (typeof opaqueDepth !== 'number' || Number.isNaN(opaqueDepth)) {
    throw new Error('INVALID_OPAQUE_DEPTH');
  }
  const visible = [];
  for (const layer of layers) {
    if (!layer || typeof layer !== 'object') throw new Error('INVALID_LAYER');
    finiteVec3(layer.rgb, 'INVALID_LAYER_RGB');
    if (typeof layer.alpha !== 'number' || !Number.isFinite(layer.alpha) || layer.alpha < 0 || layer.alpha > 1) {
      throw new Error('INVALID_LAYER_ALPHA');
    }
    if (typeof layer.depth !== 'number' || !Number.isFinite(layer.depth)) {
      throw new Error('INVALID_LAYER_DEPTH');
    }
    if (layer.depth < opaqueDepth - EPS) {
      visible.push(layer);
    }
  }
  visible.sort((a, b) => {
    const diff = b.depth - a.depth;
    if (Math.abs(diff) > EPS) return diff;
    return String(a.id ?? '').localeCompare(String(b.id ?? ''));
  });
  let r = backgroundRGB[0], g = backgroundRGB[1], b = backgroundRGB[2];
  for (const layer of visible) {
    const a = layer.alpha;
    const inv = 1 - a;
    r = layer.rgb[0] * a + r * inv;
    g = layer.rgb[1] * a + g * inv;
    b = layer.rgb[2] * a + b * inv;
  }
  return {
    rgb: [r, g, b],
    order: visible.map(l => l.id ?? null),
    clippedCount: layers.length - visible.length,
  };
}

/**
 * Build an opaque-only BufferGeometry sharing the exact 6-attribute buffers (zero vertex duplication)
 * by indexing only non-glass triangles, so `manual` draws opaque geometry in 1 draw call while
 * `glassGroup` draws each independent glass pane at its true world centroid for Three.js depth sort.
 */
export function buildOpaqueGeometryView(baked) {
  const g = baked.geometry;
  if (!baked.hasGlass) return null;
  const idx = g.index;
  const triCount = Math.floor(g.drawRange.count / 3);
  const opaqueIdx = [];
  for (let t = 0; t < triCount; t++) {
    if (baked.childAt({ faceIndex: t })?.part.role !== 'glass') {
      opaqueIdx.push(idx.getX(t * 3), idx.getX(t * 3 + 1), idx.getX(t * 3 + 2));
    }
  }
  const view = new THREE.BufferGeometry();
  for (const name of ['position', 'normal', 'aCol', 'aUv', 'aSem', 'color']) {
    if (g.attributes[name]) view.setAttribute(name, g.attributes[name]);
  }
  view.setIndex(new THREE.BufferAttribute(new Uint32Array(opaqueIdx), 1));
  view.boundingBox = g.boundingBox ? g.boundingBox.clone() : null;
  view.boundingSphere = g.boundingSphere ? g.boundingSphere.clone() : null;
  return view;
}

/**
 * Synchronize a THREE.Group of centroid-positioned independent glass pane meshes,
 * ALL sharing ONE single `sharedGlassMaterial` (0 per-pane full Material objects created).
 * Disposes replaced pane geometries cleanly to guarantee zero GPU buffer leaks.
 */
export function syncGlassPaneGroup(group, baked, sharedGlassMaterial) {
  if (!group || !sharedGlassMaterial) throw new Error('INVALID_GLASS_GROUP_ARGS');
  // Dispose previous pane geometries without touching sharedGlassMaterial.
  while (group.children.length > 0) {
    const old = group.children.pop();
    if (old.geometry) old.geometry.dispose();
  }
  if (!baked || !baked.hasGlass) return { paneCount: 0, triangleCount: 0, intersections: { supported: true, status: 'SUPPORTED_NON_INTERSECTING', intersectingPairs: [] } };

  const panes = extractGlassPaneDescriptors(baked);
  const intersections = classifyGlassPaneIntersections(panes);
  const srcPos = baked.geometry.attributes.position;
  const srcNor = baked.geometry.attributes.normal;
  const srcCol = baked.geometry.attributes.aCol;
  const srcUv = baked.geometry.attributes.aUv;
  const srcSem = baked.geometry.attributes.aSem;

  let totalTris = 0;
  for (const pane of panes) {
    const [cx, cy, cz] = pane.center;
    const remap = new Map();
    const pos = [], nor = [], col = [], uv = [], sem = [], idx = [];
    let nextV = 0;
    for (const srcI of pane.triangleIndices) {
      let localI = remap.get(srcI);
      if (localI === undefined) {
        localI = nextV++;
        remap.set(srcI, localI);
        pos.push(srcPos.getX(srcI) - cx, srcPos.getY(srcI) - cy, srcPos.getZ(srcI) - cz);
        nor.push(srcNor.getX(srcI), srcNor.getY(srcI), srcNor.getZ(srcI));
        col.push(srcCol.getX(srcI), srcCol.getY(srcI), srcCol.getZ(srcI));
        uv.push(srcUv.getX(srcI), srcUv.getY(srcI));
        sem.push(srcSem.getX(srcI), srcSem.getY(srcI), srcSem.getZ(srcI), srcSem.getW(srcI));
      }
      idx.push(localI);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
    geo.setAttribute('aCol', new THREE.Float32BufferAttribute(col, 3));
    geo.setAttribute('color', geo.attributes.aCol);
    geo.setAttribute('aUv', new THREE.Float32BufferAttribute(uv, 2));
    geo.setAttribute('aSem', new THREE.Float32BufferAttribute(sem, 4));
    geo.setIndex(new THREE.BufferAttribute(new Uint32Array(idx), 1));
    geo.computeBoundingBox();
    geo.computeBoundingSphere();

    const mesh = new THREE.Mesh(geo, sharedGlassMaterial);
    mesh.name = `glass_pane:${pane.childId}`;
    mesh.position.set(cx, cy, cz);
    mesh.userData = { childId: pane.childId, sourceId: pane.sourceId, role: 'glass' };
    group.add(mesh);
    totalTris += pane.triangleCount;
  }
  return { paneCount: panes.length, triangleCount: totalTris, intersections };
}
