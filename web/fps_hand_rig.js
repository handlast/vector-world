import * as THREE from "three";
import { makeDrawnFurnace, placeDrawnFurnace } from "./furnace_flame_fx.js";
import {fpsCastPose, fpsCastLocalReleaseAt} from "./fps_reworked_cast_poses.js";

/**
 * 3D Cel-Shaded First-Person Hands & Authentic JJK Mudra / Hand-Sign Viewmodel.
 * Attached directly to the PerspectiveCamera so the player sees sculpted hands
 * performing Gojo's Taishakuten Mudra (Unlimited Void), Blue/Red/Purple merges,
 * Black Flash fists, and Sukuna's Enmaten Mudra (Malevolent Shrine) & Fuga flame.
 */

function celMat(hex, emissiveHex = 0x000000, emissiveIntensity = 0.0) {
  return new THREE.MeshToonMaterial({
    color: hex,
    emissive: emissiveHex,
    emissiveIntensity,
  });
}
const smooth = (from, to, value) => THREE.MathUtils.smoothstep(value, from, to);
const lerp = THREE.MathUtils.lerp;
const STAGED_SIGNS = new Set(["sign_void_seal", "sign_shrine_seal", "sign_fuga", "sign_world_slash", "sign_black_flash"]);
const shrineWrist = (inward) => {
  const longitudinal = new THREE.Vector3(-inward*.49,-.60,.63).normalize();
  const palm = new THREE.Vector3(inward,0,0)
    .addScaledVector(longitudinal,-inward*longitudinal.x).normalize();
  const sideways = palm.clone().cross(longitudinal);
  return new THREE.Euler().setFromRotationMatrix(
    new THREE.Matrix4().makeBasis(sideways,palm,longitudinal));
};
const SHRINE_LEFT_WRIST = shrineWrist(1);
const SHRINE_RIGHT_WRIST = shrineWrist(-1);

function buildArticulatedHand(side, palette) {
  // side: -1 = left, +1 = right
  const arm = new THREE.Group();

  // Forearm sleeve
  const sleeve = new THREE.Mesh(
    new THREE.CylinderGeometry(0.052, 0.068, 0.44, 10),
    celMat(palette.sleeve),
  );
  sleeve.rotation.x = Math.PI * 0.5;
  sleeve.position.set(0, -0.02, 0.28);
  arm.add(sleeve);

  // Cuff accent (gold button for Gojo / black cursed band for Sukuna)
  const cuff = new THREE.Mesh(
    new THREE.CylinderGeometry(0.055, 0.055, 0.045, 10),
    celMat(palette.cuff),
  );
  cuff.rotation.x = Math.PI * 0.5;
  cuff.position.set(0, -0.02, 0.085);
  arm.add(cuff);

  // Palm
  const skinMat = celMat(palette.skin);
  const palm = new THREE.Mesh(new THREE.BoxGeometry(0.095, 0.036, 0.105), skinMat);
  palm.position.set(0, -0.015, 0.01);
  arm.add(palm);

  // 5 Articulated fingers (thumb, index, middle, ring, pinky)
  const fingers = {};
  const knuckles = {};
  const fingertips = {};
  const fingerBaseX = {};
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
    const proximal = len * .56;
    const distal = len - proximal;
    const segment = (base, end, length) => {
      const mesh = new THREE.Mesh(new THREE.CylinderGeometry(base, end, length, 7), skinMat);
      mesh.rotation.x = Math.PI * 0.5;
      mesh.position.z = -length * 0.5;
      return mesh;
    };
    const knuckle = new THREE.Group();
    const tip = new THREE.Object3D();
    knuckle.position.z = -proximal;
    tip.position.z = -distal;
    pivot.add(segment(radius, radius*.88, proximal), knuckle);
    knuckle.add(segment(radius*.90, radius*.72, distal), tip);
    arm.add(pivot);
    fingers[name] = pivot;
    fingerBaseX[name] = fx;
    knuckles[name] = knuckle;
    fingertips[name] = tip;
  }

  // Hand-mounted energy focal point (for Blue / Red / Black Flash / RCT)
  const fxAnchor = new THREE.Group();
  fxAnchor.position.set(0, 0.02, -0.15);
  arm.add(fxAnchor);

  return { arm, fingers, knuckles, fingertips, fxAnchor, fingerBaseX };
}

export class FpsHandRig {
  constructor(camera) {
    this.camera = camera;
    this.root = new THREE.Group();
    this.root.name = "fps-hand-rig";
    this.root.visible = false;
    this.camera.add(this.root);

    // Subtle local light so hands read crisply even in dark domains
    this.handLight = new THREE.PointLight(0xd8ecff, 1.4, 3.0);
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

    this._buildForPreset("gojo_satoru");
    this._buildSkillProps();
  }

  _paletteFor(preset) {
    if (preset === "ryomen_sukuna") {
      return { sleeve: 0x26121b, cuff: 0x0b070c, skin: 0xf0c9b8, accent: 0xff284d };
    }
    return { sleeve: 0x151e34, cuff: 0xd9b86c, skin: 0xf7dcd0, accent: 0x4ee8ff };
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
    this.purpleOrb.add(new THREE.Mesh(
      new THREE.SphereGeometry(0.075, 18, 14),
      new THREE.MeshBasicMaterial({ color: 0x22043c }),
    ));
    this.purpleRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.115, 0.011, 6, 30),
      new THREE.MeshBasicMaterial({ color: 0xc864ff, transparent: true, opacity: 0.92, blending: THREE.AdditiveBlending, depthWrite: false }),
    );
    this.purpleOrb.add(this.purpleRing);
    this.root.add(this.purpleOrb);

    this.fugaBow = makeDrawnFurnace(); // legacy diagnostics label only
    this.fugaBow.visible = false;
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
    this.root.visible = Boolean(vis);
  }

  triggerGesture(name, duration = 0.85, {contact=false,releaseOnly=false}={}) {
    if (name === "punch") {
      this.punchToggle = 1 - this.punchToggle;
      this.gesture = this.punchToggle ? "punch_r" : "punch_l";
      this.gestureDuration = 0.28;
    } else {
      this.gesture = name;
      this.gestureDuration = duration;
    }
    this.gestureTimer = this.gestureDuration * (releaseOnly ? .252 : contact ? .82 : 1);
  }

  clearGesture() {
    this.gesture = "idle";
    this.gestureTimer = 0;
    this.renderedGesture = "idle";
  }

  _setFingers(hand, pose, weight = 1, base = pose, mirror = 1) {
    // [base curl, lateral spread, twist, distal curl]. Curling the distal
    // knuckle makes a folded finger rather than rotating a straight cylinder.
    for (const [fname, pivot] of Object.entries(hand.fingers)) {
      const cfg = pose[fname] || [0, 0, 0];
      const start = base[fname] || [0, 0, 0];
      pivot.rotation.set(lerp(start[0],cfg[0],weight),mirror*lerp(start[1],cfg[1],weight),mirror*lerp(start[2],cfg[2],weight));
      const distal = (v) => v[3] ?? Math.max(0,(v[0]-.3)*.65);
      hand.knuckles[fname].rotation.x = lerp(distal(start),distal(cfg),weight);
    }
  }

  // undefined retains the input-driven player timer; null means the watched AI
  // is idle. A cast snapshot holds its pose until the next authoritative frame.
  update(dt, isMoving = false, observedGesture = undefined) {
    if (!this.root.visible) return;
    this.bobPhase += dt * (isMoving ? 10.5 : 2.6);
    const bobX = Math.cos(this.bobPhase * 0.5) * (isMoving ? 0.016 : 0.004);
    const bobY = Math.sin(this.bobPhase) * (isMoving ? 0.018 : 0.005);

    // Hide all skill props by default each frame
    this.blueOrb.visible = false;
    this.redOrb.visible = false;
    this.purpleOrb.visible = false;
    this.fugaBow.visible = false;
    this.bfSpark.visible = false;
    this.sealRing.visible = false;
    this.left.arm.scale.setScalar(1);
    this.right.arm.scale.setScalar(1);
    this.right.arm.visible = true;

    if (observedGesture === undefined && this.gestureTimer > 0) {
      this.gestureTimer = Math.max(0, this.gestureTimer - dt);
      if (this.gestureTimer <= 0) this.gesture = "idle";
    }

    const progress = observedGesture !== undefined
      ? observedGesture?.progress ?? 0
      : this.gestureDuration > 0 ? 1.0 - this.gestureTimer / this.gestureDuration : 0;
    const g = observedGesture !== undefined ? observedGesture?.name ?? "idle" : this.gesture;
    // The legacy digit layout is mirrored for the palm-out Furnace brace.
    // Use a fixed layout for the entire pose: interpolating across the palm
    // would make the fingers pass through each other during the draw.
    const leftDigitSide = g === "sign_fuga" ? -1 : 1;
    for (const [digit, pivot] of Object.entries(this.left.fingers)) {
      pivot.position.x = leftDigitSide * this.left.fingerBaseX[digit];
    }
    const frameReleaseAt = fpsCastLocalReleaseAt(g);
    const staged = frameReleaseAt !== null || STAGED_SIGNS.has(g);
    const releaseAt = frameReleaseAt ?? (g==="sign_black_flash" ? .37 : .72);
    const stage = observedGesture?.stage ?? (staged && progress >= releaseAt ? "release" : "windup");
    const phase = observedGesture ? progress : stage === "release"
      ? (progress-releaseAt)/(1-releaseAt) : progress/releaseAt;
    const trackedPose=fpsCastPose(g,stage,phase);
    // Other legacy gestures animate along one combined visual timeline.
    const p = observedGesture?.stage === "release" ? .78 + .22*progress : progress;
    const rise = smooth(0,.43,phase);
    const weight = stage === "release" ? 1-smooth(.52,1,phase) : stage === "open"
      ? smooth(0,.14,phase)*(1-smooth(.48,1,phase)) : rise;
    this.renderedGesture = g;

    // Default martial-arts guard position
    const lPos = new THREE.Vector3(-0.26 + bobX, -0.22 + bobY, -0.44);
    const rPos = new THREE.Vector3( 0.26 + bobX, -0.22 - bobY, -0.44);
    const lRot = new THREE.Euler(0.18, 0.22, -0.15);
    const rRot = new THREE.Euler(0.18, -0.22, 0.15);
    const lGuard = staged && lPos.clone(), rGuard = staged && rPos.clone();
    const lGuardRot = staged && lRot.clone(), rGuardRot = staged && rRot.clone();

    const openHand = {
      thumb: [0.1, 0.35, 0], index: [0.05, 0, 0], middle: [0.05, 0, 0], ring: [0.12, 0, 0], pinky: [0.18, 0, 0],
    };
    const fist = {
      thumb: [0.95, -0.4, 0], index: [1.55, 0, 0], middle: [1.60, 0, 0], ring: [1.60, 0, 0], pinky: [1.55, 0, 0],
    };
    this._setFingers(this.left, openHand);
    this._setFingers(this.right, openHand, 1, openHand, -1);

    if (["punch_l","punch_r","hook_l","uppercut_r","whiff_r","brace_kick"].includes(g)) {
      // Contact receipts start near extension; whiffs have their own light
      // recovery and never borrow the confirmed finisher animation.
      const thrust=p<.24 ? p/.24 : Math.pow(Math.max(0,(1-p)/.76),1.6);
      if (g==="brace_kick") {
        lPos.set(-.24,-.25-thrust*.11,-.46);
        rPos.set( .24,-.25-thrust*.11,-.46);
        this._setFingers(this.left,fist); this._setFingers(this.right,fist);
      } else if (g==="punch_l" || g==="hook_l") {
        const hook=g==="hook_l";
        lPos.set(-.25+thrust*(hook ? .15 : .08),-.205+thrust*.033,-.43-thrust*(hook ? .24 : .35));
        lRot.set(.04,.10+thrust*(hook?.50:.04),-.20*thrust);
        this._setFingers(this.left,fist);
      } else {
        const heavy=g==="uppercut_r", whiff=g==="whiff_r";
        rPos.set(.24-thrust*(heavy ? .12 : .075),-.21+thrust*(heavy ? .083 : .025),
          -.42-thrust*(whiff ? .23 : heavy ? .43 : .34));
        rRot.set(.06+thrust*(heavy?-0.43:.04),-.13,.14*thrust);
        this._setFingers(this.right,fist);
      }
    } else if (g === "sign_void_seal") {
      // Right lead, left support. This is camera space, so player's right
      // stays +X (it is not the audience's view of someone facing the camera).
      lPos.set(-.20,-.205,-.58);
      rPos.set(.045,-.177,-.55);
      rRot.set(1.12,-.06,.13);
      this._setFingers(this.right, {
        thumb: [.72,.18,0,.68], index: [.03,.23,0,.10], middle: [.09,-.32,0,.02],
        ring: [1.30,0,0,1.04], pinky: [1.35,0,0,1.05],
      },weight,openHand,-1);
      this.sealRing.visible = weight > .35;
      this.sealRing.material.color.setHex(0x62f2ff);
      this.sealRing.position.set(.045,-.172,-.59);
      this.sealRing.rotation.z = p * 6.0;
    } else if (g === "sign_shrine_seal") {
      // Palms face each other. Keep the two extended fingers on each
      // hand paired with their opposite fingertips on the midline.
      lPos.set(-.071,-.188,-.55);
      rPos.set( .071,-.188,-.55);
      lRot.copy(SHRINE_LEFT_WRIST);
      rRot.copy(SHRINE_RIGHT_WRIST);
      const shrineFingers = {
        thumb: [.73,.13,0,.78], index: [1.55,0,0,1.38], middle: [.03,-.18,0,.07],
        ring: [.14,.18,0,.13], pinky: [1.33,0,0,1.02],
      };
      this._setFingers(this.left, shrineFingers,weight,openHand);
      this._setFingers(this.right, shrineFingers,weight,openHand,-1);
      this.sealRing.visible = weight > .35;
      this.sealRing.material.color.setHex(0xff1e44);
      this.sealRing.position.set(0,-.234,-.64);
      this.sealRing.rotation.z = -p * 6.0;
    } else if (trackedPose) {
      const apply = (hand, pos, rot, authored, sign) => {
        if (!authored) return;
        const w = authored.weight;
        pos.set(lerp(pos.x,authored.position[0],w),lerp(pos.y,authored.position[1],w),lerp(pos.z,authored.position[2],w));
        rot.set(lerp(rot.x,authored.rotation[0],w),lerp(rot.y,authored.rotation[1],w),lerp(rot.z,authored.rotation[2],w));
        const guard=openHand;
        if (sign===-1) {
          const oriented=Object.fromEntries(Object.entries(guard).map(([key,[curl,spread,roll]])=>[key,[curl,-spread,-roll]]));
          this._setFingers(hand,authored.fingers,w,oriented);
        } else this._setFingers(hand,authored.fingers,w,guard);
      };
      apply(this.left,lPos,lRot,trackedPose.left,1);
      apply(this.right,rPos,rRot,trackedPose.right,-1);
      this.blueOrb.visible = ["blue","split"].includes(trackedPose.charge);
      this.redOrb.visible = ["red","split"].includes(trackedPose.charge);
      this.purpleOrb.visible = trackedPose.charge==="purple";
      this.blueOrb.scale.setScalar(.58+.30*phase);
      this.redOrb.scale.setScalar(.46+.34*phase);
      this.purpleOrb.scale.setScalar(.60+.30*phase);
      this.blueRing.rotation.z=-phase*8;
      this.redRing.rotation.y=phase*7;
      this.purpleRing.rotation.z=phase*12;
    } else if (g === "sign_fuga") {
      // Left index and middle point up, back of the hand toward the viewer.
      // Right index and middle hook the imagined string; the thumb stays clear.
      // On release only the right hand snaps away. Neither holds a solid prop.
      const draw = stage === "release" ? 1 : smooth(.19,.86,phase);
      const snap = stage === "release" ? smooth(0,.22,phase) : 0;
      lPos.set(-.146,-.219,-.679);
      lRot.set(1.08,-.07,-Math.PI+.11);
      rPos.set(.029+.344*draw+.032*snap,-.159-.018*draw+.023*snap,-.625+.421*draw+.038*snap);
      // Full draw is beside the cheek, outside the first-person camera.
      // Keep tracking the invisible fingertips so the flame still has a real pull anchor.
      this.right.arm.visible = !(draw > .82 && weight > .62);
      rRot.set(.73-.14*draw,.16-.29*draw,.41+.18*draw);
      const brace={thumb:[.85,.15,0,.76],index:[.02,-.075,0,.02],
        middle:[.035,.06,0,.025],ring:[1.45,0,0,1.19],pinky:[1.48,0,0,1.23]};
      const hook={thumb:[.87,-.17,0,.65],index:[.63,.04,0,1.33],
        middle:[.68,-.04,0,1.37],ring:[1.43,0,0,1.15],pinky:[1.47,0,0,1.20]};
      this._setFingers(this.left,brace,weight,openHand,-1);
      this._setFingers(this.right,hook,weight*(1-snap),openHand,-1);
      this.fugaBow.visible=stage !== "release" && weight>.49;
    } else if (g === "sign_missile") {
      rPos.set(.20,-.22,-.48-.22*Math.sin(p*Math.PI));
      rRot.set(.14,-.15,.28);
      this._setFingers(this.right,{...openHand,ring:[1.1,0,0],pinky:[1.3,0,0]});
    } else if (g === "sign_world_slash") {
      // A vertical clasp, then a forward point. Keep the cue in the
      // silhouette instead of putting another ring over the crosshair.
      const aim = stage === "release" ? smooth(0,.10,phase) : 0;
      lPos.set(lerp(-.041,-.21,aim),lerp(-.165,-.278,aim),lerp(-.596,-.49,aim));
      rPos.set(lerp(.036,.033,aim),lerp(-.179,-.207,aim),lerp(-.538,-.75,aim));
      lRot.set(lerp(.84,.24,aim),lerp(-.31,.10,aim),lerp(-.46,-.20,aim));
      rRot.set(lerp(1.02,.58,aim),lerp(.23,.05,aim),lerp(.48,-.13,aim));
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
      this._setFingers(this.right,opening,weight,openHand,-1);
    } else if (g === "sign_black_flash") {
      // A small, late knuckle accent. No spark during prep or on the target.
      const punch = stage === "release" ? smooth(0,.21,phase)*(1-smooth(.42,.74,phase)) : 0;
      lPos.set(-.195,-.226,-.476);
      rPos.set(.212-.16*punch,-.202+.030*punch,-.405-.37*punch);
      rRot.set(.31+.16*punch,-.10,.23*punch);
      this._setFingers(this.right,fist,weight,openHand,-1);
      this.bfSpark.visible = stage === "release" && phase>.11 && phase<.52;
      this.bfSpark.rotation.z = phase*16;
      this.bfSpark.scale.setScalar(.48+.42*punch);
    } else if (g === "sign_rct") {
      // Recovery comes in to the body and opens, unlike a forward attack.
      const gather=smooth(0,.32,p)*(1-smooth(.68,1,p));
      lPos.set(lerp(lPos.x,-.12,gather),lerp(lPos.y,-.175,gather),lerp(lPos.z,-.52,gather));
      rPos.set(lerp(rPos.x,.12,gather),lerp(rPos.y,-.175,gather),lerp(rPos.z,-.52,gather));
      lRot.set(lerp(.18,.60,gather),lerp(.22,.27,gather),lerp(-.15,-.28,gather));
      rRot.set(lerp(.18,.60,gather),lerp(-.22,-.27,gather),lerp(.15,.28,gather));
      const open={...openHand,thumb:[.12,.42,0,.13],index:[.22,0,0,.23],
        middle:[.26,0,0,.28],ring:[.34,0,0,.29],pinky:[.44,0,0,.34]};
      this._setFingers(this.left,open,gather,openHand);
      this._setFingers(this.right,open,gather,openHand,-1);
      this.sealRing.visible = gather>.10;
      this.sealRing.material.color.setHex(0x88fff0);
      this.sealRing.position.set(0,-.235,-.59);
      this.sealRing.rotation.z = p*2.5;

    }

    // Hands remain in the lower field; the reticle stays usable during a seal.
    if (g === "sign_rct") {
      this.sealRing.scale.setScalar(.45);
    } else if (g === "sign_void_seal" || g === "sign_shrine_seal") {
      this.sealRing.scale.setScalar(.40+.22*weight);
    } else {
      this.sealRing.scale.setScalar(1);
    }
    const charge=trackedPose?.charge && trackedPose.charge!=="none";
    if (observedGesture?.stage === "release") {
      this.blueOrb.visible=this.redOrb.visible=this.purpleOrb.visible=this.fugaBow.visible=false;
    }

    if (staged && !trackedPose) {
      lPos.lerp(lGuard,1-weight);
      rPos.lerp(rGuard,1-weight);
      for (const axis of ["x","y","z"]) {
        lRot[axis] = lerp(lGuardRot[axis],lRot[axis],weight);
        rRot[axis] = lerp(rGuardRot[axis],rRot[axis],weight);
      }
    }

    // Match the same lower-third pose across window widths instead of cutting
    // both hands off in portrait. Keep the longitudinal reach unchanged.
    const narrow = Math.min(1,this.camera.aspect/1.22);
    lPos.x *= narrow; rPos.x *= narrow;
    this.left.arm.scale.multiplyScalar(narrow);
    this.right.arm.scale.multiplyScalar(narrow);
    this.sealRing.position.x *= narrow;
    this.sealRing.scale.multiplyScalar(narrow);
    if (charge) for (const orb of [this.blueOrb,this.redOrb,this.purpleOrb]) orb.scale.multiplyScalar(narrow);
    if (this.bfSpark.visible) this.bfSpark.scale.multiplyScalar(narrow);

    this.left.arm.position.copy(lPos);
    this.left.arm.rotation.copy(lRot);
    this.right.arm.position.copy(rPos);
    this.right.arm.rotation.copy(rRot);
    if (this.bfSpark.visible) this.bfSpark.position.copy(this._handPoint(this.right.fingers.middle));

    if(charge && (this.blueOrb.visible || this.redOrb.visible || this.purpleOrb.visible)){
      const right=this._handPoint(this.right.fingertips.index), left=this._handPoint(this.left.fingertips.index);
      const merged=g==="sign_purple"||g==="sign_unlimited_purple";
      if(this.blueOrb.visible) this.blueOrb.position.copy(right);
      if(this.redOrb.visible) this.redOrb.position.copy(merged?left:right);
      if(this.purpleOrb.visible) this.purpleOrb.position.copy(left).lerp(right,.5);
    }
    if (this.fugaBow.visible) {
      const guide=this._handPoint(this.left.fingertips.index).lerp(this._handPoint(this.left.fingertips.middle),.5);
      const pull=this._handPoint(this.right.knuckles.index).lerp(this._handPoint(this.right.knuckles.middle),.5);
      const draw=smooth(.19,.86,phase);
      placeDrawnFurnace(this.fugaBow,pull,guide,performance.now()*.001,draw,.071*Math.sqrt(narrow));
    }
  }

  _handPoint(node) {
    const point = new THREE.Vector3();
    for (let part = node; part !== this.root; part = part.parent) {
      part.updateMatrix();
      point.applyMatrix4(part.matrix);
    }
    return point;
  }
}
