// Basic attacks only. Joint rotations are local radians on anime-rig/1;
// there is deliberately no root translation, hurtbox, or hit timing here.
export const BASIC_ATTACK_CYCLES = Object.freeze({
  gojo_satoru: Object.freeze([
    "wingchun_right_punch", "wingchun_left_punch", "uppercut_launch",
    "aerial_downward_kick", "wingchun_sun_punch",
  ]),
  ryomen_sukuna: Object.freeze([
    "slash_claw_right", "slash_elbow_left", "shrine_slash_kick", "shrine_cleave_finisher",
  ]),
});

const guard = {
  hips: [0, 0, 0], spine: [.06, 0, 0], chest: [0, 0, 0], neck: [0, 0, 0],
  leftShoulder: [-.59, .25, .17], rightShoulder: [-.59, -.25, -.17],
  leftElbow: [-1.36, 0, 0], rightElbow: [-1.36, 0, 0],
  leftHand: [0, 0, 0], rightHand: [0, 0, 0],
  leftHip: [-.11, 0, .06], rightHip: [.06, 0, -.06],
  leftKnee: [.18, 0, 0], rightKnee: [.15, 0, 0],
};

const straight = (side, sun = false) => {
  const l = side === "left", sign = l ? -1 : 1, other = l ? "right" : "left";
  return {
    side, style: sun ? "sun" : "straight", peakAt: sun ? .32 : .30,
    wind: {
      hips:[0,sign*(sun?.23:.09),0], spine:[sun?.20:.09,sign*(sun?.24:.11),0],
      [side+"Shoulder"]: [sun?-.30:-.40,-sign*(sun?.35:.22),-sign*.15],
      [side+"Elbow"]: [sun?-1.91:-1.65,0,0],
    },
    peak: {
      hips: [0,-sign*(sun?.30:.18),0],
      spine: [sun?.29:.16,-sign*(sun?.32:.24),-sign*(sun?.08:.02)],
      chest: [0,-sign*(sun?.17:.10),0],
      [side+"Hip"]:[sun?.15:.08,0,-sign*.055],
      [other+"Hip"]:[sun?-.22:-.12,0,sign*.055],
      [side+"Shoulder"]: [-1.43, sign*.27, -sign*.07], [side+"Elbow"]: [-.13, 0, 0],
      [side+"Hand"]: [0, 0, sign*(sun ? .12 : .46)],
      [other+"Shoulder"]: [-.75, sign*.24, sign*.20], [other+"Elbow"]: [-1.55, 0, 0],
    },
  };
};
const clips = {
  wingchun_right_punch: straight("right"),
  wingchun_left_punch: straight("left"),
  wingchun_sun_punch: straight("right", true),
  uppercut_launch: {
    side:"right", style:"uppercut", peakAt:.43,
    wind:{spine:[.26,-.34,0],rightShoulder:[.22,-.18,-.16],rightElbow:[-1.84,0,0]},
    peak:{hips:[0,-.21,0],spine:[-.18,.30,0],chest:[-.14,.16,0],
      rightShoulder:[-2.35,.16,-.17],rightElbow:[-.61,0,0],rightHand:[.24,0,.25],
      leftShoulder:[-.82,.32,.16],leftElbow:[-1.66,0,0]},
  },
  aerial_downward_kick: {
    side:"right", style:"stomp", peakAt:.49,
    wind:{spine:[-.32,.15,0],rightHip:[-1.00,0,-.12],rightKnee:[1.35,0,0]},
    peak:{hips:[0,-.19,0],spine:[.50,-.17,.10],rightHip:[-.44,.05,-.31],rightKnee:[.12,0,0],
      leftHip:[.10,0,.09],leftKnee:[.27,0,0],leftShoulder:[-.72,.22,.59],rightShoulder:[.38,-.18,-.57]},
  },
  slash_claw_right: {
    side:"right", style:"claw", peakAt:.37,
    wind:{spine:[.10,-.63,0],rightShoulder:[-1.30,-.57,-.81],rightElbow:[-.66,0,0]},
    peak:{spine:[.16,.50,.06],rightShoulder:[-1.22,.67,-.18],rightElbow:[-.25,0,0],rightHand:[-.12,0,.48],
      leftShoulder:[-.42,.14,.33],leftElbow:[-1.42,0,0]},
  },
  slash_elbow_left: {
    side:"left", style:"elbow", peakAt:.37,
    wind:{spine:[.10,.56,0],leftShoulder:[-.49,.28,.73],leftElbow:[-2.19,0,0]},
    peak:{hips:[0,-.23,0],spine:[.19,-.52,-.11],leftShoulder:[-1.38,-.34,.39],leftElbow:[-2.31,0,0],
      leftHand:[.20,0,-.27],rightShoulder:[-.71,-.27,-.24],rightElbow:[-1.50,0,0]},
  },
  shrine_slash_kick: {
    side:"right", style:"roundkick", peakAt:.45,
    wind:{hips:[0,-.48,0],rightHip:[-.91,0,-.23],rightKnee:[1.39,0,0]},
    peak:{hips:[0,.73,0],spine:[-.25,.34,.23],rightHip:[-1.46,.17,-.48],rightKnee:[.17,0,0],
      leftHip:[.10,0,.10],leftKnee:[.25,0,0],leftShoulder:[-.46,.31,.64],rightShoulder:[.30,-.12,-.67]},
  },
  shrine_cleave_finisher: {
    side:"right", style:"cleave", peakAt:.45,
    wind:{spine:[-.20,-.33,.04],rightShoulder:[-2.59,-.44,-.33],rightElbow:[-.65,0,0],rightHand:[.18,0,.51]},
    peak:{hips:[0,.15,0],spine:[.44,.35,.06],rightShoulder:[-.93,.48,-.24],rightElbow:[-.19,0,0],rightHand:[.10,0,.42],
      leftShoulder:[-.87,.19,.38],leftElbow:[-1.58,0,0],leftKnee:[.24,0,0]},
  },
};
const saturate = (x) => Math.min(1, Math.max(0, x));
const ease = (x) => { x = saturate(x); return x*x*(3-2*x); };

export function sampleBasicAttack(name, progress) {
  const clip = Object.hasOwn(clips, name) ? clips[name] : null;
  if (!clip || !Number.isFinite(progress) || progress < 0 || progress >= 1) return null;
  const p = progress, times = [0, .09, clip.peakAt, clip.peakAt+.075, 1];
  const keys = [guard, clip.wind, clip.peak, clip.peak, guard];
  let i = 0;
  while (i < times.length-2 && p >= times[i+1]) i++;
  const w = ease((p-times[i])/(times[i+1]-times[i]));
  const rotations = {};
  for (const [joint, rest] of Object.entries(guard)) {
    const a = keys[i][joint] ?? rest, b = keys[i+1][joint] ?? rest;
    rotations[joint] = a.map((v, k) => v + (b[k]-v)*w);
  }
  // A separate recovery beat lets the striking shoulder retract while the
  // rear leg catches the body. Do not move the collider or the firing ray.
  if (["straight","sun","uppercut","stomp"].includes(clip.style)) {
    const sign=clip.side==="left"?-1:1;
    const brace=Math.sin(Math.PI*ease(p/clip.peakAt));
    const recoil=Math.sin(Math.PI*ease((p-clip.peakAt-.075)/(.925-clip.peakAt)));
    const weight=clip.style==="sun"?1.35:1;
    rotations.hips[1]+=sign*(.09*brace+.14*recoil)*weight;
    rotations.chest[2]+=sign*(.075*brace-.09*recoil);
    rotations[clip.side+"Knee"][0]+=.19*brace+.16*recoil;
    rotations[clip.side+"Elbow"][0]-=.37*recoil;
    rotations[clip.side+"Shoulder"][0]+=.27*recoil;
    rotations.neck[1]-=sign*(.06*brace+.13*recoil);
    if(clip.style==="stomp"){
      rotations.rightHip[0]-=.68*recoil;
      rotations.rightKnee[0]+=.72*recoil;
    }
  }
  return {
    rotations, side: clip.side, style: clip.style,
    // Same normalized phase drives the first-person wrists and fingers.
    reach: ease((p-.06)/(clip.peakAt-.06))*(1-ease((p-clip.peakAt-.075)/(.925-clip.peakAt))),
  };
}

export function bindBasicAttack(rig, sample) {
  // An authored skin can face +Z: its anatomical right arm lives at
  // negative X and is driven by the proxy's left joint. Mirror this pose
  // once, so a remaining hand swings on the same side as the viewmodel.
  const flip = rig.gojoVoxel?.mirror ?? rig.rosterVoxel?.mirror;
  for (const [joint, [x,y,z]] of Object.entries(sample.rotations)) {
    const key = flip ? joint.replace(/^(left|right)/, k => k === "left" ? "right" : "left") : joint;
    rig[key].rotation.set(x, flip ? -y : y, flip ? -z : z);
  }
}

export function basicAttackGesture(action) {
  return sampleBasicAttack(action?.motion, action?.progress)
    ? { name: `basic:${action.motion}`, progress: action.progress, stage: "attack" } : null;
}
