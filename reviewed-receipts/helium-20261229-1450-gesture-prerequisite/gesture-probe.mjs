import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const root=process.env.VW_CHECKOUT,patch=process.env.VW_RECEIPT;
const get=(base,p)=>import(pathToFileURL(resolve(base,p)));
const {compileGestureStroke:compile}=await get(patch,'research/vw_1005_b1/gestureStrokeCompiler.mjs');
const {buildStrokeDraft:draft}=await get(patch,'research/vw_1005_b2/strokeConstructionRules.mjs');
const {computePathWallOpening:opening}=await get(patch,'research/vw_1005_b3/pathWallOpeningPreview.mjs');
const {runGestureBuildGate:gate}=await get(patch,'research/vw_1005_b4/gestureBuildGate.mjs');
const {ManualPartTransactionPort:P,buildManualPartFromSpec:build}=await get(root,'research/vw_636/manualPartTransaction.mjs');
const {bakeCreativeParts:bake}=await get(root,'tools/creative_corner/creative_material_consumer.mjs');
const {bakePanelFamily}=await get(root,'tools/creative_corner/material_panel_family.mjs');
const T=await get(root,'web/vendor/three/build/three.module.min.js');
const spec=(id,role,construction,widthM,origin,yawRad=0)=>({id,role,construction,widthM,height:2.4,depthM:.12,origin,baseY:0,yawRad,color:0x9a6b42});
const makeSamples=(n)=>Array.from({length:n+1},(_,i)=>({x:8*i/n,z:0}));
const line=[];
for(let n of [1,8,80,160]){
 const s=compile({samples:makeSamples(n)});let d=s.ok?draft({strokeId:'probe',compiledStroke:s,role:'tile',construction:'runningBond',thicknessM:.12,heightM:2.4}):null;
 let b=null; if(s.ok)try{let arr=s.segments.map((seg,i)=>build(spec('probe/'+i,'tile','runningBond',seg.lengthM,[(seg.start.x+seg.end.x)/2,0])));let g=bake(arr);b={children:g.totalChildren,triangles:g.geometry.index.count/3};g.geometry.dispose()}catch(e){b={error:e.message}}
 line.push({n,inputSamples:n+1,compileOK:s.ok,reason:s.reason,segments:s.segmentCount,length:s.totalLengthM,candidateChildren:d?.childCount,canonicalMappedBaking:b});
}
const roles=['wood','tile','concrete','metal','glass'],forms=['solid','slats','runningBond','precast','thinRibs','openFrame','glazedFrame'];
const combo=[];
for(let role of roles)for(let construction of forms){
 const s=compile({samples:[{x:0,z:0},{x:2,z:0}]});
 const d=draft({strokeId:'probe',compiledStroke:s,role,construction,thicknessM:.12,heightM:2.4});
 let g=bake([build(spec('probe/one',role,construction,2,[1,0]))]);
 combo.push({role,construction,candidateOK:d.ok,reason:d.reason,realCount:g.totalChildren,realTriangles:g.geometry.index.count/3,candidateCount:d.childCount,rawChildCanCreate:d.ok?(()=>{try{build(d.children[0]);return true}catch(e){return e.message}})():null});g.geometry.dispose();
}
const wallCases=[];
for(let yaw of [0,.37,Math.PI/2]){
 let p=new P('wall');p.create({id:'wall/a',role:'tile',construction:'solid',widthM:4,height:3,depthM:.12,baseY:2,yawRad:yaw,origin:[3,4]});let wall=p.get('wall/a').part,c=Math.cos(yaw),s=Math.sin(yaw);
 const world=(u,w)=>({x:3+c*u+s*w,z:4-s*u+c*w});
 const start=world(-2,0); // canonical wall left end, not center
 const host={wallId:wall.id,version:p.get('wall/a').version??1,originX:start.x,originZ:start.z,baseY:2,yawRad:yaw,widthM:4,heightM:3,thicknessM:.12};
 function sample(pathBaseY){let out=opening({hostWall:host,expectedHostVersion:host.version,pathSegment:{start:world(0,-1),end:world(0,1),baseY:pathBaseY}});
 const baseRecipe={unitWidthM:'span',unitHeightM:'span',gapXM:0,gapYM:0,staggerFraction:0};
 function hits(op){let g=bakePanelFamily(wall,{...baseRecipe,...(op?{opening:op}:{})}).geometry,mat=new T.MeshBasicMaterial({side:T.DoubleSide}),m=new T.Mesh(g,mat);m.updateMatrixWorld(true);let r=[0,.48,.6].map(u=>{let o=world(u,1);return new T.Raycaster(new T.Vector3(o.x,2.9,o.z),new T.Vector3(-s,0,-c),0,3).intersectObject(m).length});g.dispose();mat.dispose();return r}
 const correct=pathBaseY===2?{x0:-.5,x1:.5,y0:2,y1:4}:null;
 let actual;try{actual=hits(out.hasOpening?{x0:out.uMin-2,x1:out.uMax-2,y0:out.vMin+2,y1:out.vMax+2}:null)}catch(e){actual=e.message}
 return {pathBaseY,out,expectedHits:hits(correct),candidateHits:actual};
 }
 wallCases.push({yaw,pathAtHost:sample(2),pathBelow:sample(0),boardUnchanged:p.revision===1&&p.list().length===1});
}
const degenerate=compile({samples:[{x:0,z:0},{x:.1,z:0},{x:.02,z:0}]});
const badDraft=draft({strokeId:'probe',compiledStroke:{ok:true,segments:[{index:0,lengthM:-2}]},role:'concrete',construction:'solid',thicknessM:.12,heightM:2.4});
console.log(JSON.stringify({line,combo,wallCases,degenerate,badDraft,gate:gate()},null,2));
