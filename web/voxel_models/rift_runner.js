// Original calibration runner. 2 cm rigid cells, one skinned draw; the
// gameplay role has no dependency on this particular portrait or costume.
import {makeKit} from "./voxel-kit.js";
import {bindVoxelParts} from "./rigid-skin.js";
import {mergeGeometries} from "../previews/character-voxel/vendor/utils/BufferGeometryUtils.js";
import {beat} from "../arena/combat_performance.js";

export function createRunner(T) {
  const {part}=makeKit({
    line:0x14172b, coal:0x292943, blue:0x383d6a, stripe:0x545b8a,
    teal:0x197e85, sea:0x53dacf, gold:0xf7a338, amber:0xb15c29,
    skin:0xc88f72, warm:0xeab692, deep:0x895860, snow:0xf0eee0,
    hair:0xc7c7c8, steel:0x8d96a8, smoke:0x52516c
  },.02);
  const source=new T.Group(); source.name="Relay";
  const hips=part(source,"Hips",[0,42,0],b=>{
    b(-8,8,-4,5,-5,5,"coal"); b(-9,9,3,5,-5,6,"line");
    b(-2,2,3,6,5,7,"steel"); b(-1,1,4,5,6,7,"gold");
  });
  const body=part(hips,"Torso",[0,5,0],b=>{
    for(let h=-1;h<24;h++){
      const w=h<8?8:h<13?9:10;
      b(-w,w,h,h+1,-5,5,h<2?"line":h>19?"stripe":"blue");
      b(-w,-w+2,h,h+1,4,6,"coal");
      const x=Math.floor(.69*h)-8;
      b(x,x+3,h,h+1,5,6,h>16?"gold":"amber"); // courier sash
      if(h>13)b(-3,3,h,h+1,-6,-5,h%3?"stripe":"teal");
    }
    b(3,7,10,17,5,6,"line"); b(4,6,13,16,6,7,"sea");
    b(-9,9,22,26,-6,6,"teal"); b(-8,7,22,24,6,8,"sea");
    b(-5,4,23,25,7,9,"teal"); b(-7,-4,23,25,7,9,"gold");
    for(let k=0;k<24;k++){
      const x=-6+Math.floor(k*.18),z=-7-Math.floor(k*.17);
      b(x,x+5,23-k,24-k,z,z+2,k>20?"gold":"teal");
    }
  });
  part(body,"Head",[0,24,0],b=>{
    b(-4,4,0,5,-3,5,"deep");b(-5,5,3,7,0,7,"skin");
    b(-7,7,6,18,-6,7,(x,y,z)=>z<2||y<8?"skin":"warm");
    b(-7,7,10,14,-5,8,"line"); b(-6,6,11,13,7,9,"amber");
    b(-6,-2,12,13,8,9,"snow"); b(-2,6,12,13,8,9,"gold");
    b(-1,1,8,10,6,8,"skin");b(-3,2,6,7,7,8,"deep");
    b(-6,6,4,6,4,8,"steel");b(-4,4,3,5,4,8,"hair");
    b(-7,7,7,18,-7,-2,"steel");b(-7,7,15,19,-6,7,"hair");
    for(let i=-6;i<6;i+=2){
      const h=19+Math.round(2*Math.cos(i*.34));
      b(i,i+2,17,h,-6,6,"hair");b(i,i+2,h-1,h,-4,6,"snow");
      b(i,i+2,16+Math.floor(Math.sin(i)),18,6,8,"snow");
    }
    for(const s of [-1,1]){
      const a=s===1?6:-8;
      b(a,a+2,7,16,-2,3,"steel"); b(a,a+2,9,13,-1,2,"teal");
      b(a,a+2,10,12,0,1,"sea"); b(a,a+2,13,16,2,5,"hair");
      b(a,a+2,6,10,3,5,"steel");
    }
  });
  for(const s of [-1,1]){
    const side=s<0?"R":"L";
    const shoulder=part(body,"UpperArm_"+side,[s*12,20,0],b=>{
      b(-3,3,-13,3,-4,4,"blue");b(-4,4,-5,3,-5,5,s<0?"coal":"hair");
      b(-4,4,-4,-2,-5,5,s<0?"teal":"snow");b(-4,4,-6,-5,-4,5,"gold");
      b(-3,3,-12,-10,-4,4,"stripe");
    });
    const arm=part(shoulder,"Forearm_"+side,[0,-13,0],b=>{
      b(-3,3,-12,1,-3,3,"coal");
      b(-3,3,-10,-2,-4,4,s<0?"teal":"blue");
      b(-3,3,-9,-8,-4,4,"gold"); b(-1,1,-7,-3,3,5,"sea");
    });
    part(arm,"Hand_"+side,[0,-12,0],b=>{
      b(-2,2,-6,1,-3,3,"skin");b(-3,3,-4,0,-3,3,"line");
      b(-2,2,-6,-4,0,3,"warm");b(-2,2,-3,-1,3,4,"gold");
    });
    const thigh=part(hips,"Thigh_"+side,[s*5,0,0],b=>{
      b(-4,4,-19,1,-4,4,"coal");b(-4,4,-9,-7,-4,4,"stripe");
      b(-4,4,-19,-15,3,5,"blue");
    });
    const shin=part(thigh,"Shin_"+side,[0,-19,0],b=>{
      b(-3,3,-18,1,-4,4,"line"); b(-3,3,-14,-3,-4,4,"blue");
      b(-2,2,-13,-5,4,5,"teal");b(-3,3,-15,-13,-4,5,"gold");
    });
    part(shin,"Foot_"+side,[0,-18,0],b=>{
      b(-4,4,-5,-3,-5,9,"steel");b(-4,4,-3,1,-4,8,"coal");b(-4,4,-2,0,5,9,"teal");
    });
  }
  const root=bindVoxelParts(source),parts=root.children.filter(o=>o.isSkinnedMesh);
  const rig=parts[0].skeleton;
  const mesh=new T.SkinnedMesh(mergeGeometries(parts.map(o=>o.geometry)),parts[0].material);
  mesh.castShadow=true;mesh.frustumCulled=false;
  for(const p of parts){root.remove(p);p.geometry.dispose();}
  source.traverse(n=>n.geometry?.dispose());
  root.add(mesh);mesh.bind(rig,new T.Matrix4());
  return {root,mesh,bones:Object.fromEntries(rig.bones.map(b=>[b.name,b]))};
}

// The adult locomotion rig restores local transforms before each performance.
export function runnerPose(b,actor){
  const cue=actor.combat_motion;
  if(cue?.skill!=="ribbon_7000")return;
  const [load,strike,settle]=beat(cue);
  b.Torso.rotation.y+=.62*load-.78*strike-.26*settle;
  b.Torso.rotation.x+=.12*load+.16*strike;
  b.Head.rotation.y+=-.43*load+.57*strike;
  b.UpperArm_R.rotation.set(-1.12*load-1.55*strike-.81*settle,.53*load-.56*strike,-.08*load-.43*strike-.47*settle);
  b.Forearm_R.rotation.set(-1.18*load-.07*strike-.28*settle,0,.45*load);
  b.Hand_R.rotation.z=-.59*strike;
  b.UpperArm_L.rotation.x+=-.52*load+.72*strike;
  b.Forearm_L.rotation.x+=-.84*load-.55*strike;
}
