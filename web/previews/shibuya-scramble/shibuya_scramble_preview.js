import * as THREE from "three";
import {createStreetCurbPreviewMesh} from "./surfaces/street_curb_preview_mesh.js";
import {roadSurfaceReliefMaterial} from "./surfaces/road_surface_relief_material.js";
import {attachFacadeCornerNormals} from "./facades/facade_corner_normals.js";
import {facadeProfileFor} from "./facades/facade_profiles.js";
import {facadeShaderMaterial} from "./facades/facade_shader_material.js";
import {QFRONT_QS_EYE_SPEC, QFRONT_SOURCE_KEY, attachEmptyFrontageArcU, attachQfrontScrambleArcU} from "./facades/qfront_scramble_arc.js";
import {MAGNET_FORUM_VISION_SPEC, MAGNET_SOURCE_KEY, attachMagnetCornerSwU} from "./facades/magnet_corner_sw.js";
import {STREET_COMMERCIAL_STYLE_ID} from "./facades/street_commercial_template.js";
import {resolveExportedFrontageAllocations} from "./facades/exported_allocation_resolver.js";
import {sampleCorridorPose} from "./corridor_walkthrough.js";
import {buildMaterial1024LutData} from "../../shibuya_materials_lut.js";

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
const unpacked = buildMaterial1024LutData();
const material = (id,color) => new THREE.MeshStandardMaterial({
  color, roughness:unpacked[id*4]/255, metalness:unpacked[id*4+1]/255, side:THREE.DoubleSide,
});
const roadBump={value:1};
const pave=roadSurfaceReliefMaterial(unpacked,"granite",0x99958a,roadBump);
const asphalt=roadSurfaceReliefMaterial(unpacked,"asphalt",0x3c444b,roadBump);
const paint=roadSurfaceReliefMaterial(unpacked,"paint",0xe5e4d8,roadBump);
const wall=material(2,0x7a8c99), roof=material(5,0x99a6ad), sourceWall=material(2,0x8f989f);
function toShape([outer,...holes]){
 const points=ring=>ring.map(([x,z])=>new THREE.Vector2(x,-z));
 const shape=new THREE.Shape(points(outer));
 shape.holes=holes.map(ring=>new THREE.Path(points(ring)));
 return shape;
}
function surface(rings,y,mat){
 const geo=new THREE.ShapeGeometry(toShape(rings));
 geo.rotateX(-Math.PI/2);
 const mesh=new THREE.Mesh(geo,mat);mesh.position.y=y;scene.add(mesh);return mesh;
}
const [x0,z0,x1,z1] = layout.bounds;
surface([[[x0,z0],[x1,z0],[x1,z1],[x0,z1]]],-.08,pave);
for(const rings of layout.roads)surface(rings,0.,asphalt);
const curbMat=material(38,0x6d6a61);
const curbPreview=createStreetCurbPreviewMesh(curbGeometry,pave,curbMat);
scene.add(curbPreview);
const oldWalkway=layout.walkways.map(rings=>surface(rings,.009,pave));
oldWalkway.forEach(mesh=>{mesh.visible=false;});
const markGeometry=[];
for(const mark of layout.marks) {
 const [a,b,c,d] = mark.points;
 const along=new THREE.Vector2(c[0]+d[0]-a[0]-b[0],c[1]+d[1]-a[1]-b[1]).normalize();
 const station=([x,z])=>x*along.x+z*along.y;
 const quad=[a,b,d,c];
 function clip(ring, edge, side) {
   const result=[];
   for(let i=0;i<ring.length;i++){
     const p=ring[i],q=ring[(i+1)%ring.length];
     const u=side*(station(p)-edge),v=side*(station(q)-edge);
     if(u>=0)result.push(p);
     if((u>=0)!==(v>=0)){
       const t=u/(u-v);result.push(p.map((value,j)=>value+(q[j]-value)*t));
     }
   }
   return result;
 }
 const lo=Math.min(...quad.map(station)),hi=Math.max(...quad.map(station));
 const pitch=.79;
 for(let u=lo+.18;u<hi;u+=pitch){
   const strip=clip(clip(quad,u,1),u+pitch*.54,-1);
   for(let j=1;j+1<strip.length;j++){
     for(const [x,z] of [strip[0],strip[j],strip[j+1]])markGeometry.push(x,.018,z);
   }
 }
}
const marks=new THREE.BufferGeometry();
marks.setAttribute("position",new THREE.Float32BufferAttribute(markGeometry,3));
marks.computeVertexNormals();
scene.add(new THREE.Mesh(marks,paint));
const blockGroup=new THREE.Group();scene.add(blockGroup);
const decorated=[];
const exportedProfiles = resolveExportedFrontageAllocations(layout.buildings, exportedAllocations);
layout.buildings.forEach((building, partIndex) => {
 const {rings,height,exact,source_key} = building;
 const geo=new THREE.ExtrudeGeometry(toShape(rings),{depth:height,bevelEnabled:false});
 geo.rotateX(-Math.PI/2);
 const base=[roof,exact?sourceWall:wall];
 const mesh=new THREE.Mesh(geo,base);
 blockGroup.add(mesh);
 // Ordinary frontage parts resolve strictly via offline-exported part_id + source_group_id;
 // never fall back to array index, footprint area, or bare source_key for template styles.
 const exportedProfile = exportedProfiles[partIndex];
 const cornerAnchor = facadeProfileFor(source_key);
 const landmarkProfile = cornerAnchor && cornerAnchor.style !== STREET_COMMERCIAL_STYLE_ID ? cornerAnchor : null;
 const profile = exportedProfile || landmarkProfile;
 if(profile){
   attachFacadeCornerNormals(geo,rings);
   const frontageScreen=source_key===QFRONT_SOURCE_KEY ? QFRONT_QS_EYE_SPEC
     : source_key===MAGNET_SOURCE_KEY ? MAGNET_FORUM_VISION_SPEC : null;
   if(source_key===QFRONT_SOURCE_KEY) attachQfrontScrambleArcU(geo);
   else if(source_key===MAGNET_SOURCE_KEY) attachMagnetCornerSwU(geo);
   else attachEmptyFrontageArcU(geo);
   const styledRoof=material(profile.roof,profile.roofProfile?.capColor ?? profile.color);
   const styled=facadeShaderMaterial(profile,unpacked,height,frontageScreen);
   decorated.push({source_key,partIndex,mesh,base,styled:[styledRoof,styled]});
 }
});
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
