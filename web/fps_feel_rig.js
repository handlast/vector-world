import { valueNoise1D } from "./procedural_noise.js";

class Spring1D {
  constructor(stiffness = 180, damping = 22, initial = 0) {
    this.k = stiffness;
    this.c = damping;
    this.w = Math.sqrt(stiffness - damping * damping / 4);
    this.x = initial;
    this.v = 0;
    this.target = initial;
  }

  impulse(deltaV) {
    this.v += deltaV;
  }

  step(dt) {
    // Exact damped oscillator for the underdamped presets, even at low FPS.
    const h = Math.min(.1, Math.max(0, dt));
    const a = this.c / 2;
    const w = this.w;
    const offset = this.x - this.target;
    const decay = Math.exp(-a * h);
    const sin = Math.sin(w * h) / w, cos = Math.cos(w * h);
    this.x = this.target + decay * (offset * cos + (this.v + a * offset) * sin);
    this.v = decay * (this.v * cos - (this.k * offset + a * this.v) * sin);
    return this.x;
  }

  reset(val = 0) {
    this.x = val;
    this.v = 0;
    this.target = val;
  }
}

export class InputBuffer {
  constructor(windowMs = 120) {
    this.windowMs = windowMs;
    this.queue = new Map();
  }

  push(action, payload = null, now = performance.now()) {
    this.queue.set(action, { payload, expiresAt: now + this.windowMs });
  }

  consume(action, now = performance.now()) {
    const entry = this.queue.get(action);
    if (!entry) return null;
    this.queue.delete(action);
    if (now > entry.expiresAt) return null;
    return entry;
  }

  clear() {
    this.queue.clear();
  }
}

export { valueNoise1D };

/**
 * Compute Titanfall-2-style wall-run camera roll around the optical forward axis.
 * Because camera.rotateZ(rad) rotates strictly around local -Z, the center aim ray
 * has zero drift. `wallNormal` points INTO the facade (same convention as server).
 */
export function computeWallRunRollRad(cameraYaw, wallNormal, { maxRoll = 0.17, reducedMotion = false } = {}) {
  if (!Array.isArray(wallNormal) || wallNormal.length < 2) return 0;
  const nx = Number(wallNormal[0]) || 0;
  const nz = Number(wallNormal[1]) || 0;
  const len = Math.hypot(nx, nz);
  if (len < 1e-4) return 0;
  const rightX = Math.cos(cameraYaw);
  const rightZ = -Math.sin(cameraYaw);
  const side = (rightX * nx + rightZ * nz) / len;
  if (Math.abs(side) < 0.18) return 0;
  const cap = reducedMotion ? 0.035 : maxRoll;
  return Math.sign(side) * cap;
}

export function parkourFovBoost(locomotionMode, isDashOrSprint, forward = 0) {
  if (locomotionMode === "wall_jump") return 10.0;
  if (locomotionMode === "wall_run") return 7.8;
  if (locomotionMode === "slide") return 6.8;
  if (locomotionMode === "mantle") return 2.8;
  if (isDashOrSprint) return 8.5;
  if (forward > 0.35) return 2.2;
  return 0;
}

export class ApexOwFeelRig {
  constructor({ audio = null, reducedMotionQuery = null } = {}) {
    this.audio = audio;
    this.reducedMotionQuery = reducedMotionQuery;
    this.enabled = true;
    this.buffer = new InputBuffer(120);

    // Camera-space springs (zero aim-ray drift!)
    this.fovSpring = new Spring1D(170, 22, 0);      // degrees offset from base FOV
    this.rollSpring = new Spring1D(190, 24, 0);     // radians around sight axis
    this.dipSpring = new Spring1D(240, 24, 0);      // meters vertical landing dip

    // Viewmodel (fpsHands.root) springs
    this.swayX = new Spring1D(150, 19, 0);
    this.swayY = new Spring1D(150, 19, 0);
    this.kickZ = new Spring1D(290, 24, 0);
    this.kickPitch = new Spring1D(260, 22, 0);

    // Crosshair spread (0 = tight, 1 = wide)
    this.spreadSpring = new Spring1D(220, 24, 0);

    // Runtime trackers
    this.sprinting = false;
    this.charging = false;
    this.lastVy = 0;
    this.hitComboCount = 0;
    this.lastHitAt = 0;
    this.hitstopRemaining = 0;

    this.reducedMotionQuery?.addEventListener?.("change", () => this.reset());
    // Subtle toast indicator when toggling F8
    this._toast = null;
    this._toastTimer = null;
    if (typeof window !== "undefined") window.addEventListener("keydown", (ev) => {
      if (ev.key === "F8" && !ev.repeat) {
        ev.preventDefault();
        this.setEnabled(!this.enabled);
        this._showToast(this.enabled ? "第一人称反馈已开启 [F8]" : "第一人称反馈已关闭 [F8]");
      }
    });
  }

  _isReducedMotion() {
    return Boolean(this.reducedMotionQuery?.matches);
  }

  setEnabled(on) {
    this.enabled = Boolean(on);
    if (!this.enabled) this.reset();
    return this.enabled;
  }

  reset() {
    this.fovSpring.reset(0);
    this.rollSpring.reset(0);
    this.dipSpring.reset(0);
    this.swayX.reset(0);
    this.swayY.reset(0);
    this.kickZ.reset(0);
    this.kickPitch.reset(0);
    this.spreadSpring.reset(0);
    this.lastVy = 0;
    this.sprinting = false;
    this.charging = false;
    this.hitstopRemaining = 0;
    this.hitComboCount = 0;
    this.lastHitAt = -Infinity;
    this.lastParkourEventSeq = 0;
    this.noiseClock = 0;
    this.buffer.clear();
    this.root?.position.set(0, 0, 0);
    this.root?.rotation.set(0, 0, 0);
    this.crosshair?.style.removeProperty("--feel-spread");
  }

  _showToast(msg) {
    if (!this._toast) {
      this._toast = document.createElement("div");
      this._toast.style.cssText = [
        "position:fixed", "top:14px", "left:50%", "transform:translateX(-50%)",
        "z-index:60", "padding:6px 14px", "border-radius:8px",
        "background:rgba(10,16,28,0.88)", "border:1px solid rgba(98,204,255,0.45)",
        "color:#dff2ff", "font:600 12px/1.2 system-ui,-apple-system,sans-serif",
        "pointer-events:none", "transition:opacity 0.18s ease",
      ].join(";");
      document.body.appendChild(this._toast);
    }
    this._toast.textContent = msg;
    this._toast.style.opacity = "1";
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      if (this._toast) this._toast.style.opacity = "0";
    }, 1500);
  }

  /** Feed raw mouse/touch look delta for Apex viewmodel lag & micro-sway. */
  onLookDelta(dx, dy) {
    if (!this.enabled || this._isReducedMotion()) return;
    const clampX = Math.max(-45, Math.min(45, dx));
    const clampY = Math.max(-45, Math.min(45, dy));
    this.swayX.impulse(-clampX * 0.012);
    this.swayY.impulse(clampY * 0.009);
  }

  onPrimaryAttack() {
    if (!this.enabled) return;
    this.kickZ.impulse(0.68);
    this.kickPitch.impulse(0.75);
    this.fovSpring.impulse(28.0);
    this.spreadSpring.impulse(6.5);
    this.audio?.playFpsSwing?.();
  }

  onDash(strafe = 0) {
    if (!this.enabled) return;
    this.fovSpring.impulse(175.0);
    this.rollSpring.impulse(-strafe * 0.65);
    this.kickZ.impulse(1.1);
    this.spreadSpring.impulse(5.0);
    this.audio?.playFpsDash?.();
  }

  acknowledge(payload, actorId, strafe) {
    if (!payload.ok || !actorId || payload.actor !== actorId) return;
    if (payload.command === "player_dash" || payload.command === "player_traverse"
        || (payload.command === "player_shift" && ["ground_dash", "air_dash"].includes(payload.triggered))) {
      // A real dash intercepted after travelling still deserves a cue;
      // a flush obstruction or a rejected gesture never plays it.
      if (!payload.blocked || (payload.command === "player_shift" && payload.distance >= .5))
        this.onDash(strafe);
    } else if (payload.skill && (payload.command !== "slash_charge" || payload.phase === "release")) {
      this.onSkillCast(["hollow_purple", "unlimited_purple", "world_cutting_slash",
        "malevolent_shrine", "unlimited_void", "fuga_flame", "black_flash"].includes(payload.skill), payload.skill);
    }
  }

  onSprintChange(active) {
    this.sprinting = Boolean(active);
  }

  onChargeChange(active) {
    this.charging = Boolean(active);
  }

  onSkillCast(heavy = false, skill = null) {
    if (!this.enabled) return;
    this.fovSpring.impulse(heavy ? 72.0 : 42.0);
    this.kickZ.impulse(heavy ? 0.95 : 0.60);
    this.kickPitch.impulse(heavy ? 1.10 : 0.65);
    this.spreadSpring.impulse(heavy ? 9.0 : 5.5);
    // Orb releases have their own sampled sound, not a second ACK beep.
    if (skill !== "lapse_blue" && skill !== "reversal_red") this.audio?.playFpsCast?.(heavy);
  }

  /**
   * Overwatch-style tiered hit confirmation feedback.
   * tier: "light" | "heavy" | "crit" | "kill"
   */
  onHitConfirm(tier = "light") {
    if (!this.enabled) return;
    const now = performance.now();
    if (now - this.lastHitAt < 900) this.hitComboCount = Math.min(8, this.hitComboCount + 1);
    else this.hitComboCount = 1;
    this.lastHitAt = now;

    const isHeavy = tier === "heavy" || tier === "crit" || tier === "guard_break" || tier === "kill";
    this.spreadSpring.impulse(
      tier === "guarded" ? 2.6 : (tier === "guard_break" ? 9.8 : (isHeavy ? 8.5 : 4.2)),
    );
    this.kickZ.impulse(tier === "guarded" ? 0.08 : (isHeavy ? 0.35 : 0.16));
    if (isHeavy) {
      this.hitstopRemaining = tier === "kill" ? 0.048 : (tier === "guard_break" ? 0.040 : 0.028);
    }
    this.audio?.playFpsHit?.(tier, this.hitComboCount);
  }

  /**
   * Step all springs and apply zero-drift camera + viewmodel + crosshair feel.
   */
  update({ dt, camera, baseFov, actor, axes, fpsHands, crosshairEl, yaw = 0, speedLinesEl = null, pilotHudEl = null }) {
    if (!camera) return;
    this.root = fpsHands?.root;
    this.crosshair = crosshairEl;
    const reduced = this._isReducedMotion();
    // Render frames can repeat the same snapshot. Derive contact from the
    // server's fall velocity, including on rooftops and below ground level.
    const vy = actor?.vertical_speed ?? 0;
    if (this.enabled && this.lastVy < -2.4 && vy === 0
        && actor?.air_dash_available !== false && actor?.locomotion_mode !== "climb") {
      const strength = Math.min(1.5, -this.lastVy / 9);
      if (!reduced) {
        this.dipSpring.impulse(-1.45 * strength);
        this.kickPitch.impulse(-.42 * strength);
      }
      this.audio?.playFpsLand?.(strength);
    }
    this.lastVy = this.enabled ? vy : 0;
    const pEv = actor?.parkour_event;
    if (this.enabled && pEv && Number.isFinite(pEv.seq) && pEv.seq > (this.lastParkourEventSeq ?? 0)) {
      this.lastParkourEventSeq = pEv.seq;
      this.audio?.playParkourFoley?.(pEv.kind);
    }
    const loco = actor?.locomotion_mode ?? "normal";
    const speed = Number(actor?.parkour_speed) || 0;
    const chain = Number(actor?.parkour_chain) || 0;
    if (pilotHudEl) {
      const showPilot = this.enabled && (speed >= 12.5 || ["slide", "wall_run", "wall_jump", "mantle"].includes(loco));
      pilotHudEl.classList.toggle("active", showPilot);
      if (showPilot) {
        const modeLabel = loco === "wall_run" ? "贴墙跑"
          : loco === "wall_jump" ? "蹬墙跳"
          : loco === "slide" ? "滑铲"
          : loco === "mantle" ? "翻越"
          : "冲刺";
        const chainStr = chain >= 2 ? ` · x${chain}` : "";
        pilotHudEl.textContent = `${speed.toFixed(1)} m/s · ${modeLabel}${chainStr}`;
        pilotHudEl.classList.toggle("overdrive", speed >= 17.0);
      }
    }
    if (speedLinesEl) {
      const intensity = (!this.enabled || reduced) ? 0 : Math.max(0, Math.min(1, (speed - 15.0) / 7.0));
      speedLinesEl.style.opacity = intensity > 0.02 ? (intensity * 0.65).toFixed(3) : "0";
    }
    if (!this.enabled) {
      if (camera.fov !== baseFov) {
        camera.fov = baseFov;
        camera.updateProjectionMatrix();
      }
      return;
    }
    if (reduced) {
      if (camera.fov !== baseFov) {
        camera.fov = baseFov;
        camera.updateProjectionMatrix();
      }
      const wallRoll = loco === "wall_run"
        ? computeWallRunRollRad(yaw, actor.parkour_wall, { reducedMotion: true })
        : 0;
      if (Math.abs(wallRoll) > 1e-4) camera.rotateZ(wallRoll);
      return;
    }

    // Brief visual hitstop dampens hand motion for tactile melee impact
    let effDt = dt;
    if (this.hitstopRemaining > 0) {
      this.hitstopRemaining = Math.max(0, this.hitstopRemaining - dt);
      effDt = dt * 0.25;
    }

    const forward = axes?.forward ?? 0;
    const strafe = axes?.strafe ?? 0;
    const moving = Math.abs(forward) > 0.05 || Math.abs(strafe) > 0.05;
    const isDashPose = actor?.pose === "dash";

    // 1. Dynamic FOV target (Titanfall parkour + Apex sprint/dash widening + charge focus)
    let targetFovDelta = parkourFovBoost(loco, isDashPose || this.sprinting, forward);
    if (this.charging) targetFovDelta -= 3.2;
    this.fovSpring.target = targetFovDelta;
    const fovDelta = Math.max(-5.5, Math.min(14.0, this.fovSpring.step(dt)));
    const nextFov = baseFov + fovDelta;
    if (Math.abs(camera.fov - nextFov) > 0.03) {
      camera.fov = nextFov;
      camera.updateProjectionMatrix();
    }

    // 2. Wall-Run Bank (~9.7 deg) + Strafe Roll around forward optical axis (zero aim drift!)
    const wallRoll = loco === "wall_run"
      ? computeWallRunRollRad(yaw, actor?.parkour_wall, { maxRoll: 0.17, reducedMotion: false })
      : 0;
    const rollMax = (isDashPose || this.sprinting) ? 0.038 : 0.024;
    this.rollSpring.target = wallRoll !== 0 ? wallRoll : (-strafe * rollMax);
    const rollRad = Math.max(-0.20, Math.min(0.20, this.rollSpring.step(dt)));
    camera.rotateZ(rollRad);

    // 3. Apply landing dip only to the hands. Keep the authoritative eye fixed.
    this.dipSpring.target = 0;
    const dipY = Math.max(-0.11, Math.min(0.05, this.dipSpring.step(dt)));

    // 4. Viewmodel Sway + Parkour Slide/Mantle Cues + Organic 1D Noise Micro-Cadence
    this.swayX.target = -strafe * 0.022;
    this.swayY.target = loco === "slide" ? -0.038 : loco === "mantle" ? 0.034 : (moving ? -0.008 : 0);
    this.kickZ.target = loco === "mantle" ? -0.020 : 0;
    this.kickPitch.target = loco === "mantle" ? 0.08 : loco === "slide" ? -0.05 : 0;

    const sx = Math.max(-0.045, Math.min(0.045, this.swayX.step(effDt)));
    const sy = Math.max(-0.040, Math.min(0.040, this.swayY.step(effDt)));
    const kz = Math.max(-0.025, Math.min(0.075, this.kickZ.step(effDt)));
    const kp = Math.max(-0.12, Math.min(0.16, this.kickPitch.step(effDt)));

    this.noiseClock = (this.noiseClock ?? 0) + effDt * (loco === "wall_run" || loco === "slide" ? 9.8 : moving ? 6.4 : 1.5);
    const nAmp = loco === "slide" ? 0.0058 : loco === "wall_run" ? 0.0048 : moving ? 0.0024 : 0.0009;
    const nx = valueNoise1D(this.noiseClock, 11) * nAmp;
    const ny = valueNoise1D(this.noiseClock * 1.37 + 19.3, 29) * nAmp;
    if (fpsHands?.root) {
      fpsHands.root.position.set(sx + nx, sy + dipY * 0.45 + ny, kz);
      fpsHands.root.rotation.set(kp + sy * 1.4 + ny * 1.6, sx * 1.8 + nx * 1.4, -strafe * 0.055 + sx * 1.2);
    }

    // 5. Dynamic Crosshair Spread (OW-style crisp expansion & snap recovery)
    this.spreadSpring.target = isDashPose || this.sprinting ? 0.45 : (moving ? 0.16 : 0.0);
    const spread = Math.max(0, Math.min(1.6, this.spreadSpring.step(dt)));
    if (crosshairEl) {
      const scale = 1.0 + spread * 0.28;
      crosshairEl.style.setProperty("--feel-spread", scale.toFixed(3));
    }
  }
}
