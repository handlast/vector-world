import * as THREE from './vendor/three.module.min.js';
import {catalog} from './catalog.mjs';
const target=document.querySelector('#cards'), cards=[];
const opts=new URLSearchParams(location.search);
const initialAngle=opts.has('angle')?+opts.get('angle'):0.73;
const renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,preserveDrawingBuffer:true}); renderer.setPixelRatio(1);
renderer.setClearColor(0x1c2534);
renderer.outputColorSpace=THREE.SRGBColorSpace;
renderer.toneMapping=THREE.ACESFilmicToneMapping; renderer.toneMappingExposure=1.28;
for(const [label,make,kind,act] of catalog){
  const el=document.createElement('figure');el.className='card';
  const view=document.createElement('div');view.className='canvas';
  const canvas=document.createElement('canvas');view.append(canvas);
  const cap=document.createElement('figcaption');cap.textContent=label;el.append(view,cap);target.append(el);
  const {root,update}=make(THREE,kind); const scene=new THREE.Scene();scene.add(root);
  const box=new THREE.Box3().setFromObject(root);const size=box.getSize(new THREE.Vector3());const center=box.getCenter(new THREE.Vector3());
  const d=Math.max(size.x,size.y,size.z,0.1), floorY=Math.min(0,box.min.y)-d*.018;
  const floor=new THREE.Mesh(new THREE.CircleGeometry(d*.86,40),new THREE.MeshStandardMaterial({color:0x303e50,roughness:.95}));floor.rotation.x=-Math.PI/2;floor.position.set(center.x,floorY,center.z);scene.add(floor);
  scene.add(new THREE.HemisphereLight(0xe6f2ff,0x9b7c86,2.05));
  for(const [c,i,x,y,z] of [[0xffedd8,2.65,3,5,4],[0x8ab9ff,2.0,-3,3,-4]]){const l=new THREE.DirectionalLight(c,i);l.position.set(x,y,z);scene.add(l);}
  const camera=new THREE.PerspectiveCamera(32,1,.014,d*100+10);
  const item={label,kind,scene,camera,canvas,view,center,d,update,act,angle:initialAngle,drag:false};cards.push(item);
  view.onpointerdown=e=>{view.setPointerCapture(e.pointerId);item.drag=true;item.prevX=e.clientX;};
  view.onpointermove=e=>{if(item.drag){item.angle+=(e.clientX-item.prevX)*.012;item.prevX=e.clientX;}};
  view.onpointerup=view.onpointercancel=()=>{item.drag=false;};
}
let turn=!opts.has('still'), active=false,last=0;
const btnTurn=document.querySelector('#turn'),btnAct=document.querySelector('#action');
function turnLabel(){btnTurn.textContent=turn?'暂停转台':'开启转台'}turnLabel();
btnTurn.onclick=()=>{turn=!turn;turnLabel()};btnAct.onclick=()=>{active=!active;btnAct.textContent=active?'回到待机':'播放动作'};
function loop(ms){
 requestAnimationFrame(loop);
 if(ms-last<32)return;const dt=Math.min(.1,(ms-last)/1000);last=ms;
 for(const c of cards){
  const w=c.view.clientWidth,h=c.view.clientHeight;if(!w||!h)continue;
  if(turn&&!c.drag)c.angle+=dt*.38;
  c.update?.(ms/1000,active?c.act:'idle');
  const r=c.d*1.92;
  c.camera.aspect=w/h;c.camera.updateProjectionMatrix();
  c.camera.position.set(c.center.x+Math.sin(c.angle)*r,c.center.y+c.d*.40,c.center.z+Math.cos(c.angle)*r);
  c.camera.lookAt(c.center);
  if(c.canvas.width!==w||c.canvas.height!==h){c.canvas.width=w;c.canvas.height=h;}
  renderer.setSize(w,h,false);renderer.render(c.scene,c.camera);
  const ctx=c.canvas.getContext('2d');ctx.drawImage(renderer.domElement,0,0);
 }
 document.documentElement.dataset.ready=String(cards.length);
}
requestAnimationFrame(loop);
