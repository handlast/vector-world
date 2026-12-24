import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { VectorArenaRenderer } from '../vector_renderer.js';

import { surfaceData, installSurface } from './surface-preview.js';

const el = id => document.getElementById(id);
const say = text => el('status').textContent = text;
const names = { lakeside_cottage:'临水小屋', gable_inn_2f:'双层旅店', alley_arch_bunting:'挂旗拱巷', overhang_bridge_tower:'挑出桥塔', breached_shrine_ruin:'破损神社' };
async function get(url) {
  const response = await fetch(url);
  if (!response.ok) throw Error(url + '：HTTP ' + response.status);
  return response;
}
async function start() {
  const canvas = document.querySelector('canvas');
  const gpu = new THREE.WebGLRenderer({canvas,antialias:true});
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x182838);
  const world = new VectorArenaRenderer(scene);
  // These are complete cubic fixtures, not the arena's flattened street grid.
  for (const mat of [world.envLayer.fillMaterial, world.envLayer.outlineMaterial]) mat.uniforms.uFlattenGround.value = 0;
  const cam = new THREE.PerspectiveCamera(45,1,.02,800);
  const orbit = new OrbitControls(cam,canvas);
  const choice = el('sample'), reset = el('reset');
  const items = await (await get('manifest.json')).json();
  for (const item of items) choice.add(new Option(names[item.id] || item.id,item.id));
  const finish=el('finish'), params=new URLSearchParams(location.search);
  if(items.some(x=>x.id===params.get('sample'))) choice.value=params.get('sample');
  if(params.get('surface')==='roles') finish.value='roles';
  let active, surface=null, roles=null, generation=0, modeGeneration=0, bytes=null;
  const describe=()=>names[active.id]+' · '+active.voxels+' 个向量块 · '+(finish.value==='roles'?'B 连续材质':'A 原版');
  async function setFinish(){
    const turn=++modeGeneration, build=generation;
    if(!active) return;
    try {
      if(finish.value==='roles' && !surface){
        const data=roles || await (await get('surface-roles.json')).json();
        if(turn!==modeGeneration || build!==generation) return;
        roles=data;
        if (!crypto.subtle) throw Error('需要 localhost 或 HTTPS 以校验原帧');
        const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
        if(turn!==modeGeneration || build!==generation) return;
        const hex=Array.from(hash,b=>b.toString(16).padStart(2,'0')).join('');
        surface=installSurface(world.envLayer,active,surfaceData(world.envLayer,active,data,hex),Math.max(...items.map(x=>x.voxels)));
      }
      surface?.set(finish.value==='roles'); draw(); say(describe());
    } catch(e) {
      if(turn!==modeGeneration || build!==generation) return;
      finish.value='original'; surface?.set(false); draw(); say('已保留 A 原版：'+e.message);
    }
  }
  function draw() { if (!active) return; world.prepareView(cam); surface?.afterPrepare(); gpu.render(scene,cam); }
  function resize() {
    const w = Math.max(1,canvas.clientWidth), h = Math.max(1,canvas.clientHeight);
    gpu.setPixelRatio(Math.min(devicePixelRatio, 2));
    gpu.setSize(w,h,false); cam.aspect=w/h; cam.updateProjectionMatrix(); draw();
  }
  function frame() {
    if (!active) return;
    const lo = new THREE.Vector3(...active.bounds.min), hi = new THREE.Vector3(...active.bounds.max);
    orbit.target.copy(lo).add(hi).multiplyScalar(.5);
    const r = hi.sub(lo).addScalar(1).length()/2;
    const dist = r*1.07/Math.sin(Math.atan(Math.tan(THREE.MathUtils.degToRad(cam.fov)/2)*Math.min(1,cam.aspect)));
    orbit.minDistance=.3; orbit.maxDistance=Math.max(70,dist*3);
    cam.position.copy(orbit.target).addScaledVector(new THREE.Vector3(1,.72,1.3).normalize(),dist);
    orbit.update(); draw();
  }
  async function load() {
    const turn=++generation, item=items.find(x=>x.id===choice.value);
    if (!item || !/^[a-z0-9_]+$/.test(item.id)) throw Error('样板标识无效');
    surface?.dispose(); surface=null; active=null; bytes=null; finish.disabled=true; world.root.visible=false; gpu.render(scene,cam); reset.disabled=true;
    say('读取 '+names[item.id]+'…');
    try {
      const packet=await (await get(item.id+'.vec1')).arrayBuffer();
      if(turn!==generation) return;
      bytes=packet;
      if (!world.applyBinaryFrame(bytes,'tw-building-preview') || world.stats.envTotal!==item.voxels)
        throw Error('建筑 VEC1 数据不完整');
      active=item; world.root.visible=true; resize(); frame(); reset.disabled=false;
      finish.disabled=false; await setFinish();
    } catch(e) { if(turn===generation) say('未能打开样板：'+e.message); }
  }
  orbit.addEventListener('change',draw); new ResizeObserver(resize).observe(canvas.parentElement);
  canvas.addEventListener('webglcontextlost',()=>say('WebGL 上下文已丢失，请刷新。'));
  finish.onchange=setFinish; reset.onclick=frame; choice.onchange=load; choice.disabled=false; await load();
}
start().catch(e=>say('无法启动 3D 预览（需要 WebGL2）：'+e.message));
