// A spectator's hands are a read-only projection of cast telemetry, not a
// second action timer or a simulated key press.
const SIGN_TABLE = {
  gojo_satoru: new Map(Object.entries({
    lapse_blue: "sign_blue",
    reversal_red: "sign_red",
    hollow_purple: "sign_purple",
    unlimited_purple: "sign_unlimited_purple",
    unlimited_void: "sign_void_seal",
    black_flash: "sign_black_flash",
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
    black_flash: "sign_black_flash",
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

export class FpsWatchGestures {
  constructor() {
    this.windups = new Map();
    this.gestures = new Map();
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
      if (!isWatchableDuelist(actor) || INTERRUPTED.has(actor.pose)) continue;
      const signs = SIGN_TABLE[actor.preset];
      const releasePose = timedGesture(signs, actor.skill_release, "release");
      if (releasePose) {
        this.gestures.set(actor.id, releasePose);
        continue;
      }
      const windup = actor.skill_windup;
      const sign = signs.get(windup?.skill);
      if (sign && windup.id != null && Number.isFinite(windup.remaining) && windup.remaining > 0) {
        let duration = this.windups.get(actor.id);
        if (duration?.id !== windup.id) {
          duration = { id: windup.id, initial: Number.isFinite(windup.duration) && windup.duration > 0
            ? windup.duration : windup.remaining };
          this.windups.set(actor.id, duration);
        }
        active.add(actor.id);
        this.gestures.set(actor.id, {
          name: sign, progress: fraction(1 - windup.remaining / duration.initial), stage: "windup",
        });
        continue;
      }
      const chant = director?.chant;
      if (chant?.caster_id === actor.id && !chant.released) {
        const name = signs.get(chant.skill) ?? signs.get(chant.cast_action);
        if (name) {
          this.gestures.set(actor.id, { name, progress: fraction(chant.progress), stage: "windup" });
          continue;
        }
      }
      const view = director?.actor_actions?.[actor.id];
      if (typeof view?.action === "string") {
        const release = view.action.endsWith("_release");
        const name = signs.get(view.action.replace(/_release$/, ""));
        if (name) {
          const p = fraction(view.progress);
          this.gestures.set(actor.id, { name, progress: p, stage: release ? "release" : "windup" });
          continue;
        }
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

const INTERRUPTED = new Set(["stun", "knockdown", "hit_heavy", "dead"]);
function timedGesture(signs, view, stage) {
  const name = signs.get(view?.skill);
  if (!name || !Number.isFinite(view.duration) || !Number.isFinite(view.remaining)
    || view.duration <= 0 || view.remaining <= 0) return null;
  return { name, stage, progress: fraction(1-view.remaining/view.duration) };
}

export function playerFpsGesture({actors = [], director} = {}, actorId) {
  const actor = actors.find(a => a.id === actorId && a.player_controlled === true);
  if (!actor || INTERRUPTED.has(actor.pose) || !isFpsDuelist(actor)) return null;
  const signs = SIGN_TABLE[actor.preset];
  for (const [view,stage] of [[actor.skill_release,"release"],[actor.skill_windup,"windup"]]) {
    const gesture = timedGesture(signs, view, stage);
    if (gesture) return gesture;
  }
  const chant=director?.chant;
  if (chant?.caster_id===actorId && !chant.released) {
    const name=signs.get(chant.skill) ?? signs.get(chant.cast_action);
    if (name) return {name,stage:"windup",progress:fraction(chant.progress)};
  }
  const view=director?.actor_actions?.[actorId];
  if (typeof view?.action!=="string") return null;
  const release=view.action.endsWith("_release");
  const action=view.action.replace(/_release$/,"");
  const name=(release && chant?.caster_id===actorId && chant.cast_action===action)
    ? (signs.get(chant.skill) ?? signs.get(action)) : signs.get(action);
  if (!name) return null;
  const p=fraction(view.progress);
  return {name,stage:release?"release":"windup",progress:p};
}

const CONFIRMED_COMBO = ["punch_r","hook_l","brace_kick","uppercut_r"];
const WHIFF_REASONS = new Set(["miss","path_blocked","target_out_of_reach","no target","invalid_attack_direction"]);
const SHOT_TIME = new Map(Object.entries({
  magic_missile:["sign_missile",.32], lapse_blue:["sign_blue",.60],
  reversal_red:["sign_red",.60], hollow_purple:["sign_purple",.72],
  unlimited_purple:["sign_unlimited_purple",.75], dismantle:["sign_dismantle",.32],
  cleave:["sign_cleave",.40], fuga_flame:["sign_fuga",.68],
  black_flash:["sign_black_flash",.42],
  malevolent_shrine:["sign_shrine_seal",.52], unlimited_void:["sign_void_seal",.52],
}));

export class FpsMotionAcks {
  constructor() { this.next=0; this.pending=new Map(); }
  issue(actor,kind,now) {
    if (!actor) return null;
    if (this.pending.size>=16) this.pending.delete(this.pending.keys().next().value);
    const id="fps-"+(++this.next);
    this.pending.set(id,{actor,kind,now});
    return id;
  }
  drop(id) { this.pending.delete(id); }
  clear() { this.pending.clear(); }
  consume(reply,actor,now) {
    const id=reply?.motion_request_id, input=this.pending.get(id);
    if(!input) return null;
    this.pending.delete(id);
    if(input.actor!==actor || now-input.now>1800 || (reply.actor && reply.actor!==actor)) return null;
    const skill=reply.skill_result?.skill ?? reply.skill;
    if (input.kind==="melee" && !skill) {
      const g=CONFIRMED_COMBO[reply.combo_step-1];
      if (reply.ok && g) return {name:g,duration:reply.combo_step===4?.36:.26,contact:true,hit:Number(reply.damage)>0};
      if (!reply.ok && WHIFF_REASONS.has(reply.reason)) return {name:"whiff_r",duration:.22,contact:false};
      return null;
    }
    if(reply.ok!==true || reply.skill_result?.ok===false) return null;
    // A start ACK is not a launch. The real chant owns both animation phases.
    if(reply.skill_result?.chant_started) return null;
    if(input.kind==="rct") return {name:"sign_rct",duration:.8,contact:false};
    if(skill==="world_cutting_slash"){
      if(!reply.skill_result?.projectile_ids?.length) return null;
      return {name:"sign_world_slash",duration:.68,contact:false,releaseOnly:true};
    }
    const mapped=SHOT_TIME.get(skill);
    return mapped ? {name:mapped[0],duration:mapped[1],contact:false} : null;
  }
}
