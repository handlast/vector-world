import assert from 'node:assert/strict';
import * as THREE from '../character-voxel/vendor/three.module.min.js';
import {catalog} from './catalog.mjs';
assert.equal(catalog.length, 9);
for(const [label,make,kind,act] of catalog){
 const m=make(THREE,kind),other=make(THREE,kind);
 assert(m.root.isObject3D && m.root!==other.root,kind+' instance isolation');
 assert(m.mesh.isSkinnedMesh,kind+' SkinnedMesh');
 assert(m.mesh.skeleton.bones.length>=4,kind+' skeleton');
 const g=m.mesh.geometry;
 const s=g.getAttribute('skinWeight'), ids=g.getAttribute('skinIndex');
 assert.equal(s.count,g.getAttribute('position').count);assert.equal(ids.count,s.count);
 for(let i=0;i<s.count;i++){
   assert(Math.abs(s.getX(i)+s.getY(i)+s.getZ(i)+s.getW(i)-1)<1e-4,kind+' normalized skin weight');
   assert(s.getX(i)===0||ids.getX(i)<m.mesh.skeleton.bones.length,kind+' bone index');
 }
 m.root.updateMatrixWorld(true); const a=new THREE.Box3().setFromObject(m.root);
 const posed=()=>{m.root.updateMatrixWorld(true);m.mesh.skeleton.update();return m.mesh.skeleton.boneMatrices.slice()};
 const before=posed();
 for(const t of [.29,.68,1.3]){m.update(t,act);const matrix=posed();assert(matrix.every(Number.isFinite),kind+' finite pose');}
 assert(before.some((v,i)=>Math.abs(v-m.mesh.skeleton.boneMatrices[i])>1e-5),kind+' animated bones');
 assert(!a.isEmpty(),kind+' rest bounds');m.dispose();other.dispose();
 console.log(label, m.mesh.skeleton.bones.length, 'bones', s.count, 'vertices');
}
