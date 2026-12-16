// Rules for the visible lower body, not for combat input, hits or camera.
// Director action cards can outlive a cast's physical movement lock.
const travel = new Set(["idle", "walk", "run", "sprint", "duel_stride", "duel_read"]);
const recovery = /^(?:cast_.+_release|native_cleave_chop|native_wrist_release|duel_recover_strike|duel_recovery)$/;
const stopped = /^(?:hit|stun|launch|slam|combo|jump|air|climb|dash)/;

export const exteriorTravelAction = action => travel.has(action ?? "idle");
export function exteriorGroundMode(actor, action, {dashing, airborne, basic, skillAB} = {}) {
  const windup = actor.skill_windup;
  if (skillAB || dashing || airborne || basic || actor.void_control?.active || actor.void_controlled
      || Math.abs(actor.vertical_speed || 0) > .5 || stopped.test(actor.pose)
      || ["climb", "wall_run", "wall_jump", "slide", "air_dash", "ground_dash"].includes(actor.locomotion_mode)
      || (windup && (windup.remaining ?? 1) > 0)
      || actor.combat_motion?.stage === "windup") return "locked";
  // A short confirmed recovery may have leg travel, but it must never
  // become a new pantomimed cast after the authoritative signal is gone.
  if (recovery.test(action) || actor.skill_release?.remaining > 0) return "recover";
  if (exteriorTravelAction(action)) return "travel";
  return "locked";
}
