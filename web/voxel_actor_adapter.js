import * as THREE from "three";
import { makeVoxelActor } from "./voxel_models/index.js";
import { placeDrawnFurnace } from "./furnace_flame_fx.js";
import { bindVoxelCleaveSurface } from "./voxel_cleave_surface.js";

// The vector engine uses legacy units, calibrated to a 1.8 m adult.
export const ARENA_UNITS_PER_METRE = 5.844 / 1.8;
const Y_AXIS = new THREE.Vector3(0, 1, 0);
const BODY_CHANNELS = {
  Hips: ["hips"], Torso: ["spine", "chest"], Head: ["neck"],
  UpperArm_L: ["leftShoulder"], Forearm_L: ["leftElbow"], Hand_L: ["leftHand"],
  UpperArm_R: ["rightShoulder"], Forearm_R: ["rightElbow"], Hand_R: ["rightHand"],
  Thigh_L: ["leftHip"], Shin_L: ["leftKnee"],
  Thigh_R: ["rightHip"], Shin_R: ["rightKnee"],
  Tail: ["beastTail"], Tail_01: ["beastTail"],
};

function keepOnlyEffects(rig) {
  const effects = new Set([
    rig.leftHandOrb, rig.rightHandOrb, rig.furnaceEmber, rig.smearArc,
    rig.voidStunGroup, rig.burnoutGroup,
  ]);
  rig.root.traverse((object) => {
    if (!object.isMesh && !object.isLine && !object.isPoints) return;
    for (let node = object; node; node = node.parent) if (effects.has(node)) return;
    object.visible = false;
  });
  // The old afterimage is a separate capsule/human-head mesh in the scene.
  // Don’t spawn that legacy silhouette for a replaced body.
  rig._spawnAfterimage = () => {};
}

export function createVoxelActorAdapter(preset, rig, scene) {
  const model = makeVoxelActor(preset);
  if (!model) return null;
  const skin = new Map();
  model.traverse((node) => { if (node.isBone) skin.set(node.name, node); });
  if (!skin.size) throw new Error(`Voxel actor has no skeleton: ${preset}`);
  const cutsByPart=new Map();
  const cleaveSkin={
    clear(){for(const overlay of cutsByPart.values())overlay?.clear();},
    paint(event,...args){
      const part=event.bodyPart;
      if(!skin.has(part))return false;
      if(!cutsByPart.has(part))cutsByPart.set(part,bindVoxelCleaveSurface(model,skin.get(part),part));
      return cutsByPart.get(part)?.paint(event,...args)??false;
    },
  };
  rig.rigBinding.resetCorePose();
  const mirror = (skin.get("UpperArm_L")?.position.x ?? -1) *
    rig.leftShoulder.position.x < 0;
  const channels = [];
  for (const [name, node] of skin) {
    const input = BODY_CHANNELS[name];
    if (!input) continue;
    const sources = input.map((key) => {
      if (!mirror) return rig[key];
      return rig[key.replace(/^(left|right)/, (side) => side === "left" ? "right" : "left")];
    }).filter(Boolean);
    if (!sources.length) continue;
    channels.push({
      node, sources, neutral: sources.map((source) => source.quaternion.clone().invert()),
      bind: node.quaternion.clone(),
    });
  }

  const root = new THREE.Group();
  root.name = `voxel-actor-${preset}`;
  root.add(model);
  scene.add(root);
  keepOnlyEffects(rig);

  const castLeft = model.getObjectByName(mirror ? "Socket_Cast_R" : "Socket_Cast_L");
  const castRight = model.getObjectByName(mirror ? "Socket_Cast_L" : "Socket_Cast_R");
  const orbMounts = [[castLeft, rig.leftHandOrb], [castRight, rig.rightHandOrb]]
    .filter(([socket, orb]) => socket && orb)
    .map(([socket, orb]) => {
      const parent = orb.parent;
      const mount = new THREE.Group();
      socket.add(mount);
      mount.add(orb);
      return { mount, socket, orb, parent };
    });
  const wheel = skin.get("AdaptationWheel");
  const wheelRest = wheel?.quaternion.clone();
  const turn = new THREE.Quaternion();
  const q = new THREE.Quaternion();
  const delta = new THREE.Quaternion();
  const palmA = new THREE.Vector3();
  const palmB = new THREE.Vector3();
  const socketScale = new THREE.Vector3();
  const freeTail = rig.beastTail ? null : skin.get("Tail");
  const tailRest = freeTail?.quaternion.clone();
  let age = 0;
  let wheelAngle = 0;
  return {
    root, model, skin, cleaveSkin,
    update(actor, actionInfo, dt, hideOwnFpsBody) {
      cleaveSkin?.clear();
      root.visible = !hideOwnFpsBody;
      root.position.x = rig.root.position.x;
      // WS pos[1] = actor.base_y, i.e. the authoritative foot/hover plane.
      // The legacy rig subtracts 3.4; never copy that offset to metre art.
      root.position.y = actor.pos[1];
      root.position.z = rig.root.position.z;
      root.rotation.y = rig.root.rotation.y;
      root.scale.setScalar(ARENA_UNITS_PER_METRE * (actor.scale ?? 1));
      for (const { node, sources, neutral, bind } of channels) {
        q.identity();
        for (let i = 0; i < sources.length; i += 1) {
          q.multiply(delta.copy(sources[i].quaternion).multiply(neutral[i]));
        }
        node.quaternion.multiplyQuaternions(q, bind);
      }
      age += dt;
      if (freeTail) {
        freeTail.quaternion.copy(tailRest)
          .multiply(turn.setFromAxisAngle(Y_AXIS, Math.sin(age * 3) * .10));
      }
      for (const { mount, socket } of orbMounts) {
        // Bone authoring coordinates are voxel-template units; keep spell
        // optics at their established world size even through Stature scale.
        socket.getWorldScale(socketScale);
        mount.scale.setScalar(rig.root.scale.x / Math.max(.0001, socketScale.x));
      }
      if (wheel) {
        wheelAngle = (wheelAngle + dt * 1.4) % (Math.PI * 2);
        // Parent can be tilted by the creature’s pose. Compensate in
        // world space so the authored horizontal wheel never tips onto Z.
        wheel.parent.getWorldQuaternion(q).invert();
        turn.setFromAxisAngle(Y_AXIS, wheelAngle + root.rotation.y);
        wheel.quaternion.copy(q).multiply(turn).multiply(wheelRest);
      }
      if (castLeft && castRight && rig.furnaceEmber?.visible) {
        const now = performance.now() * 0.001;
        const draw = THREE.MathUtils.smoothstep(actionInfo?.progress ?? 0, .16, .86);
        placeDrawnFurnace(rig.furnaceEmber,
          rig.root.worldToLocal(castRight.getWorldPosition(palmB)),
          rig.root.worldToLocal(castLeft.getWorldPosition(palmA)),
          now, draw, .10);
      }
    },
    dispose() {
      for (const { orb, parent } of orbMounts) parent.add(orb);
      scene.remove(root);
      const geometries = new Set(), materials = new Set(), skeletons = new Set();
      model.traverse((node) => {
        if (node.geometry) geometries.add(node.geometry);
        if (node.skeleton) skeletons.add(node.skeleton);
        for (const material of (Array.isArray(node.material) ? node.material : [node.material])) {
          if (material) materials.add(material);
        }
      });
      for (const geometry of geometries) geometry.dispose();
      for (const material of materials) material.dispose();
      for (const skeleton of skeletons) skeleton.dispose();
    },
  };
}
