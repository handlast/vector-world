// Retarget only the approved native skins. All phase clocks come from the
// simulation, not from an effect age, renderer tick count or camera cut.
import { makeKit } from "../voxel_models/voxel-kit.js";
import { Vector3, Quaternion } from "three";

const smooth = x => { x=Math.min(1,Math.max(0,x)); return x*x*(3-2*x); };
export function beat(cue) {
  if (!cue) return [0,0,0];
  const p=cue.p;
  if(cue.stage==="windup"){
    // Anticipate then accelerate into contact, not a pause until after damage.
    return [smooth(p/.58)*(1-smooth((p-.61)/.39)),smooth((p-.61)/.39),0];
  }
  return [0,1-smooth((p-.055)/.76),Math.sin(Math.PI*smooth(p))];
}

export function drawBlade(parent) {
  const {part}=makeKit({edge:0xfff5c7, steel:0x8aabcf, grip:0x35233c, gold:0xe4a446, inlay:0xff5368},.02);
  const pivot=part(parent,"bond-katana",[0,0,0],box=>{
      box(-1,1,-9,5,-1,1,"grip");
      for(let y=-9;y<5;y+=3)box(-1,1,y,y+1,-1,1,"inlay");
      box(-4,4,5,6,-3,3,"gold");
      for(let y=6;y<51;y++){
        const k=y>47?2:y>39?1:0;
        box(-1+k,1+k,y,y+1,-1,0,"steel");box(1+k,2+k,y,y+1,-1,0,"edge");
      }
  });
  pivot.scale.setScalar(1/parent.getWorldScale(new Vector3()).x);
  pivot.children[0].material.emissive.setHex(0x23111d);
  return pivot;
}

function bindSerpent(b){
  // Each direction is relative to the hips; inverse parent compensation
  // prevents accumulating yaw from driving the tip through the torso.
  const chain=[b.Tail_01,b.Tail_02,b.Tail_03,b.Tail_04,b.TailHead];
  const home=chain.slice(1).map(j=>j.position.clone().normalize());
  const unit=v=>new Vector3(...v).normalize();
  const wind=[[-.48,.7,-.94],[-.28,1,-.35],[-.86,.85,-.06],[-.96,.29,.55]].map(unit);
  const swing=[[-.94,.78,-.48],[-1,.76,-.23],[-.91,.47,.28],[-.64,.38,1]].map(unit);
  const desired=new Vector3(),world=new Quaternion(),parentInv=new Quaternion();
  return (load,drive,settle)=>{
    const a=Math.min(1,load+.17*settle), d=Math.min(1,drive+.24*settle);
    parentInv.identity();
    for(let i=0;i<4;i++){
      desired.copy(home[i]).lerp(wind[i],a).lerp(swing[i],d).normalize();
      world.setFromUnitVectors(home[i],desired);
      chain[i].quaternion.multiplyQuaternions(parentInv,world);
      parentInv.copy(world).invert();
    }
    b.TailHead.rotation.set(.34*d-.25*a,-.48*d-.17*a,.11*d);
    b.TailHead.quaternion.premultiply(parentInv);
  };
}

export function bindSummonPerformance(b,guardian) {
  const serpent=guardian?null:bindSerpent(b);
  return (actor,kicking)=>{
    const cue=actor.combat_motion, id=cue?.skill;
    const severed=actor.body_breaks?.includes("arm_right");
    if(guardian)b.ExorcismBlade.rotation.y=0;
    if(!cue || kicking || actor.void_controlled)return;
    const [load,drive,returning]=beat(cue);
    if(guardian && ["arcane_impact","spatial_slash","adapted_shell_strike"].includes(id)){
      const cleave=id!=="arcane_impact", side=severed?"L":"R", s=severed?1:-1;
      if(severed && actor.body_breaks?.includes("arm_left"))return;
      b.Torso.rotation.set(.11-.27*load+.36*drive,s*(.76*load-.32*drive-.24*returning),s*.14*drive);
      b.Head.rotation.y=-.6*b.Torso.rotation.y;
      b["UpperArm_"+side].rotation.set(-.38-(cleave?1.82:.56)*load-1.10*drive,
        s*(.86*load-.18*drive-.21*returning),s*(.35+.83*load-.20*drive));
      b["Forearm_"+side].rotation.x=-.47-.87*load+.39*drive;
      b["UpperArm_"+(severed?"R":"L")].rotation.x=-.43-.44*load+.57*drive;
      b.ExorcismBlade.rotation.y=.16*load-.05*drive;
    } else if(!guardian && id.startsWith("agito_")){
      const lash=id==="agito_serpent_lash", heal=id==="agito_deer_rct";
      b.Torso.rotation.set(.27+.27*load+(lash?.27:-.44)*drive,
        lash?-.58*load+.36*drive+.21*returning:0,lash?-.3*drive:0);
      b.Head.rotation.x=.17*load-.47*drive;
      b.Jaw.rotation.x=.18+.66*drive;
      for(const s of [-1,1]){
        const arm=b["UpperArm_"+(s<0?"R":"L")];
        arm.rotation.set(-.39-.24*load-(lash?.67:heal?.92:1.9)*drive,
          s*.15,s*(.27+.51*load+(heal?-.16:.84)*drive));
      }
      if(lash){
        serpent(load,drive,returning);
        b.UpperArm_R.rotation.set(.22*load+.37*drive,.21,-.34-.23*drive);
        b.UpperArm_L.rotation.set(-.42-.96*drive,-.25,.38-.14*drive);
        b.Forearm_L.rotation.x=-.66-.56*load;
      }
      b.TailJaw.rotation.x+=lash?.76*drive:.15*load;
    }
  };
}

export function sukunaPerformance(b,actor) {
  b.Hand_L.scale.setScalar(1);
  b.Hand_R.scale.setScalar(1);
  const cue=actor.slash_charge?
    {stage:"windup",skill:actor.slash_charge.skill,p:.22+.41*actor.slash_charge.progress}:
    actor.combat_motion;
  if(!cue || !["dismantle","cleave","world_cutting_slash"].includes(cue.skill) || actor.void_controlled)return;
  const [w,h,f]=beat(cue), world=cue.skill==="world_cutting_slash", palm=cue.skill==="cleave";
  const a=actor.body_breaks?.includes("arm_right")?"L":"R", s=a==="L"?1:-1;
  const reach=palm?1.05:world?1.76:1.38;
  const mix=Math.min(1,w+h+f*.64);
  function rotate(j,x,y,z){
    const r=b[j].rotation;
    r.set(r.x+(x-r.x)*mix,r.y+(y-r.y)*mix,r.z+(z-r.z)*mix);
  }
  rotate("Torso",.12-.16*w+.23*h,s*((palm?.23:.74)*w-.56*h-.27*f),.1*s*h);
  rotate("Head",-.12*h,-.64*b.Torso.rotation.y,0);
  rotate("UpperArm_"+a,-.45-(world?2.17:.59)*w-reach*h,s*(.87*w-.49*h-.32*f),
         s*(.22+(palm?.1:.74)*w+.16*h));
  rotate("Forearm_"+a,-.85-.94*w+.78*h,0,0);
  rotate("Hand_"+a,.34*w-.24*h,0,s*(.35+.92*h));
  const cut=Math.min(1,.60*w+h+.18*f);
  b["Hand_"+a].scale.set(1-.31*cut,1+.45*cut,1-.09*cut);
  rotate("UpperArm_"+(a==="R"?"L":"R"),-.5-(world?1.02:.55)*w+.3*h,s*.37*w,-s*(.25+.64*h));
  rotate("Forearm_"+(a==="R"?"L":"R"),-1.11-.55*w+.2*h,0,0);
}

export function bindPairPerformance(built) {
  const {bones:b,update}=built;
  if(b.Jaw) return (actor,t)=>{
    update(t,"idle");
    const [w,h,f]=beat(actor.combat_motion), id=actor.combat_motion?.skill;
    const both=id==="rika_slam" || id==="pair_beam";
    const drift=actor.pose==="run"?1:0;
    b.Hips.position.y+=.10*w+.065*drift;
    b.Torso.rotation.x+=.25*drift-.31*w+.44*h;
    b.Torso.rotation.y+=both?0:-.52*w+.55*h+.17*f;
    b.Head.rotation.x+=.23*w-.48*h;
    b.Jaw.rotation.x+=.35*w+.66*h;
    for(const s of [-1,1]){
      const k=s<0?"R":"L", power=both||s<0?1:.35;
      const u=b["UpperArm_"+k].rotation;
      u.x+=.47*drift-((both?2.27:.34)*w+1.45*h)*power;
      u.y+=s*(.62*w-.71*h-.2*f)*power;
      u.z+=s*(.59*w+.14*h);
      b["Forearm_"+k].rotation.x+=-.52*w+.39*h;
      b["Hand_"+k].rotation.x+=.27*w-.47*h;
      for(let i=0;i<4;i++) b["Claw"+i+"_"+k].rotation.x+=.39*w-.29*h+.26*f;
    }
    for(const [i,k] of ["Tail","TailMid","TailCurve","TailTip"].entries()){
      b[k].rotation.x+=.19*drift+.14*w-.22*h;
      b[k].rotation.y+=.21*Math.sin(t*5-i*.71)*drift+.21*w-.31*h;
    }
  };
  const blade=drawBlade(b.Hand_R);
  b.SheathedKatana.scale.setScalar(.0001);
  return actor=>{
    const left=actor.body_breaks?.includes("arm_right"), side=left?"L":"R", s=left?1:-1;
    const hand=b["Hand_"+side];
    if(blade.parent!==hand) hand.add(blade);
    blade.visible=!(left&&actor.body_breaks.includes("arm_left"));
    const cue=actor.combat_motion, id=cue?.skill;
    const [w,h,f]=beat(cue), back=id==="return_cut"?-1:1, high=id==="crescent";
    const cut=["iaido","return_cut","crescent","copied_cut"].includes(id);
    const pull=cut?w:0, hit=cut?h:0;
    blade.rotation.set(2.05-.82*pull+.35*hit,s*.43,s*(.28+.64*hit*back));
    blade.position.set(0,-.12,.08);
    if(!blade.visible || actor.void_controlled)return;
    const moving=/run|dash|sprint/.test(actor.pose);
    if(!moving || cue){
      b["UpperArm_"+side].rotation.set(-.40-(high?2.1:.56)*pull-1.34*hit,
        s*back*(.99*pull-.57*hit-.25*f),s*(.28+.64*pull+.15*hit));
      b["Forearm_"+side].rotation.x=-.43-.82*pull+.32*hit;
    }
    if(!cue)return;
    b.Torso.rotation.set(.13-.12*w+.25*h,s*back*(.65*pull-.56*hit-.16*f),s*.11*h);
    b.Head.rotation.y=-.66*b.Torso.rotation.y;
    const seal=id==="authentic_mutual_love", voice=id==="cursed_speech";
    b["UpperArm_"+(left?"R":"L")].rotation.set(-.58-.41*w-(cut?-.34:voice?.12:1.03)*h,
      s*.21,-s*(.27+(seal?.32:.11)*h));
    b["Forearm_"+(left?"R":"L")].rotation.x=-1.03-.63*w+(voice?-1.11:.64)*h;
    if(seal)b["UpperArm_"+side].rotation.x-=1.14*h;
  };
}
