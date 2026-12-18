import { slideStreetEye } from "./arena/scramble_director_sight.js";
import * as THREE from "three";
import { cinematicSubjects, DuelShotPlanner, duelRigGround, isShibuyaStreet } from "./arena/duel_motion_and_camera_framing.js";

// HUD geometry changes on orientation, control wrap and status-row changes.
// Never force layout on every animation frame.
function observeHud() {
  if (typeof ResizeObserver === "undefined" || typeof document === "undefined") return null;
  const bars = [...document.querySelectorAll("#top-hud .fighter")];
  const status = document.querySelector(".bottom-hud .status-strip");
  const phase = document.querySelector(".phase-panel");
  const tools = document.querySelector(".bottom-hud .utility-panel");
  const safe = { top: .1, bottom: .9 };
  const observer = new ResizeObserver(() => {
    const height = Math.max(1, window.innerHeight);
    const visible = el => el && getComputedStyle(el).visibility !== "hidden" ? el.getBoundingClientRect() : null;
    const fighters = Math.max(0, ...bars.map(el => visible(el)?.bottom || 0));
    const bottom = visible(status)?.top || visible(tools)?.top || height;
    const header = Math.max(fighters, visible(phase)?.bottom || 0);
    // A second HUD row on short screens can consume the entire viewport.
    const top = bottom - header > height * .2 ? header : fighters;
    safe.top = Math.min(.41, (top + 4) / height);
    safe.bottom = Math.max(.59, (bottom - 4) / height);
  });
  for (const el of [...bars, phase, status, tools, document.documentElement]) if (el) observer.observe(el);
  return safe;
}

/**
 * AAA Anime Action Cinematic Camera Rig (One-Writer Architecture).
 * Combines engineering patterns from:
 * - yomotsu/camera-controls (damped spherical dolly, Dolly vs FOV zoom separation, anti-clip push-in)
 * - nytimes/three-story-controls (semantic shot overrides: domain_clash, counter_parry, sky_orb, smash_cut)
 * - One-Writer Trauma^2 Game-Feel (harmonic pitch/yaw/roll shake + Dutch angle + 2-target perpendicular framing)
 */
export class CinematicCameraRig {
  constructor(camera, controls) {
    this.camera = camera;
    this.controls = controls;

    this.baseFov = camera.fov || 50;
    this.currentFov = this.baseFov;
    this.targetFov = this.baseFov;

    this.trauma = 0;
    this.dutchRoll = 0;
    this.targetDutchRoll = 0;
    this.orbitAngle = 0.28;
    this.orbitSide = 1;

    // Active semantic shot override
    this.shotKind = "duel_framing";
    this.shotRemaining = 0;
    this.shotFocus = new THREE.Vector3(0, 3.0, 0);
    this.shotDesiredPos = new THREE.Vector3(0, 8.0, 22.0);

    // Event deduplication cursors
    this._lastTacticalKey = "";
    this._lastRuleKey = "";
    this._safeDistRatio = 1.0;
    this.duelShot = new DuelShotPlanner();
    this.hud = observeHud();
    this.reducedMotion = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)");

    // Scratch vectors (zero per-frame GC)
    this._vMid = new THREE.Vector3();
    this._vAxis = new THREE.Vector3();
    this._vPerp = new THREE.Vector3();
    this._vDesired = new THREE.Vector3();
    this._vFocus = new THREE.Vector3();
    this._vRay = new THREE.Vector3();
    this._vScreen = new THREE.Vector3();
    this._priorEye = [0, 0, 0];
    this._streetEye = [0, 0, 0];
    this._vUp = new THREE.Vector3(0, 1, 0);
    this._shakeEuler = new THREE.Euler(0, 0, 0, "YXZ");
  }

  resetPresentation(state) {
    this.trauma = this.dutchRoll = this.targetDutchRoll = this.shotRemaining = 0;
    this.currentFov = this.camera.fov;
    this.targetFov = this.baseFov;
    this.shotKind = "duel_framing";
    this._safeDistRatio = 1;
    this.duelShot.reset();
    const latest = state?.tactical_log?.at(-1);
    const rule = state?.vector_rules?.recent?.at(-1);
    this._lastTacticalKey = latest ? `${latest.t}:${latest.kind}:${latest.text}` : "";
    this._lastRuleKey = rule ? `${rule.t}:${rule.rule}:${rule.outcome}` : "";
  }

  addTrauma(amount = 0.35) {
    this.trauma = Math.min(1.0, this.trauma + Math.max(0, amount));
  }

  triggerShot(kind, { duration = 1.2, focus = null, fov = null, dutch = 0, trauma = 0 } = {}) {
    this.shotKind = kind;
    this.shotRemaining = Math.max(this.shotRemaining, duration);
    if (focus) this.shotFocus.copy(focus);
    if (fov !== null) this.targetFov = fov;
    this.targetDutchRoll = dutch;
    if (trauma > 0) this.addTrauma(trauma);
  }

  _inspectStateEvents(state) {
    if (!state) return;

    // 1) Inspect latest tactical combat events (Counter / Parry / Punish / Overwhelming Kill)
    const tlog = state.tactical_log;
    if (Array.isArray(tlog) && tlog.length > 0) {
      const last = tlog[tlog.length - 1];
      const key = `${last.t}:${last.kind}:${last.text}`;
      if (key !== this._lastTacticalKey) {
        this._lastTacticalKey = key;
        if (last.kind === "overwhelming_kill") {
          this.triggerShot("smash_cut", { duration: 1.45, fov: 39, dutch: 0.12 * this.orbitSide, trauma: 0.85 });
        } else if (last.kind === "counter" || last.kind === "punish") {
          this.triggerShot("counter_parry", { duration: 0.85, fov: 43, dutch: 0.08 * this.orbitSide, trauma: 0.48 });
        }
      }
    }

    // 2) Inspect latest 100-rule Vector Clash events (R01 Cancel / R03 Breakthrough / R05 Fusion)
    const recentRules = state.vector_rules?.recent;
    if (Array.isArray(recentRules) && recentRules.length > 0) {
      const lastR = recentRules[recentRules.length - 1];
      const rkey = `${lastR.t}:${lastR.rule}:${lastR.outcome}`;
      if (rkey !== this._lastRuleKey) {
        this._lastRuleKey = rkey;
        if (lastR.outcome === "cancelled" || lastR.outcome === "fused_singularity") {
          this.triggerShot("vector_clash", { duration: 1.25, fov: 41, dutch: -0.09 * this.orbitSide, trauma: 0.72 });
        } else {
          this.addTrauma(0.35);
        }
      }
    }
  }

  _pushOutOfBuildings(focus, desiredPos, buildings, dt = 0.016) {
    if (!Array.isArray(buildings) || buildings.length === 0) return desiredPos;
    this._vRay.copy(desiredPos).sub(focus);
    const totalDist = this._vRay.length();
    if (totalDist < 0.8) return desiredPos;

    let minT = 1.0;
    const margin = 3.2;

    // Continuous Ray-AABB slab intersection from focus -> desiredPos
    for (const b of buildings) {
      const bp = b.pos;
      const bs = b.size;
      if (!bp || !bs) continue;
      const cx = bp[0];
      const cz = bp[2];
      const hw = bs[0] * 0.5 + margin;
      const hd = bs[2] * 0.5 + margin;
      const bh = bs[1] + 2.4;

      const minX = cx - hw, maxX = cx + hw;
      const minY = -2.0,    maxY = bh;
      const minZ = cz - hd, maxZ = cz + hd;

      // Skip buildings that enclose the focus itself (let push-out handle end point)
      if (
        focus.x > minX && focus.x < maxX &&
        focus.y > minY && focus.y < maxY &&
        focus.z > minZ && focus.z < maxZ
      ) {
        continue;
      }

      let tEnter = 0.0;
      let tExit = 1.0;
      const axes = [
        [focus.x, this._vRay.x, minX, maxX],
        [focus.y, this._vRay.y, minY, maxY],
        [focus.z, this._vRay.z, minZ, maxZ],
      ];
      let hit = true;
      for (const [orig, dir, bmin, bmax] of axes) {
        if (Math.abs(dir) < 1e-6) {
          if (orig < bmin || orig > bmax) {
            hit = false;
            break;
          }
        } else {
          let t1 = (bmin - orig) / dir;
          let t2 = (bmax - orig) / dir;
          if (t1 > t2) { const tmp = t1; t1 = t2; t2 = tmp; }
          tEnter = Math.max(tEnter, t1);
          tExit = Math.min(tExit, t2);
          if (tEnter > tExit) {
            hit = false;
            break;
          }
        }
      }
      if (hit && tEnter > 0.02 && tEnter < minT) {
        minT = Math.max(0.28, tEnter - 0.04);
      }
    }

    // Critically-damped spring on safeDistRatio: fast snap-in when blocked, smooth ease-out when clear
    const rate = minT < this._safeDistRatio ? 18.0 : 3.5;
    this._safeDistRatio = THREE.MathUtils.lerp(this._safeDistRatio, minT, 1 - Math.exp(-rate * dt));
    desiredPos.copy(focus).addScaledVector(this._vRay, this._safeDistRatio);

    // Final hard AABB push-out so camera near-plane never sits inside a building
    for (const b of buildings) {
      const bp = b.pos;
      const bs = b.size;
      if (!bp || !bs) continue;
      const cx = bp[0], cz = bp[2];
      const hw = bs[0] * 0.5 + margin;
      const hd = bs[2] * 0.5 + margin;
      const bh = bs[1] + 2.4;
      if (desiredPos.y < bh && Math.abs(desiredPos.x - cx) < hw && Math.abs(desiredPos.z - cz) < hd) {
        const ox = hw - Math.abs(desiredPos.x - cx);
        const oz = hd - Math.abs(desiredPos.z - cz);
        if (ox < oz) {
          desiredPos.x = cx + hw * (desiredPos.x >= cx ? 1 : -1);
        } else {
          desiredPos.z = cz + hd * (desiredPos.z >= cz ? 1 : -1);
        }
      }
    }
    return desiredPos;
  }

  update(dt, state, { cameraMode = "cinematic", now = performance.now(), domainWide = false, impactClose = false, streetSight = null } = {}) {
    if (!state?.actors?.length) return false;
    const pair = cameraMode === "cinematic" ? cinematicSubjects(state) : null;
    if (pair) {
      // A nearby summon stays in the same shot. No hit or chant cuts.
      this.shotKind = "duel_framing";
      this.shotRemaining = 0;
      this.targetDutchRoll = 0;
      this.dutchRoll = 0;
      this.trauma = 0;
      const tracked = this.duelShot.lastFrame?.subjectIds;
      const frame = this.duelShot.plan(pair, state.buildings, {
        dt, aspect: this.camera.aspect, eye: this.camera.position.toArray(), sceneId: state.scene_id,
        safe: this.hud ?? undefined, reducedMotion: this.reducedMotion?.matches,
        domain: domainWide || state.domains?.some(d => d.remaining > 0),
        impact: impactClose, state, streetSight,
      });
      const street = streetSight && isShibuyaStreet(state.scene_id) && pair[0].body_height > 0 && pair[1].body_height > 0;
      if (street) {
        this.camera.position.toArray(this._priorEye);
        this._vMid.copy(this.controls.target);
      }
      this._vDesired.set(...frame.position);
      this._vFocus.set(...frame.focus);
      const visualWidthChanged = (this.camera.aspect < 0.85) !== (this._duelAspect < 0.85);
      this._duelAspect = this.camera.aspect;
      if (frame.fresh || visualWidthChanged) {
        this.camera.position.copy(this._vDesired);
        this.controls.target.copy(this._vFocus);
        this.currentFov = frame.fov;
        this.camera.fov = frame.fov;
        this.camera.updateProjectionMatrix();
      } else {
        // Fast actual knockback can cross several metres between network/render
        // frames. Keep the same side and lens, but prioritize a safe two-shot
        // before part of either body leaves frame.
        this.camera.updateMatrixWorld();
        const { top, bottom } = this.hud ?? { top: .1, bottom: .9 };
        const centreY = 1 - top - bottom;
        let edge = 0;
        for (const actor of pair) {
          // Only an already tracked body can force emergency recovery.
          // The arrival of a summon should never cause an instant cut.
          if (!frame.subjectIds.includes(actor.id) || !tracked?.includes(actor.id)) continue;
          for (const h of actor.body_height ? [0, actor.body_height] : [2.2]) {
            const p = this._vScreen.set(actor.pos[0], duelRigGround(actor) + h, actor.pos[2]).project(this.camera);
            const vertical = Math.abs(p.y - centreY) / Math.max(.17, bottom - top);
            edge = Math.max(edge, Math.abs(p.x), vertical, p.z > 1 || p.z < -1 ? 2 : 0);
          }
        }
        const catchUp = THREE.MathUtils.smoothstep(edge, .82, 1.15) * .96;
        const spread = this.camera.position.distanceTo(this._vFocus) < frame.distance - 1;
        this.camera.position.lerp(this._vDesired, Math.max(catchUp, 1 - Math.exp(-(spread ? 9 : 5) * dt)));
        this.controls.target.lerp(this._vFocus, Math.max(catchUp, 1 - Math.exp(-7 * dt)));
      }
      if (street && !frame.fresh && !visualWidthChanged) {
        // Fast escape or reacquisition: translate eye and aim together so
        // the catch-up above cannot jump across a building in a single tick.
        const travel = this._vAxis.fromArray(this._priorEye).distanceTo(this.camera.position);
        const limit = dt * 110;
        if (travel > limit) {
          this.camera.position.lerp(this._vAxis, 1 - limit / travel);
          this.controls.target.lerp(this._vMid, 1 - limit / travel);
        }
        this.camera.position.toArray(this._streetEye);
        frame.blocked = slideStreetEye(streetSight, this._priorEye, this._streetEye, pair, frame.subjectIds, dt);
        this.camera.position.fromArray(this._streetEye);
      }
      this.currentFov = this.targetFov = frame.fov;
      if (this.camera.fov !== frame.fov) {
        this.camera.fov = frame.fov;
        this.camera.updateProjectionMatrix();
      }
      this.camera.lookAt(this.controls.target);
      return true;
    }
    if (this.duelShot.lastFrame) this.resetPresentation(state);
    this._inspectStateEvents(state);

    // Decay semantic shot timer & trauma
    if (this.shotRemaining > 0) {
      this.shotRemaining = Math.max(0, this.shotRemaining - dt);
      if (this.shotRemaining <= 0) {
        this.shotKind = "duel_framing";
        this.targetFov = this.baseFov;
        this.targetDutchRoll = 0;
      }
    }
    this.trauma = Math.max(0, this.trauma - dt * 1.45);

    // Only own full camera pose in "cinematic" mode; in orbit/fixed/player just apply subtle trauma/FOV recovery
    if (cameraMode !== "cinematic") {
      this._applyLensAndTrauma(dt, now, false);
      return false;
    }

    const actors = state.actors;
    const a0 = actors[0];
    const a1 = actors.length >= 2 ? actors[1] : actors[0];
    const hasMahoraga = actors.some((a) => a.preset === "mahoraga");

    // 1) Fighting-Game 2-Target Midpoint & Perpendicular Axis
    this._vMid.set(
      (a0.pos[0] + a1.pos[0]) * 0.5,
      Math.max(0, (a0.pos[1] + a1.pos[1]) * 0.5) + (hasMahoraga ? 3.2 : 2.3),
      (a0.pos[2] + a1.pos[2]) * 0.5,
    );

    const dx = a1.pos[0] - a0.pos[0];
    const dz = a1.pos[2] - a0.pos[2];
    const sep = Math.hypot(dx, dz);

    if (sep > 0.6) {
      this._vAxis.set(dx / sep, 0, dz / sep);
      // Perpendicular hero framing vector (slightly angled 22 deg for 3D depth)
      this._vPerp.set(-this._vAxis.z * this.orbitSide, 0, this._vAxis.x * this.orbitSide);
      this.orbitAngle += dt * 0.14;
      const drift = Math.sin(this.orbitAngle) * 0.32;
      this._vPerp.applyAxisAngle(this._vUp, drift).normalize();
    } else {
      this.orbitAngle += dt * 0.25;
      this._vPerp.set(Math.sin(this.orbitAngle), 0, Math.cos(this.orbitAngle));
    }

    // 2) Semantic Shot Framing (Domain Clash / Sky Limitless Orbs / Counter Parry / Default Duel)
    const isDomainClash = (state.domains?.length || 0) >= 2 || domainWide;
    const orbs = state.director?.limitless_orbs || [];
    const skyOrb = orbs.find((o) => o.kind === "blue_persistent" || o.kind === "unlimited_purple");

    let desiredDist = THREE.MathUtils.clamp(sep * 1.12 + (hasMahoraga ? 12.5 : 9.8), 13.5, 42.0);
    let desiredHeight = hasMahoraga ? 7.8 : 5.8;
    this._vFocus.copy(this._vMid);

    if (isDomainClash) {
      // Monumental low-angle wide hero shot framing both domains + 116m Shibuya skyline
      desiredDist = Math.max(desiredDist + 10.5, 28.0);
      desiredHeight = 4.6;
      this._vFocus.y += 4.2;
      this.targetFov = 60;
      this.targetDutchRoll = 0.03 * Math.sin(now * 0.0012);
    } else if (skyOrb) {
      // Tilt upward to frame hovering Blue / Unlimited Purple + fighters below
      this._vFocus.lerp(new THREE.Vector3(skyOrb.pos[0], skyOrb.pos[1] * 0.65, skyOrb.pos[2]), 0.45);
      desiredDist = Math.max(desiredDist + 4.0, 22.0);
      desiredHeight = 4.2;
      this.targetFov = 56;
    } else if (this.shotKind === "counter_parry" || this.shotKind === "vector_clash" || impactClose) {
      desiredDist = Math.max(10.2, desiredDist * 0.62);
      desiredHeight = 3.6;
    } else if (this.shotKind === "smash_cut") {
      desiredDist = Math.max(9.2, desiredDist * 0.55);
      desiredHeight = 2.6;
    } else {
      const aspect = this.camera.aspect;
      this.targetFov = aspect < 0.85 ? 66
        : this.baseFov + THREE.MathUtils.clamp((sep - 12) * 0.25, 0, 7);
      const halfWidthPerMetre = Math.tan(THREE.MathUtils.degToRad(this.targetFov * 0.5)) * aspect;
      const framingDistance = (sep * 0.5 + 3) / Math.max(0.36, halfWidthPerMetre * 0.9);
      desiredDist = Math.max(desiredDist, Math.min(135, framingDistance));
      desiredHeight += aspect < 0.85
        ? Math.min(21, (desiredDist - 13.5) * 0.24)
        : Math.min(10, (desiredDist - 13.5) * 0.12);
    }

    this._vDesired
      .copy(this._vFocus)
      .addScaledVector(this._vPerp, desiredDist)
      .add(new THREE.Vector3(0, desiredHeight, 0));

    // 3) Anti-Clip Skyscraper Push-In
    this._pushOutOfBuildings(this._vFocus, this._vDesired, state.buildings, dt);
    this._vDesired.y = Math.max(2.2, this._vDesired.y);

    // 4) Critically-Damped Smooth Tracking
    const posSpeed = (this.shotKind === "smash_cut" || this.shotKind === "counter_parry") ? 11.5 : 4.2;
    const focusSpeed = (this.shotKind === "smash_cut" || this.shotKind === "counter_parry") ? 14.0 : 6.4;
    this.camera.position.lerp(this._vDesired, 1 - Math.exp(-posSpeed * dt));
    this.controls.target.lerp(this._vFocus, 1 - Math.exp(-focusSpeed * dt));
    this.camera.lookAt(this.controls.target);

    this._applyLensAndTrauma(dt, now);
    return true;
  }

  _applyLensAndTrauma(dt, now, applyShake = true) {
    // Smooth FOV zoom (Dolly vs FOV separation)
    const nextFov = THREE.MathUtils.lerp(this.currentFov, this.targetFov, 1 - Math.exp(-7.5 * dt));
    if (Math.abs(nextFov - this.currentFov) > 0.02) {
      this.currentFov = nextFov;
      this.camera.fov = nextFov;
      this.camera.updateProjectionMatrix();
    }

    // Smooth Dutch angle + Trauma^2 harmonic rotational shake (zero ugly random teleport jitter!)
    this.dutchRoll = THREE.MathUtils.lerp(this.dutchRoll, this.targetDutchRoll, 1 - Math.exp(-8.0 * dt));
    const shake = this.trauma * this.trauma;
    const t = now * 0.001;
    const pitchOff = shake * 0.045 * (Math.sin(t * 47.0) * 0.6 + Math.cos(t * 73.0) * 0.4);
    const yawOff = shake * 0.045 * (Math.cos(t * 53.0) * 0.6 + Math.sin(t * 67.0) * 0.4);
    const rollOff = this.dutchRoll + shake * 0.065 * Math.sin(t * 61.0);

    if (applyShake && (this.trauma > 0.01 || Math.abs(this.dutchRoll) > 1e-4) && (Math.abs(pitchOff) > 1e-4 || Math.abs(yawOff) > 1e-4 || Math.abs(rollOff) > 1e-4)) {
      this.camera.rotateX(pitchOff);
      this.camera.rotateY(yawOff);
      this.camera.rotateZ(rollOff);
    }
  }
}
