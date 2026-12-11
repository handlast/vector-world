// Camera-local, presentation-only data. These tracks never decide whether a
// cast hit, move the player, or create a world skill. Screen right and forward
// are +X and -Z respectively. Each hand blends from its own neutral guard.
const RELEASE_AT = Object.freeze({
  sign_blue: .64,
  sign_red: .55,
  sign_purple: .74,
  sign_unlimited_purple: .74,
  sign_dismantle: .40,
  sign_cleave: .58,
});

const clamp = (x) => Number.isFinite(x) ? Math.max(0,Math.min(1,x)) : 0;
const smooth = (x,a,b) => {
  const t=clamp((x-a)/(b-a));
  return t*t*(3-2*t);
};
const hand = (position,rotation,fingers,weight) => ({position,rotation,fingers,weight});

// [base curl, sideways spread, twist, distal curl], authored per hand.
const TWO_FINGERS = Object.freeze({
  thumb:[.74,-.22,0,.61],index:[.02,.08,0,0],middle:[.04,-.04,0,.03],ring:[1.45,0,0,.87],pinky:[1.57,0,0,.90],
});
const ONE_FINGER = Object.freeze({
  ...TWO_FINGERS,middle:[1.51,0,0,.94],
});
const FLICK = Object.freeze({
  ...TWO_FINGERS,thumb:[.29,-.15,0,.22],index:[.06,.10,0,.02],middle:[.11,-.12,0,.02],ring:[1.34,0,0,.84],
});
const KNIFE_HAND = Object.freeze({
  thumb:[.65,-.02,0,.52],index:[.02,0,0,0],middle:[.02,0,0,0],ring:[.03,0,0,0],pinky:[.06,0,0,0],
});
const CUP_RIGHT = Object.freeze({
  thumb:[.57,-.23,0,.34],index:[.20,.09,0,.31],middle:[.26,.01,0,.35],ring:[.32,-.04,0,.41],pinky:[.39,-.08,0,.45],
});
const PALM_RIGHT = Object.freeze({
  thumb:[.21,-.27,0,.11],index:[.06,.14,0,.04],middle:[.06,.02,0,.04],ring:[.08,-.06,0,.06],pinky:[.11,-.12,0,.09],
});

function mirror(fingers) {
  return Object.fromEntries(Object.entries(fingers).map(([name,[curl,spread,roll,tip]]) => [name,[curl,-spread,-roll,tip]]));
}
const CUP_LEFT = mirror(CUP_RIGHT);
const PALM_LEFT = mirror(PALM_RIGHT);

function blendFingers(from,to,amount) {
  if (!amount) return from;
  if (amount===1) return to;
  return Object.fromEntries(Object.entries(from).map(([name,cfg])=>[name,cfg.map((v,i)=>v+(to[name][i]-v)*amount)]));
}

export function fpsCastLocalReleaseAt(name) {
  return Object.hasOwn(RELEASE_AT,name) ? RELEASE_AT[name] : null;
}

export function fpsCastPose(name, stage, progress) {
  if (!Object.hasOwn(RELEASE_AT,name) || !["windup","release"].includes(stage)) return null;
  const p=clamp(progress), firing=stage==="release";
  const loaded=(end=.44)=>smooth(p,0,end);
  const recover=(start=.50)=>1-smooth(p,start,1);
  let left, right, charge="none";

  if (name==="sign_blue") {
    // Two leading fingers present outward, then draw in towards the caster.
    const reach=firing?1:smooth(p,.10,.87);
    const draw=firing?smooth(p,0,.42):0;
    const weight=firing?recover(.45):loaded(.36);
    right=hand([.155-.046*reach+.065*draw,-.182-.021*draw,-.53-.12*reach+.17*draw],
      [.58+.19*draw,-.10-.17*draw,.12+.22*draw],TWO_FINGERS,weight);
    left=hand([-.213,-.218,-.51],[.22,.19,-.30],CUP_LEFT,weight*.60);
    if (!firing && p>.12) charge="blue";
  } else if (name==="sign_red") {
    // Single compressed index cue, then a short forward wrist snap. This
    // accelerates in the opposite depth direction to Blue's draw in.
    const step=firing?smooth(p,0,.26):0;
    const releaseKick=firing?smooth(p,.27,.53)*.065:0;
    const weight=firing?recover(.38):loaded(.30);
    right=hand([.112-.049*step,-.183+.022*step-.016*(releaseKick/.065),-.526-.232*step+releaseKick],
      [.65-.12*step+.09*(releaseKick/.065),-.13+.09*step,.23-.12*step],ONE_FINGER,weight);
    left=hand([-.218,-.221,-.50],[.24,.26,-.36],CUP_LEFT,weight*.69);
    if (!firing && p>.11) charge="red";
  } else if (name==="sign_purple" || name==="sign_unlimited_purple") {
    // Bring two channels together first; one fused charge appears only once
    // the gap is small. Heavy Purple holds slightly longer, then opens wider.
    const heavy=name==="sign_unlimited_purple";
    const converge=firing?1:smooth(p,heavy ? .19 : .12,heavy ? .86 : .78);
    const push=firing?smooth(p,0,heavy ? .45 : .35):0;
    const weight=firing?recover(heavy ? .64 : .49):loaded(.30);
    const gap=.190-.127*converge+(heavy ? .095 : .069)*push;
    const baseY=-.195+.018*push, baseZ=-.56-.046*converge-(heavy ? .190 : .139)*push;
    left=hand([-gap,baseY,baseZ],[.26+.17*push,-.19-.44*converge+.38*push,-.24-.12*converge+.18*push],
      blendFingers(CUP_LEFT,PALM_LEFT,push),weight);
    right=hand([gap,baseY,baseZ],[.26+.17*push,.19+.44*converge-.38*push,.24+.12*converge-.18*push],
      blendFingers(CUP_RIGHT,PALM_RIGHT,push),weight);
    if (!firing && p>.13) charge=converge>.76?"purple":"split";
  } else if (name==="sign_dismantle") {
    // A quick finger flick, not a shoulder-led chopping motion like Cleave.
    const cock=firing?1:smooth(p,.05,.80);
    const snap=firing?smooth(p,0,.25):0;
    right=hand([.196+.022*cock-.128*snap,-.189+.022*cock-.011*snap,-.56+.036*cock-.184*snap],
      [.65+.11*cock-.17*snap,-.23-.06*cock+.30*snap,.37+.05*cock-.35*snap],FLICK,
      firing?recover(.29):loaded(.33));
  } else {
    // Right-side vertical palm chambers, travels lower and across the chest,
    // then returns to guard. Positive pitch keeps the sleeve below the digits.
    const cut=firing?smooth(p,0,.54):0;
    right=hand([.205-.285*cut,-.159-.123*cut,-.57-.19*cut],
      [.72-.54*cut,-.21+.34*cut,.45-.92*cut],KNIFE_HAND,firing?recover(.52):loaded(.43));
  }
  return {left,right,charge};
}
