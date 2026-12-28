import assert from 'node:assert/strict';
import * as THREE from 'three';
import {bakeSector} from './web/tw-buildings/city/bake.mjs';
import {CITY_SEM,CITY_ROLE_SEM} from './web/tw-buildings/city/palette.mjs';
import {ManualPartTransactionPort} from './research/vw_636/manualPartTransaction.mjs';
import {UvAnchorTransactionAdapter,DEFAULT_ROLE_UV_ANCHOR} from './research/vw_187/uvAnchorTransactionAdapter.mjs';
import {resolveMaterialFamilyOption} from './research/vw_659/manualMaterialFamilyCatalog.mjs';
import {raycastSurfaceHost,resolveGridlessPlacement,createBoundSurfaceHost} from './research/vw_636/gridlessSurfaceHost.mjs';
import {partitionWallRectOpenings} from './web/tw-buildings/city/profile-opening/wallRectOpeningPartition.mjs';
const tests=[];
function run(name,fn){try{const r=fn();console.log(name,JSON.stringify(r));tests.push([name,r]);}catch(e){console.log(name,'ERROR',e.message);tests.push([name,{error:e.message}]);}}
const maxdiff=(a,b)=>Math.max(...a.map((v,i)=>Math.abs(v-b[i])));
const get=(ps,key='aUv')=>{const g=bakeSector(ps);try{return Array.from(g.geometry.attributes[key].array)}finally{g.geometry.dispose()}};
const spec=(id,role='wood',extra={})=>({id,role,color:0x995533,origin:[0,0],widthM:2,height:3,depthM:.2,baseY:0,yawRad:.4,lod:'detail',...extra});
run('B real port move and undo localUV',()=>{
 let board=new ManualPartTransactionPort(),ad=new UvAnchorTransactionAdapter(board);
 ad.create(spec('manual/a'));
 const start=get(ad.partsForBake());const orig=board.get('manual/a');
 board.move('manual/a',{dxM:3.125,dzM:2.75,dyM:1.5});
 const moved=get(ad.partsForBake()); const actualMoved=get(board.list().map(r=>r.part));
 ad.undo(); const undo=board.get('manual/a'),anchor=ad.getUvAnchor('manual/a'),post=get(ad.partsForBake());
 return {moveDiff:maxdiff(start,moved),directBoardDiff:maxdiff(moved,actualMoved),sameRestoredRecord:orig===undo,anchorAfterUndo:anchor,anchorShouldBe:'local',uvAfterUndoDiff:maxdiff(start,post),historyDepth:board.historyDepth};
});
run('B anchor mutation bypasses authority/revision and stale preview',()=>{
 let board=new ManualPartTransactionPort(),ad=new UvAnchorTransactionAdapter(board);ad.create(spec('manual/a','concrete'));
 const draft=board.previewMove('manual/a',{dxM:1,dzM:0,dyM:0}),rev0=board.revision,ver0=board.get('manual/a').version;
 ad.setUvAnchor('manual/a','local');const rev1=board.revision,ver1=board.get('manual/a').version;
 const rec=draft.commit(); let undo=ad.undo();
 return {rev0,rev1,ver0,ver1,staleDraftCommitted:rec.part.origin,undoUndo:undo,boardOriginAfterAdapterUndo:board.get('manual/a').part.origin,anchorAfterUndo:ad.getUvAnchor('manual/a')};
});
run('B restore disconnected archive / actual valid role coverage',()=>{
 let b=new ManualPartTransactionPort(),ad=new UvAnchorTransactionAdapter(b);ad.create(spec('manual/a','wood',{uvAnchor:'world'}));let archived=ad.serialize();
 let another=new UvAnchorTransactionAdapter(b),parsed=UvAnchorTransactionAdapter.restoreAnchors(archived);
 let unknown=Object.keys(CITY_ROLE_SEM).filter(r=>!(r in DEFAULT_ROLE_UV_ANCHOR));
 b.create(spec('manual/b','bark'));let error;try{another.partsForBake()}catch(e){error=e.message}
 return {archived:parsed.get('manual/a'),newAdapterAnchor:another.getUvAnchor('manual/a'),unknownRoleCount:unknown.length,error};
});
const wall={id:'w',role:'concrete',color:0x999999,poly:[[0,0],[1,0],[1,4],[0,4]],z:[0,.2],origin:[0,0],yaw:0};
run('C effective materials actual UV on all+interior+exterior faces',()=>{let out={};for(const a of ['world','local']) {
 let base={...wall,origin:[4,1],yaw:.71,uvAnchor:a},u0=get([base]),uw=get([{...base,role:'wood'}]);
 for(const domain of ['all','interior','exterior']) {let p={...base,semOverride:CITY_SEM.WOOD_ACCENT,faceDomain:domain},v=get([p]),sem=get([p],'aSem');let target=v.map((_,i)=>sem[Math.floor(i/2)*4]===CITY_SEM.WOOD_ACCENT?uw[i]:u0[i]);out[a+'_'+domain]=maxdiff(v,target)}
 }return out;});
run('C real road albedo and sem guard',()=>{let r={...wall,role:'paint',id:'road'};let failures=[];for(const opts of [{albedoOverride:[1,0,0]},{semOverride:CITY_SEM.WOOD_ACCENT},{albedoOverride:[1,1,1],faceDomain:'interior'}])try{get([{...r,...opts}]);failures.push('ACCEPTED')}catch(e){failures.push(e.message)};return failures});
run('C actual rotated opening stock partition with meshes',()=>{let angle=.48,origin=[2,3],panel={hostId:'host',width:4,height:3,thickness:.3,role:'concrete',origin,yaw:angle,baseY:0};let result=partitionWallRectOpenings(panel,[{id:'window',u0:1.5,u1:2.5,v0:1,v1:2}]);let parts=result.parts??result;let baked=bakeSector(parts.map(p=>({...p,semOverride:CITY_SEM.WOOD_ACCENT,faceDomain:'exterior'})));let mesh=new THREE.Mesh(baked.geometry,new THREE.MeshBasicMaterial({side:THREE.DoubleSide}));mesh.updateMatrixWorld(true);let c=Math.cos(angle),s=Math.sin(angle);const ray=(x,y)=>new THREE.Raycaster(new THREE.Vector3(origin[0]+c*x+s*2,y,origin[1]-s*x+c*2),new THREE.Vector3(-s,0,-c)).intersectObject(mesh).length;let out={hole:ray(0,1.5),wall:ray(-1.2,1.4),parts:parts.length};baked.geometry.dispose();mesh.material.dispose();return out});
run('D family cap and real geometery',()=>{let out=[];for(const n of [9,1000,1000.01,0,1e-12]){try{let opt=resolveMaterialFamilyOption('concrete',{depthM:n});let b=new ManualPartTransactionPort();try{let rec=b.create(spec('manual/d',opt.role,{depthM:opt.depthM}));out.push([n,'accepted',rec.part.meta.depthM,rec.part.z]);}catch(e){out.push([n,'catalog accepted, actual port rejected',e.message])}}catch(e){out.push([n,'catalog rejected',e.message])}}return out;});
run('E previous pathological finite input guard',()=>raycastSurfaceHost([0,1e308,0],[0,-1,0],{y:-1e308,minX:-10,maxX:10,minZ:-10,maxZ:10}));
run('E rotated host false positive vs real geometry; forged provenance',()=>{let phi=Math.PI/4,host=createBoundSurfaceHost({hostId:'manual/slab',version:1,y:.2,minX:-2,maxX:2,minZ:-1,maxZ:1,yawRad:phi});let board=new ManualPartTransactionPort();let rec=board.create(spec('manual/slab','concrete',{widthM:4,height:.2,depthM:2,yawRad:phi}));let geo=bakeSector([rec.part]).geometry;let mesh=new THREE.Mesh(geo,new THREE.MeshBasicMaterial({side:THREE.DoubleSide}));mesh.updateMatrixWorld(true);let pt=[2,8,2],dir=[0,-1,0],r=resolveGridlessPlacement(pt,dir,host,{expectedHostId:rec.part.id,expectedVersion:1});let actual=new THREE.Raycaster(new THREE.Vector3(...pt),new THREE.Vector3(...dir)).intersectObject(mesh).length;geo.dispose();mesh.material.dispose();
 let forged=resolveGridlessPlacement([0,8,0],dir,{hostId:'absent',version:77,minX:-1,maxX:1,minZ:-1,maxZ:1,y:6},{expectedHostId:'absent',expectedVersion:77});return {boundCandidate:r,actualHits:actual,forged};
});
run('B explicit non-default anchor lost after unrelated genuine move + adapter undo',()=>{
 const b=new ManualPartTransactionPort(),a=new UvAnchorTransactionAdapter(b);a.create(spec('manual/explicit','wood',{uvAnchor:'world'}));const before=get(a.partsForBake());b.move('manual/explicit',{dxM:4,dzM:0,dyM:1});a.undo();return {revision:b.revision,historyDepth:b.historyDepth,anchorAfterUndo:a.getUvAnchor('manual/explicit'),effective:a.partsForBake()[0].uvAnchor,actualRestoredUvDiff:maxdiff(before,get(a.partsForBake()))}
});
run('B copy unsupported true source mutates board then throws',()=>{
 const b=new ManualPartTransactionPort(),a=new UvAnchorTransactionAdapter(b);b.create(spec('manual/bark','bark'));let rev=b.revision;try{a.copy('manual/bark','manual/bark-copy',[2,0]);return 'unexpected'}catch(e){return {error:e.message,before:rev,after:b.revision,copyNowExists:b.has('manual/bark-copy')}}
});
run('D exact real transaction cap',()=>{let out=[];for(const n of [499.99,500,500.01]){let opt=resolveMaterialFamilyOption('wood',{depthM:n});let b=new ManualPartTransactionPort();try{let rec=b.create(spec('manual/cap',opt.role,{depthM:n}));out.push([n,rec.part.meta.depthM]);}catch(e){out.push([n,e.message])}}return out;});
