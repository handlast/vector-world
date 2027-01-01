// RINGS-02: Dual-ring styling, deterministic curve picking, handle avoidance,
// touch 44 CSS px hit-zones, safe-zone clamping, and occluded arc trimming.

export const TOUCH_HIT_RADIUS_PX = 22; // 44 CSS px total hit diameter
export const MOUSE_HIT_RADIUS_PX = 10;
export const HANDLE_PRIORITY_MARGIN_PX = 4;

export const RING_STYLES = Object.freeze({
  yaw_world_y: Object.freeze({
    underlayColor: 'rgba(15, 23, 42, 0.72)',
    underlayWidthPx: 4,
    strokeColor: '#38bdf8',
    hoverColor: '#7dd3fc',
    strokeWidthPx: 2,
    hoverWidthPx: 3,
  }),
  tilt_local_z: Object.freeze({
    underlayColor: 'rgba(15, 23, 42, 0.72)',
    underlayWidthPx: 4,
    strokeColor: '#f59e0b',
    hoverColor: '#fcd34d',
    strokeWidthPx: 2,
    hoverWidthPx: 3,
  }),
});

function isFiniteNumber(v) {
  return typeof v === 'number' && Number.isFinite(v);
}

function deepFreeze(obj) {
  if (obj === null || typeof obj !== 'object' || Object.isFrozen(obj)) {
    return obj;
  }
  Object.freeze(obj);
  for (const key of Object.keys(obj)) {
    deepFreeze(obj[key]);
  }
  return obj;
}

export function pointToSegmentDistance(px, py, ax, ay, bx, by) {
  const dx = bx - ax;
  const dy = by - ay;
  const lenSq = dx * dx + dy * dy;
  if (lenSq <= 1e-12) {
    return { dist: Math.hypot(px - ax, py - ay), t: 0 };
  }
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lenSq));
  const projX = ax + t * dx;
  const projY = ay + t * dy;
  return { dist: Math.hypot(px - projX, py - projY), t };
}

export function getRingStyle(axisKind, hovered = false) {
  const base = RING_STYLES[axisKind];
  if (!base) {
    throw new Error(`UNKNOWN_AXIS_KIND: ${String(axisKind)}`);
  }
  return deepFreeze({
    axisKind,
    underlayColor: base.underlayColor,
    underlayWidthPx: base.underlayWidthPx,
    strokeColor: hovered ? base.hoverColor : base.strokeColor,
    strokeWidthPx: hovered ? base.hoverWidthPx : base.strokeWidthPx,
    hovered: Boolean(hovered),
  });
}

function isInsideRect(x, y, rect) {
  return x >= rect.x && x <= rect.x + rect.width && y >= rect.y && y <= rect.y + rect.height;
}

function isSafePoint(x, y, viewport, safeZones) {
  const pad = viewport.edgePaddingPx ?? 0;
  if (x < pad || x > viewport.width - pad || y < pad || y > viewport.height - pad) {
    return false;
  }
  for (const zone of safeZones) {
    if (isInsideRect(x, y, zone)) {
      return false;
    }
  }
  return true;
}

function validateViewport(viewport) {
  if (!viewport || !isFiniteNumber(viewport.width) || !isFiniteNumber(viewport.height)) {
    throw new Error('INVALID_VIEWPORT');
  }
  if (viewport.width < 32 || viewport.height < 32) {
    throw new Error('INVALID_VIEWPORT: dimensions must be >= 32');
  }
}

export function trimOccludedSegments(ring, options = {}) {
  if (!ring || !Array.isArray(ring.segments)) {
    throw new Error('INVALID_RING: segments array required');
  }
  const viewport = options.viewport;
  validateViewport(viewport);
  const safeZones = options.safeZones ?? [];
  if (!Array.isArray(safeZones)) {
    throw new Error('INVALID_SAFE_ZONES: expected array');
  }
  const occluderDepthAt = options.occluderDepthAt ?? null;
  if (occluderDepthAt !== null && typeof occluderDepthAt !== 'function') {
    throw new Error('INVALID_OCCLUDER: expected function');
  }
  const depthBias = options.depthBias ?? 0.02;

  const visibleSegments = [];
  for (const seg of ring.segments) {
    const midX = (seg.ax + seg.bx) * 0.5;
    const midY = (seg.ay + seg.by) * 0.5;
    if (!isSafePoint(midX, midY, viewport, safeZones)) {
      continue;
    }
    if (occluderDepthAt) {
      const occDepth = occluderDepthAt(midX, midY);
      if (isFiniteNumber(occDepth) && occDepth + depthBias < seg.avgDepth) {
        continue;
      }
    }
    visibleSegments.push({ ...seg });
  }
  return deepFreeze(visibleSegments);
}

export function pickDualRing(projected, pointer, options = {}) {
  if (!projected || !Array.isArray(projected.rings)) {
    throw new Error('INVALID_PROJECTED_RINGS');
  }
  if (!pointer || !isFiniteNumber(pointer.x) || !isFiniteNumber(pointer.y)) {
    throw new Error('INVALID_POINTER: x and y must be finite numbers');
  }
  const pointerType = options.pointerType ?? 'mouse';
  if (pointerType !== 'mouse' && pointerType !== 'touch' && pointerType !== 'pen') {
    throw new Error(`INVALID_POINTER_TYPE: ${String(pointerType)}`);
  }
  const hitRadiusPx =
    options.hitRadiusPx ?? (pointerType === 'touch' ? TOUCH_HIT_RADIUS_PX : MOUSE_HIT_RADIUS_PX);
  if (!isFiniteNumber(hitRadiusPx) || hitRadiusPx <= 0 || hitRadiusPx > 64) {
    throw new Error('INVALID_HIT_RADIUS: must be in (0, 64]');
  }

  const sizeHandles = options.sizeHandles ?? [];
  if (!Array.isArray(sizeHandles)) {
    throw new Error('INVALID_SIZE_HANDLES: expected array');
  }

  // Size/width/height/thickness handles always win when pointer is inside their priority zone.
  for (const h of sizeHandles) {
    if (!h || !isFiniteNumber(h.x) || !isFiniteNumber(h.y)) {
      throw new Error('INVALID_SIZE_HANDLE_ENTRY');
    }
    const r = (isFiniteNumber(h.radiusPx) ? h.radiusPx : MOUSE_HIT_RADIUS_PX) + HANDLE_PRIORITY_MARGIN_PX;
    if (Math.hypot(pointer.x - h.x, pointer.y - h.y) <= r) {
      return deepFreeze({
        hit: false,
        blockedBy: 'SIZE_HANDLE',
        handleId: h.id ?? null,
        ringId: null,
        axisKind: null,
        distancePx: Math.hypot(pointer.x - h.x, pointer.y - h.y),
      });
    }
  }

  const viewport = options.viewport;
  if (viewport) {
    validateViewport(viewport);
    const safeZones = options.safeZones ?? [];
    if (!isSafePoint(pointer.x, pointer.y, viewport, safeZones)) {
      return deepFreeze({
        hit: false,
        blockedBy: 'SAFE_ZONE',
        handleId: null,
        ringId: null,
        axisKind: null,
        distancePx: Infinity,
      });
    }
  }

  let best = null;
  for (const ring of projected.rings) {
    if (!ring.visible || !Array.isArray(ring.segments)) continue;
    const segments = viewport
      ? trimOccludedSegments(ring, {
          viewport,
          safeZones: options.safeZones ?? [],
          occluderDepthAt: options.occluderDepthAt ?? null,
        })
      : ring.segments;

    for (const seg of segments) {
      const { dist, t } = pointToSegmentDistance(pointer.x, pointer.y, seg.ax, seg.ay, seg.bx, seg.by);
      if (dist > hitRadiusPx) continue;
      const candidate = {
        ringId: ring.id,
        axisKind: ring.axisKind,
        segmentIndex: seg.index,
        distancePx: dist,
        t,
        depth: seg.avgDepth,
      };
      if (!best) {
        best = candidate;
      } else {
        const distDiff = candidate.distancePx - best.distancePx;
        if (Math.abs(distDiff) <= 0.5) {
          // Deterministic tie-breaker at crossing nodes: nearer depth first, then yaw before tilt.
          const depthDiff = candidate.depth - best.depth;
          if (Math.abs(depthDiff) > 1e-4) {
            if (depthDiff < 0) best = candidate;
          } else if (candidate.axisKind === 'yaw_world_y' && best.axisKind !== 'yaw_world_y') {
            best = candidate;
          }
        } else if (distDiff < 0) {
          best = candidate;
        }
      }
    }
  }

  if (!best) {
    return deepFreeze({
      hit: false,
      blockedBy: null,
      handleId: null,
      ringId: null,
      axisKind: null,
      distancePx: Infinity,
    });
  }

  return deepFreeze({
    hit: true,
    blockedBy: null,
    handleId: null,
    ringId: best.ringId,
    axisKind: best.axisKind,
    segmentIndex: best.segmentIndex,
    distancePx: best.distancePx,
    depth: best.depth,
    style: getRingStyle(best.axisKind, true),
  });
}
