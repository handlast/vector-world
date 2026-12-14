import * as THREE from "three";
import {sampleCorridorPose} from "./corridor_walkthrough.js";
import {buildScrambleSurfaces} from "./scramble_surfaces.js";

const load = async (path)=>{
  const response = await fetch(path);
  if (!response.ok) throw new Error("涩谷路口预览数据读取失败："+path);
  return response.json();
};
const [layout,curbGeometry,exportedAllocations]=await Promise.all([
  load("./scramble_source_layout.json"),
  load("./street_curb_preview_geometry.json"),
  load("./facades/exported_frontage_allocations.json"),
]);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xa3b5c4);
const renderer = new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = .92;
renderer.setPixelRatio(Math.min(1.5, devicePixelRatio));
document.body.prepend(renderer.domElement);

const sun = new THREE.DirectionalLight(0xffedcf,2.1);
sun.position.set(-52,80,30);
scene.add(sun,new THREE.HemisphereLight(0xddeeff,0x9f9783,1.6));
const {blockGroup,decorated,curbPreview,oldWalkway,roadBump} =
  buildScrambleSurfaces(scene, layout, curbGeometry, exportedAllocations);
const camera=new THREE.OrthographicCamera(-60,60,44,-44,.1,460);
const walkCamera = new THREE.PerspectiveCamera(53,1,.15,300);
const urlParams=new URLSearchParams(location.search);
if (urlParams.get("hud")==="0") document.body.classList.add("hide-hud");
const parseVec3=raw=>raw?raw.split(",").map(Number):null;
const customCam=parseVec3(urlParams.get("cam")), customLook=parseVec3(urlParams.get("look"));
const customV=Number(urlParams.get("v"));
const fixedCorridorT = urlParams.has("t") ? Number(urlParams.get("t")) : null;
let view=urlParams.get("view")||"oblique", showFacades=true;
let corridorT = Number.isFinite(fixedCorridorT) ? fixedCorridorT : 0;
let rafId = null;
let lastFrameMs = 0;
const walkBadge = document.querySelector("#walk-badge");

function renderCurrent(){
 const aspect=innerWidth/innerHeight;
 const v=(Number.isFinite(customV)&&customV>0)?customV:Math.max(43,65/aspect);
 camera.top=v; camera.bottom=-v; camera.left=-v*aspect;camera.right=v*aspect;
 camera.position.set(...(customCam&&view==="oblique"?customCam:(view==="plan" ? [0,143,0] : [57,92,69])));
 camera.up.set(...(view==="plan" ? [0,0,-1] : [0,1,0]));
 camera.lookAt(...(customLook&&view==="oblique"?customLook:[0,0,0]));
 walkCamera.aspect=aspect;
 walkCamera.position.set(...(customCam&&view==="street"?customCam:[14,10.8,21]));
 walkCamera.lookAt(...(customLook&&view==="street"?customLook:[0,12,-22]));
 if(view==="road"){
   walkCamera.position.set(13.4,1.66,16.8);
   walkCamera.lookAt(-1.7,-2.2,5.4);
 }
 if(view==="corridor"){
   const pose = sampleCorridorPose(corridorT);
   walkCamera.position.set(...pose.pos);
   walkCamera.lookAt(...pose.look);
   if(walkBadge){
     walkBadge.style.display="block";
     walkBadge.textContent=`沿街漫游 · ${pose.label}`;
   }
 } else if(walkBadge){
   walkBadge.style.display="none";
 }
 walkCamera.updateProjectionMatrix();
 blockGroup.visible=view!=="plan";
 for(const entry of decorated) entry.mesh.material=showFacades?entry.styled:entry.base;
 const toggle=document.querySelector("#facade-switch");
 toggle.setAttribute("aria-pressed",String(showFacades));
 toggle.textContent=showFacades?"立面：开":"立面：关";
 toggle.disabled=view==="plan";
 document.querySelector(".north").hidden=view!=="plan";
 for(const b of document.querySelectorAll("[data-view]"))b.setAttribute("aria-pressed",String(b.dataset.view===view));
 camera.updateProjectionMatrix();
 renderer.setSize(innerWidth,innerHeight,false);
 const usePerspective = view==="street"||view==="road"||view==="corridor";
 renderer.render(scene,usePerspective?walkCamera:camera);
 document.body.dataset.ready=view;
 document.body.dataset.crosswalkRampEndpoints=String(curbGeometry.crosswalk_endpoints.length);
 document.body.dataset.pilotFacades=String(new Set(decorated.map(f=>f.source_key)).size);
}

function stopWalkLoop(){
 if(rafId!==null){cancelAnimationFrame(rafId);rafId=null;}
}

function tickWalk(now){
 if(view!=="corridor"||Number.isFinite(fixedCorridorT)){stopWalkLoop();return;}
 if(lastFrameMs>0){
   const dt=Math.min(.1,(now-lastFrameMs)/1000);
   corridorT=(corridorT+dt/18)%1;
 }
 lastFrameMs=now;
 renderCurrent();
 rafId=requestAnimationFrame(tickWalk);
}

function draw(next=view){
 view=next;
 stopWalkLoop();
 renderCurrent();
 if(view==="corridor"&&!Number.isFinite(fixedCorridorT)){
   lastFrameMs=0;
   rafId=requestAnimationFrame(tickWalk);
 }
}

// Deterministic scrub hook for automated corridor walkthrough capture
window.__setCorridorT = (t)=>{
 stopWalkLoop();
 view="corridor";
 corridorT=Math.max(0,Math.min(1,Number(t)||0));
 renderCurrent();
};

for(const b of document.querySelectorAll("[data-view]")) b.addEventListener("click",()=>draw(b.dataset.view));
document.querySelector("#facade-switch").addEventListener("click",()=>{showFacades=!showFacades;draw();});
document.querySelector("#street-curb-switch").addEventListener("click",event=>{
 curbPreview.visible=!curbPreview.visible;
 oldWalkway.forEach(mesh=>{mesh.visible=!curbPreview.visible;});
 event.currentTarget.setAttribute("aria-pressed",String(curbPreview.visible));
 event.currentTarget.textContent=curbPreview.visible?"实体路缘：开":"实体路缘：关";
 draw();
});
document.querySelector("#road-relief-switch").addEventListener("click",event=>{
 roadBump.value=1-roadBump.value;
 event.currentTarget.setAttribute("aria-pressed",String(Boolean(roadBump.value)));
 event.currentTarget.textContent=roadBump.value?"路面凹凸：开":"路面凹凸：关";
 draw();
});
window.addEventListener("resize",()=>draw());
draw();
