import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {VectorArenaRenderer} from '../../vector_renderer.js';
import {installSurface,surfaceData} from '../surface-preview.js';
import {compose} from './layout.mjs';import {bake,memberOnHit} from './mesh.mjs';
const el=id=>document.getElementById(id),params=new URLSearchParams(location.search);
async function request(url,type){const r=await fetch(url);if(!r.ok)throw Error(url+' '+r.status);return r[type]()}
import {frameCamera} from "./camera.mjs";
async function start(){
 const [items,manifest,roles]=await Promise.all([request('sources.json','json'),request('../manifest.json','json'),request('../surface-roles.json','json')]);
 const canvas=document.querySelector('canvas'),gpu=new THREE.WebGLRenderer({canvas,antialias:true}),scene=new THREE.Scene(),cam=new THREE.PerspectiveCamera(45,1,.02,800),orb=new OrbitControls(cam,canvas);
 scene.background=new THREE.Color(0x182838);const world=new VectorArenaRenderer(scene),layer=world.envLayer;for(const m of [layer.fillMaterial,layer.outlineMaterial])m.uniforms.uFlattenGround.value=0;
 let src,geometry,mesh,surface,token=0,seed=Number(params.get('seed')??11);if(!Number.isSafeInteger(seed))seed=11;
 const mode=el('mode'),choice=el('sample'); for(const i of items) choice.add(new Option(i.layers.length+' 层 · '+i.id,i.id));if(items.some(x=>x.id===params.get('sample')))choice.value=params.get('sample');if(params.get('mode')==='A')mode.value='A';
 function draw(){if(!src||!mesh)return;world.root.visible=mode.value==='A';mesh.visible=!world.root.visible;if(world.root.visible){world.prepareView(cam);surface.afterPrepare()}gpu.render(scene,cam)}
 function say(extra=''){el('status').textContent='种子 '+seed+' · '+geometry.parts.length+' 构件 · 已绑定 '+geometry.openings.length+' 个来源开口、'+geometry.inferred.length+' 个生成侧窗'+(geometry.unbound.length?' · 未接入：'+geometry.unbound.join(','):'')+' · 只验证预览几何，不代表可走/可破坏。'+extra}
 function build(){if(mesh){scene.remove(mesh);mesh.geometry.dispose();mesh.material.dispose();}geometry=compose(src,seed);mesh=bake(geometry.parts);scene.add(mesh);draw();say()}
 function frame(){orb.target.copy(frameCamera(cam,src));orb.update();draw()}
 function resize(){const w=Math.max(1,canvas.clientWidth),h=Math.max(1,canvas.clientHeight);gpu.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix();draw()}
 async function load(){const id=++token,item=items.find(x=>x.id===choice.value),m=manifest.find(x=>x.id===item.id),raw=await request('../'+item.id+'.vec1','arrayBuffer'),hex=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw)),x=>x.toString(16).padStart(2,'0')).join('');
 if(id!==token)return;if(hex!==item.packet||m.source!==item.source)throw Error('原建筑版本不一致');surface?.dispose();
 if(!world.applyBinaryFrame(raw,'tw-building-preview')||world.stats.envTotal!==m.voxels)throw Error('VEC1 数量不符');
 surface=installSurface(layer,m,surfaceData(layer,m,roles,hex),Math.max(...manifest.map(x=>x.voxels)));surface.set(true);src=item;build();frame();}
 choice.onchange=()=>load().catch(fail);mode.onchange=()=>{draw();say()};el('seed').onclick=()=>{if(src){seed=(seed+1)>>>0;build()}};el('reset').onclick=()=>src&&frame();orb.addEventListener('change',draw);
 canvas.ondblclick=e=>{if(!mesh?.visible)return;const r=canvas.getBoundingClientRect(),ray=new THREE.Raycaster();ray.setFromCamera({x:(e.clientX-r.left)/r.width*2-1,y:1-(e.clientY-r.top)/r.height*2},cam);const hit=ray.intersectObject(mesh)[0];say(hit?' 选中 '+memberOnHit(mesh,hit):' 未命中。')};
 new ResizeObserver(resize).observe(canvas.parentElement);resize();await load()
}
function fail(e){el('status').textContent='预览不可用：'+e.message}
start().catch(fail);
