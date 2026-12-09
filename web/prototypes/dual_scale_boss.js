import * as THREE from "three";

/**
 * Standalone Three.js prototype for the original mechanical Boss "Dual-Scale Pivot" (双尺枢机).
 *
 * Pure geometry + pivot hierarchy + zero-pop detachment only.
 * Intentionally excludes damage, collision, falling physics, and particles.
 */

export const DUAL_SCALE_SPEC = Object.freeze({
  id: "dual_scale_pivot",
  name: "双尺枢机",
  // Compatibility metadata retained from the prototype; mesh bounds can differ.
  parts: Object.freeze({
    boss_root: Object.freeze({
      id: "boss_root",
      parent: null,
      pivot: Object.freeze([0.0, 0.0, 0.0]),
      dimensions: Object.freeze([6.4, 4.4, 2.2]),
    }),
    base_ring: Object.freeze({
      id: "base_ring",
      parent: "boss_root",
      pivot: Object.freeze([0.0, 0.36, 0.0]),
      dimensions: Object.freeze([2.72, 0.28, 2.72]),
    }),
    core_prism: Object.freeze({
      id: "core_prism",
      parent: "boss_root",
      pivot: Object.freeze([0.0, 2.15, 0.0]),
      dimensions: Object.freeze([1.56, 2.5, 1.24]),
    }),
    left_shield_arm: Object.freeze({
      id: "left_shield_arm",
      parent: "core_prism",
      pivot: Object.freeze([-1.28, 0.05, 0.26]),
      dimensions: Object.freeze([0.62, 2.24, 1.6]),
    }),
    right_shoulder_pivot: Object.freeze({
      id: "right_shoulder_pivot",
      parent: "core_prism",
      pivot: Object.freeze([1.14, 0.34, 0.0]),
      dimensions: Object.freeze([0.64, 0.64, 0.64]),
    }),
    right_blade_arm: Object.freeze({
      id: "right_blade_arm",
      parent: "right_shoulder_pivot",
      pivot: Object.freeze([0.34, 0.0, 0.0]),
      dimensions: Object.freeze([3.85, 0.44, 0.26]),
    }),
  }),
  windupPose: Object.freeze({
    coreYaw: 0.24,
    coreRoll: 0.04,
    shoulderRotation: Object.freeze([-0.14, 0.62, 0.28]),
    leftShieldYaw: -0.22,
  }),
});

function createMaterials() {
  const darkSteel = new THREE.MeshStandardMaterial({
    color: 0x263242,
    metalness: 0.42,
    roughness: 0.42,
  });
  const forgedPlate = new THREE.MeshStandardMaterial({
    color: 0x4d6075,
    metalness: 0.38,
    roughness: 0.36,
  });
  const shieldFace = new THREE.MeshStandardMaterial({
    color: 0x354659,
    metalness: 0.4,
    roughness: 0.38,
  });
  const shieldTrim = new THREE.MeshStandardMaterial({
    color: 0x8397ae,
    metalness: 0.48,
    roughness: 0.3,
  });
  const bladeEdge = new THREE.MeshStandardMaterial({
    color: 0xc7d9e9,
    metalness: 0.52,
    roughness: 0.22,
  });
  const socketDark = new THREE.MeshStandardMaterial({
    color: 0x151c27,
    metalness: 0.3,
    roughness: 0.72,
  });
  const coreSlit = new THREE.MeshStandardMaterial({
    color: 0x80dce6,
    emissive: 0x3ad8f5,
    emissiveIntensity: 0.65,
    metalness: 0.15,
    roughness: 0.25,
  });
  const pivotRing = new THREE.MeshStandardMaterial({
    color: 0xffb347,
    emissive: 0xff8c1a,
    emissiveIntensity: 0.95,
    metalness: 0.25,
    roughness: 0.25,
  });
  const bladeConduit = new THREE.MeshStandardMaterial({
    color: 0xffbe5c,
    emissive: 0xff8c1a,
    emissiveIntensity: 0.65,
    metalness: 0.25,
    roughness: 0.3,
  });

  return {
    darkSteel,
    forgedPlate,
    shieldFace,
    shieldTrim,
    bladeEdge,
    socketDark,
    coreSlit,
    pivotRing,
    bladeConduit,
  };
}

function addBox(parent, size, pos, mat, name, rot = null) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(size[0], size[1], size[2]), mat);
  mesh.name = name;
  mesh.position.set(pos[0], pos[1], pos[2]);
  if (rot) mesh.rotation.set(rot[0], rot[1], rot[2]);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  parent.add(mesh);
  return mesh;
}

// Solid front-facing plate from an XY outline; keep all joints on their
// existing groups. Z is thickness only, not a second authored pivot.
function addPlate(parent, profile, thickness, pos, mat, name, bevel = 0.03, yaw = 0) {
  const shape = new THREE.Shape();
  profile.forEach(([x, y], index) => {
    if (index === 0) shape.moveTo(x, y);
    else shape.lineTo(x, y);
  });
  shape.closePath();
  const geometry = new THREE.ExtrudeGeometry(shape, {
    depth: thickness, bevelEnabled: bevel > 0, bevelSegments: 1,
    bevelSize: bevel, bevelThickness: bevel,
  });
  geometry.translate(0, 0, -thickness / 2);
  const plate = new THREE.Mesh(geometry, mat);
  plate.name = name;
  plate.position.set(...pos);
  plate.rotation.y = yaw;
  plate.castShadow = true;
  plate.receiveShadow = true;
  parent.add(plate);
  return plate;
}

function snapshotWorldTransform(obj) {
  obj.updateWorldMatrix(true, false);
  const pos = new THREE.Vector3();
  const quat = new THREE.Quaternion();
  const scale = new THREE.Vector3();
  obj.matrixWorld.decompose(pos, quat, scale);
  return {
    uuid: obj.uuid,
    parentName: obj.parent ? obj.parent.name || obj.parent.type : null,
    position: [pos.x, pos.y, pos.z],
    quaternion: [quat.x, quat.y, quat.z, quat.w],
    scale: [scale.x, scale.y, scale.z],
  };
}

function vec3Delta(a, b) {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

function quatDelta(a, b) {
  const dot = Math.min(
    1,
    Math.abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]),
  );
  return 2 * Math.acos(dot);
}

/**
 * Builds the standalone Dual-Scale Pivot prototype rig.
 */
export function createDualScaleBossPrototype() {
  const mats = createMaterials();
  const P = DUAL_SCALE_SPEC.parts;

  const root = new THREE.Group();
  root.name = P.boss_root.id;
  root.userData.partId = P.boss_root.id;

  // 1. Base counterweight ring (anchors silhouette above floor)
  const baseRing = new THREE.Group();
  baseRing.name = P.base_ring.id;
  baseRing.userData.partId = P.base_ring.id;
  baseRing.position.set(...P.base_ring.pivot);
  root.add(baseRing);

  const ringMesh = new THREE.Mesh(
    new THREE.TorusGeometry(1.34, 0.19, 10, 32),
    mats.darkSteel,
  );
  ringMesh.rotation.x = Math.PI / 2;
  ringMesh.name = "base_ring_torus";
  ringMesh.castShadow = true;
  ringMesh.receiveShadow = true;
  baseRing.add(ringMesh);

  for (let i = 0; i < 3; i += 1) {
    const angle = (i * Math.PI * 2) / 3 + Math.PI / 6;
    const block = addBox(
      baseRing,
      [0.54, 0.43, 0.71],
      [Math.cos(angle) * 1.28, -0.10, Math.sin(angle) * 1.28],
      mats.forgedPlate,
      `base_counterweight_${i}`,
    );
    block.rotation.y = -angle;
  }

  // Recessed base collar leaves three heavy shoes on the ground instead of
  // making the torso look set on a thin display stand.
  const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.67, 0.88, 0.33, 8), mats.darkSteel);
  hub.name = "base_load_collar";
  hub.position.y = 0.02;
  hub.castShadow = true;
  baseRing.add(hub);

  // Central load-bearing column connecting base and tapered torso
  const spineCol = new THREE.Mesh(
    new THREE.CylinderGeometry(0.43, 0.64, 1.10, 8),
    mats.socketDark,
  );
  spineCol.name = "core_pedestal";
  spineCol.position.set(0, 0.72, 0);
  spineCol.castShadow = true;
  root.add(spineCol);

  // 2. Dark steel core prism (torso + faceted crown + front visor slit)
  const corePrism = new THREE.Group();
  corePrism.name = P.core_prism.id;
  corePrism.userData.partId = P.core_prism.id;
  corePrism.position.set(...P.core_prism.pivot);
  root.add(corePrism);

  // Wide armored shoulders over a narrow waist; the right edge pulls
  // inward by the joint so the amber break point never sits behind a plate.
  addPlate(corePrism, [
    [-1.28, 0.70], [-0.88, 1.02], [0.69, 1.02], [1.10, 0.74], [0.92, 0.23],
    [0.60, -0.65], [0.33, -1.07], [-0.42, -1.07], [-0.83, -0.66], [-1.18, -0.10],
  ], 1.00, [0, 0, 0], mats.darkSteel, "core_torso_body", 0.065);
  addPlate(corePrism, [
    [-1.07, 0.54], [-0.66, 0.77], [0.60, 0.76], [0.89, 0.52],
    [0.55, -0.49], [0.19, -0.78], [-0.23, -0.78], [-0.71, -0.42],
  ], 0.16, [0, 0, 0.54], mats.forgedPlate, "core_breastplate");
  addPlate(corePrism, [
    [-0.60, 0.91], [-0.40, 1.35], [0.36, 1.35], [0.53, 1.14], [0.62, 0.89],
    [0.23, 0.76], [-0.23, 0.76],
  ], 1.02, [0, 0, 0.11], mats.darkSteel, "core_crown_prism", 0.07);
  addPlate(corePrism, [
    [-1.56, 0.49], [-1.44, 0.86], [-0.97, 1.12], [-0.49, 0.93], [-0.63, 0.60],
  ], 0.80, [0, 0, -0.03], mats.forgedPlate, "core_left_pauldron", 0.06);

  // Keep the cyan mark inside a shadowed channel; the brow reads as armor
  // from below and hides less of the mark than a flat bright face would.
  addPlate(corePrism, [
    [-0.27, 0.91], [0.28, 0.91], [0.18, 0.62], [0.12, 0.05],
    [0, -0.17], [-0.12, 0.05], [-0.18, 0.62],
  ], 0.09, [0, 0, 0.665], mats.socketDark, "core_visor_recess", 0.02);
  addBox(corePrism, [0.10, 0.60, 0.04], [0, 0.35, 0.722], mats.coreSlit, "core_front_slit");
  addPlate(corePrism, [
    [-0.54, 0.94], [0.54, 0.94], [0.43, 0.83], [0, 0.74], [-0.43, 0.83],
  ], 0.15, [0, 0, 0.69], mats.forgedPlate, "core_brow_bar", 0.035);

  // Embedded dark left shoulder socket (visually non-breakable)
  addBox(corePrism, [0.42, 0.64, 0.66], [-0.94, 0.12, 0.14], mats.socketDark, "left_shoulder_socket");

  // 3. Left short heavy shield arm (asymmetric compact defensive slab)
  const leftShieldArm = new THREE.Group();
  leftShieldArm.name = P.left_shield_arm.id;
  leftShieldArm.userData.partId = P.left_shield_arm.id;
  leftShieldArm.position.set(...P.left_shield_arm.pivot);
  corePrism.add(leftShieldArm);

  // Broad shield reads from the front as well as the flank; its wide top
  // and low pointed keel carry more visual weight than a stack of thin ribs.
  const shieldProfile = [
    [-0.66, 0.74], [-0.40, 1.13], [0.44, 1.06], [0.67, 0.74],
    [0.42, -0.80], [-0.10, -1.28], [-0.57, -0.94],
  ];
  addPlate(leftShieldArm, shieldProfile, 0.41, [-0.25, -0.07, 0.19],
    mats.darkSteel, "left_shield_slab", 0.055, -0.26);
  addPlate(leftShieldArm, shieldProfile.map(([x, y]) => [x * 0.87, y * 0.87]),
    0.13, [-0.30, -0.07, 0.42], mats.shieldFace, "left_shield_outer_plate", 0.035, -0.26);
  addBox(leftShieldArm, [0.13, 1.73, 0.12], [-0.43, -0.08, 0.52],
    mats.forgedPlate, "left_shield_load_ridge", [0.03, -0.26, -0.07]);

  // 4. Right shoulder pivot (independent node — exposed cylindrical joint + glowing ring)
  const rightShoulderPivot = new THREE.Group();
  rightShoulderPivot.name = P.right_shoulder_pivot.id;
  rightShoulderPivot.userData.partId = P.right_shoulder_pivot.id;
  rightShoulderPivot.position.set(...P.right_shoulder_pivot.pivot);
  corePrism.add(rightShoulderPivot);

  const shoulderAxle = new THREE.Mesh(
    new THREE.CylinderGeometry(0.19, 0.19, 0.56, 16),
    mats.shieldTrim,
  );
  shoulderAxle.name = "right_shoulder_axle";
  shoulderAxle.rotation.z = Math.PI / 2;
  shoulderAxle.position.set(-0.08, 0, 0);
  shoulderAxle.castShadow = true;
  rightShoulderPivot.add(shoulderAxle);

  const socketCap = new THREE.Mesh(
    new THREE.CylinderGeometry(0.24, 0.24, 0.1, 16),
    mats.socketDark,
  );
  socketCap.name = "right_shoulder_socket_face";
  socketCap.rotation.z = Math.PI / 2;
  socketCap.position.set(0.14, 0, 0);
  rightShoulderPivot.add(socketCap);

  // Exposed amber warning ring around the breakable seam (zero particles)
  const pivotRingMesh = new THREE.Mesh(
    new THREE.TorusGeometry(0.31, 0.055, 12, 28),
    mats.pivotRing,
  );
  pivotRingMesh.name = "right_shoulder_warning_ring";
  pivotRingMesh.rotation.y = Math.PI / 2;
  pivotRingMesh.position.set(0.16, 0, 0);
  rightShoulderPivot.add(pivotRingMesh);

  // 5. Right long caliper/scale-blade arm (independent detachable node)
  const rightBladeArm = new THREE.Group();
  rightBladeArm.name = P.right_blade_arm.id;
  rightBladeArm.userData.partId = P.right_blade_arm.id;
  rightBladeArm.position.set(...P.right_blade_arm.pivot);
  rightShoulderPivot.add(rightBladeArm);

  // Compact coupling at the original mount, then a solid, tapered blade.
  // All plates/ticks stay children of the same detachable rightBladeArm.
  addBox(rightBladeArm, [0.50, 0.48, 0.36], [0.23, 0.0, 0.0], mats.forgedPlate, "right_blade_coupler");
  addPlate(rightBladeArm, [
    [0.41, 0.23], [0.87, 0.37], [2.64, 0.36], [3.16, 0.24], [3.85, 0.02],
    [3.17, -0.37], [2.62, -0.50], [0.97, -0.34], [0.43, -0.23],
  ], 0.30, [0, 0, 0], mats.darkSteel, "right_blade_spine", 0.035);
  // Bright sharpened bevel ends at one tip, not a straight glowing bar.
  addPlate(rightBladeArm, [
    [0.68, -0.21], [2.60, -0.30], [3.16, -0.22], [3.85, 0.02],
    [3.17, -0.37], [2.62, -0.50], [0.97, -0.34],
  ], 0.11, [0, 0, 0.142], mats.bladeEdge, "right_blade_edge", 0.012);
  addBox(rightBladeArm, [1.08, 0.045, 0.05], [1.64, 0.08, 0.174],
    mats.bladeConduit, "right_blade_conduit");

  // Keep the ruler cue as inset graduations on the upper face, well below
  // the silhouette so they don't look like serrated antennae.
  for (let i = 0; i < 6; i += 1) {
    addBox(rightBladeArm, [0.042, i % 2 === 0 ? 0.093 : 0.055, 0.025],
      [0.94 + i * 0.30, 0.26, 0.166], mats.shieldTrim, `right_blade_tick_${i}`);
  }

  let windupProgress = 0;
  let detached = false;
  let lastDetachReport = null;

  function setWindup(progress) {
    const t = Math.max(0, Math.min(1, Number(progress) || 0));
    windupProgress = t;
    const pose = DUAL_SCALE_SPEC.windupPose;

    corePrism.rotation.set(0, pose.coreYaw * t, pose.coreRoll * t);
    leftShieldArm.rotation.set(0, pose.leftShieldYaw * t, 0);
    rightShoulderPivot.rotation.set(
      pose.shoulderRotation[0] * t,
      pose.shoulderRotation[1] * t,
      pose.shoulderRotation[2] * t,
    );

    if (!detached) {
      mats.pivotRing.emissiveIntensity = 0.95 + 0.9 * t;
      mats.bladeConduit.emissiveIntensity = 0.65 + 0.85 * t;
    }
    root.updateWorldMatrix(true, true);
    return windupProgress;
  }

  /**
   * Detaches the exact same `right_blade_arm` Object3D from `right_shoulder_pivot`
   * onto `targetParent` (typically the Three.js Scene) while preserving its exact
   * world position, rotation, and scale on the detachment frame.
   */
  function detachRightArm(targetParent) {
    if (!targetParent) {
      throw new Error("detachRightArm requires a targetParent (e.g. THREE.Scene)");
    }
    if (detached) {
      return lastDetachReport;
    }

    root.updateWorldMatrix(true, true);
    targetParent.updateWorldMatrix(true, true);

    const before = snapshotWorldTransform(rightBladeArm);
    targetParent.attach(rightBladeArm);
    rightBladeArm.updateWorldMatrix(true, true);
    const after = snapshotWorldTransform(rightBladeArm);

    detached = true;
    mats.pivotRing.emissiveIntensity = 0.08;
    mats.pivotRing.color.setHex(0x524234);
    mats.bladeConduit.emissiveIntensity = 0.16;

    lastDetachReport = {
      partId: P.right_blade_arm.id,
      sameObject: before.uuid === after.uuid,
      previousParent: before.parentName,
      currentParent: after.parentName,
      before,
      after,
      posDelta: vec3Delta(before.position, after.position),
      quatDelta: quatDelta(before.quaternion, after.quaternion),
      scaleDelta: vec3Delta(before.scale, after.scale),
    };
    return lastDetachReport;
  }

  function reset() {
    if (detached) {
      rightShoulderPivot.add(rightBladeArm);
      rightBladeArm.position.set(...P.right_blade_arm.pivot);
      rightBladeArm.rotation.set(0, 0, 0);
      rightBladeArm.scale.set(1, 1, 1);
      detached = false;
    }
    mats.pivotRing.color.setHex(0xffb347);
    mats.pivotRing.emissiveIntensity = 0.95;
    mats.bladeConduit.emissiveIntensity = 0.65;
    lastDetachReport = null;
    setWindup(0);
  }

  function getState() {
    return {
      id: DUAL_SCALE_SPEC.id,
      windupProgress,
      detached,
      rightArmWorld: snapshotWorldTransform(rightBladeArm),
      shoulderWorld: snapshotWorldTransform(rightShoulderPivot),
      lastDetachReport,
    };
  }

  root.updateWorldMatrix(true, true);

  return {
    spec: DUAL_SCALE_SPEC,
    root,
    parts: {
      boss_root: root,
      base_ring: baseRing,
      core_prism: corePrism,
      left_shield_arm: leftShieldArm,
      right_shoulder_pivot: rightShoulderPivot,
      right_blade_arm: rightBladeArm,
    },
    setWindup,
    detachRightArm,
    reset,
    getState,
  };
}