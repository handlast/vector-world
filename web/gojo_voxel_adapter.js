import * as T from "three";
import buildGojo from "./voxel_models/gojo-seven-flat.js";
import { bindVoxelParts } from "./voxel_models/rigid-skin.js";
import { bindRigPartCleaveSurface } from "./rig_cleave_surface.js";

const channels = {
  Hips:["hips"], Torso:["spine","chest"], Head:["neck"],
  UpperArm_L:["leftShoulder"], Forearm_L:["leftElbow"], Hand_L:["leftHand"],
  UpperArm_R:["rightShoulder"], Forearm_R:["rightElbow"], Hand_R:["rightHand"],
  Thigh_L:["leftHip"], Shin_L:["leftKnee"], Thigh_R:["rightHip"], Shin_R:["rightKnee"],
};
const LEGACY_SCALE = 5.844 / 1.8;

// The art is the approved 7-head asset, not a second animation driver.
export function bindGojoVoxelActor(rig, scene) {
  const model=bindVoxelParts(buildGojo());
  const root=new T.Group();
  root.name="voxel-actor-gojo_satoru";
  root.add(model);
  scene.add(root);
  const bones=new Map(), strokes=new Map();
  model.traverse(node=>{if(node.isBone)bones.set(node.name,node);});
  rig.rigBinding.resetCorePose();
  const mirror=bones.get("UpperArm_L").position.x*rig.leftShoulder.position.x<0;
  const stages=Object.entries(channels).map(([name,sources])=>{
    const bone = bones.get(name);
    const drivers=sources.map(key=>rig[mirror ? key.replace(/^(left|right)/,k=>k==="left"?"right":"left") : key]);
    return {bone,drivers,bind:bone.quaternion.clone(),neutral:drivers.map(d=>d.quaternion.clone().invert())};
  });
  const effects=new Set([rig.smearArc,rig.voidStunGroup,rig.burnoutGroup,rig.fusedHandOrb,rig.leftHandOrb,rig.rightHandOrb]);
  rig.root.traverse(node=>{
    if(!node.isMesh&&!node.isLine&&!node.isPoints)return;
    for(let n=node;n;n=n.parent)if(effects.has(n))return;
    node.visible=false;
  });
  // Legacy body silhouettes must not reappear during dash.
  rig._spawnAfterimage=()=>{};
  const mounts=[[mirror?"R":"L",rig.leftHandOrb],[mirror?"L":"R",rig.rightHandOrb]].map(([side,orb])=>{
    const socket=model.getObjectByName("Socket_Cast_"+side);
    const original=orb.parent;
    const holder=new T.Group();
    socket.add(holder);
    holder.add(orb);
    return {socket,holder,orb,original};
  });
  const q=new T.Quaternion(), delta=new T.Quaternion(), scale=new T.Vector3(), a=new T.Vector3(), b=new T.Vector3();
  const bodyHeight=model.userData.characterProfile.height;
  return {
    root, model, bones,
    update(actor, hidden) {
      root.visible=!hidden;
      root.position.set(rig.root.position.x,actor.pos[1],rig.root.position.z);
      root.rotation.y=rig.root.rotation.y;
      root.scale.setScalar(Number.isFinite(actor.body_height)&&actor.body_height>0
        ? actor.body_height/bodyHeight : LEGACY_SCALE*(actor.scale??1));
      for(const {bone,drivers,bind,neutral} of stages){
        q.identity();
        for(let i=0;i<drivers.length;i++)q.multiply(delta.copy(drivers[i].quaternion).multiply(neutral[i]));
        bone.quaternion.multiplyQuaternions(q,bind);
      }
      for(const {socket,holder} of mounts){
        socket.getWorldScale(scale);
        holder.scale.setScalar(rig.root.scale.x/Math.max(.0001,scale.x));
      }
      if(rig.fusedHandOrb.visible){
        mounts[0].socket.getWorldPosition(a).lerp(mounts[1].socket.getWorldPosition(b),.5);
        rig.fusedHandOrb.position.copy(rig.chest.worldToLocal(a));
      }
    },
    clearCleave(){for(const stroke of strokes.values())stroke?.clear();},
    paintCleave(event,...args){
      if(!root.visible)return false;
      const part=event.bodyPart;
      if(!strokes.has(part)){
        const mesh=model.getObjectByName(part+"_voxel");
        if(!mesh)return false;
        strokes.set(part,bindRigPartCleaveSurface(mesh,part));
      }
      return strokes.get(part)?.paint(event,...args) ?? false;
    },
    dispose(){
      for(const {orb,original} of mounts)original.add(orb);
      root.removeFromParent();
      const geo=new Set(), mats=new Set(), skels=new Set();
      model.traverse(n=>{
        if(n.geometry)geo.add(n.geometry);
        if(n.material)mats.add(n.material);
        if(n.skeleton)skels.add(n.skeleton);
      });
      for(const item of [...geo,...mats,...skels])item.dispose();
    },
  };
}
