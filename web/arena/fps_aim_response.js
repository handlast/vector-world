// VW-115: First-person aim & input-response module (opt-in, presentation/input only).
// Strictly separates local camera orientation from authoritative server body position.
// Never sends origin, hit, victim, or fake position prediction.
// Default OFF (?fpsAim=1 to enable); legacy fps_controls.js behavior stays untouched.

export const FPS_PITCH_LIMIT = 1.25;
export const FPS_SENS_MIN = 0.1;
export const FPS_SENS_MAX = 5.0;
export const FPS_FOV_MIN = 50;
export const FPS_FOV_MAX = 110;
export const BASE_MOUSE_SX = 0.0024;
export const BASE_MOUSE_SY = 0.0022;
export const BASE_TOUCH_SX = 0.005;
export const BASE_TOUCH_SY = 0.0045;

const TWO_PI = Math.PI * 2;
const DEG_TO_RAD = Math.PI / 180;

/** Wrap any finite angle in radians into [-PI, PI]. Returns fallback if non-finite. */
export function normalizeYaw(yaw, fallback = 0) {
  if (!Number.isFinite(yaw)) return Number.isFinite(fallback) ? normalizeYaw(fallback, 0) : 0;
  let wrapped = (yaw + Math.PI) % TWO_PI;
  if (wrapped < 0) wrapped += TWO_PI;
  return wrapped - Math.PI;
}

/** Shortest signed angular delta from `from` to `to` in [-PI, PI]. */
export function shortestAngleDelta(from, to) {
  if (!Number.isFinite(from) || !Number.isFinite(to)) return 0;
  return Math.atan2(Math.sin(to - from), Math.cos(to - from));
}

function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

/**
 * Side-effect-free FOV override for projection matrix only.
 * Never alters physics, hit detection, ray origin, or keybinds.
 */
export function resolveOptInFov(baseFov, overrideDeg = null) {
  const safeBase = Number.isFinite(baseFov) ? baseFov : 59;
  if (overrideDeg === null || overrideDeg === undefined || overrideDeg === "") return safeBase;
  const parsed = Number(overrideDeg);
  if (!Number.isFinite(parsed)) return safeBase;
  return clamp(parsed, FPS_FOV_MIN, FPS_FOV_MAX);
}

/**
 * Parse opt-in VW-115 URL params. Defaults to disabled so legacy mode is unchanged.
 * Supported: ?fpsAim=1, ?fpsSens=0.1..5.0, ?fpsFov=50..110, ?fpsAimDiag=1
 */
export function readFpsAimConfig(search = "") {
  const params = new URLSearchParams(typeof search === "string" ? search : "");
  const enabled = params.get("fpsAim") === "1";
  const diag = params.get("fpsAimDiag") === "1";
  const rawSens = params.get("fpsSens");
  const parsedSens = rawSens !== null && rawSens !== "" ? Number(rawSens) : NaN;
  const sensitivity = Number.isFinite(parsedSens) ? clamp(parsedSens, FPS_SENS_MIN, FPS_SENS_MAX) : 1.0;
  const rawFov = params.get("fpsFov");
  const parsedFov = rawFov !== null && rawFov !== "" ? Number(rawFov) : NaN;
  const fovDeg = Number.isFinite(parsedFov) ? clamp(parsedFov, FPS_FOV_MIN, FPS_FOV_MAX) : null;
  const invertY = params.get("fpsInvertY") === "1";
  const fovScale = params.get("fpsFovScale") === "1";
  return { enabled, diag, sensitivity, fovDeg, invertY, fovScale };
}

/** Keep only validated FPS settings when the roster menu hands off to the arena. */
export function carryFpsAimOptions(source, target) {
  for (const key of ["fpsAim", "fpsAimDiag", "fpsInvertY", "fpsFovScale"]) {
    if (source.get(key) === "1") target.set(key, "1");
  }
  const cfg = readFpsAimConfig(source.toString());
  const sens = source.get("fpsSens");
  if (sens?.trim() && Number.isFinite(Number(sens))) target.set("fpsSens", String(cfg.sensitivity));
  const fov = source.get("fpsFov");
  if (fov?.trim() && cfg.fovDeg !== null) target.set("fpsFov", String(cfg.fovDeg));
}

/**
 * Apply relative look delta with strict finite guards, yaw wrapping,
 * and optional sensitivity / invertY / FOV scaling.
 * Additive at fixed scale away from the pitch clamps; no render-dt multiplier.
 */
export function applyLookDeltaSafe(
  yaw,
  pitch,
  dx,
  dy,
  {
    touch = false,
    sensitivity = 1.0,
    invertY = false,
    fovScale = false,
    currentFov = 59,
    baseFov = 59,
  } = {},
) {
  const safeYaw = normalizeYaw(yaw, 0);
  const safePitch = Number.isFinite(pitch) ? clamp(pitch, -FPS_PITCH_LIMIT, FPS_PITCH_LIMIT) : 0;
  if (!Number.isFinite(dx) || !Number.isFinite(dy)) {
    return { yaw: safeYaw, pitch: safePitch, rejected: true, wrapped: false };
  }
  const sens = Number.isFinite(sensitivity) ? clamp(sensitivity, FPS_SENS_MIN, FPS_SENS_MAX) : 1.0;
  let scale = sens;
  if (fovScale && Number.isFinite(currentFov) && Number.isFinite(baseFov) && baseFov > 1) {
    const tanBase = Math.tan(clamp(baseFov, FPS_FOV_MIN, FPS_FOV_MAX) * 0.5 * DEG_TO_RAD);
    const tanCur = Math.tan(clamp(currentFov, FPS_FOV_MIN, FPS_FOV_MAX) * 0.5 * DEG_TO_RAD);
    if (tanBase > 1e-6) scale *= tanCur / tanBase;
  }
  const sx = (touch ? BASE_TOUCH_SX : BASE_MOUSE_SX) * scale;
  const sy = (touch ? BASE_TOUCH_SY : BASE_MOUSE_SY) * scale * (invertY ? -1 : 1);
  const rawYaw = safeYaw - dx * sx;
  const nextYaw = normalizeYaw(rawYaw, safeYaw);
  const nextPitch = clamp(safePitch - dy * sy, -FPS_PITCH_LIMIT, FPS_PITCH_LIMIT);
  const wrapped = Math.abs(rawYaw - nextYaw) > 1e-6;
  return { yaw: nextYaw, pitch: nextPitch, rejected: false, wrapped };
}

/** Clear all held keys atomically on focus/blur/pointerlock transitions to prevent sticky keys. */
export function reconcileReleasedKeys(pressedKeys) {
  if (!pressedKeys || typeof pressedKeys.clear !== "function") return 0;
  const cleared = Number(pressedKeys.size) || 0;
  pressedKeys.clear();
  return cleared;
}

class BoundedRing {
  constructor(capacity = 512) {
    this.capacity = Math.max(16, capacity | 0);
    this.buf = new Float64Array(this.capacity);
    this.head = 0;
    this.count = 0;
  }
  push(value) {
    if (!Number.isFinite(value)) return;
    this.buf[this.head] = value;
    this.head = (this.head + 1) % this.capacity;
    if (this.count < this.capacity) this.count++;
  }
  values() {
    if (this.count === 0) return [];
    const out = new Array(this.count);
    const start = (this.head - this.count + this.capacity) % this.capacity;
    for (let i = 0; i < this.count; i++) out[i] = this.buf[(start + i) % this.capacity];
    return out;
  }
  clear() {
    this.head = 0;
    this.count = 0;
  }
}

export function percentileSummary(values) {
  if (!values || values.length === 0) return { count: 0, p50: null, p95: null, max: null };
  const sorted = values.filter(Number.isFinite).sort((a, b) => a - b);
  if (sorted.length === 0) return { count: 0, p50: null, p95: null, max: null };
  const pick = (p) => sorted[Math.min(sorted.length - 1, Math.floor(p * (sorted.length - 1)))];
  return {
    count: sorted.length,
    p50: Number(pick(0.50).toFixed(4)),
    p95: Number(pick(0.95).toFixed(4)),
    max: Number(sorted[sorted.length - 1].toFixed(4)),
  };
}

/**
 * Bounded diagnostic recorder separating:
 * 1) Time spent applying the angle in the input callback (not displayed latency).
 * 2) Command send -> server ACK round-trip (using shared freeze diagnostics).
 * 3) Per-frame distance from the authority eye; not a prediction rollback metric.
 */
export class FpsAimDiagnostics {
  constructor({ enabled = false, capacity = 512, maxPending = 128 } = {}) {
    this.enabled = Boolean(enabled);
    this.capacity = capacity;
    this.maxPending = maxPending;
    this.lookHandlerMs = new BoundedRing(capacity);
    this.ackRttMs = new BoundedRing(capacity);
    this.presentationOffsetM = new BoundedRing(capacity);
    this.pendingSends = new Map();
    this.resetCounters();
  }

  resetCounters() {
    this.rejectedNonFiniteInputs = 0;
    this.yawWrapCount = 0;
    this.inputClears = 0;
    this.keysCleared = 0;
    this.aimOverwriteCount = 0;
    this.maxAimOverwriteGapRad = 0;
    this.forgetAim();
  }

  forgetAim() {
    this.lastExpectedYaw = null;
    this.lastExpectedPitch = null;
  }

  clear() {
    this.lookHandlerMs.clear();
    this.ackRttMs.clear();
    this.presentationOffsetM.clear();
    this.pendingSends.clear();
    this.resetCounters();
  }

  recordLocalLook({ eventMs = null, appliedMs = null, yaw, pitch, rejected = false, wrapped = false } = {}) {
    if (!this.enabled) return;
    if (rejected) {
      this.rejectedNonFiniteInputs++;
      return;
    }
    if (wrapped) this.yawWrapCount++;
    if (Number.isFinite(eventMs) && Number.isFinite(appliedMs) && appliedMs >= eventMs) {
      this.lookHandlerMs.push(appliedMs - eventMs);
    }
    if (Number.isFinite(yaw)) this.lastExpectedYaw = yaw;
    if (Number.isFinite(pitch)) this.lastExpectedPitch = pitch;
  }

  /** Detect if local yaw/pitch was unexpectedly overwritten without local mouse input. */
  checkAimIntegrity(currentYaw, currentPitch, { toleranceRad = 1e-4 } = {}) {
    if (!this.enabled || this.lastExpectedYaw === null || this.lastExpectedPitch === null) return false;
    const dYaw = Math.abs(shortestAngleDelta(this.lastExpectedYaw, currentYaw));
    const dPitch = Math.abs((currentPitch ?? 0) - this.lastExpectedPitch);
    const gap = Math.max(dYaw, dPitch);
    if (gap > toleranceRad) {
      this.aimOverwriteCount++;
      if (gap > this.maxAimOverwriteGapRad) this.maxAimOverwriteGapRad = gap;
      this.lastExpectedYaw = currentYaw;
      this.lastExpectedPitch = currentPitch;
      return true;
    }
    return false;
  }

  recordSend(seq, sentMs) {
    if (!this.enabled || !Number.isFinite(seq) || !Number.isFinite(sentMs)) return;
    if (this.pendingSends.size >= this.maxPending) {
      const oldestKey = this.pendingSends.keys().next().value;
      if (oldestKey !== undefined) this.pendingSends.delete(oldestKey);
    }
    this.pendingSends.set(seq, sentMs);
  }

  recordAck(seq, recvMs) {
    if (!this.enabled || !Number.isFinite(seq) || !Number.isFinite(recvMs)) return;
    const sentMs = this.pendingSends.get(seq);
    if (sentMs === undefined) return;
    this.pendingSends.delete(seq);
    if (recvMs >= sentMs) this.ackRttMs.push(recvMs - sentMs);
  }

  /** The displayed camera can normally lag the authoritative swept body. */
  recordPresentationOffset(pos, cameraX, cameraZ) {
    if (!this.enabled || !Array.isArray(pos) || pos.length < 3) return;
    if (![pos[0], pos[2], cameraX, cameraZ].every(Number.isFinite)) return;
    this.presentationOffsetM.push(Math.hypot(cameraX - pos[0], cameraZ - pos[2]));
  }

  recordInputClear(clearedKeyCount = 0) {
    if (!this.enabled) return;
    this.forgetAim();
    this.inputClears++;
    this.keysCleared += Math.max(0, Number(clearedKeyCount) || 0);
  }

  summary() {
    return {
      enabled: this.enabled,
      lookHandlerMs: percentileSummary(this.lookHandlerMs.values()),
      ackRttMs: percentileSummary(this.ackRttMs.values()),
      presentationOffsetM: percentileSummary(this.presentationOffsetM.values()),
      rejectedNonFiniteInputs: this.rejectedNonFiniteInputs,
      yawWrapCount: this.yawWrapCount,
      inputClears: this.inputClears,
      keysCleared: this.keysCleared,
      aimOverwriteCount: this.aimOverwriteCount,
      maxAimOverwriteGapRad: Number(this.maxAimOverwriteGapRad.toFixed(6)),
    };
  }
}
