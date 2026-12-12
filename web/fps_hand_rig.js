import * as THREE from "three";
import { makePurpleEnergy, setPurpleEnergy, purpleChargeCompression } from "./purple_energy_fx.js";
import { gojoCastBeat } from "./gojo_cast_motion.js";
import { sampleBasicAttack } from "./basic_attack_motion.js";
import { makeFurnaceEmber, updateFurnaceEmber } from "./furnace_flame_fx.js";

/**
 * 3D Cel-Shaded First-Person Hands & Authentic JJK Mudra / Hand-Sign Viewmodel.
 * Attached directly to the PerspectiveCamera so the player sees sculpted hands
 * performing Gojo's Taishakuten Mudra (Unlimited Void), Blue/Red/Purple merges,
 * Black Flash fists, and Sukuna's Enmaten Mudra (Malevolent Shrine) & Furnace flame.
 */

function celMat(hex, emissiveHex = 0x000000, emissiveIntensity = 0.0) {
  return new THREE.MeshToonMaterial({
    color: hex,
    emissive: emissiveHex,
    emissiveIntensity,
  });
}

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
  const sleeve = new THREE.Mesh(
    new THREE.CylinderGeometry(0.059, 0.042, forearmLength, 10),
    celMat(palette.sleeve),
  );
  sleeve.quaternion.copy(forearmRotation);
  sleeve.position.copy(wrist).lerp(elbow, 0.5);
  arm.add(sleeve);

  // Open cuff rim plus a small accent; no opaque gold disk over the palm.
  const cuff = new THREE.Mesh(
    new THREE.CylinderGeometry(0.046, 0.046, 0.024, 10, 1, true),
    celMat(palette.sleeve),
  );
  cuff.quaternion.copy(forearmRotation);
  cuff.position.copy(wrist).addScaledVector(forearm, 0.013);
  arm.add(cuff);
  const cuffButton = new THREE.Mesh(new THREE.SphereGeometry(0.010, 7, 5), celMat(palette.cuff));
  cuffButton.position.copy(cuff.position).add(new THREE.Vector3(side * 0.023, 0.032, 0));
  arm.add(cuffButton);

  // Palm
  const skinMat = celMat(palette.skin);
  // A palm tapers from a narrow wrist into broad knuckles; an extruded
  // six-sided silhouette leaves room for a distinct thumb web.
  const outline = new THREE.Shape();
  [[-.035,.054],[-.047,.015],[-.049,-.036],[-.035,-.050],[.033,-.052],[.047,-.039],[.044,.013],[.031,.054]]
    .forEach(([x,z],i) => i ? outline.lineTo(x*side,-z) : outline.moveTo(x*side,-z));
  outline.closePath();
  const palmGeo = new THREE.ExtrudeGeometry(outline, {depth:.024, bevelEnabled:true,
    bevelThickness:.004, bevelSize:.004, bevelSegments:1, steps:1, curveSegments:1});
  palmGeo.rotateX(-Math.PI/2).translate(0,-.012,0);
  const palm = new THREE.Mesh(palmGeo, skinMat);
  palm.name = "palm";
  palm.position.set(0, -0.015, 0.01);
  arm.add(palm);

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
    // Three tapered phalanges rather than a single cylinder hinged like a
    // lever. Curl distributes over two additional knuckles; straight poses
    // keep visible finger gaps and all five fingertips stay independent.
    const joints=[], parts=name==="thumb" ? [.54,.46] : [.43,.32,.25];
    let joint=pivot;
    for (let i=0;i<parts.length;i++) {
      const l=len*parts[i], width=radius*.68*(1-.12*i);
      const seg=new THREE.Mesh(new THREE.CylinderGeometry(width*.82,width,l+.001,7),skinMat);
      seg.rotation.x=-Math.PI*.5;
      seg.position.z=-l*.5;
      joint.add(seg);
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

  return { arm, palm, fingers, fxAnchor, side };
}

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

    this.castTip = new THREE.Vector3();
    this.otherCastTip = new THREE.Vector3();
    this._buildForPreset("gojo_satoru");
    this._buildSkillProps();
  }

  _paletteFor(preset) {
    if (preset === "ryomen_sukuna") {
      return { sleeve: 0x26121b, cuff: 0x0b070c, skin: 0xc89786, accent: 0xff284d };
    }
    return { sleeve: 0x151e34, cuff: 0xd9b86c, skin: 0xd8aa96, accent: 0x4ee8ff };
  }

  _buildForPreset(preset) {
    if (this.left) this.root.remove(this.left.arm);
    if (this.right) this.root.remove(this.right.arm);
    this.preset = preset;
    let set = this.handSets.get(preset);
    if (!set) {
      const pal = this._paletteFor(preset);
      set = { left: buildArticulatedHand(-1, pal), right: buildArticulatedHand(1, pal) };
      this.handSets.set(preset, set);
    }
    this.left = set.left;
    this.right = set.right;
    this.root.add(this.left.arm, this.right.arm);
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

    // 4. Two hands channel a flame; there is no held implement.
    this.fugaFlame = makeFurnaceEmber(.066);
    this.fugaFlame.rotation.set(0,.1,-.16);
    this.fugaFlame.visible = false;
    this.root.add(this.fugaFlame);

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
    this.gesture = "idle";
    this.gestureTimer = 0;
    this.renderedGesture = "idle";
    this.renderedPose = idlePose();
  }

  _setFingers(hand, pose) {
    // pose: map of finger name -> [rotX (curl down +), rotY (spread), rotZ]
    for (const [fname, pivot] of Object.entries(hand.fingers)) {
      const cfg = pose[fname] || [0, 0, 0];
      // Mesh fingers extend along local -Z, so positive semantic curl is
      // negative X rotation (towards the underside of the palm).
      // Mirror lateral spread (rotY) and roll (rotZ) across left/right hands.
      const s = hand.side || 1;
      pivot.rotation.set(-cfg[0], cfg[1] * s, cfg[2] * s);
      for (const [i,knuckle] of pivot.userData.knuckles.entries())
        knuckle.rotation.x = -Math.min(1.15,cfg[0] * (i ? .57 : .83));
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
    this.blueOrb.visible = false;
    this.redOrb.visible = false;
    this.purpleOrb.visible = false;
    this.fugaFlame.visible = false;
    this.bfSpark.visible = false;
    this.sealRing.visible = false;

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

    const basic = g.startsWith("basic:") ? sampleBasicAttack(g.slice(6), p) : null;
    if (basic) {
      const left = basic.side === "left", sign = left ? -1 : 1, w = basic.reach;
      const pos = left ? lPos : rPos, rot = left ? lRot : rRot;
      const guardPos = left ? rPos : lPos, guardRot = left ? rRot : lRot;
      const grip = left ? this.left : this.right;
      const guard = left ? this.right : this.left;
      this._setFingers(grip, fist);
      this._setFingers(guard, brace);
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
        // These are leg strikes in the full-body rig, so the hands brace.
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
      // SUKUNA CANON ENMATEN MUDRA: Both palms face inward & clasp center-screen, middle+ring upright!
      lPos.set(-0.058, -0.12, -0.37);
      rPos.set( 0.058, -0.12, -0.37);
      lRot.set(1.15, -0.25, 1.02);
      rRot.set(1.15,  0.25, -1.02);
      const shrineFingers = {
        thumb: [0.35, 0.25, 0], index: [0.95, 0.08, 0], middle: [0.03, 0, 0], ring: [0.03, 0, 0], pinky: [0.95, -0.08, 0],
      };
      this._setFingers(this.left, shrineFingers);
      this._setFingers(this.right, shrineFingers);
      this.sealRing.visible = true;
      this.sealRing.material.color.setHex(0xff1e44);
      this.sealRing.position.set(0, -0.06, -0.46);
      this.sealRing.rotation.z = -p * 6.0;
    } else if (g === "sign_blue") {
      // Gojo Lapse Blue: index + middle point forward, dark-navy singularity spinning at fingertips!
      lPos.set(-0.19, -0.141, -0.49);
      lRot.set(0.54, 0.38, -0.27);
      this._setFingers(this.left, brace);
      const phase=observedGesture?.stage;
      const {pull}=gojoCastBeat("blue",phase,phase==="release" ? (p-.78)/.22 : p);
      rPos.set(.23-.15*pull,-.18+.075*pull,-.60+.18*pull);
      rRot.set(.39+.20*pull,-.34+.26*pull,.06+.22*pull);
      this._setFingers(this.right, {
        thumb: [0.9, -0.3, 0], index: [0.0, 0, 0], middle: [0.0, 0, 0], ring: [1.5, 0, 0], pinky: [1.5, 0, 0],
      });
      this.blueOrb.visible = observedGesture?.stage !== "release";
      this.blueOrb.scale.setScalar(0.85 + Math.sin(p * Math.PI) * 0.55);
      this.blueRing.rotation.z = p * 12.0;
      this.blueRing.rotation.x = 0.7;
    } else if (g === "sign_red") {
      // Gojo Reversal Red: single index finger pointing dead-center with compressed crimson core!
      const phase=observedGesture?.stage;
      const {shape,gather,kick}=gojoCastBeat("red",phase,phase==="release" ? (p-.78)/.22 : p);
      const recoil=.12*kick;
      lPos.set(-0.19 - recoil * 0.26, -0.139, -0.49);
      lRot.set(0.55 - recoil, 0.44, -0.37);
      this._setFingers(this.left, brace);
      rPos.set(.17-.13*shape,-.17+.083*shape,-.48-.08*gather+recoil);
      rRot.set(.56-.20*shape+2.1*recoil,-.22,.04+.1*shape);
      this._setFingers(this.right, {
        thumb: [0.95, -0.3, 0], index: [0.0, 0, 0], middle: [1.55, 0, 0], ring: [1.55, 0, 0], pinky: [1.55, 0, 0],
      });
      this.redOrb.visible = observedGesture?.stage !== "release";
      const lock=THREE.MathUtils.smoothstep(p,.54,.99);
      this.redOrb.scale.setScalar(.84+.49*gather-.77*lock);
      this.redRing.rotation.y = p * 11.0;
      this.redRing.material.opacity=.90-.59*lock;
    } else if (g === "sign_purple" || g === "sign_unlimited_purple") {
      // Gojo Hollow Purple: Blue in left hand + Red in right hand physically converge & merge into Purple!
      const phase=observedGesture?.stage;
      const {merge,drive,shape}=gojoCastBeat("purple",phase,phase==="release" ? (p-.78)/.22 : p);
      const spread = 0.24 * (1.0 - merge) + 0.05;
      lPos.set(-spread-(1-shape)*.07, -.17+.05*shape+.04*drive, -.44-.18*drive);
      rPos.set( spread+(1-shape)*.07, -.16+.05*shape+.05*drive, -.45-.21*drive);
      lRot.set(0.62, -0.46 * merge, 0.44 * merge);
      rRot.set(0.62,  0.46 * merge, -0.44 * merge);
      const mergeFingers = {
        thumb: [0.65, 0.26, 0.04], index: [0.15 + merge * 0.25, 0.10, 0],
        middle: [0.20 + merge * 0.25, 0.02, 0], ring: [0.66, -0.08, 0], pinky: [0.82, -0.11, 0],
      };
      this._setFingers(this.left, mergeFingers);
      this._setFingers(this.right, mergeFingers);
      if (merge < 0.82 && observedGesture?.stage !== "release") {
        this.blueOrb.visible = true;
        this.redOrb.visible = true;
        this.blueOrb.scale.setScalar(.94);
        this.redOrb.scale.setScalar(.94);
        this.redRing.material.opacity=.9;
        this.blueRing.rotation.z = p * 14.0;
        this.redRing.rotation.z = -p * 14.0;
      } else {
        this.purpleOrb.visible = observedGesture?.stage !== "release";
        // The posed fingertips determine the fusion point after viewport fit.
        const compression=purpleChargeCompression(p);
        this.purpleOrb.scale.setScalar(compression.scale);
        setPurpleEnergy(this.purpleEnergy,performance.now()*.001,compression.force);
      }
    } else if (g === "sign_fuga") {
      const released = observedGesture?.stage === "release";
      const gather = THREE.MathUtils.smoothstep(p, 0, .72);
      const thrust = released ? 1 - THREE.MathUtils.smoothstep(p,.22,.98) : 0;
      lPos.set(-.18+.063*gather, -.12+.05*gather, -.47-.16*thrust);
      rPos.set(.18-.069*gather, -.13+.047*gather, -.44-.12*thrust);
      lRot.set(1.12-.30*thrust,-.48,-.34);
      rRot.set(1.05-.24*thrust,.48,.34);
      const channel = {thumb:[.23,.60,0],index:[.32,.21,0],
        middle:[.40,.055,0],ring:[.53,-.11,0],pinky:[.68,-.26,0]};
      this._setFingers(this.left,channel);
      this._setFingers(this.right,channel);
      this.fugaFlame.visible = !released;
      this.fugaFlame.position.set(0,-.045,-.65);
      updateFurnaceEmber(this.fugaFlame,performance.now()*.001,{charge:gather,opacity:.55+.45*gather});
    } else if (g === "sign_cleave") {
      const windup = observedGesture?.stage === "windup";
      const ease = THREE.MathUtils.smoothstep;
      const load = windup ? ease(p, 0, .86) : 1;
      const sweep = windup ? 0 : ease(observedGesture ? p : .18 + .82 * p, 0, .62);
      const recover = windup ? 0 : ease(p, .62, 1);
      // Open vertical edge rises beside the right shoulder, then moves down
      // and across the view in one continuous committed diagonal motion.
      rPos.set(.235 - .059 * load - .43 * sweep + .46 * recover,
        -.16 + .23 * load - .33 * sweep + .09 * recover,
        -.51 + .08 * load - .27 * sweep + .16 * recover);
      rRot.set(.34 + .25 * load - .56 * sweep + .31 * recover,
        -.28 + .74 * load - .58 * sweep - .16 * recover,
        .16 + .91 * load - 1.65 * sweep + .65 * recover);
      this._setFingers(this.right, {
        thumb: [1.02, -.29, -.16], index: [.032, .075, 0], middle: [.035, .018, 0],
        ring: [.045, -.036, 0], pinky: [.06, -.085, 0],
      });
    } else if (g === "sign_dismantle" || g === "sign_zero_dismantle") {
      // A two-finger wrist cut from below the shoulder. The variant at touch
      // stops at the fingertips: no shoulder-wide sword swing or midair beam.
      const touch=g==="sign_zero_dismantle", wind=observedGesture?.stage==="windup";
      const kick=wind ? -.17*p : Math.sin(Math.min(1,p/.76)*Math.PI);
      rPos.set(.153-(touch?.053:.111)*kick,-.135+.038*kick,-.49-(touch?.074:.12)*kick);
      rRot.set(.61+.13*kick,-.55+.73*kick,.78-(touch?.49:1.02)*kick);
      this._setFingers(this.right,{thumb:[.82,-.20,0],index:[.07,.14,0],middle:[.10,-.03,0],
        ring:[1.15,-.04,0],pinky:[1.38,-.07,0]});
      this._setFingers(this.left,brace);
    } else if (g === "sign_world_slash") {
      // Sukuna Slash / World Slash: sweeping palm slash across screen!
      const sweep = Math.sin(Math.min(1.0, p * 1.5) * Math.PI);
      rPos.set(0.24 - sweep * 0.44, -0.12 + sweep * 0.06, -0.44 - sweep * 0.14);
      rRot.set(0.08, -0.35 + sweep * 1.1, -0.55 + sweep * 1.1);
      if (g === "sign_world_slash") {
        lPos.set(-0.10, -0.13, -0.40);
        lRot.set(-1.0, 0.4, -0.2);
        this.sealRing.visible = true;
        this.sealRing.material.color.setHex(0xff143c);
        this.sealRing.position.set(0, -0.08, -0.52);
        this.sealRing.rotation.z = p * 9.0;
      }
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

    // Fit the viewmodel in camera space rather than asking players to widen
    // their FOV. Portrait keeps both palms visible and the same seal timings.
    const aspect = this.camera.aspect > 0 ? this.camera.aspect : 1;
    const tangent = Math.tan(THREE.MathUtils.degToRad(this.camera.fov * 0.5));
    const widthFit = Math.min(1, aspect / 1.26);
    const armScale = Math.min(0.88, Math.max(0.46, aspect / 1.12));
    const horizontalMargin = Math.min(0.78, 0.55 + aspect * 0.20);
    const fit = (point) => {
      const height = Math.max(0.12, -point.z) * tangent;
      const width = height * aspect;
      point.x = THREE.MathUtils.clamp(point.x * widthFit, -width * horizontalMargin, width * horizontalMargin);
      point.y = THREE.MathUtils.clamp(point.y, -height * 0.79, height * 0.81);
    };
    fit(lPos);
    fit(rPos);
    for (const prop of [this.blueOrb, this.redOrb, this.purpleOrb, this.fugaFlame, this.bfSpark, this.sealRing]) {
      if (prop.visible) fit(prop.position);
    }
    this.left.arm.scale.setScalar(armScale);
    this.right.arm.scale.setScalar(armScale);
    this.left.arm.position.copy(lPos);
    this.left.arm.rotation.copy(lRot);
    this.right.arm.position.copy(rPos);
    this.right.arm.rotation.copy(rRot);
    // Posed fingertip -> viewmodel-local. Do this *after* viewport fit and
    // joint rotation so a portrait viewport or a moving camera cannot detach it.
    const atTip=(hand,out)=>{
      out.set(0,.008,-.036);
      hand.fingers.index.userData.tip.localToWorld(out);
      return this.root.worldToLocal(out);
    };
    if(this.blueOrb.visible || this.redOrb.visible || this.purpleOrb.visible) {
      atTip(this.right,this.castTip);
      const fusion=g==="sign_purple" || g==="sign_unlimited_purple";
      if(fusion)atTip(this.left,this.otherCastTip);
      if(this.blueOrb.visible)this.blueOrb.position.copy(fusion?this.otherCastTip:this.castTip);
      if(this.redOrb.visible)this.redOrb.position.copy(this.castTip);
      if(this.purpleOrb.visible)this.purpleOrb.position.copy(this.castTip).lerp(this.otherCastTip,.5);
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
