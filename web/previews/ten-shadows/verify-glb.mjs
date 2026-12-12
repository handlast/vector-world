import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import * as T from '../character-voxel/vendor/three.module.min.js';
import {GLTFLoader} from '../character-voxel/vendor/loaders/GLTFLoader.js';
import {catalog} from './catalog.mjs';
const loader=new GLTFLoader();
const select = new Set(process.argv.slice(2));
for(const [,create,kind] of catalog) {
 if(select.size && !select.has(kind))continue;
 const buf=await readFile(new URL('./glb/'+kind+'.glb',import.meta.url));
 const gltf=await loader.parseAsync(buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength),'');
 const model=create(T,kind), meshes=[];
 gltf.scene.traverse(n=>{if(n.isSkinnedMesh) meshes.push(n)});
 assert.equal(meshes.length,1,kind);
 assert.equal(meshes[0].skeleton.bones.length,model.mesh.skeleton.bones.length,kind);
 assert(gltf.animations.length>=1,kind);
 const bones=meshes[0].skeleton.bones;
 const mixer=new T.AnimationMixer(gltf.scene);
 const action=mixer.clipAction(gltf.animations.at(-1));action.play();mixer.setTime(.15);
 const snapshot=JSON.stringify(bones.map(b=>[...b.quaternion.toArray(),...b.position.toArray()]));
 mixer.setTime(.55);assert.notEqual(JSON.stringify(bones.map(b=>[...b.quaternion.toArray(),...b.position.toArray()])),snapshot,kind);
 model.dispose();console.log(kind,'round trip OK');
}
