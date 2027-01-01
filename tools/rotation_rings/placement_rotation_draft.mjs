// RINGS-04: Pre-placement direct rotation draft controller (begin/move/stop/restore).
// Release keeps draft angle only (zero ledger writes); cancel/invalid/stale restores anchor.

export const MIN_TILT_RAD = -Math.PI * 0.45;
export const MAX_TILT_RAD = Math.PI * 0.45;

function isFiniteNumber(v) {
  return typeof v === 'number' && Number.isFinite(v);
}

function isValidVec3(v) {
  return (
    v !== null &&
    typeof v === 'object' &&
    isFiniteNumber(v.x) &&
    isFiniteNumber(v.y) &&
    isFiniteNumber(v.z)
  );
}

function assertRevision(v) {
  if (!Number.isInteger(v) || v < 0) {
    throw new Error('INVALID_REVISION: must be a nonnegative integer');
  }
}

// The manual board uses opaque Symbols for history heads, or null with no undo entries.
const validHead = id => id === null || typeof id === 'symbol' || (typeof id === 'string' && id.trim().length > 0);

export function beginDirectRotation({
  anchor,
  axisKind,
  initialYawRad = 0,
  initialTiltRad = 0,
  revision,
  headId,
  supportValid = true,
  ledger,
}) {
  if (!anchor || !isValidVec3(anchor)) {
    throw new Error('INVALID_ANCHOR: expected finite vec3');
  }
  if (axisKind !== 'yaw_world_y' && axisKind !== 'tilt_local_z') {
    throw new Error(`INVALID_AXIS_KIND: ${String(axisKind)}`);
  }
  if (!isFiniteNumber(initialYawRad) || !isFiniteNumber(initialTiltRad)) {
    throw new Error('INVALID_ANGLE: yaw and tilt must be finite numbers');
  }
  assertRevision(revision);
  if (!validHead(headId)) {
    throw new Error('INVALID_HEAD_ID');
  }
  if (!supportValid) {
    throw new Error('INVALID_SUPPORT: cannot begin rotation without legal support');
  }
  if (!ledger || typeof ledger.revision !== 'number' || !validHead(ledger.headId)) {
    throw new Error('INVALID_LEDGER');
  }
  if (ledger.revision !== revision || ledger.headId !== headId) {
    throw new Error('STALE_STATE: revision or headId mismatch');
  }

  return Object.freeze({
    active: true,
    axisKind,
    frozenAnchor: Object.freeze({ x: anchor.x, y: anchor.y, z: anchor.z }),
    originalYawRad: initialYawRad,
    originalTiltRad: initialTiltRad,
    draftYawRad: initialYawRad,
    draftTiltRad: initialTiltRad,
    revision,
    headId,
    ledgerWriteCount: 0,
  });
}

export function moveDirectRotation(session, { deltaRad, supportValid = true, ledger }) {
  if (!session || typeof session !== 'object' || !session.active) {
    throw new Error('INACTIVE_ROTATION_SESSION');
  }
  if (!isFiniteNumber(deltaRad)) {
    throw new Error('INVALID_DELTA_RAD');
  }
  if (!ledger || typeof ledger.revision !== 'number' || !validHead(ledger.headId)) {
    throw new Error('INVALID_LEDGER');
  }
  if (ledger.revision !== session.revision || ledger.headId !== session.headId) {
    return Object.freeze({
      applied: false,
      reason: 'STALE_STATE',
      session: restorePlacementAnchor(session),
      ledgerWrites: 0,
    });
  }
  if (!supportValid) {
    return Object.freeze({
      applied: false,
      reason: 'INVALID_SUPPORT',
      session: restorePlacementAnchor(session),
      ledgerWrites: 0,
    });
  }

  let nextYaw = session.draftYawRad;
  let nextTilt = session.draftTiltRad;
  if (session.axisKind === 'yaw_world_y') {
    nextYaw = session.originalYawRad + deltaRad;
  } else {
    const unclamped = session.originalTiltRad + deltaRad;
    nextTilt = Math.max(MIN_TILT_RAD, Math.min(MAX_TILT_RAD, unclamped));
  }

  const nextSession = Object.freeze({
    ...session,
    draftYawRad: nextYaw,
    draftTiltRad: nextTilt,
    ledgerWriteCount: 0,
  });

  return Object.freeze({
    applied: true,
    reason: 'OK',
    session: nextSession,
    ghostPart: Object.freeze({
      anchor: session.frozenAnchor,
      yawRad: nextYaw,
      tiltRad: nextTilt,
    }),
    ledgerWrites: 0,
  });
}

export function stopDirectRotation(session, { cancelled = false, ledger } = {}) {
  if (!session || typeof session !== 'object') {
    throw new Error('INVALID_ROTATION_SESSION');
  }
  if (!session.active) {
    return Object.freeze({
      active: false,
      draftOnly: true,
      restored: true,
      anchor: session.frozenAnchor,
      yawRad: session.originalYawRad,
      tiltRad: session.originalTiltRad,
      ledgerWrites: 0,
    });
  }
  if (cancelled) {
    const restored = restorePlacementAnchor(session);
    return Object.freeze({
      active: false,
      draftOnly: true,
      restored: true,
      anchor: restored.frozenAnchor,
      yawRad: restored.draftYawRad,
      tiltRad: restored.draftTiltRad,
      ledgerWrites: 0,
    });
  }
  if (ledger && (ledger.revision !== session.revision || ledger.headId !== session.headId)) {
    const restored = restorePlacementAnchor(session);
    return Object.freeze({
      active: false,
      draftOnly: true,
      restored: true,
      reason: 'STALE_STATE',
      anchor: restored.frozenAnchor,
      yawRad: restored.draftYawRad,
      tiltRad: restored.draftTiltRad,
      ledgerWrites: 0,
    });
  }

  // Release keeps draft angle ONLY — never commits directly to ledger.
  return Object.freeze({
    active: false,
    draftOnly: true,
    restored: false,
    anchor: session.frozenAnchor,
    yawRad: session.draftYawRad,
    tiltRad: session.draftTiltRad,
    ledgerWrites: 0,
  });
}

export function restorePlacementAnchor(session) {
  if (!session || typeof session !== 'object' || !isValidVec3(session.frozenAnchor)) {
    throw new Error('INVALID_ROTATION_SESSION');
  }
  return Object.freeze({
    ...session,
    active: false,
    draftYawRad: session.originalYawRad,
    draftTiltRad: session.originalTiltRad,
    ledgerWriteCount: 0,
  });
}
