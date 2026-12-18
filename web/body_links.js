import * as T from "three";
import { MicroVoxelPool } from "./micro_voxel_pool.js";

// A skinned mesh is often a sibling of its bones. Keep the hierarchy intact and
// drive the broken joint in world space after the normal animation has run.
export function bodyJoint(rig, zone) {
  const model = rig.gojoVoxel?.model ?? rig.rosterVoxel?.model;
  if (model) {
    const side = zone === "arm_left" ? "_L" : "_R";
    const names = zone === "waist"
      ? ["Torso", "Chest", "Breast", "Body", "Spine_13"]
      : ["UpperArm", "Fore", "Shoulder", "Arm", "LegFront"].map(n => n + side);
    for (const name of names) {
      const joint = model.getObjectByName(name);
      if (joint) return joint;
    }
    return null;
  }
  if (rig.proto) {
    if (zone === "arm_right" && rig._detached) return null;
    const key = {waist:"core_prism", arm_left:"left_shield_arm", arm_right:"right_blade_arm"}[zone];
    return rig.proto.parts[key];
  }
  return {waist:rig.spine, arm_left:rig.leftShoulder, arm_right:rig.rightShoulder}[zone];
}

function capture(joint, actor, zone) {
  joint.updateWorldMatrix(true, true);
  const origin = new T.Vector3(), rotation = new T.Quaternion(), scale = new T.Vector3();
  joint.matrixWorld.decompose(origin, rotation, scale);
  const height = actor.body_height || (actor.scale || 1) * 5.85;
  const side = zone === "arm_right" ? -1 : 1;
  const direction = new T.Vector3(side, 0, .28).applyAxisAngle(new T.Vector3(0, 1, 0), actor.yaw || 0);
  const axis = new T.Vector3(direction.z, 0, -direction.x).normalize();
  joint.matrixAutoUpdate = false;
  return {joint, zone, age:0, origin, rotation, scale, height, direction, axis,
    floor:actor.pos[1] + height * (zone === "waist" ? .15 : .085)};
}

const position = new T.Vector3(), turn = new T.Quaternion(), matrix = new T.Matrix4();

function fall(piece, dt) {
  const {joint, origin, direction, rotation, scale, height, axis, floor} = piece;
  const age = piece.age = Math.min(1, piece.age + dt);
  const t = Math.min(1, age / .68);
  const travel = 1 - (1-t)**2;
  position.copy(origin).addScaledVector(direction, height * .44 * travel);
  position.y = Math.max(floor, origin.y + height * (.22 * age - 1.7 * age * age));
  turn.setFromAxisAngle(axis, travel * (piece.zone === "waist" ? 1.46 : -1.68)).multiply(rotation);
  matrix.compose(position, turn, scale);
  joint.parent.updateWorldMatrix(true, false);
  joint.matrix.copy(joint.parent.matrixWorld).invert().multiply(matrix);
  joint.matrixWorldNeedsUpdate = true;
  joint.updateMatrixWorld(true);
}

export function releaseBodyLinks(rig) {
  for (const {joint} of rig.fragments?.values() ?? []) {
    joint.matrixAutoUpdate = true;
    joint.updateMatrix();
  }
  rig.fragments?.clear();
}

export function updateBodyLinks(rig, actor, dt, shards) {
  const zones = actor.body_breaks || [];
  if (actor.id !== rig.linkOwner || !zones.length) {
    if (rig.fragments?.size) releaseBodyLinks(rig);
    rig.linkOwner = actor.id;
  }
  if (!zones.length) return;
  rig.fragments ??= new Map();
  for (const [zone, piece] of rig.fragments) {
    if (!zones.includes(zone)) {
      piece.joint.matrixAutoUpdate = true;
      piece.joint.updateMatrix();
      rig.fragments.delete(zone);
    }
  }
  // Parent first so a previously released arm cannot follow a new torso cut.
  for (const zone of ["waist", "arm_left", "arm_right"]) {
    if (!zones.includes(zone)) continue;
    let piece = rig.fragments.get(zone);
    if (!piece) {
      const joint = bodyJoint(rig, zone);
      if (!joint) continue;
      piece = capture(joint, actor, zone);
      rig.fragments.set(zone, piece);
      shards?.burst(piece.origin, zone);
    }
    fall(piece, Math.min(.1, Math.max(0, dt)));
  }
  if (zones.includes("arm_left") && rig.leftHandOrb) rig.leftHandOrb.visible = false;
  if (zones.includes("arm_right") && rig.rightHandOrb) rig.rightHandOrb.visible = false;
  if (zones.some(z => z !== "waist") && rig.fusedHandOrb) rig.fusedHandOrb.visible = false;
}

export function syncLinkedHands(hands, actor) {
  const zones = actor.body_breaks ?? [];
  hands.left.arm.visible = !zones.includes("arm_left");
  hands.right.arm.visible = !zones.includes("arm_right");
  const blade = hands.handSets?.get(hands.preset)?.blade;
  if (blade) {
    const grip = hands.right.arm.visible ? hands.right.arm : hands.left.arm;
    if (blade.parent !== grip) grip.add(blade);
  }
  if (!hands.left.arm.visible || !hands.right.arm.visible) {
    hands.fugaBow.visible = false;
    hands.sealRing.visible = false;
  }
}

export function bodyShards(scene) {
  let pool;
  return {
    burst(p, zone) {
      pool ??= new MicroVoxelPool(384);
      pool.emitTieredBurst(p.x,p.y,p.z,0x474359,{minTier:0,maxTier:2,count:zone==="waist"?18:10});
      pool.emitTieredBurst(p.x,p.y,p.z,0x99d9ff,{minTier:0,maxTier:1,count:6});
      if (pool.mesh && !pool.mesh.parent) scene.add(pool.mesh);
    },
    update(dt) { pool?.update(dt); },
    clear() { pool?.clear(); },
  };
}
