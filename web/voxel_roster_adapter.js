import {createRunner, runnerPose} from "./voxel_models/rift_runner.js";
import { createPair } from "./previews/character-voxel/pair/index.mjs";
import { bindPairPerformance, sukunaPerformance } from "./arena/combat_performance.js";
import { bindAdultExterior } from "./arena/adult_exterior_motion.js";
import { bindSummonCombatMotion } from "./summon_combat_motion.js";
import * as THREE from "three";
import { createAdult } from "./previews/character-voxel/adults/adults.mjs";
import { createSummon } from "./previews/character-voxel/summons/summons.mjs";
import { createQuadruped } from "./previews/ten-shadows/quadrupeds.mjs";
import { createFlier } from "./previews/ten-shadows/fliers.mjs";
import { createCreature } from "./previews/ten-shadows/creatures.mjs";

const ROSTER_BUILDERS = {
  rift_runner: {make:createRunner,kind:"runner",fallbackHeight:5.84},
  yuta_okkotsu: { make: createPair, kind: "yuta", fallbackHeight: 5.55 },
  rika: { make: createPair, kind: "rika", fallbackHeight: 8.77 },
  ryomen_sukuna: { make: createAdult, kind: "sukuna", fallbackHeight: 5.95, castAction: "cast", attackAction: "cast" },
  mahoraga: { make: createSummon, kind: "mahoraga", fallbackHeight: 8.6, castAction: "attack", attackAction: "attack" },
  merged_beast_agito: { make: createSummon, kind: "merged_beast_agito", fallbackHeight: 8.1, castAction: "attack", attackAction: "attack" },
  agito: { make: createSummon, kind: "merged_beast_agito", fallbackHeight: 8.1, castAction: "attack", attackAction: "attack" },
  divine_dog_white: { make: createQuadruped, kind: "divine_dog_white", fallbackHeight: 2.2, castAction: "attack", attackAction: "attack" },
  divine_dog_black: { make: createQuadruped, kind: "divine_dog_black", fallbackHeight: 2.2, castAction: "attack", attackAction: "attack" },
  divine_dog: { make: createQuadruped, kind: "divine_dog_black", fallbackHeight: 2.2, castAction: "attack", attackAction: "attack" },
  round_deer: { make: createQuadruped, kind: "round_deer", fallbackHeight: 4.8, castAction: "attack", attackAction: "attack" },
  piercing_ox: { make: createQuadruped, kind: "piercing_ox", fallbackHeight: 3.4, castAction: "attack", attackAction: "attack" },
  nue: { make: createFlier, kind: "nue", fallbackHeight: 4.2, castAction: "attack", attackAction: "attack" },
  great_serpent: { make: createFlier, kind: "great_serpent", fallbackHeight: 5.5, castAction: "attack", attackAction: "attack" },
  toad: { make: createCreature, kind: "toad", fallbackHeight: 2.6, castAction: "attack", attackAction: "attack" },
  max_elephant: { make: createCreature, kind: "max_elephant", fallbackHeight: 6.4, castAction: "attack", attackAction: "attack" },
  rabbit_escape: { make: createCreature, kind: "rabbit_escape", fallbackHeight: 1.4, castAction: "run", attackAction: "run" },
};

function resolveAction(actor, spec) {
  const pose = String(actor?.pose || "idle").toLowerCase();
  if (pose.includes("chant") || pose.includes("cast") || pose.includes("domain") || pose.includes("fuga")) {
    return spec.castAction;
  }
  if (pose.includes("attack") || pose.includes("combo") || pose.includes("slash") || pose.includes("strike")) {
    return spec.attackAction;
  }
  if (pose === "run" || pose === "dash" || pose === "sprint" || pose === "climb") {
    return "run";
  }
  return "idle";
}

export function hasVoxelRosterModel(preset) {
  return Object.prototype.hasOwnProperty.call(ROSTER_BUILDERS, preset);
}

// Binds approved voxel character & Ten Shadows models onto an existing AnimeCombatRig
// while preserving the rig's combat VFX nodes (smearArc, stun/burnout, hand orbs).
export function bindVoxelRosterActor(preset, rig, scene) {
  const spec = ROSTER_BUILDERS[preset];
  if (!spec) return null;
  const built = spec.make(THREE, spec.kind);
  if (!built?.root) return null;

  const model = built.root;
  model.updateMatrixWorld(true);
  // The summon generator grounds the feet and records body height excluding
  // the floating halo; a whole-mesh AABB both shrinks the body and skins
  // tens of thousands of vertices on the first visible frame.
  const motion = spec.make === createSummon ? bindSummonCombatMotion(built, rig) : null;
  const adult = spec.make === createAdult || spec.kind === "yuta" || spec.kind === "runner" ? bindAdultExterior(rig,new Map(Object.entries(built.bones)),spec.kind==="sukuna" ? model : null) : null;
  const pair = spec.make === createPair ? bindPairPerformance(built) : null;
  const box = (motion || pair) ? null : new THREE.Box3().setFromObject(model);
  const baseHeight = pair ? model.userData.characterProfile.height : motion ? model.userData.height : Math.max(0.1, box.max.y - box.min.y);
  if (Number.isFinite(box?.min.y)) model.position.y -= box.min.y;

  const root = new THREE.Group();
  root.name = `voxel-roster-${preset}`;
  root.add(model);
  scene.add(root);

  const effects = new Set([
    rig.smearArc,
    rig.voidStunGroup,
    rig.burnoutGroup,
    rig.fusedHandOrb,
    rig.leftHandOrb,
    rig.rightHandOrb,
  ].filter(Boolean));
  rig.root.traverse((node) => {
    if (!node.isMesh && !node.isLine && !node.isPoints) return;
    for (let n = node; n; n = n.parent) {
      if (effects.has(n)) return;
    }
    node.visible = false;
  });
  rig._spawnAfterimage = () => {};
  rig.nativeVoxelHands = spec.kind === "sukuna";

  return {
    preset,
    kind: spec.kind,
    mirror: adult?.mirror,
    root,
    model,
    update(actor, hidden, timeS, dt = 1/60) {
      root.visible = !hidden;
      root.position.set(rig.root.position.x, actor.pos[1], rig.root.position.z);
      root.rotation.y = rig.root.rotation.y;
      const targetHeight = Number.isFinite(actor.body_height) && actor.body_height > 0
        ? actor.body_height
        : spec.fallbackHeight * (actor.scale ?? 1);
      root.scale.setScalar(targetHeight / baseHeight);
      if (adult) adult.update(actor);
      if (pair) pair(actor,timeS);
      else if (spec.kind==="runner") runnerPose(built.bones,actor);
      else if (adult) sukunaPerformance(built.bones,actor);
      else if (motion) motion(actor, timeS, Math.min(.1, Math.max(0,dt)));
      else if (typeof built.update === "function") {
        built.update(timeS, resolveAction(actor, spec));
      }
    },
    dispose() {
      root.removeFromParent();
      const geo = new Set();
      const mats = new Set();
      const skels = new Set();
      model.traverse((n) => {
        if (n.geometry) geo.add(n.geometry);
        if (Array.isArray(n.material)) n.material.forEach((m) => m && mats.add(m));
        else if (n.material) mats.add(n.material);
        if (n.skeleton) skels.add(n.skeleton);
      });
      for (const item of [...geo, ...mats, ...skels]) {
        if (typeof item.dispose === "function") item.dispose();
      }
    },
  };
}
