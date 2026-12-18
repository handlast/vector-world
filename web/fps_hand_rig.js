import * as THREE from "three";
import { beat, drawBlade } from "./arena/combat_performance.js";
import { makePurpleEnergy, setPurpleEnergy, purpleChargeCompression } from "./purple_energy_fx.js";
import { fpsCastPose, fpsCastLocalReleaseAt } from "./arena/fps_cast_hand_tracks.js";
import { gojoCastBeat } from "./gojo_cast_motion.js";
import { sampleBasicAttack } from "./basic_attack_motion.js";
import { makeDrawnFurnace, placeDrawnFurnace } from "./furnace_flame_fx.js";
import { makeKit } from "./voxel_models/voxel-kit.js";

// The close-up rig uses a finer grid than the full-body figures so each
// joint can move independently. One surface mesh per rigid part.
function buildArticulatedHand(side, palette) {
  // side: -1 = left, +1 = right
  const arm = new THREE.Group();
  arm.name = side < 0 ? "fps-left-hand" : "fps-right-hand";

  // The near end of the sleeve runs down and out of frame instead of
  // pointing straight at the camera and covering the fingers with a cuff cap.
  const wrist = new THREE.Vector3(0, -0.022, 0.054);
  const elbow = new THREE.Vector3(side * 0.11, -0.19, 0.32);
  const forearm = elbow.clone().sub(wrist);
  const forearmLength = forearm.length();
  forearm.normalize();
  const forearmRotation = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), forearm);
  const { part } = makeKit(palette, .01);
  const forearmPivot = new THREE.Group();
  forearmPivot.position.copy(wrist);
  arm.add(forearmPivot);
  const cuff = part(forearmPivot, "wrist", [0,0,0], box => {
    box(-4,4,0,8,-4,4, palette.mark ? "skin" : "cloth");
    if (palette.mark) {
      for (const y of [2,5]) box(-4,4,y,y+1,-4,4,"mark");
    } else {
      box(-4,4,0,2,-4,4,"shade");
      box(-3,0,3,4,3,4,"fold");
      box(-1,2,4,5,3,4,"fold");
    }
  });
  cuff.quaternion.copy(forearmRotation);
  const sleeve = part(cuff, "forearm", [0,8,0], box => {
    box(-4,4,0,6,-4,4, palette.mark ? "skin" : "cloth");
    box(-5,5,6,24,-5,5, palette.mark ? "skin" : "shade");
    box(-4,-3,6,12,4,5, palette.mark ? "mark" : "fold");
    box(-3,-2,12,18,4,5, palette.mark ? "mark" : "fold");
  });

  // Keep the elbow below frame as the wrist turns. Only the section
  // behind the wrist bands stretches, so their spacing stays fixed.
  const direction = new THREE.Vector3();
  const turn = new THREE.Quaternion();
  // The palm turns independently of the sleeve. Aim the cuff at a fixed
  // elbow below the viewport, using the *fitted* wrist in viewmodel space.
  // Undo palm rotation before applying the new aim so an uppercut cannot
  // swing the sleeve over the fist. Scale only the fabric behind the cuff.
  const anchor = new THREE.Vector3();
  function anchorSleeve(widthFit) {
    anchor.set(side * .30 * widthFit, -.415, -.26);
    direction.copy(wrist).multiplyScalar(arm.scale.y).applyQuaternion(arm.quaternion).add(arm.position);
    direction.subVectors(anchor, direction);
    const length = direction.length() / arm.scale.y;
    forearmPivot.quaternion.setFromUnitVectors(forearm, direction.normalize())
      .premultiply(turn.copy(arm.quaternion).invert());
    sleeve.scale.y = Math.max(.001, length - .08) / .24;
  }

  function poseForearm(weight, across = 0) {
    forearmPivot.quaternion.identity();
    if (weight > 0) {
      direction.set(side * .31 - .76 * across, -.68, .32).normalize()
        .applyQuaternion(turn.copy(arm.quaternion).invert());
      forearmPivot.quaternion.slerp(turn.setFromUnitVectors(forearm, direction), weight);
    }
    const length = THREE.MathUtils.lerp(forearmLength, .68 / arm.scale.y, weight);
    sleeve.scale.y = (length - .08) / .24;
  }

  const palm = part(arm, "palm", [0,0,0], box => {
    box(-4,4,-2,1,-5,5,"skin");
    box(-5,5,-2,1,-5,2,"skin");
    box(-5,5,-2,-1,-5,-4,"skinS");
    box(-4,4,1,2,-4,2,"skin");
    box(-3,3,1,2,-4,-3,"skinH");
    box(-1,1,1,2,-2,0,palette.mark ? "mark" : "skinH");
    box(side > 0 ? -6 : 4,side > 0 ? -4 : 6,-1,1,-1,2,"skinH");
  });
  palm.position.set(0, -.01, .005);

  // 5 Articulated fingers (thumb, index, middle, ring, pinky)
  const fingers = {};
  const specs = [
    ["thumb",  -side * 0.055, -0.01,  0.015, 0.020, 0.068],
    ["index",  -side * 0.032, -0.01, -0.042, 0.017, 0.092],
    ["middle", -side * 0.008, -0.01, -0.046, 0.018, 0.102],
    ["ring",    side * 0.016, -0.01, -0.044, 0.017, 0.090],
    ["pinky",   side * 0.038, -0.01, -0.038, 0.015, 0.072],
  ];
  for (const [name, fx, fy, fz, radius, len] of specs) {
    const pivot = new THREE.Group();
    pivot.position.set(fx, fy, fz);
    const joints=[], parts=name==="thumb" ? [.54,.46] : [.43,.32,.25];
    let joint=pivot;
    for (let i=0;i<parts.length;i++) {
      const l = len * parts[i], width = radius * 1.25 * (1 - .10 * i);
      const seg = part(joint, name + "-" + i, [0,0,0], box => {
        box(-1,1,-1,1,-3,0,"skin");
        box(-1,1,-1,0,-1,0,"skinS");
        if (i === parts.length - 1) box(-1,1,0,1,-3,-1,"skinH");
      });
      seg.scale.set(width / .02, width / .02, (l + .002) / .03);
      seg.position.z = .001;
      const next=new THREE.Group(); next.position.z=-l;
      joint.add(next);
      if (i<parts.length-1) joints.push(next);
      else { next.name=name+"-tip"; pivot.userData.tip=next; }
      joint=next;
    }
    pivot.userData.knuckles=joints;
    arm.add(pivot);
    fingers[name] = pivot;
  }

  // Hand-mounted energy focal point (for Blue / Red / Black Flash / RCT)
  const fxAnchor = new THREE.Group();
  fxAnchor.position.set(0, 0.02, -0.15);
  arm.add(fxAnchor);

  return { arm, palm, fingers, fxAnchor, side, poseForearm, anchorSleeve };
}

// Match the articulated hands: one rigid voxel mesh, cached per preset.
// The trouser leg disappears below frame, not at a floating ankle.
function buildKickBoot(marked) {
  const {part} = makeKit({
    cloth: marked ? 0xcbb5af : 0x272d49, fold: marked ? 0x986d69 : 0x3e4866,
    leather: 0x242130, toe: 0x3c3746, sole: 0x171423,
  }, .02);
  const pivot = new THREE.Group();
  part(pivot, "fps-kick-boot", [0,0,0], box => {
    box(-3,3,-3,3,2,29,"cloth");
    box(-3,3,2,3,7,9,"fold");
    box(-3,3,2,3,13,14,"fold");
    box(-3,3,-4,4,-3,4,"leather");
    box(-3,3,4,8,-3,1,"toe");
    box(-3,3,-4,8,-4,-3,"sole");
  });
  pivot.visible = false;
  return pivot;
}

function jointBend([curl, , , distal], thumb, index) {
  // Share the authored distal bend across the two smaller phalanges.
  if (distal == null) return Math.min(1.15, curl * (index ? .57 : .83));
  return thumb ? distal : distal * (index ? .4 : .6);
}

const shrineWrist = (inward) => {
  const longitudinal = new THREE.Vector3(-inward*.49,-.60,.63).normalize();
  const palm = new THREE.Vector3(-inward,0,0)
    .addScaledVector(longitudinal,inward*longitudinal.x).normalize();
  const sideways = palm.clone().cross(longitudinal);
  return new THREE.Euler().setFromRotationMatrix(
    new THREE.Matrix4().makeBasis(sideways,palm,longitudinal));
};
const SHRINE_LEFT_WRIST = shrineWrist(1);
const SHRINE_RIGHT_WRIST = shrineWrist(-1);

const idlePose = () => ({ source: "idle", stage: "idle", progress: 0 });

export class FpsHandRig {
  constructor(camera) {
    this.camera = camera;
    this.root = new THREE.Group();
    this.root.name = "fps-hand-rig";
    this.root.visible = false;
    this.camera.add(this.root);

    // Subtle local light so hands read crisply even in dark domains
    this.handLight = new THREE.PointLight(0xd8ecff, 0.26, 2.0);
    this.handLight.position.set(0, 0.25, 0.1);
    this.root.add(this.handLight);

    this.preset = "gojo_satoru";
    this.gesture = "idle";
    this.gestureTimer = 0;
    this.gestureDuration = 0.6;
    this.bobPhase = 0;
    this.punchToggle = 0;
    this.handSets = new Map();
    this.renderedGesture = "idle";
    this.renderedPose = idlePose();

    this.guardTurn = new THREE.Quaternion();
    this.castTip = new THREE.Vector3();
    this.otherCastTip = new THREE.Vector3();
    this._buildForPreset("gojo_satoru");
    this._buildSkillProps();
  }

  _paletteFor(preset) {
    if (preset === "rift_runner") {
      return {skin:0xc88f72,skinH:0xeab692,skinS:0x895860,cloth:0x197e85,shade:0x14172b,fold:0xf7a338};
    }
    if (preset === "yuta_okkotsu") {
      return {skin:0xf2c4b0,skinH:0xffd9bf,skinS:0xbc8f86,cloth:0xece6db,shade:0xaaa7bd,fold:0xc2c1c3};
    }
    if (preset === "ryomen_sukuna") {
      return { skin: 0xe6a28a, skinH: 0xf2b99c, skinS: 0xb76262, mark: 0x331e2c };
    }
    return { skin: 0xe8b49d, skinH: 0xf6c6b1, skinS: 0xb98278, cloth: 0x323a53, shade: 0x24283d, fold: 0x404b67 };
  }

  _buildForPreset(preset) {
    if (this.left) this.root.remove(this.left.arm);
    if (this.right) this.root.remove(this.right.arm);
    if (this.boot) this.root.remove(this.boot);
    this.trackGuard = false;
    this.preset = preset;
    let set = this.handSets.get(preset);
    if (!set) {
      const pal = this._paletteFor(preset);
      set = { left: buildArticulatedHand(-1, pal), right: buildArticulatedHand(1, pal), boot: buildKickBoot(pal.mark) };
      if (preset === "yuta_okkotsu") {
        set.blade = drawBlade(set.right.arm);
        set.blade.position.set(0,0,-.06);
        set.blade.rotation.set(-.69,.09,-.19);
        set.blade.scale.setScalar(.72);
      }
      this.handSets.set(preset, set);
    }
    this.left = set.left;
    this.right = set.right;
    this.boot = set.boot;
    this.boot.visible = false;
    this.root.add(this.left.arm, this.right.arm, this.boot);
  }

  _buildSkillProps() {
    // 1. Gojo Blue Singularity Orb (left hand / right fingertip)
    this.blueOrb = new THREE.Group();
    this.blueOrb.visible = false;
    this.blueOrb.add(new THREE.Mesh(
      new THREE.SphereGeometry(0.055, 16, 12),
      new THREE.MeshBasicMaterial({ color: 0x051730 }),
    ));
    this.blueRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.088, 0.008, 6, 28),
      new THREE.MeshBasicMaterial({ color: 0x48ecff, transparent: true, opacity: 0.92, blending: THREE.AdditiveBlending, depthWrite: false }),
    );
    this.blueOrb.add(this.blueRing);
    this.root.add(this.blueOrb);

    // 2. Gojo Red Compressed Core
    this.redOrb = new THREE.Group();
    this.redOrb.visible = false;
    this.redOrb.add(new THREE.Mesh(
      new THREE.SphereGeometry(0.048, 16, 12),
      new THREE.MeshBasicMaterial({ color: 0xffe4ec, transparent: true, opacity: 0.98, blending: THREE.AdditiveBlending, depthWrite: false }),
    ));
    this.redRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.082, 0.009, 6, 28),
      new THREE.MeshBasicMaterial({ color: 0xff1e44, transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false }),
    );
    this.redOrb.add(this.redRing);
    this.root.add(this.redOrb);

    // 3. Purple Fusion Core
    this.purpleOrb = new THREE.Group();
    this.purpleOrb.visible = false;
    this.purpleEnergy = makePurpleEnergy();
    this.purpleEnergy.scale.setScalar(.135);
    this.purpleOrb.add(this.purpleEnergy);
    this.root.add(this.purpleOrb);

    this.fugaBow = makeDrawnFurnace();
    this.fugaBow.visible = false;
    this.fugaFlame = this.fugaBow; // Existing viewmodel diagnostics.
    this.root.add(this.fugaBow);

    // 5. Black Flash Knuckle Spark (pitch-black core + crimson halo)
    this.bfSpark = new THREE.Group();
    this.bfSpark.visible = false;
    this.bfSpark.add(new THREE.Mesh(
      new THREE.OctahedronGeometry(0.075, 0),
      new THREE.MeshBasicMaterial({ color: 0x050208 }),
    ));
    this.bfSpark.add(new THREE.Mesh(
      new THREE.TorusGeometry(0.11, 0.012, 6, 20),
      new THREE.MeshBasicMaterial({ color: 0xff1638, transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending, depthWrite: false }),
    ));
    this.root.add(this.bfSpark);

    // 6. Domain Seal Aura Ring (Gojo Cyan / Sukuna Crimson)
    this.sealRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.16, 0.008, 6, 36),
      new THREE.MeshBasicMaterial({ color: 0x62f2ff, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false }),
    );
    this.sealRing.visible = false;
    this.root.add(this.sealRing);
  }

  setPreset(preset) {
    if (preset && preset !== this.preset) {
      this._buildForPreset(preset);
    }
  }

  setVisible(vis) {
    if (!vis) this.trackGuard = false;
    this.root.visible = Boolean(vis);
  }

  triggerGesture(name, duration = 0.85) {
    if (name === "punch") {
      this.punchToggle = 1 - this.punchToggle;
      this.gesture = this.punchToggle ? "punch_r" : "punch_l";
      this.gestureDuration = 0.28;
    } else {
      this.gesture = name;
      this.gestureDuration = duration;
    }
    this.gestureTimer = this.gestureDuration;
  }

  clearGesture() {
    this.trackGuard = false;
    this.boot.visible = false;
    this.gesture = "idle";
    this.gestureTimer = 0;
    this.renderedGesture = "idle";
    this.renderedPose = idlePose();
  }

  _setFingers(hand, pose, weight = 1, base = pose, mirror = hand.side) {
    const { lerp } = THREE.MathUtils;
    for (const [name, pivot] of Object.entries(hand.fingers)) {
      const from = base[name] ?? [0, 0, 0], to = pose[name] ?? from;
      // Legacy poses use hand-relative spread. The new cast tracks already
      // specify left/right spread separately. Both curl toward local -Y.
      pivot.rotation.set(
        -lerp(from[0], to[0], weight),
        lerp(from[1] * hand.side, to[1] * mirror, weight),
        lerp(from[2] * hand.side, to[2] * mirror, weight),
      );
      for (const [i, joint] of pivot.userData.knuckles.entries()) {
        const thumb = name === "thumb";
        joint.rotation.x = -lerp(jointBend(from, thumb, i), jointBend(to, thumb, i), weight);
      }
    }
  }

  // A cast snapshot drives the pose until the next authoritative frame.
  // Undefined allows short manual non-chant action cues; null is read-only idle.
  update(dt, isMoving = false, observedGesture = undefined) {
    if (!this.root.visible) return;
    this.bobPhase += dt * (isMoving ? 10.5 : 2.6);
    const bobX = Math.cos(this.bobPhase * 0.5) * (isMoving ? 0.016 : 0.004);
    const bobY = Math.sin(this.bobPhase) * (isMoving ? 0.018 : 0.005);

    // Hide all skill props by default each frame
    this.boot.visible = false;
    this.blueOrb.visible = false;
    this.redOrb.visible = false;
    this.purpleOrb.visible = false;
    this.fugaBow.visible = false;
    this.bfSpark.visible = false;
    this.sealRing.visible = false;
    this.sealRing.material.opacity = .85;

    if (observedGesture !== undefined) {
      this.gesture = "idle";
      this.gestureTimer = 0;
    } else if (this.gestureTimer > 0) {
      this.gestureTimer = Math.max(0, this.gestureTimer - dt);
      if (this.gestureTimer <= 0) this.gesture = "idle";
    }

    const p = observedGesture !== undefined
      ? observedGesture?.progress ?? 0
      : this.gesture !== "idle" && this.gestureDuration > 0 ? 1.0 - this.gestureTimer / this.gestureDuration : 0;
    const g = observedGesture !== undefined ? observedGesture?.name ?? "idle" : this.gesture;
    this.renderedGesture = g;
    this.renderedPose = observedGesture
      ? { source: "director", stage: observedGesture.stage, progress: p }
      : g === "idle" ? idlePose() : { source: "input", stage: "action", progress: p };

    // Default martial-arts guard position
    const lPos = new THREE.Vector3(-0.235 + bobX, -0.159 + bobY, -0.51);
    const rPos = new THREE.Vector3( 0.235 + bobX, -0.159 - bobY, -0.51);
    const lRot = new THREE.Euler(0.34, 0.28, -0.16);
    const rRot = new THREE.Euler(0.34, -0.28, 0.16);

    const openHand = {
      thumb: [0.1, 0.35, 0], index: [0.05, 0, 0], middle: [0.05, 0, 0], ring: [0.12, 0, 0], pinky: [0.18, 0, 0],
    };
    const fist = {
      thumb: [0.95, -0.4, 0], index: [1.55, 0, 0], middle: [1.60, 0, 0], ring: [1.60, 0, 0], pinky: [1.55, 0, 0],
    };
    const brace = {
      thumb: [0.49, 0.31, -0.08], index: [0.46, 0.31, 0.04], middle: [0.33, 0.13, 0],
      ring: [0.65, -0.05, 0], pinky: [0.82, -0.12, 0],
    };
    this._setFingers(this.left, openHand);
    this._setFingers(this.right, openHand);

    const { lerp, smoothstep: smooth } = THREE.MathUtils;
    const releaseAt = fpsCastLocalReleaseAt(g) ?? .72;
    const stage = observedGesture?.stage ?? (p < releaseAt ? "windup" : "release");
    const released = stage === "release";
    // Director releases occupy the last 22% of the chant. Native Cleave
    // already supplies a normalized phase, as do independent local cues.
    let phase = p;
    if (!observedGesture) {
      phase = released ? (p - releaseAt) / (1 - releaseAt) : p / releaseAt;
    } else if (released && g !== "sign_cleave") {
      phase = THREE.MathUtils.clamp((p - .78) / .22, 0, 1);
    }
    const fusion = g === "sign_purple" || g === "sign_unlimited_purple";
    const tracked = fpsCastPose(g, stage, phase, Boolean(observedGesture));
    const staged = g === "sign_shrine_seal" || g === "sign_fuga" || g === "sign_world_slash";
    const basic = g.startsWith("basic:") ? sampleBasicAttack(g.slice(6), p) : null;
    const gojoBasic = this.preset === "gojo_satoru" && Boolean(basic);
    const guards = (staged || gojoBasic) && [
      [lPos, lRot, lPos.clone(), lRot.clone()],
      [rPos, rRot, rPos.clone(), rRot.clone()],
    ];
    const weight = gojoBasic ? smooth(p, 0, .12) * (1 - smooth(p, .72, 1))
      : released || stage === "open" ? 1 - smooth(phase, .48, 1) : smooth(phase, 0, .43);
    const draw = released ? 1 : smooth(phase, .19, .86);
    if (basic) {
      const left = basic.side === "left", sign = left ? -1 : 1, w = basic.reach;
      const pos = left ? lPos : rPos, rot = left ? lRot : rRot;
      const guardPos = left ? rPos : lPos, guardRot = left ? rRot : lRot;
      const grip = left ? this.left : this.right;
      const guard = left ? this.right : this.left;
      this._setFingers(grip, fist, gojoBasic ? weight : 1, openHand);
      this._setFingers(guard, brace, gojoBasic ? weight : 1, openHand);
      if (basic.style === "uppercut") {
        pos.set(sign*(.23-.05*w), -.24+.40*w, -.48-.23*w);
        rot.set(-.9*w, -.18*sign, .37*sign*w);
      } else if (basic.style === "claw" || basic.style === "cleave") {
        const vertical = basic.style === "cleave";
        pos.set(sign*(.28-.37*w), -.14+(vertical ? .13*(1-w) : .11*w), -.49-.24*w);
        rot.set((vertical ? -1.05 : -.37)*(1-w), -.33*sign, sign*(.30+.61*w));
        this._setFingers(grip, vertical ? openHand : brace);
      } else if (basic.style === "elbow") {
        pos.set(sign*(.24-.10*w), -.18+.12*w, -.49-.12*w);
        rot.set(-.43-.65*w, .31*sign, .78*sign*w);
      } else if (basic.style === "stomp" || basic.style === "roundkick") {
        // The boot itself must be readable even when both hands are gone.
        const sweep = basic.style === "roundkick";
        this.boot.visible = w > .025;
        this.boot.position.set(sweep ? .48-.58*w : .25-.14*w, -.59+.39*w, -.38-.44*w);
        this.boot.rotation.set(.64-.18*w, sweep ? .54 : .18, sweep ? -.56 : -.12);
        // Surviving hands brace without crossing the target.
        pos.set(sign*(.24+.12*w), -.17-.09*w, -.52+.09*w);
        guardPos.set(-sign*(.20+.09*w), -.12-.06*w, -.51+.05*w);
        rot.set(.28+.44*w, -.10*sign, .26*sign*w);
        guardRot.set(.33, .14*sign, -.32*sign*w);
      } else {
        const sun = basic.style === "sun";
        pos.set(sign*(.22-.15*w), -.16+.08*w, -.51-(sun ? .37 : .29)*w);
        rot.set(.15-.09*w, -.12*sign, sign*(sun ? .05 : .37)*w);
        guardPos.set(-sign*.216, -.18, -.50);
      }
      if (gojoBasic && basic.style!=="stomp") {
        const settle=Math.sin(Math.PI*smooth(p,.5,1));
        guardPos.y+=.033*w;
        guardRot.z-=sign*.18*w;
        rot.z+=sign*(.13*w-.21*settle);
        pos.z+=.043*settle;
        pos.y-=.023*settle;
      }
    } else if (g === "punch_l") {
      const thrust = Math.sin(p * Math.PI);
      lPos.set(-0.18 + thrust * 0.14, -0.16 + thrust * 0.08, -0.44 - thrust * 0.36);
      lRot.set(0.05, 0.1, -0.35 * thrust);
      this._setFingers(this.left, fist);
    } else if (g === "punch_r") {
      const thrust = Math.sin(p * Math.PI);
      rPos.set(0.18 - thrust * 0.14, -0.16 + thrust * 0.08, -0.44 - thrust * 0.36);
      rRot.set(0.05, -0.1, 0.35 * thrust);
      this._setFingers(this.right, fist);
    } else if (g === "sign_void_seal") {
      const phase = observedGesture?.stage;
      const ending=phase==="release" || phase==="open";
      const {shape} = gojoCastBeat("void",ending ? "release" : phase,phase==="release" ? (p-.78)/.22 : p);
      // GOJO CANON TAISHAKUTEN MUDRA: Right hand center-screen, middle finger crosses LEFT over index!
      lPos.set(-.21,-.23+.035*shape,-.49);
      lRot.set(0.48, 0.43, -0.39);
      this._setFingers(this.left, brace);
      rPos.set(.145-.115*shape,-.235+.125*shape,-.49+.11*shape);
      rRot.set(1.24, -0.18, -0.08);
      this._setFingers(this.right, {
        thumb:  [0.85, -0.45, 0],
        index:  [0.06, -0.04, 0],
        middle: [-0.08, 0.34, 0.16], // Positive rotY swings right middle finger LEFT (-X) across index!
        ring:   [1.55, 0, 0],
        pinky:  [1.55, 0, 0],
      });

    } else if (g === "sign_shrine_seal") {
      // Palms face each other. Keep the two extended fingers on each
      // hand paired with their opposite fingertips on the midline.
      const lock = released || stage === "open" ? 1 : smooth(phase, .38, .72);
      lPos.set(-.071,-.188 + .034 * lock,-.55);
      rPos.set( .071,-.188 + .034 * lock,-.55);
      lPos.x -= .035 * (1 - lock);
      rPos.x += .035 * (1 - lock);
      lRot.copy(SHRINE_LEFT_WRIST);
      rRot.copy(SHRINE_RIGHT_WRIST);
      const shrineFingers = {
        thumb: [.73,.13,0,.78], index: [1.55,0,0,1.38], middle: [.03,-.18,0,.07],
        ring: [.14,.18,0,.13], pinky: [1.33,0,0,1.02],
      };
      this._setFingers(this.left, shrineFingers, weight, openHand);
      this._setFingers(this.right, shrineFingers, weight, openHand);
      this.sealRing.visible = weight > .35;
      this.sealRing.material.color.setHex(0xff1e44);
      this.sealRing.position.set(0,-.234,-.64);
      this.sealRing.rotation.z = -6 * (released ? 1 + phase : phase);
      this.sealRing.material.opacity = .85 * smooth(weight, .35, .9);
    } else if (tracked) {
      const apply = (hand, pos, rot, target) => {
        if (!target) return;
        const { position, rotation, fingers, weight: w } = target;
        pos.set(lerp(pos.x, position[0], w), lerp(pos.y, position[1], w), lerp(pos.z, position[2], w));
        rot.set(lerp(rot.x, rotation[0], w), lerp(rot.y, rotation[1], w), lerp(rot.z, rotation[2], w));
        this._setFingers(hand, fingers, w, openHand, 1);
      };
      apply(this.left, lPos, lRot, tracked.left);
      apply(this.right, rPos, rRot, tracked.right);

      // Clear the crossing forearm without changing the off-hand guard.
      if (g === "sign_cleave" || g === "sign_dismantle") {
        lPos.y -= .095 * tracked.right.weight;
        lPos.x -= .04 * tracked.right.weight;
      }

      // Layer the director's anticipation over the authored local tracks.
      if (g === "sign_blue" && observedGesture && !released) {
        // Reach out first so the pull continues through the release.
        rPos.z -= .28 * smooth(phase, 0, .18) * (1 - smooth(phase, .18, .87));
      } else if (g === "sign_red" && observedGesture && released) {
        const recoil = smooth(phase, 0, .065) * (1 - smooth(phase, .065, .26));
        rPos.z += .135 * recoil;
        rPos.y += .055 * recoil;
      }

      this.blueOrb.visible = tracked.charge === "blue" || tracked.charge === "split";
      this.redOrb.visible = tracked.charge === "red" || tracked.charge === "split";
      this.purpleOrb.visible = tracked.charge === "purple";
      const grow = smooth(phase, .11, .32);
      this.blueOrb.scale.setScalar((.58 + .30 * phase) * grow);
      this.redOrb.scale.setScalar((.46 + .34 * phase) * grow);
      this.blueRing.rotation.z = -phase * 8;
      this.redRing.rotation.y = phase * 7;
      if (this.purpleOrb.visible) {
        const compression = purpleChargeCompression(phase);
        this.purpleOrb.scale.setScalar(compression.scale);
        setPurpleEnergy(this.purpleEnergy, performance.now() * .001, compression.force);
      }
    } else if (g === "sign_fuga") {
      // Keep the pulling hand inside the lower right edge at full draw.
      const snap = released ? smooth(phase, 0, .18) : 0;
      const recoil = snap * (1 - smooth(phase, .18, .52));
      lPos.set(-.146, -.19, -.679);
      lRot.set(1.08, -.07, .11);
      rPos.set(.029 + .17 * draw + .026 * snap, -.135 + .024 * snap + .024 * recoil, -.625 + .17 * draw - .034 * recoil);
      rRot.set(.73 - .14 * draw, .16 - .29 * draw, .41 + .18 * draw + .24 * recoil);
      const guide = {thumb:[.85,.15,0,.76],index:[.02,.06,0,.02],
        middle:[.035,-.06,0,.025],ring:[1.45,0,0,1.19],pinky:[1.48,0,0,1.23]};
      const hook = {thumb:[.87,-.17,0,.65],index:[.63,.06,0,1.33],
        middle:[.68,-.04,0,1.37],ring:[1.43,0,0,1.15],pinky:[1.47,0,0,1.20]};
      this._setFingers(this.left, guide, weight, openHand);
      this._setFingers(this.right, hook, weight * (1 - snap), openHand);
      this.fugaBow.visible = !released && weight > .49;
    } else if (g === "sign_zero_dismantle") {
      // A two-finger wrist cut from below the shoulder. The variant at touch
      // stops at the fingertips: no shoulder-wide sword swing or midair beam.
      const wind=observedGesture?.stage==="windup";
      const kick=wind ? -.17*p : Math.sin(Math.min(1,p/.76)*Math.PI);
      rPos.set(.153-.053*kick,-.135+.038*kick,-.49-.074*kick);
      rRot.set(.61+.13*kick,-.55+.73*kick,.78-.49*kick);
      this._setFingers(this.right,{thumb:[.82,-.20,0],index:[.07,.14,0],middle:[.10,-.03,0],
        ring:[1.15,-.04,0],pinky:[1.38,-.07,0]});
      this._setFingers(this.left,brace);
    } else if (g === "sign_world_slash") {
      // A vertical clasp, then a forward point. Keep the cue in the
      // silhouette instead of putting another ring over the crosshair.
      const aim = stage === "release" ? smooth(phase,0,.23) : 0;
      const slice = released ? smooth(phase,.23,.49) : 0;
      lPos.set(lerp(-.041,-.21,aim),lerp(-.165,-.278,aim),lerp(-.596,-.49,aim));
      rPos.set(lerp(.036,.095,aim)-.19*slice,lerp(-.179,-.115,aim)-.09*slice,lerp(-.538,-.75,aim));
      lRot.set(lerp(.84,.24,aim),lerp(-.31,.10,aim),lerp(-.46,-.20,aim));
      rRot.set(lerp(1.02,.58,aim),lerp(.23,.05,aim),lerp(.48,-.13,aim)-.39*slice);
      const outer = {thumb:[.48,.20,0,.60],index:[.80,.11,0,.71],
        middle:[.84,0,0,.74],ring:[1.16,0,0,.98],pinky:[1.22,0,0,.95]};
      const inner = {thumb:[.62,.14,0,.70],index:[.07,-.13,0,.10],
        middle:[.11,.08,0,.15],ring:[1.22,0,0,1.06],pinky:[1.25,0,0,1.03]};
      const point = {thumb:[.87,.18,0,.74],index:[0,.03,0,0],
        middle:[.06,-.04,0,.03],ring:[1.47,0,0,1.18],pinky:[1.53,0,0,1.20]};
      this._setFingers(this.left,outer,weight*(1-aim),openHand);
      const opening = Object.fromEntries(Object.entries(inner).map(([digit,curl])=>[
        digit,curl.map((value,j)=>lerp(value,point[digit][j],aim)),
      ]));
      this._setFingers(this.right,opening,weight,openHand);
    } else if (g === "sign_black_flash") {
      // Black Flash: Right fist cocks back then rockets dead-center with pitch-black + crimson spark!
      const thrust = p < 0.3 ? -p * 0.4 : Math.sin(((p - 0.3) / 0.7) * Math.PI);
      rPos.set(0.14 - thrust * 0.14, -0.14 + thrust * 0.08, -0.42 - thrust * 0.38);
      rRot.set(0.04, -0.1, 0.25 * thrust);
      this._setFingers(this.right, fist);
      this.bfSpark.visible = true;
      this.bfSpark.position.set(rPos.x, rPos.y + 0.04, rPos.z - 0.16);
      this.bfSpark.rotation.z = p * 20.0;
      this.bfSpark.scale.setScalar(0.8 + Math.abs(thrust) * 0.9);
    } else if (g === "sign_rct") {
      // RCT Brain Heal: hands rise near brow flashing cyan-white healing energy
      lPos.set(-0.14, -0.05, -0.34);
      rPos.set( 0.14, -0.05, -0.34);
      lRot.set(0.76, 0.3, 0);
      rRot.set(0.76, -0.3, 0);
      this.sealRing.visible = true;
      this.sealRing.material.color.setHex(0x88fff0);
      this.sealRing.position.set(0, -0.02, -0.42);
      this.sealRing.rotation.z = p * 8.0;
    }

    if (this.preset==="yuta_okkotsu" && (g.startsWith("pair:") || g==="idle")) {
      const [w,h,f]=beat(observedGesture?{stage,p}:null);
      const side=g==="pair:return_cut"?-1:1;
      const cut=/iaido|return_cut|crescent|copied_cut/.test(g);
      const blade=this.handSets.get(this.preset).blade;
      this._setFingers(this.right,fist);
      this._setFingers(this.left,brace);
      rPos.x+=.067*w-(cut?.26:.04)*h;
      rPos.y+=g==="pair:crescent"?.26*w:.06*w;
      rRot.set(.1-.16*h,-.25+.28*h,.07-.37*w);
      blade.rotation.set(-.68+.33*w-.66*h,-.15, -.16+side*(-.56*w+1.31*h+.61*f));
      if (!cut) {
        lPos.set(-.21+.12*w,-.18-.06*w+.11*h,-.5-.24*h);
        lRot.set(.51-.58*h,.13,.42*w);
        this._setFingers(this.left,openHand,h,brace);
        if(g==="pair:authentic_mutual_love" || g==="pair:rika_link"){
          this.sealRing.visible=true;
          this.sealRing.material.color.setHex(0xffc573);
          this.sealRing.position.copy(lPos);this.sealRing.position.z-=.12;
        }
      }
      if (blade.parent === this.left.arm) {
        lPos.set(-rPos.x,rPos.y,rPos.z);
        lRot.set(rRot.x,-rRot.y,-rRot.z);
        blade.rotation.z*=-1;
        this._setFingers(this.left,fist);
      }
    }
    if (guards) {
      // Cover both the seal and the transitions into/out of a basic strike.
      // The guard is the current breathing pose, not a fixed off-axis pose.
      for (const [pos, rot, rest, rotation] of guards) {
        pos.lerp(rest, 1 - weight);
        const guard = new THREE.Quaternion().setFromEuler(rotation);
        rot.setFromQuaternion(guard.slerp(new THREE.Quaternion().setFromEuler(rot), weight));
      }
    }

    // Fit the viewmodel in camera space rather than asking players to widen
    // their FOV. Portrait keeps both palms visible and the same seal timings.
    const aspect = this.camera.aspect > 0 ? this.camera.aspect : 1;
    const tangent = Math.tan(THREE.MathUtils.degToRad(this.camera.fov * 0.5));
    const widthFit = Math.min(1, aspect / 1.26);
    const armScale = Math.min(0.88, Math.max(0.46, aspect / 1.12));
    // Leave room for the outer digits during the fan and string release.
    const extraSpace = g === "sign_cleave" ? smooth(tracked?.right.weight ?? 0, 0, .25)
      : g === "sign_fuga" ? weight : 0;
    const horizontalMargin = Math.min(.78, .55 + aspect * .20) - .21 * (1 - widthFit) * extraSpace;
    const fit = (point) => {
      const height = Math.max(0.12, -point.z) * tangent;
      const width = height * aspect;
      point.x = THREE.MathUtils.clamp(point.x * widthFit, -width * horizontalMargin, width * horizontalMargin);
      point.y = THREE.MathUtils.clamp(point.y, -height * 0.79, height * 0.81);
    };
    fit(lPos);
    fit(rPos);
    if (g === "sign_shrine_seal") {
      // Fit the gap to the scaled finger lengths, even on a narrow screen.
      const gap = .071 * widthFit - .094 * armScale;
      lPos.x += gap * weight;
      rPos.x -= gap * weight;
    }
    for (const prop of [this.blueOrb, this.redOrb, this.purpleOrb, this.bfSpark, this.sealRing]) {
      if (prop.visible) fit(prop.position);
    }
    this.left.arm.scale.setScalar(armScale);
    this.right.arm.scale.setScalar(armScale);
    const anchored = gojoBasic || (this.preset === "gojo_satoru" && g === "idle");
    // Uninterrupted 300 ms punches stay on the authored curve. Only bridge
    // jumps (a new attack mid-swing, sparse snapshots, or an interruption)
    // faster than its peak speed. Never blend across camera/preset changes.
    const follow = anchored && this.trackGuard && dt > 0;
    for (const hand of [this.left, this.right]) {
      const { arm } = hand;
      const pos = hand === this.left ? lPos : rPos;
      const rot = hand === this.left ? lRot : rRot;
      if (follow && arm.visible) {
        const distance = arm.position.distanceTo(pos);
        if (distance > 9 * dt) pos.lerp(arm.position, 1 - 9 * dt / distance);
        arm.quaternion.rotateTowards(this.guardTurn.setFromEuler(rot), 26 * dt);
      } else arm.rotation.copy(rot);
      arm.position.copy(pos);
      if (anchored) hand.anchorSleeve(widthFit);
      else hand.poseForearm(staged ? weight : (hand === this.left ? tracked?.left : tracked?.right)?.weight ?? 0,
        hand === this.right && g === "sign_cleave" && released ? smooth(phase, 0, .46) : 0);
    }
    this.trackGuard = anchored;
    // Posed fingertip -> viewmodel-local. Do this *after* viewport fit and
    // joint rotation so a portrait viewport or a moving camera cannot detach it.
    const atTip=(hand,out)=>{
      out.set(0,.008,-.036);
      hand.fingers.index.userData.tip.localToWorld(out);
      return this.root.worldToLocal(out);
    };
    if (this.fugaBow.visible) {
      // Both ends follow the posed fingers after viewport fitting.
      const midpoint = (hand, joint) => {
        const { index, middle } = hand.fingers;
        const a = joint(index.userData).getWorldPosition(new THREE.Vector3());
        const b = joint(middle.userData).getWorldPosition(new THREE.Vector3());
        return this.root.worldToLocal(a.lerp(b, .5));
      };
      const guide = midpoint(this.left, digit => digit.tip);
      const pull = midpoint(this.right, digit => digit.knuckles[0]);
      placeDrawnFurnace(this.fugaBow, pull, guide, performance.now() * .001, draw,
        .071 * Math.sqrt(widthFit) * smooth(weight, .49, 1));
    }
    if(this.blueOrb.visible || this.redOrb.visible || this.purpleOrb.visible) {
      if (this.blueOrb.visible) atTip(fusion ? this.left : this.right, this.blueOrb.position);
      if (this.redOrb.visible) atTip(this.right, this.redOrb.position);
      if (fusion) {
        // Pull the two channels onto the actual finger pads before fusion.
        const { thumb, middle } = this.right.fingers;
        thumb.userData.tip.getWorldPosition(this.castTip);
        middle.userData.tip.getWorldPosition(this.otherCastTip);
        const focus = this.purpleOrb.position.copy(this.castTip).lerp(this.otherCastTip, .5);
        this.root.worldToLocal(focus);
        this.redOrb.position.lerp(focus, tracked.merge);
        this.blueOrb.position.lerp(focus, tracked.merge);
      }
      this.blueOrb.scale.multiplyScalar(this.blueOrb.visible ? .56 : 1);
      this.redOrb.scale.multiplyScalar(this.redOrb.visible ? .56 : 1);
    }
  }

  get handMeshes() {
    const detail = ({ arm, palm, fingers }) => {
      const palmNdc = palm.position.clone().multiply(arm.scale).applyQuaternion(arm.quaternion)
        .add(arm.position).applyMatrix4(this.camera.projectionMatrix).toArray();
      let meshCount = 0;
      arm.traverseVisible((node) => {
        if (node.isMesh) meshCount += 1;
      });
      return {
        visible: this.root.visible && arm.visible && palm.visible && meshCount > 0
          && palmNdc.every((coordinate) => Number.isFinite(coordinate) && Math.abs(coordinate) <= 1),
        meshCount, palmNdc, mount: arm.position.toArray(),
        fingerCurl: Object.fromEntries(Object.entries(fingers).map(([name, pivot]) => [name, -pivot.rotation.x])),
      };
    };
    return { left: detail(this.left), right: detail(this.right) };
  }
}
