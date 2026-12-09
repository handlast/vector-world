import { Object3D, Vector3 } from "three";

export const RIG_SCHEMA = "anime-rig/1";

const core = [
  ["root", null],
  ["hips", "root"], ["spine", "hips"], ["chest", "spine"], ["neck", "chest"],
  ["leftShoulder", "chest"], ["leftElbow", "leftShoulder"], ["leftHand", "leftElbow"],
  ["rightShoulder", "chest"], ["rightElbow", "rightShoulder"], ["rightHand", "rightElbow"],
  ["leftHip", "hips"], ["leftKnee", "leftHip"], ["rightHip", "hips"], ["rightKnee", "rightHip"],
];
const neutral = {
  leftShoulder: [0, 0, .14], rightShoulder: [0, 0, -.14],
  leftElbow: [-.32, 0, 0], rightElbow: [-.32, 0, 0],
  leftHip: [0, 0, .04], rightHip: [0, 0, -.04],
  leftKnee: [.06, 0, 0], rightKnee: [.06, 0, 0],
};
// Local Euler display guardrails (radians); the root and pelvis may spin.
// These are animation safety limits, not inverse kinematics or hitboxes.
const guards = {
  spine: [[-1, 1], [-1.25, 1.25], [-.8, .8]],
  chest: [[-1, 1], [-1.25, 1.25], [-.8, .8]],
  neck: [[-.9, .9], [-1.1, 1.1], [-.65, .65]],
  leftElbow: [[-2.65, .28], [-.65, .65], [-.65, .65]],
  rightElbow: [[-2.65, .28], [-.65, .65], [-.65, .65]],
  leftKnee: [[-.22, 2.75], [-.45, .45], [-.45, .45]],
  rightKnee: [[-.22, 2.75], [-.45, .45], [-.45, .45]],
  beastTail: [[-.7, .7], [-1.2, 1.2], [-.6, .6]],
};
const sockets = [
  ["cast_left", "leftHand", [0, 0, 0]],
  ["cast_right", "rightHand", [0, 0, 0]],
  ["grip_left", "leftHand", [0, 0, 0]],
  ["grip_right", "rightHand", [0, 0, 0]],
  ["grip_forearm_right", "rightElbow", [0, 0, 0]],
  ["foot_left", "leftKnee", [0, -.86, .09]],
  ["foot_right", "rightKnee", [0, -.86, .09]],
  ["focus", "chest", [0, .3, 0]],
  ["nameplate", "neck", [0, .72, 0]],
];

export function bindArenaRig(rig) {
  // All core joints are mandatory; extensions use the same parent/offset rules.
  const schema = [...core];
  if (rig.wheel) schema.push(["wheel", "chest"]);
  if (rig.beastTail) schema.push(["beastTail", "hips"]);
  const bones = new Map();
  for (const [id, parent] of schema) {
    const node = rig[id];
    if (!node?.isObject3D || (parent && node.parent !== bones.get(parent)?.node)) {
      throw new Error(`Invalid ${RIG_SCHEMA} joint: ${id}`);
    }
    const restPosition = node.position.toArray();
    if (!restPosition.every(Number.isFinite)) throw new Error(`Non-finite joint: ${id}`);
    bones.set(id, { node, parent, restPosition, restEuler: neutral[id] || [0, 0, 0] });
  }
  const attachments = new Map();
  const defs = [...sockets];
  if (bones.has("wheel")) defs.push(["adaptation_wheel", "wheel", [0, 0, 0]]);
  if (bones.has("beastTail")) defs.push(["tail_base", "beastTail", [0, 0, 0]]);
  for (const [id, parent, offset] of defs) {
    const node = new Object3D();
    node.name = `socket:${id}`;
    node.position.fromArray(offset);
    bones.get(parent).node.add(node);
    attachments.set(id, { node, parent, offset });
  }
  const constrained = [...bones].filter(([id]) => guards[id]).map(([id, b]) => [b, guards[id]]);
  return {
    resetCorePose() {
      for (const [id, b] of bones) {
        if (id === "root" || id === "wheel" || id === "beastTail") continue;
        b.node.position.fromArray(b.restPosition);
        b.node.rotation.set(...b.restEuler);
      }
    },
    constrainPose() {
      for (const [b, ranges] of constrained) {
        const e = b.node.rotation;
        for (let i = 0; i < 3; i += 1) {
          const axis = "xyz"[i];
          const value = Number.isFinite(e[axis]) ? e[axis] : b.restEuler[i];
          e[axis] = Math.min(ranges[i][1], Math.max(ranges[i][0], value));
        }
      }
    },
    socket(id) { return attachments.get(id)?.node ?? null; },
    socketWorld(id, out = new Vector3()) {
      const node = attachments.get(id)?.node;
      return node ? node.getWorldPosition(out) : null;
    },
    describe() {
      return {
        schema: RIG_SCHEMA,
        space: "parent-local",
        root: "root",
        rotation_units: "radians",
        joints: [...bones].map(([id, b]) => ({
          id, parent: b.parent, offset: [...b.restPosition], euler: [...b.restEuler],
          ...(guards[id] ? { limits: guards[id].map((r) => [...r]) } : {}),
        })),
        sockets: [...attachments].map(([id, s]) => ({ id, joint: s.parent, offset: [...s.offset] })),
      };
    },
  };
}
