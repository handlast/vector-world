import test from 'node:test';import assert from 'node:assert/strict';import * as T from 'three';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {floorDoorPlan,validateFloorFitGroups,validateFloorFitClearance} from './floor_door_fit.mjs';
import {doorLeafPose,previewDoorLeaf,checkDoorLeafSweep} from './door_leaf.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
const opts=b=>({expectedRevision:b.revision,expectedHead:b.historyHead}),host='corner/front',fid='corner/fit',p=b=>b.get(host).part,op=b=>p(b).meta.openings[0];
function make({yaw=0,role='wood',construction='logWall',door=true,leaf=true,open=false,wing=true,tilt=0}={}){
 const b=new Board('corner'),x=[Math.cos(yaw),-Math.sin(yaw)],z=[Math.sin(yaw),Math.cos(yaw)],pt=(u,v)=>[x[0]*u+z[0]*v,x[1]*u+z[1]*v];
 const D={id:'door',kind:'door',u0:1.15,u1:2.15,v0:0,v1:1.72,frameStyle:'none',...(leaf?{leaf:{hinge:'left',swing:1,open}}:{})};
 for(const [name,loc,width,a,ops] of [['front',[0,1.4],3.6,yaw,door?[D]:[]],['back',[0,-1.4],3.6,yaw,[]],['left',[-1.6,0],2.8,yaw+Math.PI/2,[]],['right',[1.6,0],2.8,yaw+Math.PI/2,[]]]){
  if(!wing&&name==='right')continue;
  b.create({id:'corner/'+name,role,construction,widthM:width,height:2.35,depthM:.28,baseY:.18,origin:pt(...loc),yawRad:a,tiltRad:name==='right'?tilt:0,openings:ops});
 }
 return b;
}
const fit=(b,q={})=>b.previewFloorDoorFit([0,0],{id:fid,role:'stone',height:.12,...q},opts(b)).commit();
const toggle=(b,open)=>previewDoorLeaf(b,host,'door',{...op(b).leaf,open},{...opts(b),expectedVersion:b.get(host).version}).commit();
const bake=(b,f)=>{const g=bakeCreativeParts(b.list().map(r=>r.part),{handcraftA:true});try{return f(g)}finally{g.geometry.dispose()}};
const state=b=>JSON.stringify([b.list(),b.revision,b.historyDepth,b.historyHead]),reject=(b,f,re=/FLOOR_FIT|DOOR_LEAF|STALE|CREATIVE|OPENING|FLOOR_/)=>{const s=state(b);assert.throws(f,re);assert.equal(state(b),s)};
const pos=(n,f)=>test('POS FD '+n,f),neg=(n,f)=>test('NEG FD '+n,f);
const buf=g=>({...Object.fromEntries(Object.entries(g.geometry.attributes).map(([k,v])=>[k,v.array])),index:g.geometry.index.array});
function move(g,b,from,dir,n=65){const yaw=p(b).yaw,c=Math.cos(yaw),s=Math.sin(yaw),w=compileWalkWorld(g),a=p(b).origin;let q=from??{x:a[0]+s*.9,z:a[1]+c*.9,footY:.18,bodyYaw:yaw,grounded:true};for(let i=0;i<n;i++)q=resolveWalk(w,q,{dx:dir*s*.05,dz:dir*c*.05,yaw,seconds:.05});return q;}
for(const role of ['wood','tile','stone'])for(const height of [.08,.12,.18])pos(role+' '+height+' real complete floor, threshold and closed/open passage',()=>{const b=make(),a=doorLeafPose(p(b),op(b));fit(b,{role,height});const q=doorLeafPose(p(b),op(b));assert.ok(Math.abs(q.baseY-(.18+height+.015))<1e-7);assert.ok(Math.abs(q.height+q.baseY-a.height-a.baseY)<1e-7);bake(b,g=>{assert.equal(g.children.filter(c=>c.floorThreshold).length,1);assert.ok(move(g,b,null,-1,35).blocked?.includes('/leaf_'));});toggle(b,true);bake(b,g=>{const inside=move(g,b,null,-1,35);assert.ok(inside.z<.8&&inside.grounded&&!inside.blocked);assert.ok(inside.footY>=.18+height-.03);const out=move(g,b,inside,1,35);assert.ok(out.z>1.65&&out.grounded&&!out.blocked);assert.ok(Math.abs(out.footY-.18)<1e-5);});});
pos('exact one commit, one undo both old source and full buffers',()=>{const b=make(),s=b.list(),a=bake(b,buf),h=b.historyDepth;fit(b);assert.equal(b.historyDepth,h+1);b.undo();assert.deepEqual(b.list(),s);bake(b,g=>assert.deepEqual(buf(g),a))});
pos('cancel true draft no mutation',()=>{const b=make(),s=state(b),t=b.previewFloorDoorFit([0,0],{id:fid},opts(b));assert.equal(t.parts.length,2);t.cancel();assert.throws(()=>t.commit(),/STALE/);assert.equal(state(b),s)});
pos('canonical save restores open and closed real floor and leaf all buffers',()=>{const b=make();fit(b);for(const open of [false,true]){toggle(b,open);const a=exportBoardState(b),bb=new Board('corner');assert.ok(a.ok&&!a.json.includes('/threshold'));assert.ok(importBoardState(bb,a.json,{expectedRevision:0,handcraftA:true}).ok);assert.deepEqual(bb.list().map(r=>r.part),b.list().map(r=>r.part));bake(bb,g=>bake(b,h=>assert.deepEqual(buf(g),buf(h))))}});
pos('rotated mixed ashlar walls: exact threshold aligned and real pass',()=>{const b=make({yaw:.51,role:'stone',construction:'stoneWall'});fit(b);toggle(b,true);bake(b,g=>assert.ok(move(g,b,null,-1,35).grounded&&!move(g,b,null,-1,35).blocked))});
pos('real mesh ray vertical support inside threshold and room while external ground unaffected',()=>{const b=make();fit(b);bake(b,g=>{const mesh=new T.Mesh(g.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));const ray=(x,z)=>new T.Raycaster(new T.Vector3(x,.32,z),new T.Vector3(0,-1,0),0,.16).intersectObject(mesh);const t=ray(-.15,1.4);assert.ok(t.some(h=>g.childAt(h).floorThreshold));assert.ok(ray(0,0).length);assert.equal(ray(0,2).length,0);mesh.material.dispose()})});
pos('old closed leaf default 15mm and independent floor unchanged before explicit fit',()=>{const b=make();assert.equal(doorLeafPose(p(b),op(b)).baseY,.195);b.create({id:'corner/free',role:'stone',construction:'stoneFloor',origin:[0,-.6],yawRad:0,widthM:1,depthM:.5,height:.12,baseY:.18});assert.equal(op(b).leaf.fit,undefined)});
for(const role of ['wood','tile','stone'])for(const height of [.01,.012,.02,.04])neg(role+' illegal thin fit '+height,()=>{const b=make();reject(b,()=>fit(b,{role,height}))});
for(const q of [{door:false},{leaf:false},{wing:false},{tilt:.1}])neg('unsafe unsupported room '+JSON.stringify(q),()=>{const b=make(q);reject(b,()=>fit(b))});
neg('wrong point outside room',()=>{const b=make();reject(b,()=>b.previewFloorDoorFit([5,5],{id:fid},opts(b)))});
neg('oversized step disallowed',()=>{const b=make();reject(b,()=>fit(b,{height:.20}))});
neg('arbitrary floor obstacle no automatic height claim',()=>{const b=make();b.create({id:'corner/free',role:'stone',construction:'solid',origin:[0,0],widthM:.25,depthM:.25,height:.12,baseY:.18,yawRad:0});reject(b,()=>fit(b),/FLOOR_FIT_BLOCKED/)});
neg('old independent full unadapted slab still blocked',()=>{const b=make();reject(b,()=>b.create({id:fid,role:'stone',construction:'stoneFloor',origin:[0,0],widthM:2.9,depthM:2.5,height:.12,baseY:.18,yawRad:0}),/DOOR_LEAF_SWEEP_BLOCKED/)});
neg('no duplicate fit',()=>{const b=make();fit(b);reject(b,()=>fit(b,{id:'corner/again'}))});
neg('floor cannot be independently removed or moved leaving shortened door',()=>{const b=make();fit(b);reject(b,()=>b.remove(fid));reject(b,()=>b.move(fid,{dxM:.2,dzM:0}))});
neg('host leaf cannot be removed leaving floor dependency',()=>{const b=make();fit(b);reject(b,()=>previewDoorLeaf(b,host,'door',null,{...opts(b),expectedVersion:b.get(host).version}).commit())});
neg('forged leaf rise via edit rejects reciprocal mismatch',()=>{const b=make();fit(b);reject(b,()=>previewDoorLeaf(b,host,'door',{...op(b).leaf,fit:{floorId:fid,riseM:.09}},{...opts(b),expectedVersion:b.get(host).version}).commit())});
neg('forged unlinked floor in save no writes',()=>{const b=make();fit(b);const a=JSON.parse(exportBoardState(b).json),s=state(b);a.records.find(r=>r.id===fid).part.meta.floorFit.threshold.width=1.2;assert.equal(importBoardState(b,JSON.stringify(a),{expectedRevision:b.revision}).ok,false);assert.equal(state(b),s)});
neg('actor within prospective flooring cannot be buried',()=>{const b=make();fit(b);bake(b,g=>assert.throws(()=>validateFloorFitClearance(b.list(),g,{x:0,z:0,footY:.18,bodyYaw:0}),/FLOOR_FIT_PLAYER_BLOCKED/))});
neg('new obstacle in door sweep rejected after fit',()=>{const b=make();fit(b);reject(b,()=>b.create({id:'corner/obstacle',role:'wood',construction:'solid',origin:[-.25,1.05],widthM:.15,depthM:.15,height:.22,baseY:.30,yawRad:0}),/DOOR_LEAF_SWEEP_BLOCKED/)});
neg('stale fitting draft cannot write',()=>{const b=make(),t=b.previewFloorDoorFit([0,0],{id:fid},opts(b));b.create({id:'corner/far',role:'wood',widthM:.15,depthM:.15,height:.2,baseY:.18,origin:[3,3]});reject(b,()=>t.commit(),/STALE/)});

neg('forged local floor translation with identical metadata rejected',()=>{const b=make();fit(b);const a=JSON.parse(exportBoardState(b).json),s=state(b);a.records.find(r=>r.id===fid).part.poly.forEach(q=>q[0]+=.15);assert.equal(importBoardState(b,JSON.stringify(a),{expectedRevision:b.revision}).ok,false);assert.equal(state(b),s)});
