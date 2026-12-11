// Read-only showroom. These display poses do not simulate combat or hitboxes.
import * as THREE from "three";
import { makeVoxelActor } from "./voxel_models/index.js";
const roster = [
  ["gojo_satoru","五条悟"], ["ryomen_sukuna","两面宿傩"],
  ["mahoraga","魔虚罗"], ["merged_beast_agito","颚吐"],
  ["yuta_okkotsu","乙骨忧太",true], ["rika","里香",true],
];
const stage=document.querySelector("#stage"), status=document.querySelector("#status");
const controls=document.querySelector("#actors"), pose=document.querySelector("#pose");
const scene=new THREE.Scene(), camera=new THREE.OrthographicCamera(-2,2,2,-2,.01,50);
scene.background=new THREE.Color("#21314d");
scene.add(new THREE.HemisphereLight(0xf0f6ff,0x8c9cbf,2.1));
const sun=new THREE.DirectionalLight(0xfff1de,2.5);sun.position.set(-4,7,6);scene.add(sun);
const rim=new THREE.DirectionalLight(0x9caeff,1.7);rim.position.set(3,3,-5);scene.add(rim);
const floor=new THREE.Mesh(new THREE.CircleGeometry(1,64),new THREE.MeshStandardMaterial({color:0x3b5474}));
floor.rotation.x=-Math.PI/2;floor.position.y=-.01;scene.add(floor);
const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));stage.append(renderer.domElement);
const models=new Map();let root, bound, joints=[], side=false, started=0, activeId="";
const target=new THREE.Vector3(), motion=new THREE.Quaternion();
function frame(now=0){
  if(!root)return;
  if(!started)started=now;
  for(const {bone,base,axis} of joints){
    bone.quaternion.copy(base);
    if (pose.getAttribute("aria-pressed")==="true") {
      bone.quaternion.multiply(motion.setFromAxisAngle(axis,Math.sin((now-started)*.004)*.33));
    }
  }
  const aspect=stage.clientWidth/Math.max(1,stage.clientHeight), h=Math.max(bound.y*.64,Math.max(bound.x,bound.z)*.72/aspect);
  camera.left=-aspect*h;camera.right=aspect*h;camera.top=h;camera.bottom=-h;camera.updateProjectionMatrix();
  camera.position.set(side?-8:-4,target.y+1.05,side?0:7);
  camera.lookAt(target);renderer.render(scene,camera);
}
function select([id,label,previewOnly]){
  if(root){for(const {bone,base} of joints)bone.quaternion.copy(base);scene.remove(root);}
  root=models.get(id);
  if(!root){root=makeVoxelActor(id);if(!root)throw Error("Unknown voxel preset "+id);models.set(id,root);}
  scene.add(root);root.updateMatrixWorld(true);
  const bounds=new THREE.Box3().setFromObject(root,true);
  bound=bounds.getSize(new THREE.Vector3());bounds.getCenter(target);
  floor.scale.setScalar(Math.max(.48,bound.y*.31));
  joints=[];
  const axes={Jaw:[1,0,0],Forearm_R:[1,0,0],HeadWingUpper_L:[1,0,0],TailHead:[0,1,0],AdaptationWheel:[0,1,0]};
  for(const [name,axis] of Object.entries(axes)){
    const bone=root.getObjectByName(name);
    if(bone?.isBone)joints.push({bone,base:bone.quaternion.clone(),axis:new THREE.Vector3(...axis)});
  }
  activeId=id;started=0;
  for(const b of controls.children)b.setAttribute("aria-pressed",String(b.dataset.preset===id));
  status.textContent=label+(previewOnly?" · 仅预览，未接入战斗":" · 战场外观");
  frame();
}
for(const record of roster){
  const button=document.createElement("button");button.textContent=record[1];button.dataset.preset=record[0];
  button.type="button";button.onclick=()=>select(record);controls.append(button);
}
pose.onclick=()=>{pose.setAttribute("aria-pressed",String(pose.getAttribute("aria-pressed")!=="true"));started=0;frame();};
document.querySelector("#rotate").onclick=e=>{side=!side;e.currentTarget.textContent=side?"返回斜视":"转到侧面";frame();};
new ResizeObserver(()=>{renderer.setSize(stage.clientWidth,stage.clientHeight,false);frame();}).observe(stage);
function loop(now){requestAnimationFrame(loop);if(pose.getAttribute("aria-pressed")==="true")frame(now);}
renderer.setSize(stage.clientWidth,stage.clientHeight,false); select(roster[0]);requestAnimationFrame(loop);
window.__VOXEL_SHOWROOM__={get preset(){return activeId;},get bones(){let count=0;root?.traverse(o=>{if(o.isBone)count++;});return count;},get joints(){return Object.fromEntries(joints.map(({bone})=>[bone.name,bone.quaternion.toArray()]));}};
