import {mkdir,writeFile} from 'node:fs/promises';
import * as T from '../character-voxel/vendor/three.module.min.js';
import {GLTFExporter} from '../character-voxel/vendor/GLTFExporter.mjs';
import {catalog} from './catalog.mjs';
globalThis.FileReader ||= class {
 readAsArrayBuffer(blob){blob.arrayBuffer().then(v=>{this.result=v;this.onloadend?.()})}
 readAsDataURL(blob){blob.arrayBuffer().then(v=>{this.result='data:'+blob.type+';base64,'+Buffer.from(v).toString('base64');this.onloadend?.()})}
};
const folder=new URL('./glb/',import.meta.url);await mkdir(folder,{recursive:true});
const select = new Set(process.argv.slice(2));
for(const [,make,kind,act] of catalog) {
 if(select.size && !select.has(kind))continue;
 const m=make(T,kind);
 const bindings=[m.root,...m.mesh.skeleton.bones].filter((b,i,o)=>o.indexOf(b)===i);
 const bind=bindings.map(n=>[n,n.position.clone(),n.quaternion.clone(),n.scale.clone()]);
 const animations=[];
 for(const [motion,duration] of [['idle',2], [act,1.2]]) {
  if(animations.some(a=>a.name===motion))continue;
  for(const [n,p,q,s] of bind){n.position.copy(p);n.quaternion.copy(q);n.scale.copy(s);}
  const times=[], out=bindings.map(()=>[[],[],[]]);
  for(let i=0;i<=duration*30;i++){const seconds=i/30;times.push(seconds);m.update(seconds,motion);
   bindings.forEach((n,j)=>{out[j][0].push(...n.position.toArray());out[j][1].push(...n.quaternion.toArray());out[j][2].push(...n.scale.toArray())});
  }
  const tracks=bindings.flatMap((n,j)=>{
   const all=[new T.VectorKeyframeTrack(n.uuid+'.position',times,out[j][0]),new T.QuaternionKeyframeTrack(n.uuid+'.quaternion',times,out[j][1]),new T.VectorKeyframeTrack(n.uuid+'.scale',times,out[j][2])];return all.filter(tr=>tr.values.some((v,i)=>Math.abs(v-tr.values[i%tr.getValueSize()])>1e-6));
  });
  if(tracks.length)animations.push(new T.AnimationClip(motion,duration,tracks).optimize());
 }
 for(const [n,p,q,s] of bind){n.position.copy(p);n.quaternion.copy(q);n.scale.copy(s);}
 m.root.updateMatrixWorld(true);
 const result=Buffer.from(await new GLTFExporter().parseAsync(m.root,{binary:true,animations}));
 const len=result.readUInt32LE(12),doc=JSON.parse(result.subarray(20,20+len));
 if(!doc.skins?.[0]?.joints?.length||!doc.animations?.length)throw Error(kind+' skeleton or animation export missing');
 await writeFile(new URL(kind+'.glb',folder),result);
 console.log(kind,result.length,doc.skins[0].joints.length,doc.animations.map(a=>a.name).join('/'));
 m.dispose();
}
