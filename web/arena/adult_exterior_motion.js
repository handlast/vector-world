// These are presentation-space steps. Wire yaw still belongs to the opponent /
// aiming system, even during a retreat. Never rotate the camera or the actor.
import {Matrix4, Quaternion, Vector3} from "three";
import {ExteriorGroundPlayback} from "./exterior_ground_playback.js";

import { exteriorGroundMode } from "./exterior_motion_authority.js";

const wrap = angle => Math.atan2(Math.sin(angle), Math.cos(angle));
const clamp = t => Math.min(1, Math.max(0, t));
const smooth = (low, high, t) => {
  const x = clamp((t-low)/(high-low));
  return x*x*(3-2*x);
};
const TAU = Math.PI*2;

export class ExteriorStride {
  path = new ExteriorGroundPlayback();
  phase = 0;
  flight = 0;
  weight = 0;
  turn = 0;
  age = 0;
  running = 0;
  speed = 0;
  rolls = [0,0];

  apply(rig, actor, action, dt, context = {}) {
    // Pose and visible body travel on the same clock, even at 240 Hz.
    const {x,y,z} = rig.root.position;
    this.flight = this.rolls[0] = this.rolls[1] = 0;
    const height = actor.body_height || 5.9 * (actor.scale || 1);
    const dx = x - this.x, dz = z - this.z;
    const distance = Math.hypot(dx, dz);
    // Include the current display interval. At normal sprint speed a single
    // buffered frame can legitimately cover more than the .28m jitter slack.
    this.age += dt;
    const snapped = !Number.isFinite(distance) || distance > Math.min(height*1.5,.28+26*this.age)
      || Math.abs(y-this.y) > height*.15 || actor.id !== this.id;
    this.x = x; this.y = y; this.z = z; this.id = actor.id;
    const mode = exteriorGroundMode(actor,action,context);
    this.mode = mode;
    if (snapped || mode === "locked") {
      this.weight = this.turn = this.running = this.age = this.speed = 0;
      return;
    }
    if (distance > .0001) {
      this.heading = Math.atan2(dx,dz);
      const sampleTime = Math.max(1/240,this.age);
      this.speed += (distance / (sampleTime*height)-this.speed) * (1-Math.exp(-25*sampleTime));
      // Cadence follows distance. Lengthen the fast stride while keeping
      // the rotation readable at the deliberately exaggerated game speed.
      this.phase += Math.min(.95,distance/height*4.05,sampleTime*(16.1+.095*Math.min(8,this.speed)));
      this.age = 0;
    }
    const moving = this.age < .105 && this.speed > .14;
    const p = Number.isFinite(context.progress) ? context.progress : 0;
    const castTail = action.startsWith("cast_") && context.directorTail;
    const lowerRelease = action === "duel_recovery" ? 1 : smooth(.08,castTail ? .30 : .43,p);
    const upperRelease = action === "duel_recovery" ? .58 : smooth(.32,castTail ? .58 : .91,p);
    const lower = mode === "recover" ? lowerRelease : 1;
    const upper = mode === "recover" ? upperRelease : 1;
    this.weight += (Number(moving)*lower-this.weight) * (1-Math.exp(-25*dt));
    if (this.weight < .005) { this.turn = 0; return; }

    const relative = wrap(this.heading-rig.root.rotation.y);
    const sprintMode = actor.locomotion_mode === "sprint";
    // Close orbit: keep the upper body oriented toward the opponent and
    // drive the boots sideways. True pursuit and flight turn to the path.
    const circle = Number.isFinite(context.targetRange) && !sprintMode
      ? (1-smooth(2.5,5.5,context.targetRange/height)) * smooth(.47,.92,Math.abs(Math.sin(relative))) : 0;
    this.running = moving && this.speed > 1.55 ? this.running+dt : 0;
    const run = smooth(1.3,3.45,this.speed)*smooth(.045,.21,this.running)*(1-.81*circle);
    const sprint = run*smooth(3.8,7.6,this.speed);
    const sideStep = (.35+.17*circle)*Math.sin(relative);
    let offset = wrap(relative-sideStep);
    // A +/-pi sign flip must not change the chosen turning shoulder.
    if (Math.abs(offset)>2.8 && Math.abs(this.turn)>.1 && Math.sign(offset)!==Math.sign(this.turn)) {
      offset += Math.sign(this.turn)*TAU;
    }
    const turn = moving ? (sideStep+run*offset)*(.4+.6*upper) : 0;
    this.turn = wrap(this.turn+wrap(turn-this.turn)*(1-Math.exp(-13*dt)));
    const fwd = Math.cos(relative-this.turn), side = Math.sin(relative-this.turn);
    const swing = Math.sin(this.phase), rise = Math.cos(this.phase);
    const lead = rig.preset === "gojo_satoru" ? -1 : 1;
    const w = this.weight;
    const body = w*upper;
    const mix = (a,b,t=w) => a+(b-a)*t;
    // Takeoff happens between alternating support feet, not at heel strike.
    // Do not move the parent/root (which also owns hit and aim anchors).
    this.flight = .029*sprint*w*upper*smooth(.57,.99,Math.abs(swing));
    rig.hips.rotation.y = mix(rig.hips.rotation.y,this.turn+.11*swing);
    rig.hips.rotation.z = mix(rig.hips.rotation.z,.07*side*rise+.03*swing);
    rig.spine.rotation.set(mix(rig.spine.rotation.x,(.13+.29*run+.085*sprint)*fwd,body),
      mix(rig.spine.rotation.y,.10*lead-.27*swing-.52*Math.sin(this.turn)*circle,body),
      mix(rig.spine.rotation.z,-.18*side-.064*rise,body));
    rig.neck.rotation.set(mix(rig.neck.rotation.x,-.23*run*fwd,body),
      mix(rig.neck.rotation.y,.10*swing-.34*Math.sin(this.turn),body),
      mix(rig.neck.rotation.z,.075*side,body));
    for (const sign of [-1,1]) {
      const thigh = sign<0 ? rig.leftHip : rig.rightHip;
      const knee = sign<0 ? rig.leftKnee : rig.rightKnee;
      const arm = sign<0 ? rig.leftShoulder : rig.rightShoulder;
      const elbow = sign<0 ? rig.leftElbow : rig.rightElbow;
      const beat = sign*swing, rate = sign*rise;
      // Apex occurs just after toe-off: fold, drive through, extend
      // before contact. Side-steps lift less and drive on the lateral axis.
      const recovery = smooth(-.12,.91,rate-.20*beat*run);
      const bend = .16+(.57+1.14*run+.15*sprint)*recovery;
      thigh.rotation.x = mix(thigh.rotation.x,-(.41+.245*run+.025*sprint)*beat*fwd-.37*bend);
      thigh.rotation.z = mix(thigh.rotation.z,.47*beat*side+.07*sign);
      knee.rotation.x = mix(knee.rotation.x,bend);
      const armDrive = (lead<0 ? .61 : .69)*run + .18;
      // The opposing arm leads cleanly rather than both hands fixed at the chest.
      arm.rotation.set(mix(arm.rotation.x,-.32+.18*run+armDrive*beat*fwd+.09*lead*sign,body),
        mix(arm.rotation.y,-.10*sign+.11*beat*side,body),
        mix(arm.rotation.z,sign*(.18+.095*run)-.15*side,body));
      elbow.rotation.x = mix(elbow.rotation.x,-.87-.48*run+.37*beat*fwd,body);
      const push = .27*smooth(-.19,.98,-beat)*smooth(-.65,.22,rate);
      const heel = .20*smooth(.3,1,beat);
      this.rolls[sign<0 ? 0 : 1] = (push-heel)*w*(.25+.75*run);
    }
  }
}

const channels = {
  Hips:["hips"], Torso:["spine","chest"], Head:["neck"],
  UpperArm_L:["leftShoulder"], Forearm_L:["leftElbow"], Hand_L:["leftHand"],
  UpperArm_R:["rightShoulder"], Forearm_R:["rightElbow"], Hand_R:["rightHand"],
  Thigh_L:["leftHip"], Shin_L:["leftKnee"], Thigh_R:["rightHip"], Shin_R:["rightKnee"],
};

// Retain a few actual rigid-shoe support points once at bind. When pitching
// a boot, support is the sole/heel/toe rather than the ankle joint. A skin
// without foot-tagged geometry retains the previous horizontal-sole path.
function shoeContact(model, foot) {
  const pitches = [-.35,-.20,-.09,0,.09,.20,.35];
  const support = pitches.map(p => ({sin:Math.sin(p),cos:Math.cos(p),low:Infinity,y:0,z:0}));
  const point = new Vector3(), local = new Matrix4().copy(foot.matrixWorld).invert();
  model.traverse(obj => {
    if (!obj.isSkinnedMesh || obj.name.endsWith("_voxel") && obj.name !== foot.name+"_voxel") return;
    const joint=obj.skeleton.bones.indexOf(foot), geo=obj.geometry;
    const pos=geo.attributes.position, skin=geo.attributes.skinIndex, weights=geo.attributes.skinWeight;
    if (joint<0 || !pos || !skin || !weights) return;
    for (let i=0; i<pos.count; ++i) {
      if (skin.getX(i)!==joint || weights.getX(i)<.99) continue;
      point.fromBufferAttribute(pos,i).applyMatrix4(obj.matrixWorld).applyMatrix4(local);
      for (const s of support) {
        const h = s.cos*point.y-s.sin*point.z;
        if (h<s.low) { s.low=h;s.y=point.y;s.z=point.z; }
      }
    }
  });
  if (!Number.isFinite(support[3].low)) return null;
  const rest = support[3].low;
  return pitch => {
    const sin=Math.sin(pitch),cos=Math.cos(pitch);
    let lowest=Infinity;
    for (const {y,z} of support) lowest=Math.min(lowest,cos*y-sin*z);
    return lowest-rest;
  };
}

// Both visible adult skins use the same joint vocabulary, not the preview
// gallery's idle/cast loop. Retarget against each mesh's own bind rotations.
export function bindAdultExterior(rig,bones,model=null) {
  rig.rigBinding.resetCorePose();
  const mirror=bones.get("UpperArm_L").position.x*rig.leftShoulder.position.x<0;
  const stages=Object.entries(channels).map(([name,sources])=>{
    const bone = bones.get(name);
    const drivers=sources.map(key=>rig[mirror ? key.replace(/^(left|right)/,k=>k==="left"?"right":"left") : key]);
    return {bone,drivers,bind:bone.quaternion.clone(),neutral:drivers.map(d=>d.quaternion.clone().invert())};
  });
  const q=new Quaternion(), delta=new Quaternion(), ankle=new Vector3(), pitchAxis=new Vector3(1,0,0);
  const hip=bones.get("Hips"), rest=hip.position.y;
  model?.updateMatrixWorld(true);
  const legs=["L","R"].map((s,i)=>{
    const foot=bones.get("Foot_"+s);
    return {thigh:bones.get("Thigh_"+s),shin:bones.get("Shin_"+s),foot,
      i:mirror ? 1-i : i,contact:model && shoeContact(model,foot)};
  });
  return {mirror, update(actor) {
    for(const {bone,drivers,bind,neutral} of stages){
      q.identity();
      for(let i=0;i<drivers.length;i++)q.multiply(delta.copy(drivers[i].quaternion).multiply(neutral[i]));
      bone.quaternion.multiplyQuaternions(q,bind);
    }
    // Keep boots on the contact surface, with heel strike and toe-off on
    // the visibly grounded leg. Only cached bind-space points are used here.
    const flying = /^(jump|airborne|launched|slammed|climb)$/.test(actor.pose);
    let plant=Infinity;
    for (const {thigh,shin,foot,i,contact} of legs) {
      foot.quaternion.identity();
      if (flying) continue;
      foot.quaternion.copy(hip.quaternion).multiply(thigh.quaternion).multiply(shin.quaternion).invert();
      // Restore the body's facing, then articulate the native shoe.
      foot.quaternion.multiply(q.setFromAxisAngle(hip.up,rig.hips.rotation.y));
      const pitch = contact && !(actor.void_control?.active || actor.void_controlled) ? rig.stride?.rolls[i] ?? 0 : 0;
      if (pitch) foot.quaternion.multiply(q.setFromAxisAngle(pitchAxis,pitch));
      const y=ankle.copy(foot.position).applyQuaternion(shin.quaternion)
        .add(shin.position).applyQuaternion(thigh.quaternion).add(thigh.position).applyQuaternion(hip.quaternion).y;
      plant=Math.min(plant,y-foot.position.y-shin.position.y-thigh.position.y+(pitch ? contact(pitch) : 0));
    }
    const flight = actor.void_control?.active || actor.void_controlled ? 0 : (rig.stride?.flight ?? 0);
    hip.position.y = flying ? rest : rest-plant + 2*rest*flight;
  }};
}
