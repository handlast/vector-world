import {pathToFileURL} from 'node:url';
const root=process.argv[2],base=process.argv[3],get=async p=>import(pathToFileURL(p).href);
const {ManualPartTransactionPort:P}=await get(root+'/research/vw_636/manualPartTransaction.mjs');
const {bakePanelFamily:bake}=await get(root+'/tools/creative_corner/material_panel_family.mjs');
const {worldOpeningToPanelLocal:op}=await get(base+'/1/checkout/research/vw_night_fix_0201_p2/panelLocalOpening.mjs');
const T=await get(root+'/web/vendor/three/build/three.module.min.js');
let rows=[];
for(let yaw of [0,.37,Math.PI/2]){
 let p=new P('wall');p.create({id:'wall/a',role:'tile',widthM:4,height:3,depthM:.12,baseY:2,yawRad:yaw,origin:[3,4],construction:'solid'});
 const wall=p.get('wall/a').part;
 const baseRecipe={unitWidthM:'span',unitHeightM:'span',gapXM:0,gapYM:0,staggerFraction:0};
 const correct={x0:-.5,x1:.5,y0:2.3,y1:3.5};
 const worldX=[-.5,.5].map(u=>wall.origin[0]+Math.cos(yaw)*u);
 let pred=null,err=null;
 try{pred=op({wallId:wall.id,widthM:4,heightM:3,thicknessM:.12,centerXM:3,baseYM:2,yawRad:yaw},{shape:'rect',xMinM:Math.min(...worldX),xMaxM:Math.max(...worldX),yMinM:2.3,yMaxM:3.5})}catch(e){err=e.message}
 function hits(opening){let g=bake(wall,{...baseRecipe,opening}).geometry;let mat=new T.MeshBasicMaterial({side:T.DoubleSide}),mesh=new T.Mesh(g,mat);mesh.updateMatrixWorld(true);let result=[0,.48,.6].map(u=>{let z=wall.z[1]+1,o=new T.Vector3(3+Math.cos(yaw)*u+Math.sin(yaw)*z,2.9,4-Math.sin(yaw)*u+Math.cos(yaw)*z),d=new T.Vector3(-Math.sin(yaw),0,-Math.cos(yaw));return new T.Raycaster(o,d,0,3).intersectObject(mesh).length});g.dispose();mat.dispose();return result}
 rows.push({yaw,localRayU:[0,.48,.6],correctHits:hits(correct),candidateHits:pred?hits({x0:pred.uMin-2,x1:pred.uMax-2,y0:pred.vMin+2,y1:pred.vMax+2}):null,candidateWidth:pred?.widthM,error:err})
}
console.log(JSON.stringify(rows,null,2))
