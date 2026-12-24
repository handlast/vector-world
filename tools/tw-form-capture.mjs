// Export the actual arrays, materials and matrix from both render paths for EGL QA.
import {registerHooks} from 'node:module';import {readFile,writeFile} from 'node:fs/promises';import {createHash} from 'node:crypto';
const web=new URL('../web/',import.meta.url),dir=new URL('tw-buildings/',web);registerHooks({resolve(s,c,next){return s==='three'?{url:new URL('vendor/three/build/three.module.min.js',web).href,shortCircuit:true}:next(s,c)}});
const THREE=await import('three'), {VectorArenaRenderer}=await import(new URL('vector_renderer.js',web)), {surfaceData,installSurface}=await import(new URL('surface-preview.js',dir));
const {compose}=await import(new URL('form/layout.mjs',dir)), {bake}=await import(new URL('form/mesh.mjs',dir)),{frameCamera}=await import(new URL('form/camera.mjs',dir));
const json=async p=>JSON.parse(await readFile(new URL(p,dir))),name=process.argv[2],seed=Number(process.argv[3]||11),entry=(await json('manifest.json')).find(i=>i.id===name),src=(await json('form/sources.json')).find(i=>i.id===name);
const cam=new THREE.PerspectiveCamera(45,1.6,.02,800);frameCamera(cam,src);
const raw=await readFile(new URL(name+'.vec1',dir)),world=new VectorArenaRenderer(new THREE.Scene()),l=world.envLayer;
world.applyBinaryFrame(raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.length),'tw-building-preview');
for(const m of [l.fillMaterial,l.outlineMaterial])m.uniforms.uFlattenGround.value=0;
const surf=installSurface(l,entry,surfaceData(l,entry,await json('surface-roles.json'),createHash('sha256').update(raw).digest('hex')),471);
const {parts}=compose(src,seed),b=bake(parts);
function collect(mesh){
 const g=mesh.geometry,m=mesh.material,attrs={},uniforms={},n=g.isInstancedBufferGeometry?g.instanceCount:1;
 for(const [name,a] of Object.entries(g.attributes))attrs[name]={dim:a.itemSize,inst:!!a.isInstancedBufferAttribute,data:Array.from(a.array.slice(0,(a.isInstancedBufferAttribute?n:a.count)*a.itemSize),x=>x/(a.normalized?255:1))};
 for(const [k,u] of Object.entries(m.uniforms)){const x=u.value;if(typeof x==='number')uniforms[k]=x;else if(x?.toArray)uniforms[k]=x.toArray();else if(x?.isTexture)uniforms[k]={w:x.image.width,h:x.image.height,data:Array.from(x.image.data)};}
 return {vertex:m.vertexShader,fragment:m.fragmentShader,defines:m.defines||{},n,indices:Array.from(g.index.array),attrs,uniforms};
}
surf.set(true);world.prepareView(cam);surf.afterPrepare();
const A=[collect(l.fillMesh)],B=[collect(b)];world.root.visible=false;world.root.visible=true;world.prepareView(cam);surf.afterPrepare();const restored=[collect(l.fillMesh)];
await writeFile(process.argv[4]||'egl-ab.json',JSON.stringify({name,A,B,restored,P:cam.projectionMatrix.elements,V:cam.matrixWorldInverse.elements,cam:cam.position.toArray()}));
