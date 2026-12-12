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
// Thumb and middle pads meet on the three-phalange rig.
const PINCH = Object.freeze({
  thumb:[1.01,-.32,.02,.69], index:[.57,.17,0,.97], middle:[1.41,.18,-.08,1.70],
  ring:[1.36,-.08,0,1.22], pinky:[1.48,-.14,0,1.18],
});
const FLICK = Object.freeze({
  ...PINCH, thumb:[.28,.30,0,.18], middle:[.01,-.04,0,.02],
});
const TRACE = Object.freeze({
  thumb:[.33,.74,0,.32], index:[.02,.10,0,.02], middle:[1.29,.02,0,1.31],
  ring:[1.42,-.04,0,1.28], pinky:[1.54,-.10,0,1.22],
});
const CONTACT = Object.freeze({
  thumb:[.08,1.41,0,.23], index:[.02,.33,0,.02], middle:[.02,.04,0,.02],
  ring:[.03,-.19,0,.04], pinky:[.05,-.62,0,.06],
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

export function fpsCastPose(name, stage, progress, director = false) {
  if (!Object.hasOwn(RELEASE_AT,name) || !["windup","release"].includes(stage)) return null;
  const p=clamp(progress), firing=stage==="release";
  const loaded=(end=.44)=>smooth(p,0,end);
  const recover=(start=.50)=>1-smooth(p,start,1);
  let left, right, charge="none", merge=0;

  if (name==="sign_blue") {
    // Two leading fingers present outward, then draw in towards the caster.
    const reach=firing?1:smooth(p,.10,.87);
    const draw=firing?smooth(p,0,.42):0;
    const hook=firing?smooth(p,.04,.48):0;
    const weight=firing?recover(.45):loaded(.36);
    right=hand([.155-.046*reach+.065*draw,-.182-.021*draw,-.53-.12*reach+.17*draw],
      [.58+.19*draw,-.10-.17*draw,.12+.22*draw],
      blendFingers(TWO_FINGERS,{...TWO_FINGERS,index:[.26,.1,0,.48],middle:[.32,-.04,0,.53]},hook),weight);
    left=hand([-.213,-.218,-.51],[.22,.19,-.30],CUP_LEFT,weight*.60);
    if (!firing && p>.12) charge="blue";
  } else if (name==="sign_red") {
    // Single compressed index cue, then a short forward wrist snap. This
    // accelerates in the opposite depth direction to Blue's draw in.
    const step=firing?smooth(p,0,.26):0;
    const releaseKick=firing?smooth(p,.27,.53)*.065:0;
    const weight=firing?recover(.38):loaded(.30);
    right=hand([.112-.049*step,-.183+.022*step-.016*(releaseKick/.065),-.526-.232*step+releaseKick],
      [.65-.12*step+.09*(releaseKick/.065),-.13+.09*step,.23-.12*step],
      blendFingers(ONE_FINGER,{...ONE_FINGER,thumb:[.25,.42,0,.16]},step),weight);
    left=hand([-.218,-.221,-.50],[.24,.26,-.36],CUP_LEFT,weight*.69);
    if (!firing && p>.11) charge="red";
  } else if (name==="sign_purple" || name==="sign_unlimited_purple") {
    // Gather both channels, hold the pinch, then release the thumb just
    // before the middle finger springs forward. The off hand clears the shot.
    const heavy=name==="sign_unlimited_purple";
    const converge=firing?1:smooth(p,heavy ? .19 : .12,heavy ? .78 : .72);
    const pinch=firing?1:smooth(p,.36,.77);
    const push=firing?smooth(p,0,heavy ? .45 : .35):0;
    const flick=firing?smooth(p,.025,heavy ? .20 : .15):0;
    const weight=firing?recover(heavy ? .64 : .49):loaded(.30);
    const gap=.19-.12*converge+(heavy ? .11 : .081)*push;
    // Director releases start the forward drive immediately. Keep the
    // finger timing independent so the flick stays visible for several frames.
    const drive=director && firing ? smooth(p,0,.055) : push;
    const depth=-.56+.115*converge-(heavy ? .20 : .145)*drive;
    left=hand([-gap,-.19+.035*converge-.05*push,depth-.12*converge],
      [.39+.32*converge,-.31-.24*converge,-.24-.25*converge],
      blendFingers(CUP_LEFT,PALM_LEFT,push),weight);
    const fingers=firing
      ? {...blendFingers(PINCH,FLICK,flick),
        thumb:PINCH.thumb.map((v,i)=>v+(FLICK.thumb[i]-v)*smooth(p,0,.09))}
      : blendFingers(CUP_RIGHT,PINCH,pinch);
    right=hand([gap,-.19+.15*converge-.037*push,depth],
      [.45+.09*pinch+.13*flick,.19+.12*pinch,-.18-1.18*pinch+.62*flick],
      fingers,weight);
    merge=smooth(p,.38,heavy ? .74 : .70);
    if (!firing && p>.13) charge=merge===1?"purple":"split";
  } else if (name==="sign_dismantle") {
    // Trace a diagonal seam with the index while the other digits stay folded.
    const trace=firing?smooth(p,0,.36):0;
    right=hand([-.055+.227*trace,-.18+.144*trace,-.55-.087*trace],
      [1.21-.16*trace,.20-.12*trace,-.21+.29*trace],TRACE,
      firing?recover(.44):loaded(.55));
  } else {
    // Turn the back of the hand toward the camera, fan the fingers and
    // stop the palm flat against the contact plane before withdrawing.
    const press=firing?smooth(p,0,.46):0;
    right=hand([.111-.172*press,-.035-.045*press,-.47-.12*press],
      [1.14+.43*press,-.61-1.40*press,.13*(1-press)],
      blendFingers(PALM_RIGHT,CONTACT,.35+.65*press),firing?recover(.65):loaded(.56));
  }
  return {left,right,charge,merge};
}
