import * as THREE from "three";
import { createDualScaleBossPrototype } from "./dual_scale_boss.js";

function shortestAngleDelta(from, to) {
  let diff = ((to - from + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return diff;
}

/**
 * Arena rig adapter for the original mechanical Boss "Dual-Scale Pivot" (双尺枢机).
 * Wraps the standalone prototype without modifying dual_scale_boss.js or anime_combat_rig.js.
 */
export class DualScaleArenaRig {
  constructor(scene) {
    this.scene = scene;
    this.preset = "dual_scale_pivot";
    this.proto = createDualScaleBossPrototype();
    this.root = this.proto.root;
    this.chest = this.proto.parts.core_prism;
    this.standingEyeHeight = 2.6;
    this.duelDisplay = null;
    this.cutSurface = null;
    this.wheelCue = null;

    this._initialized = false;
    this._windup = 0;
    this._detached = false;
    this._detachedArm = null;
    this._targetPos = new THREE.Vector3();

    this.scene.add(this.root);
  }

  paintCleave() {
    return false;
  }

  update(actorState, _motion, dt = 1 / 60) {
    if (!actorState) return;
    const step = Math.min(Math.max(Number(dt) || 1 / 60, 0), 0.1);

    const pos = Array.isArray(actorState.pos) ? actorState.pos : [0, 0, 0];
    this._targetPos.set(Number(pos[0]) || 0, Number(pos[1]) || 0, Number(pos[2]) || 0);
    const scale = Math.max(0.25, Number(actorState.scale) || 1.0);
    const targetYaw = Number(actorState.yaw) || 0;

    if (!this._initialized || this.root.position.distanceTo(this._targetPos) > 6.0) {
      this.root.position.copy(this._targetPos);
      this.root.rotation.y = targetYaw;
      this._initialized = true;
    } else {
      const alpha = Math.min(1, step * 14);
      this.root.position.lerp(this._targetPos, alpha);
      this.root.rotation.y += shortestAngleDelta(this.root.rotation.y, targetYaw) * Math.min(1, step * 12);
    }
    this.root.scale.setScalar(scale);

    // Base-ring continuous spin (accelerates after right-arm severance).
    const spinRate = this._detached ? 1.6 : 0.9;
    this.proto.parts.base_ring.rotation.y += step * spinRate;

    // Check authoritative severance BEFORE updating windup so the arm detaches
    // at its exact pre-severance world pose with zero pop even if windup clears simultaneously.
    const severed = Array.isArray(actorState.severed_parts) ? actorState.severed_parts : [];
    const shouldDetach =
      severed.includes("right_blade_arm") || severed.includes("right_shoulder_pivot");
    if (shouldDetach && !this._detached) {
      this.root.updateMatrixWorld(true);
      this.proto.detachRightArm(this.scene);
      this._detachedArm = this.proto.parts.right_blade_arm;
      this._detached = true;
    }

    // Windup pull-back while the right blade arm is still attached.
    if (!this._detached) {
      let targetWindup = 0;
      const windup = actorState.skill_windup;
      if (windup && typeof windup === "object") {
        const remaining = Math.max(0, Number(windup.remaining) || 0);
        const duration = Math.max(0.15, Number(windup.duration) || 1.0);
        targetWindup = THREE.MathUtils.clamp(1 - remaining / duration, 0, 1);
      }
      const blend = Math.min(1, step * 10);
      this._windup += (targetWindup - this._windup) * blend;
      this.proto.setWindup(this._windup);
    }
  }

  dispose() {
    const disposeTree = (node) => {
      if (!node) return;
      node.traverse((obj) => {
        if (obj.geometry) obj.geometry.dispose();
        if (Array.isArray(obj.material)) {
          obj.material.forEach((m) => m?.dispose?.());
        } else if (obj.material) {
          obj.material.dispose?.();
        }
      });
    };
    if (this._detachedArm && this._detachedArm.parent) {
      this._detachedArm.parent.remove(this._detachedArm);
      disposeTree(this._detachedArm);
      this._detachedArm = null;
    }
    if (this.root && this.root.parent) {
      this.root.parent.remove(this.root);
    }
    disposeTree(this.root);
  }
}
