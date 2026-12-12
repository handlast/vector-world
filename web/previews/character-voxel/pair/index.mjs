import yuta from './yuta-six-heads.mjs';
import rika from './rika-backtail.mjs';
import {bindVoxelParts} from './rigid-skin.mjs';
import {mergeGeometries} from '../vendor/utils/BufferGeometryUtils.js';
export function createPair(T,kind){
 if(!['yuta','rika'].includes(kind)) throw Error('Unknown pair slot');
 const src=(kind==='yuta'?yuta:rika)();
 const root=bindVoxelParts(src);
 const parts=root.children.filter(o=>o.isSkinnedMesh), rig=parts[0].skeleton;
 const mesh=new T.SkinnedMesh(mergeGeometries(parts.map(o=>o.geometry)),parts[0].material);
 mesh.name=kind+'_skin';mesh.castShadow=true;mesh.frustumCulled=false;
 for(const p of parts){root.remove(p);p.geometry.dispose();}
 src.traverse(n=>n.geometry?.dispose());
 root.add(mesh);mesh.bind(rig,new T.Matrix4());
 const bones=Object.fromEntries(rig.bones.map(b=>[b.name,b]));
 const pose=rig.bones.map(b=>[b,b.rotation.clone(),b.position.clone()]);
 function update(t,action='idle'){
  for(const [b,r,p] of pose){b.rotation.copy(r);b.position.copy(p)}
  const w=t*Math.PI*2/(action==='idle'?2:1.2), a=Math.sin(w), b=Math.sin(w-.5), k=action==='attack'?Math.sin(w*.5)**4:0;
  const turn=(name,x=0,y=0,z=0)=>{const r=bones[name].rotation;r.x+=x;r.y+=y;r.z+=z};
  if(kind==='yuta'){
   turn('Torso',.02*a+.20*k,-.58*k);turn('Head',-.015*a-.10*k,.035*b+.43*k);
   turn('UpperArm_L',-.06+.03*b-1.33*k,-.13*k,.02+.16*k);turn('Forearm_L',-.09-.035*a-.36*k,.02,.1*k);
   turn('UpperArm_R',.04-.03*b+.4*k,-.3*k,-.06-.24*k);turn('Forearm_R',-.15+.04*a-.65*k);
  }else{
   bones.Hips.position.y+=.022*a+.09*k;
   turn('Torso',.035*a+.19*k,.04*b);turn('Head',-.05*b-.29*k,.06*a);turn('Jaw',.065*a+.45*k);
   for(const [i,j] of ['Tail','TailMid','TailCurve','TailTip'].entries()) turn(j,.065*Math.sin(w-i*.62),.13*Math.cos(w-i*.7));
   for(const s of [-1,1]){const n=s<0?'R':'L';turn('UpperArm_'+n,.07*b-.59*k,0,s*(.045*a+.33*k));turn('Forearm_'+n,.045*a-.29*k,0,-s*.25*k);turn('Hand_'+n,.05*b+.28*k);
    for(let i=0;i<4;i++)turn('Claw'+i+'_'+n,.11*Math.sin(w+i*.4)+.25*k);
   }
  }
  root.updateMatrixWorld(true);rig.update();
 }
 return {root,mesh,bones,update,dispose(){mesh.geometry.dispose();mesh.material.dispose();rig.dispose()}};
}
