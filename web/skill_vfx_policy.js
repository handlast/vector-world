// Standard effects are selected from authoritative skill/profile fields,
// never from a screen color or because the projectile vanished.
const DEFAULT_LOOK = Object.freeze({kind:"orb",wake:0});
const LOOKS = Object.freeze({
  dismantle: Object.freeze({kind:"contact-only",wake:0}),
  world_cutting_slash: Object.freeze({kind:"local-negative",wake:0}),
  fuga_flame: Object.freeze({kind:"flame",wake:0}),
  hollow_purple: Object.freeze({kind:"orb",wake:6.5}),
  unlimited_purple: Object.freeze({kind:"orb",wake:8}),
  magic_missile: Object.freeze({kind:"crater",wake:0}),
});
const CRATER=LOOKS.magic_missile;

export function projectileLook(skill,surfaceProfile) {
  return (Object.hasOwn(LOOKS,skill) ? LOOKS[skill] : null)
    ?? (surfaceProfile==="crater" ? CRATER : DEFAULT_LOOK);
}

// Keep the wire carrier for engine hit tests, never give it a live draw object.
export const visibleArenaProjectile = (shot) => !shot.world_slash_lock && shot.skill !== "dismantle";

const CONTACT = new Set(["actor","structure","projectile"]);
export function localImpactReceipt(event) {
  if (!event || !CONTACT.has(event.kind)
      || ["dismantle","cleave","world_cutting_slash"].includes(event.skill)) return null;
  const point=event.destruction_center ?? event.contact;
  if (!Array.isArray(point) || point.length!==3 || !point.every(Number.isFinite)) return null;
  return {point,color:event.color};
}

const IMPACTS = Object.freeze({
  lapse_blue: Object.freeze({beat:"pull",duration:.30,radius:1.30,width:.18}),
  reversal_red: Object.freeze({beat:"recoil",duration:.28,radius:1.55,width:.28}),
  hollow_purple: Object.freeze({beat:"pierce",duration:.42,radius:1.80,width:.24}),
  unlimited_purple: Object.freeze({beat:"pierce",duration:.45,radius:2.30,width:.24}),
  fuga_flame: Object.freeze({beat:"roll",duration:.34,radius:1.50,width:.30}),
  magic_missile: Object.freeze({beat:"chip",duration:.20,radius:.62,width:.26}),
});
const MISC_IMPACT=Object.freeze({beat:"chip",duration:.24,radius:.77,width:.24});
export function impactArt(skill){
  return Object.hasOwn(IMPACTS,skill) ? IMPACTS[skill] : MISC_IMPACT;
}

export function impactPose(beat,t) {
  t=Math.max(0,Math.min(1,t));
  const snap=1-(1-t)**4;
  switch(beat){
    case "pull": return {radial:1.1-.86*t**.72,depth:1,opacity:.75*(1-t)};
    case "recoil": return {radial:.13+.94*snap,depth:1,opacity:.86*(1-t)**1.6};
    case "pierce": return {radial:.47+.62*snap,depth:.63+.14*t,opacity:.85*(1-t)**1.1};
    case "roll": return {radial:.4+.64*snap,depth:.70+.31*t,opacity:.83*(1-t)**1.35};
    default: return {radial:.66+.32*snap,depth:1,opacity:.7*(1-t)**1.9};
  }
}
