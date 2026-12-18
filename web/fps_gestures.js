import { basicAttackGesture } from "./basic_attack_motion.js";

// A spectator's hands are a read-only projection of cast telemetry, not a
// second action timer or a simulated key press.
const SIGN_TABLE = {
  rift_runner: new Map(),
  yuta_okkotsu: new Map(),
  gojo_satoru: new Map(Object.entries({
    lapse_blue: "sign_blue",
    reversal_red: "sign_red",
    hollow_purple: "sign_purple",
    unlimited_purple: "sign_unlimited_purple",
    unlimited_void: "sign_void_seal",
    cast_blue: "sign_blue",
    cast_red: "sign_red",
    cast_purple: "sign_purple",
    cast_void_seal: "sign_void_seal",
  })),
  ryomen_sukuna: new Map(Object.entries({
    malevolent_shrine: "sign_shrine_seal",
    summon_mahoraga: "sign_shrine_seal",
    summon_agito: "sign_shrine_seal",
    fuga_flame: "sign_fuga",
    world_cutting_slash: "sign_world_slash",
    dismantle: "sign_dismantle",
    cleave: "sign_cleave",
    cast_shrine_seal: "sign_shrine_seal",
    cast_fuga_bow: "sign_fuga",
    cast_world_slash: "sign_world_slash",
  })),
};

const fraction = (value) => Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0;
const DOMAIN_FLASH = 0.55;
export const isFpsDuelist = (actor) => Object.hasOwn(SIGN_TABLE, actor?.preset);
export const isWatchableDuelist = (actor) => isFpsDuelist(actor) && actor.player_controlled !== true;

export function preferredDuelist(actors, previousId, filter = isFpsDuelist) {
  return actors.find((actor) => filter(actor) && actor.id === previousId)
    ?? actors.find((actor) => filter(actor) && actor.preset === "gojo_satoru")
    ?? actors.find(filter)
    ?? null;
}

function directorGesture(actor, director) {
  if (actor.preset==="rift_runner" && actor.combat_motion?.skill==="ribbon_7000") {
    return {name:"sign_dismantle", stage:actor.combat_motion.stage, progress:actor.combat_motion.p};
  }
  if (actor.preset==="yuta_okkotsu" && actor.combat_motion) {
    const {skill,stage,p}=actor.combat_motion;
    return { name: "pair:"+skill, stage, progress:p };
  }
  const signs = SIGN_TABLE[actor.preset];
  const chant = director?.chant;
  const ownsChant = chant?.caster_id === actor.id;
  const chantSign = ownsChant ? signs.get(chant.skill) ?? signs.get(chant.cast_action) : null;
  if (chantSign && !chant.released) {
    return { name: chantSign, progress: fraction(chant.progress), stage: "windup" };
  }
  const view = director?.actor_actions?.[actor.id];
  if (typeof view?.action !== "string") return null;
  if (actor.pose !== "stun") {
    const basic = basicAttackGesture(view);
    if (basic) return basic;
  }
  const release = view.action.endsWith("_release");
  const action = view.action.replace(/_release$/, "");
  const name = release && chantSign && (chant.cast_action == null || chant.cast_action === action)
    ? chantSign : signs.get(action);
  if (!name) return null;
  const p = fraction(view.progress);
  return { name, progress: release ? 0.78 + 0.22 * p : p, stage: release ? "release" : "windup" };
}

function cleaveGesture(actor) {
  if (actor.preset !== "ryomen_sukuna" || actor.pose === "stun" || actor.pose === "hit") return null;
  for (const [stage, cast] of [["windup", actor.skill_windup], ["release", actor.skill_release]]) {
    if (cast?.id != null && cast.skill === "cleave" && Number.isFinite(cast.remaining)
        && Number.isFinite(cast.duration) && cast.remaining > 0 && cast.duration > 0) {
      return { name: "sign_cleave", stage, progress: fraction(1 - cast.remaining / cast.duration) };
    }
  }
  return null;
}

// Controlled attacks come from their own authoritative snapshots. A local key
// press is not proof of a start, release or contact.
export function playerFpsGesture(snapshot, actorId) {
  const actor = snapshot?.actors?.find((candidate) => candidate.id === actorId);
  if (!isFpsDuelist(actor) || actor.player_controlled !== true) return null;
  return cleaveGesture(actor) ?? directorGesture(actor, snapshot.director);
}

export class FpsWatchGestures {
  constructor() {
    this.windups = new Map();
    this.gestures = new Map();
    this.reset();
  }
  reset() {
    this.windups.clear();
    this.gestures.clear();
    this.scene = null;
    this.tick = 0;
  }
  sync({ tick, scene_id: scene, actors = [], director, domains = [] }) {
    if (this.scene !== scene || tick < this.tick) this.windups.clear();
    this.scene = scene;
    this.tick = tick;
    this.gestures.clear();
    const active = new Set();
    for (const actor of actors) {
      if (!isWatchableDuelist(actor)) continue;
      const cleave = cleaveGesture(actor);
      if (cleave) {
        this.gestures.set(actor.id, cleave);
        continue;
      }
      const signs = SIGN_TABLE[actor.preset];
      const windup = actor.skill_windup;
      const sign = windup?.skill === "cleave" && ["hit", "stun"].includes(actor.pose) ? null : signs.get(windup?.skill);
      if (sign && windup.id != null && Number.isFinite(windup.remaining) && windup.remaining > 0) {
        let duration = this.windups.get(actor.id);
        if (duration?.id !== windup.id) {
          duration = { id: windup.id, initial: windup.remaining };
          this.windups.set(actor.id, duration);
        }
        active.add(actor.id);
        this.gestures.set(actor.id, {
          name: sign, progress: fraction(1 - windup.remaining / duration.initial), stage: "windup",
        });
        continue;
      }
      const gesture = directorGesture(actor, director);
      if (gesture) {
        this.gestures.set(actor.id, gesture);
        continue;
      }
      const opened = domains.find((domain) =>
        domain.owner === actor.id && Number.isFinite(domain.age) && domain.age >= 0
        && domain.age < DOMAIN_FLASH && signs.has(domain.id));
      if (opened) {
        this.gestures.set(actor.id, { name: signs.get(opened.id), progress: opened.age / DOMAIN_FLASH, stage: "open" });
      }
    }
    for (const actorId of this.windups.keys()) {
      if (!active.has(actorId)) this.windups.delete(actorId);
    }
  }
  forActor(actorId) {
    return this.gestures.get(actorId) ?? null;
  }
  choose(actors, previousId, autoFollow) {
    const previouslyWatched = preferredDuelist(actors, previousId, isWatchableDuelist);
    if (!autoFollow || this.forActor(previouslyWatched?.id)) return previouslyWatched;
    return actors.find((actor) => isWatchableDuelist(actor) && this.gestures.has(actor.id)) ?? previouslyWatched;
  }
}
