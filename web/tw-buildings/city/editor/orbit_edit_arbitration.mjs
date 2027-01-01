/**
 * VW-598: Mutual exclusion arbitration between real Three.js r180 OrbitControls
 * and building edit drags on the same canvas.
 * - Edit drag saves prior orbit.enabled, locks orbit, and suppresses ONLY the trailing
 *   synthetic click of that completed edit gesture (never after cancel, and never
 *   swallowing an independent subsequent click).
 * - Non-edit drag (e.g. background, right-click, secondary touch) leaves orbit enabled.
 * - Finish/cancel restores the exact pre-drag enabled state (even if previously disabled).
 * - Dispose removes any registered listeners and restores orbit if still mid-edit.
 * - Note: real browser/canvas native event ordering remains WAIT_INPUT without live browser.
 */

export function createOrbitEditArbitrator({
  orbitControls,
  camera,
  target = null,
  isEditHit = () => false,
} = {}) {
  if (!orbitControls || typeof orbitControls.enabled !== 'boolean') {
    throw new TypeError('orbitControls with boolean enabled property is required');
  }

  let mode = 'idle'; // 'idle' | 'edit' | 'orbit'
  let activePointerId = null;
  let savedOrbitEnabled = orbitControls.enabled;
  let savedCameraPose = null;
  let suppressedClickPointerId = null;
  let disposed = false;

  function snapshotCamera() {
    if (!camera) return null;
    return {
      position: camera.position?.toArray ? camera.position.toArray() : null,
      quaternion: camera.quaternion?.toArray ? camera.quaternion.toArray() : null,
      target: orbitControls.target?.toArray ? orbitControls.target.toArray() : null,
    };
  }

  function restoreOrbit() {
    orbitControls.enabled = savedOrbitEnabled;
    mode = 'idle';
    activePointerId = null;
    savedCameraPose = null;
  }

  function onPointerDown(ev) {
    if (disposed || !ev) return { mode: 'ignored' };
    if (mode !== 'idle') return { mode: 'busy', activePointerId };

    // A new gesture starts; never carry over a stale click suppression flag.
    suppressedClickPointerId = null;

    const isPrimary = (ev.button === undefined || ev.button === 0) && ev.isPrimary !== false;
    const isTouch = ev.pointerType === 'touch';
    const wantEdit = isPrimary && !(isTouch && ev.isPrimary === false) && Boolean(isEditHit(ev));

    savedOrbitEnabled = orbitControls.enabled;
    activePointerId = ev.pointerId ?? null;

    if (wantEdit && savedOrbitEnabled) {
      savedCameraPose = snapshotCamera();
      orbitControls.enabled = false;
      mode = 'edit';
      return { mode: 'edit', orbitEnabled: orbitControls.enabled, savedOrbitEnabled };
    }
    if (wantEdit && !savedOrbitEnabled) {
      savedCameraPose = snapshotCamera();
      mode = 'edit';
      return { mode: 'edit', orbitEnabled: false, savedOrbitEnabled: false };
    }

    mode = 'orbit';
    return { mode: 'orbit', orbitEnabled: orbitControls.enabled, savedOrbitEnabled };
  }

  function finishPointer(ev, { cancelled = false } = {}) {
    if (disposed) return { mode: 'disposed' };
    if (mode === 'idle') return { mode: 'idle' };
    if (activePointerId !== null && ev?.pointerId !== undefined && ev.pointerId !== activePointerId) {
      return { mode: 'ignored_foreign_pointer', activeMode: mode };
    }
    const prevMode = mode;
    const endedPointerId = activePointerId;
    const pose = savedCameraPose;
    restoreOrbit();
    if (prevMode === 'edit' && !cancelled) {
      suppressedClickPointerId = endedPointerId;
    } else if (cancelled) {
      // Cancelled gestures emit no valid edit completion click; never swallow next independent click.
      suppressedClickPointerId = null;
    }
    return {
      mode: 'idle',
      ended: prevMode,
      cancelled,
      orbitEnabled: orbitControls.enabled,
      savedCameraPose: pose,
    };
  }

  function onPointerUp(ev) {
    return finishPointer(ev, { cancelled: false });
  }

  function onPointerCancel(ev) {
    return finishPointer(ev, { cancelled: true });
  }

  function consumeClick(ev = null) {
    if (suppressedClickPointerId === null) {
      return { suppressed: false };
    }
    if (ev && ev.pointerId !== undefined && ev.pointerId !== null && ev.pointerId !== suppressedClickPointerId) {
      return { suppressed: false };
    }
    suppressedClickPointerId = null;
    return { suppressed: true };
  }

  const listeners = [];
  if (target && typeof target.addEventListener === 'function' && typeof target.removeEventListener === 'function') {
    const downH = (e) => onPointerDown(e);
    const upH = (e) => onPointerUp(e);
    const cancelH = (e) => onPointerCancel(e);
    const clickH = (e) => {
      if (consumeClick(e).suppressed && typeof e?.stopPropagation === 'function') {
        e.stopPropagation();
      }
    };
    target.addEventListener('pointerdown', downH);
    target.addEventListener('pointerup', upH);
    target.addEventListener('pointercancel', cancelH);
    target.addEventListener('click', clickH, true);
    listeners.push(
      ['pointerdown', downH, false],
      ['pointerup', upH, false],
      ['pointercancel', cancelH, false],
      ['click', clickH, true],
    );
  }

  function dispose() {
    if (disposed) return;
    if (mode !== 'idle') restoreOrbit();
    if (target && typeof target.removeEventListener === 'function') {
      for (const [type, fn, cap] of listeners) {
        target.removeEventListener(type, fn, cap);
      }
    }
    listeners.length = 0;
    suppressedClickPointerId = null;
    disposed = true;
  }

  return {
    onPointerDown,
    onPointerUp,
    onPointerCancel,
    consumeClick,
    dispose,
    getState: () => ({
      mode,
      activePointerId,
      orbitEnabled: orbitControls.enabled,
      savedOrbitEnabled,
      suppressNextClick: suppressedClickPointerId !== null,
      suppressedClickPointerId,
      disposed,
      listenerCount: listeners.length,
    }),
  };
}
