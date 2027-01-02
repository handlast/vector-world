import {RAT_SEAT_POSE,seatWeight} from './rat_seat_pose.mjs';
import * as THREE from 'three';

/**
 * Group R (R01/a, R04/a) — Co-sourced low-poly fancy rat character rig
 * built directly against the reconstructed Step 14 player source (ee9bf732).
 *
 * - Two reusable coat palettes sharing identical geometry/skeleton parameters.
 * - Default palette: hooded_slate.
 * - Connected forearm -> wrist -> palm -> digits FP viewmodel (no floating wrist gap).
 * - Dedicated non-interactive render layer (VIEWMODEL_LAYER = 1) so world Raycaster
 *   on layer 0 never hits avatar geometry.
 */

export const WORLD_LAYER = 0;
export const VIEWMODEL_LAYER = 1;
export const TP_AVATAR_LAYER = 2;

export const DEFAULT_PALETTE_ID = 'hooded_slate';

export const FANCY_RAT_PALETTES = Object.freeze({
  hooded_slate: Object.freeze({
    id: 'hooded_slate',
    label: 'Slate Hooded Fancy Rat (Default)',
    coatBack: 0x5c6470,
    coatBelly: 0xefeae0,
    hood: 0x454c56,
    earOuter: 0x6b717a,
    earInner: 0xdba5a8,
    nose: 0xe0959a,
    pawSkin: 0xdeb0b2,
    tail: 0xd4a4a6,
    eye: 0x1a1a22,
    whisker: 0xdbd7d0,
  }),
  agouti_amber: Object.freeze({
    id: 'agouti_amber',
    label: 'Warm Agouti & Cream Fancy Rat',
    coatBack: 0x9c6e46,
    coatBelly: 0xf4ece0,
    hood: 0x7b5332,
    earOuter: 0x8f6948,
    earInner: 0xe3aba8,
    nose: 0xde9196,
    pawSkin: 0xe0b2ae,
    tail: 0xd9a7a4,
    eye: 0x1d1614,
    whisker: 0xe8dfd5,
  }),
});

export const FANCY_RAT_SPEC = Object.freeze({
  // World-space anatomical metrics (meters) — preserves Step 14 player metric contract.
  // Camera/world scale contract:
  // - eyeHeightM (1.62 m) matches Step 14 first_person.mjs EYE_HEIGHT (builder camera mode).
  // - ratModelHeightM (0.34 m) is the stylized tabletop fancy-rat figure scale for TP mascot view;
  //   FP viewmodel uses camera-local slimmer rodent paw proportions (target 0.5%-4% per side).
  eyeHeightM: 1.62,
  ratModelHeightM: 0.34,
  modelScaleMode: 'meter_scale_body_with_rat_eye_and_raised_builder_lens',
  bodyLengthM: 0.42,
  bodyWidthM: 0.22,
  bodyHeightM: 0.19,
  headLengthM: 0.16,
  snoutLengthM: 0.095,
  earRadiusM: 0.056,
  earThicknessM: 0.012,
  tailLengthM: 0.40,
  tailSegments: 7,
  // Slimmed & shortened rodent forearm/wrist/palm (fedffe2 R01/a rework: was 0.135 / 0.021 / 0.056 / 0.052)
  forearmLengthM: 0.050,
  wristRadiusM: 0.0145,
  palmLengthM: 0.038,
  palmWidthM: 0.031,
  digitCount: 4,
  pawScaleMin: 0.5,
  pawScaleMax: 2.5,
});

export const CANONICAL_CAMERA_VIEWS = Object.freeze({
  front: Object.freeze({ id: 'front', position: [0, 0.22, 0.95], target: [0, 0.16, 0], fov: 42 }),
  side: Object.freeze({ id: 'side', position: [0.95, 0.22, 0.0], target: [0, 0.16, 0], fov: 42 }),
  back: Object.freeze({ id: 'back', position: [0, 0.22, -0.95], target: [0, 0.16, 0], fov: 42 }),
  three_quarter: Object.freeze({ id: 'three_quarter', position: [0.72, 0.34, 0.72], target: [0, 0.16, 0], fov: 42 }),
});

export function getPalette(paletteId = DEFAULT_PALETTE_ID) {
  if (typeof paletteId !== 'string' || !Object.prototype.hasOwnProperty.call(FANCY_RAT_PALETTES, paletteId)) {
    throw new RangeError(`UNKNOWN_PALETTE_ID:${String(paletteId)}`);
  }
  return FANCY_RAT_PALETTES[paletteId];
}

export function getCanonicalCameraPose(viewName) {
  if (typeof viewName !== 'string' || !Object.prototype.hasOwnProperty.call(CANONICAL_CAMERA_VIEWS, viewName)) {
    throw new RangeError(`UNKNOWN_CANONICAL_VIEW:${String(viewName)}`);
  }
  const v = CANONICAL_CAMERA_VIEWS[viewName];
  return {
    id: v.id,
    position: [...v.position],
    target: [...v.target],
    fov: v.fov,
  };
}

function validateScale(scale) {
  if (typeof scale !== 'number' || !Number.isFinite(scale) || scale <= 0 || scale > FANCY_RAT_SPEC.pawScaleMax) {
    throw new RangeError(`INVALID_SCALE:${String(scale)}`);
  }
  return scale;
}

function trackResource(tracker, obj) {
  if (obj.geometry) tracker.geometries.add(obj.geometry);
  if (obj.material) {
    if (Array.isArray(obj.material)) obj.material.forEach(m => tracker.materials.add(m));
    else tracker.materials.add(obj.material);
  }
  return obj;
}

function makeMat(tracker, color, opts = {}) {
  const mat = new THREE.MeshToonMaterial({
    color,
    ...opts,
  });
  tracker.materials.add(mat);
  return mat;
}

function setLayerRecursive(node, layer) {
  node.layers.set(layer);
  if (node.children) {
    for (const child of node.children) setLayerRecursive(child, layer);
  }
}

/**
 * Builds one connected forearm + wrist + palm + 4 curled digits mesh group
 * shared identically by both the FP viewmodel and the TP full-body forelimbs.
 */
function buildCoSourcedPawAssembly(sideSign, palette, tracker, scale = 1, layer = VIEWMODEL_LAYER) {
  const group = new THREE.Group();
  group.name = sideSign < 0 ? 'rat_forelimb_left' : 'rat_forelimb_right';
  group.userData.side = sideSign < 0 ? 'left' : 'right';
  group.userData.isNonInteractiveAvatar = true;

  const fur = new THREE.Color(palette.coatBelly).lerp(new THREE.Color(palette.pawSkin),.20);
  const coatMat = makeMat(tracker, fur);
  const wristMat = makeMat(tracker, fur.clone().lerp(new THREE.Color(palette.pawSkin),.40));
  const skinMat = makeMat(tracker, palette.pawSkin);

  // Fur follows a soft taper into the narrow wrist, without a straight sleeve or cuff.
  const armLen = FANCY_RAT_SPEC.forearmLengthM * scale;
  const wristRadius = FANCY_RAT_SPEC.wristRadiusM * scale;
  const armGeo = new THREE.SphereGeometry(1,8,6);
  armGeo.scale(wristRadius*1.06,wristRadius*.77,armLen*.68);
  armGeo.translate(0,-wristRadius*.18,armLen*.47);
  tracker.geometries.add(armGeo);
  const forearm = new THREE.Mesh(armGeo, coatMat);
  forearm.name = `${group.name}_forearm`;
  group.add(forearm);

  // The faintly pink wrist overlaps both fur and palm.
  const wristGeo = new THREE.SphereGeometry(FANCY_RAT_SPEC.wristRadiusM * scale * .91, 8, 6);
  tracker.geometries.add(wristGeo);
  const wrist = new THREE.Mesh(wristGeo, wristMat);
  wrist.name = `${group.name}_wrist`;
  wrist.position.set(0, 0, 0);
  wrist.scale.set(1.05, 0.88, 1.15);
  group.add(wrist);

  // Round paw pad and spread toes make the paw profile readable in silhouette.
  const palmPivot = new THREE.Group();
  palmPivot.name = `${group.name}_palm_pivot`;
  palmPivot.position.set(0, 0, -0.004 * scale);

  const palmGeo = new THREE.SphereGeometry(1,8,6);
  palmGeo.scale(FANCY_RAT_SPEC.palmWidthM*scale*.58,wristRadius*.51,
    FANCY_RAT_SPEC.palmLengthM*scale*.65);
  palmGeo.translate(0,0,-FANCY_RAT_SPEC.palmLengthM*scale*.44);
  tracker.geometries.add(palmGeo);
  const palm = new THREE.Mesh(palmGeo, skinMat);
  palm.name = `${group.name}_palm`;
  palmPivot.add(palm);

  // 4 slender delicate rodent digits fanning gently forward (non-human silhouette).
  const digitGeo = new THREE.CylinderGeometry(0.0025 * scale, 0.0038 * scale, 0.025 * scale, 6, 1);
  digitGeo.rotateX(-Math.PI / 2);
  digitGeo.translate(0, 0, -0.012 * scale);
  tracker.geometries.add(digitGeo);

  const clawGeo = new THREE.ConeGeometry(0.0026 * scale, 0.0085 * scale, 5);
  clawGeo.rotateX(-Math.PI / 2);
  clawGeo.translate(0, 0, -0.026 * scale);
  tracker.geometries.add(clawGeo);

  const clawMat = makeMat(tracker, 0xffeed5);
  const digitOffsets = [-0.0125, -0.0042, 0.0042, 0.0125];
  const digitLengths = [0.88, 1.05, 1.02, 0.84];
  const digitYaws = [.34, .12, -.10, -.37];
  for (let i = 0; i < FANCY_RAT_SPEC.digitCount; i++) {
    const dGroup = new THREE.Group();
    dGroup.name = `${group.name}_digit_${i}`;
    dGroup.position.set(digitOffsets[i] * scale, -0.002 * scale, -FANCY_RAT_SPEC.palmLengthM * scale * 0.82);
    dGroup.rotation.set(-0.18, digitYaws[i], 0);
    dGroup.scale.set(1, 1, digitLengths[i]);

    const finger = new THREE.Mesh(digitGeo, skinMat);
    const claw = new THREE.Mesh(clawGeo, clawMat);
    dGroup.add(finger, claw);
    palmPivot.add(dGroup);
  }

  group.add(palmPivot);
  setLayerRecursive(group, layer);
  return { group, forearm, wrist, palmPivot, palm };
}

/**
 * Creates a lightweight first-person viewmodel rig containing ONLY the left & right
 * co-sourced forearms, wrists, palms, and digits (zero head/ear clutter).
 */
export function createFirstPersonPawRig(options = {}) {
  if (options === null || typeof options !== 'object') {
    throw new TypeError('INVALID_OPTIONS');
  }
  const palette = getPalette(options.paletteId ?? DEFAULT_PALETTE_ID);
  const scale = validateScale(options.scale ?? 1.0);
  const tracker = { geometries: new Set(), materials: new Set() };

  const root = new THREE.Group();
  root.name = 'fancy_rat_fp_viewmodel';
  root.userData = {
    rigType: 'fp_viewmodel',
    paletteId: palette.id,
    scale,
    layer: VIEWMODEL_LAYER,
    isNonInteractiveAvatar: true,
  };

  const left = buildCoSourcedPawAssembly(-1, palette, tracker, scale, VIEWMODEL_LAYER);
  const right = buildCoSourcedPawAssembly(1, palette, tracker, scale, VIEWMODEL_LAYER);
  root.add(left.group, right.group);

  let disposed = false;

  function applyLocalPose(pose) {
    if (disposed || !pose) return;
    if (pose.leftPos) left.group.position.set(pose.leftPos[0], pose.leftPos[1], pose.leftPos[2]);
    if (pose.rightPos) right.group.position.set(pose.rightPos[0], pose.rightPos[1], pose.rightPos[2]);
    if (pose.leftRot) left.group.rotation.set(pose.leftRot[0], pose.leftRot[1], pose.leftRot[2]);
    if (pose.rightRot) right.group.rotation.set(pose.rightRot[0], pose.rightRot[1], pose.rightRot[2]);
    if (pose.leftPalmPitch !== undefined) left.palmPivot.rotation.x = pose.leftPalmPitch;
    if (pose.rightPalmPitch !== undefined) right.palmPivot.rotation.x = pose.rightPalmPitch;
    root.updateMatrixWorld(true);
  }

  function applyAnchors(anchors) {
    if (disposed || !anchors) return;
    left.group.position.set(...anchors.left.position);
    left.group.rotation.set(...anchors.left.rotation);
    right.group.position.set(...anchors.right.position);
    right.group.rotation.set(...anchors.right.rotation);
    root.updateMatrixWorld(true);
  }

  function collectWorldVertices(target = 'both') {
    root.updateMatrixWorld(true);
    const out = [];
    const tmp = new THREE.Vector3();
    const visit = (sub) => {
      sub.traverse(obj => {
        if (!obj.isMesh || !obj.geometry?.attributes?.position) return;
        const pos = obj.geometry.attributes.position;
        for (let i = 0; i < pos.count; i++) {
          tmp.fromBufferAttribute(pos, i).applyMatrix4(obj.matrixWorld);
          out.push([tmp.x, tmp.y, tmp.z]);
        }
      });
    };
    if (target === 'left' || target === 'both') visit(left.group);
    if (target === 'right' || target === 'both') visit(right.group);
    return out;
  }

  function stats() {
    let meshCount = 0;
    let vertexCount = 0;
    root.traverse(o => {
      if (o.isMesh && o.geometry?.attributes?.position) {
        meshCount++;
        vertexCount += o.geometry.attributes.position.count;
      }
    });
    return {
      rigType: 'fp_viewmodel',
      paletteId: palette.id,
      meshCount,
      vertexCount,
      geometryCount: tracker.geometries.size,
      materialCount: tracker.materials.size,
      layer: VIEWMODEL_LAYER,
      disposed,
    };
  }

  function dispose() {
    if (disposed) return false;
    disposed = true;
    for (const g of tracker.geometries) g.dispose();
    for (const m of tracker.materials) m.dispose();
    tracker.geometries.clear();
    tracker.materials.clear();
    if (root.parent) root.parent.remove(root);
    return true;
  }

  return { root, left, right, palette, applyLocalPose, applyAnchors, collectWorldVertices, stats, dispose };
}

/**
 * Creates the full third-person low-poly fancy rat body sharing the same coat
 * palette and co-sourced forelimb assemblies as the FP viewmodel.
 */
export function createThirdPersonRatRig(options = {}) {
  if (options === null || typeof options !== 'object') {
    throw new TypeError('INVALID_OPTIONS');
  }
  const palette = getPalette(options.paletteId ?? DEFAULT_PALETTE_ID);
  const scale = validateScale(options.scale ?? 1.0);
  const showWhiskers = options.showWhiskers ?? true;
  if (typeof showWhiskers !== 'boolean') {
    throw new TypeError('INVALID_SHOW_WHISKERS');
  }
  const tracker = { geometries: new Set(), materials: new Set() };

  const root = new THREE.Group();
  root.name = 'fancy_rat_tp_body';
  root.userData = {
    rigType: 'tp_full_body',
    paletteId: palette.id,
    scale,
    layer: TP_AVATAR_LAYER,
    isNonInteractiveAvatar: true,
  };

  const backMat = makeMat(tracker, palette.coatBack);
  const bellyMat = makeMat(tracker, palette.coatBelly);
  const hoodMat = makeMat(tracker, palette.hood);
  const earOuterMat = makeMat(tracker, palette.earOuter);
  const earInnerMat = makeMat(tracker, palette.earInner);
  const noseMat = makeMat(tracker, palette.nose);
  const eyeMat = makeMat(tracker, palette.eye);
  const tailMat = makeMat(tracker, palette.tail);
  const whiskerMat = makeMat(tracker, palette.whisker);

  const torsoPivot = new THREE.Group();
  torsoPivot.name = 'rat_torso_pivot';
  torsoPivot.position.set(0, 0.135 * scale, 0);

  // Main rounded low-poly torso.
  const torsoGeo = new THREE.SphereGeometry(0.115 * scale, 10, 8);
  torsoGeo.scale(0.95, 0.82, 1.55);
  tracker.geometries.add(torsoGeo);
  const torso = new THREE.Mesh(torsoGeo, backMat);
  torso.name = 'rat_torso';
  torsoPivot.add(torso);

  // Soft pale belly patch underneath (blended curve, no boxy stripe).
  const bellyGeo = new THREE.SphereGeometry(0.095 * scale, 9, 7);
  bellyGeo.scale(0.86, 0.62, 1.38);
  tracker.geometries.add(bellyGeo);
  const belly = new THREE.Mesh(bellyGeo, bellyMat);
  belly.name = 'rat_belly';
  belly.position.set(0, -0.032 * scale, 0.01 * scale);
  torsoPivot.add(belly);

  // Head + hood + pointed snout + round thin ears + whiskers.
  const headPivot = new THREE.Group();
  headPivot.name = 'rat_head_pivot';
  headPivot.position.set(0, 0.055 * scale, -0.155 * scale);

  const craniumGeo = new THREE.SphereGeometry(0.072 * scale, 9, 7);
  craniumGeo.scale(0.94, 0.86, 1.08);
  tracker.geometries.add(craniumGeo);
  const cranium = new THREE.Mesh(craniumGeo, hoodMat);
  cranium.name = 'rat_head';
  headPivot.add(cranium);

  const snoutGeo = new THREE.ConeGeometry(0.044 * scale, FANCY_RAT_SPEC.snoutLengthM * scale, 8);
  snoutGeo.rotateX(-Math.PI / 2);
  tracker.geometries.add(snoutGeo);
  const snout = new THREE.Mesh(snoutGeo, bellyMat);
  snout.name = 'rat_snout';
  snout.position.set(0, -0.008 * scale, -0.088 * scale);
  headPivot.add(snout);

  const noseGeo = new THREE.SphereGeometry(0.012 * scale, 6, 5);
  tracker.geometries.add(noseGeo);
  const nose = new THREE.Mesh(noseGeo, noseMat);
  nose.name = 'rat_nose';
  nose.position.set(0, -0.008 * scale, -0.135 * scale);
  headPivot.add(nose);

  // Eyes
  const eyeGeo = new THREE.SphereGeometry(0.012 * scale, 6, 5);
  tracker.geometries.add(eyeGeo);
  for (const s of [-1, 1]) {
    const eye = new THREE.Mesh(eyeGeo, eyeMat);
    eye.name = s < 0 ? 'rat_eye_left' : 'rat_eye_right';
    eye.position.set(s * 0.045 * scale, 0.018 * scale, -0.048 * scale);
    headPivot.add(eye);
  }

  // Round thin ears
  const earGeo = new THREE.CylinderGeometry(
    FANCY_RAT_SPEC.earRadiusM * scale,
    FANCY_RAT_SPEC.earRadiusM * scale * 0.92,
    FANCY_RAT_SPEC.earThicknessM * scale,
    10
  );
  earGeo.rotateX(Math.PI / 2);
  tracker.geometries.add(earGeo);
  const innerEarGeo = new THREE.CylinderGeometry(
    FANCY_RAT_SPEC.earRadiusM * scale * 0.72,
    FANCY_RAT_SPEC.earRadiusM * scale * 0.70,
    FANCY_RAT_SPEC.earThicknessM * scale * 1.15,
    8
  );
  innerEarGeo.rotateX(Math.PI / 2);
  tracker.geometries.add(innerEarGeo);

  for (const s of [-1, 1]) {
    const ear = new THREE.Group();
    ear.name = s < 0 ? 'rat_ear_left' : 'rat_ear_right';
    ear.position.set(s * 0.056 * scale, 0.058 * scale, 0.012 * scale);
    ear.rotation.set(-0.22, s * 0.25, -s * 0.18);
    ear.add(new THREE.Mesh(earGeo, earOuterMat));
    const inner = new THREE.Mesh(innerEarGeo, earInnerMat);
    inner.position.set(0, 0, -0.002 * scale);
    ear.add(inner);
    headPivot.add(ear);
  }

  // Optional whiskers
  if (showWhiskers) {
    const wGeo = new THREE.CylinderGeometry(0.0014 * scale, 0.0008 * scale, 0.075 * scale, 4);
    wGeo.rotateZ(Math.PI / 2);
    tracker.geometries.add(wGeo);
    for (const s of [-1, 1]) {
      for (let i = 0; i < 3; i++) {
        const w = new THREE.Mesh(wGeo, whiskerMat);
        w.name = `rat_whisker_${s < 0 ? 'l' : 'r'}_${i}`;
        w.position.set(s * 0.048 * scale, (-0.012 + (i - 1) * 0.007) * scale, -0.102 * scale);
        w.rotation.set(0, s * (-0.18 + (i - 1) * 0.12), s * (i - 1) * 0.14);
        headPivot.add(w);
      }
    }
  }

  torsoPivot.add(headPivot);

  // Co-sourced forelimbs mounted to chest shoulders
  const leftFore = buildCoSourcedPawAssembly(-1, palette, tracker, scale * 0.72, TP_AVATAR_LAYER);
  leftFore.group.position.set(-0.068 * scale, -0.045 * scale, -0.095 * scale);
  leftFore.group.rotation.set(0.38, 0.12, 0);
  const rightFore = buildCoSourcedPawAssembly(1, palette, tracker, scale * 0.72, TP_AVATAR_LAYER);
  rightFore.group.position.set(0.068 * scale, -0.045 * scale, -0.095 * scale);
  rightFore.group.rotation.set(0.38, -0.12, 0);
  torsoPivot.add(leftFore.group, rightFore.group);

  // Hind legs
  const hindGeo = new THREE.SphereGeometry(0.048 * scale, 7, 6);
  hindGeo.scale(0.75, 0.85, 1.15);
  tracker.geometries.add(hindGeo);
  const hindParts=[];
  for (const s of [-1, 1]) {
    const hind = new THREE.Mesh(hindGeo, backMat);
    hind.name = s < 0 ? 'rat_hind_left' : 'rat_hind_right';
    hind.position.set(s * 0.072 * scale, -0.062 * scale, 0.105 * scale);
    torsoPivot.add(hind);hindParts.push(hind);
  }

  // 7-segment tapered tail chain
  const tailSegments = [];
  let tailParent = torsoPivot;
  const segLen = (FANCY_RAT_SPEC.tailLengthM / FANCY_RAT_SPEC.tailSegments) * scale;
  for (let i = 0; i < FANCY_RAT_SPEC.tailSegments; i++) {
    const pivot = new THREE.Group();
    pivot.name = `rat_tail_seg_${i}`;
    pivot.position.set(0, i === 0 ? -0.015 * scale : 0, i === 0 ? 0.16 * scale : segLen);
    const r0 = (0.016 - i * 0.0017) * scale;
    const r1 = (0.014 - i * 0.0017) * scale;
    const sGeo = new THREE.CylinderGeometry(Math.max(0.003 * scale, r1), Math.max(0.004 * scale, r0), segLen, 6);
    sGeo.rotateX(Math.PI / 2);
    sGeo.translate(0, 0, segLen * 0.5);
    tracker.geometries.add(sGeo);
    pivot.add(new THREE.Mesh(sGeo, tailMat));
    tailParent.add(pivot);
    tailSegments.push(pivot);
    tailParent = pivot;
  }

  root.add(torsoPivot);
  setLayerRecursive(root, TP_AVATAR_LAYER);

  let disposed = false;

  function applyLocalPose(pose) {
    if (disposed || !pose) return;
    const s=seatWeight(pose.seated);
    torsoPivot.position.y=(RAT_SEAT_POSE.torsoBase+RAT_SEAT_POSE.torsoLift*s)*scale;
    torsoPivot.rotation.x=RAT_SEAT_POSE.torsoPitch*s;
    for(const hind of hindParts){hind.position.y=(-.062+RAT_SEAT_POSE.hindY*s)*scale;hind.position.z=(.105+RAT_SEAT_POSE.hindZ*s)*scale;hind.rotation.x=RAT_SEAT_POSE.hindPitch*s;}
    tailSegments[0].rotation.x=RAT_SEAT_POSE.tailCounterPitch*s;
    if (pose.breathScaleY !== undefined) torsoPivot.scale.y = pose.breathScaleY;
    if (pose.headPitch !== undefined||s) headPivot.rotation.x = (pose.headPitch??0)*(1-s)+RAT_SEAT_POSE.headCounterPitch*s;
    if (pose.leftForeRotX !== undefined||s) leftFore.group.rotation.x = .38+(pose.leftForeRotX??0)*(1-s)+RAT_SEAT_POSE.foreTuck*s;
    if (pose.rightForeRotX !== undefined||s) rightFore.group.rotation.x = .38+(pose.rightForeRotX??0)*(1-s)+RAT_SEAT_POSE.foreTuck*s;
    if (Array.isArray(pose.tailYaws)) {
      for (let i = 0; i < Math.min(tailSegments.length, pose.tailYaws.length); i++) {
        tailSegments[i].rotation.y = pose.tailYaws[i];
      }
    }
    root.updateMatrixWorld(true);
  }

  function stats() {
    let meshCount = 0;
    let vertexCount = 0;
    root.traverse(o => {
      if (o.isMesh && o.geometry?.attributes?.position) {
        meshCount++;
        vertexCount += o.geometry.attributes.position.count;
      }
    });
    return {
      rigType: 'tp_full_body',
      paletteId: palette.id,
      meshCount,
      vertexCount,
      tailSegments: tailSegments.length,
      geometryCount: tracker.geometries.size,
      materialCount: tracker.materials.size,
      layer: TP_AVATAR_LAYER,
      disposed,
    };
  }

  function dispose() {
    if (disposed) return false;
    disposed = true;
    for (const g of tracker.geometries) g.dispose();
    for (const m of tracker.materials) m.dispose();
    tracker.geometries.clear();
    tracker.materials.clear();
    if (root.parent) root.parent.remove(root);
    return true;
  }

  return {
    root,
    torsoPivot,
    headPivot,
    leftFore,
    rightFore,
    tailSegments,
    palette,
    applyLocalPose,
    stats,
    dispose,
  };
}
