/**
 * VW-597: W3C Pointer Events Level 3 pointerId capture/release transaction lifecycle.
 * - pointerdown validates finite coords & required rev, pins source & rev, and calls capture callback
 * - pointermove previews only (never commits)
 * - pointerup validates finite coords & matching rev, commits at most once, and releases capture
 * - pointercancel / lostpointercapture / Escape / detach cancel cleanly with zero pending leak
 * - foreign pointerId, duplicate pointerup, or late pointermove after cancel/commit cannot mutate state
 */

function isFiniteCoord(v) {
  return typeof v === 'number' && Number.isFinite(v);
}

function isValidRev(v) {
  return (typeof v === 'number' && Number.isInteger(v)) || (typeof v === 'string' && v.length > 0);
}

export function createPointerTransactionController({
  onPreview = () => {},
  onCommit = () => {},
  onCancel = () => {},
  onCapture = () => {},
  onRelease = () => {},
} = {}) {
  let active = null;
  let lastOutcome = null;
  let commitCount = 0;
  let cancelCount = 0;
  let previewCount = 0;
  const capturedIds = new Set();

  function releaseActive(reason) {
    if (!active) return;
    const pid = active.pointerId;
    const wasCaptured = capturedIds.has(pid);
    capturedIds.delete(pid);
    active = null;
    if (wasCaptured) {
      onRelease(pid, reason);
    }
  }

  function pointerDown(ev, { source = null, rev = null } = {}) {
    if (!ev || typeof ev.pointerId !== 'number' || !Number.isInteger(ev.pointerId)) {
      return { ok: false, reason: 'invalid_pointer_id' };
    }
    if (ev.button !== undefined && ev.button !== 0) {
      return { ok: false, reason: 'non_primary_button' };
    }
    if (!isFiniteCoord(ev.clientX) || !isFiniteCoord(ev.clientY)) {
      return { ok: false, reason: 'non_finite_pointer' };
    }
    if (!isValidRev(rev)) {
      return { ok: false, reason: 'missing_or_invalid_rev' };
    }
    if (active) {
      return { ok: false, reason: 'transaction_already_active', activePointerId: active.pointerId };
    }
    active = {
      pointerId: ev.pointerId,
      source,
      rev,
      startX: ev.clientX,
      startY: ev.clientY,
      lastX: ev.clientX,
      lastY: ev.clientY,
      hasMoved: false,
      state: 'pending',
    };
    capturedIds.add(ev.pointerId);
    onCapture(ev.pointerId);
    return { ok: true, state: 'pending', pointerId: ev.pointerId, rev };
  }

  function pointerMove(ev, { currentRev = null } = {}) {
    if (!active) {
      return { ok: false, reason: 'no_active_transaction' };
    }
    if (!ev || ev.pointerId !== active.pointerId) {
      return { ok: false, reason: 'foreign_pointer_id' };
    }
    if (currentRev === null || currentRev === undefined) {
      return cancel('missing_rev');
    }
    if (active.rev !== currentRev) {
      return cancel('stale_rev');
    }
    if (!isFiniteCoord(ev.clientX) || !isFiniteCoord(ev.clientY)) {
      return { ok: false, reason: 'non_finite_pointer' };
    }
    active.lastX = ev.clientX;
    active.lastY = ev.clientY;
    active.hasMoved = true;
    previewCount += 1;
    onPreview({
      pointerId: active.pointerId,
      source: active.source,
      rev: active.rev,
      x: ev.clientX,
      y: ev.clientY,
      dx: ev.clientX - active.startX,
      dy: ev.clientY - active.startY,
    });
    return { ok: true, state: 'preview', pointerId: active.pointerId };
  }

  function pointerUp(ev, { currentRev = null } = {}) {
    if (!active) {
      return { ok: false, reason: lastOutcome ? 'duplicate_or_late_up' : 'no_active_transaction' };
    }
    if (!ev || ev.pointerId !== active.pointerId) {
      return { ok: false, reason: 'foreign_pointer_id' };
    }
    if (currentRev === null || currentRev === undefined) {
      return cancel('missing_rev');
    }
    if (active.rev !== currentRev) {
      return cancel('stale_rev');
    }
    if (!isFiniteCoord(ev.clientX) || !isFiniteCoord(ev.clientY)) {
      return cancel('non_finite_pointer');
    }
    const payload = {
      pointerId: active.pointerId,
      source: active.source,
      rev: active.rev,
      x: ev.clientX,
      y: ev.clientY,
      hasMoved: active.hasMoved,
    };
    commitCount += 1;
    lastOutcome = { type: 'committed', payload };
    releaseActive('pointerup');
    onCommit(payload);
    return { ok: true, state: 'committed', payload };
  }

  function cancel(reason = 'cancel', ev = null) {
    if (!active) {
      return { ok: false, reason: 'no_active_transaction' };
    }
    if (ev && ev.pointerId !== undefined && ev.pointerId !== active.pointerId) {
      return { ok: false, reason: 'foreign_pointer_id' };
    }
    const payload = {
      pointerId: active.pointerId,
      source: active.source,
      rev: active.rev,
      reason,
    };
    cancelCount += 1;
    lastOutcome = { type: 'cancelled', payload };
    releaseActive(reason);
    onCancel(payload);
    return { ok: true, state: 'cancelled', reason };
  }

  return {
    pointerDown,
    pointerMove,
    pointerUp,
    pointerCancel: (ev) => cancel('pointercancel', ev),
    lostPointerCapture: (ev) => cancel('lostpointercapture', ev),
    keyDown: (ev) => (ev?.key === 'Escape' ? cancel('escape') : { ok: false, reason: 'ignored_key' }),
    detach: () => (active ? cancel('detach') : { ok: true, state: 'idle' }),
    getState: () => ({
      active: active ? { ...active } : null,
      capturedCount: capturedIds.size,
      commitCount,
      cancelCount,
      previewCount,
      lastOutcome,
    }),
  };
}
