import test from 'node:test';import assert from 'node:assert/strict';
import {Mesh,MeshBasicMaterial,Raycaster,Vector3,DoubleSide} from 'three';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {previewFloorShaft} from './floor_shaft.mjs';
import {deriveStair,planDirectStair,validateStairPart} from './direct_stair.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
import {exportBoardState,importBoardState,validateScenePacket} from './scene_persistence_adapter.mjs';
const id='corner/deck',sid='corner/u-stair',cut={x0:-1.38,x1:1.79,z0:-1.10,z1:-.10};
const opts=(b,i=id)=>({expectedRevision:b.revision,expectedHead:b.historyHead,expectedVersion:b.get(i).version});
const rev=b=>({expectedRevision:b.revision,expectedHead:b.historyHead});
const bake=b=>bakeCreativeParts(b.list().map(r=>r.part));
const local=(yaw,x,z)=>[Math.cos(yaw)*x+Math.sin(yaw)*z,-Math.sin(yaw)*x+Math.cos(yaw)*z];
function make({yaw=0,h=2.65,shaft=cut,cutFloor=true,width=3.92}={}){const b=new Board('corner');b.create({id,role:'wood',construction:'floorPlanks',widthM:width,depthM:3,height:.12,baseY:h-.12,origin:[0,0],yawRad:yaw},{expectedRevision:0});if(cutFloor)previewFloorShaft(b,id,shaft,opts(b)).commit();return b;}
const state=b=>JSON.stringify([b.list(),b.revision,b.historyDepth]);
const bad=(b,f)=>{const s=state(b);assert.throws(f);assert.equal(state(b),s)};
function hit(g,p,y){const m=new Mesh(g.geometry,new MeshBasicMaterial({side:DoubleSide}));m.updateMatrixWorld(true);const hits=new Raycaster(new Vector3(p[0],y+.01,p[1]),new Vector3(0,-1,0),0,.02).intersectObject(m);m.material.dispose();return hits;}
const ground=p=>({pointXZ:p,host:{kind:'platform',id:'platform',topY:.18}});
function target(b,g,p=local(b.get(id).part.yaw,-1.72,-.6),patch={}){const r=b.get(id),y=r.part.meta.baseY+r.part.meta.height,h=hit(g,p,y)[0];return {pointXZ:p,host:{kind:'member',id,childId:h?g.childAt(h).childId:'fake',version:r.version,generation:r.generation,topY:y,...patch}}}
function plan(b,g,a=ground(local(b.get(id).part.yaw,-1.38,.30)),t=target(b,g),patch={}){return planDirectStair(b,g,a,t,{id:sid,expectedRevision:b.revision,turn:'u',...patch})}
function add(b,g=bake(b),p=plan(b,g)){b.previewCreateBatch([p.spec],rev(b)).commit();g.geometry.dispose();return p;}
function same(a,b){for(const k in a.geometry.attributes)assert.deepEqual(a.geometry.attributes[k].array,b.geometry.attributes[k].array);assert.deepEqual(a.geometry.index.array,b.geometry.index.array)}
const near=(a,b)=>Math.abs(a-b)<.001;
test('POS actual compact footprint old straight rejects, folded physical fits',()=>{const b=make(),g=bake(b);bad(b,()=>plan(b,g,undefined,undefined,{turn:null}));const p=add(b,g);assert.ok(near(p.spec.widthM,3.32)&&near(p.spec.depthM,1.72));assert.equal(p.levels,16)});
test('POS one exact source preview no mutation, single commit, 17 physical children',()=>{const b=make(),g=bake(b),p=plan(b,g),s=state(b),d=b.previewCreateBatch([p.spec],rev(b));assert.equal(state(b),s);assert.equal(d.parts.length,1);d.commit();const z=bake(b);assert.equal(z.children.filter(c=>c.sourceId===sid).length,17);assert.equal(b.list().length,2);[g,z].forEach(v=>v.geometry.dispose())});
test('POS 8+8 actual convex step solids with authentic middle platform',()=>{const b=make();add(b);const g=bake(b),p=g.children.filter(c=>c.sourceId===sid),w=compileWalkWorld(g);assert.equal(p.filter(c=>c.childId.includes('/lower/')).length,8);assert.equal(p.filter(c=>c.childId.includes('/upper/')).length,8);const l=p.find(c=>c.stairLanding);assert.ok(l&&near(l.part.meta.height+ .18,1.415));assert.ok(w.solids.filter(x=>x.id.startsWith(sid)).every(x=>x.convex));g.geometry.dispose()});
for(const yaw of [0,.4,Math.PI/2,Math.PI])test('POS rotated exact original host '+yaw,()=>{const b=make({yaw});const p=add(b);assert.ok(near(Math.sin(p.spec.yawRad-yaw),0));});
test('POS mirrored alternate stair lane hand',()=>{const b=make({shaft:{...cut,z0:.10,z1:1.10}}),g=bake(b);const p=plan(b,g,ground([-1.38,-.30]),target(b,g,[-1.72,.6]));assert.equal(p.spec.stair.hand,-1);add(b,g,p)});
test('POS real step sequence ascends/crosses/returns no body teleport or collision',()=>{const b=make();add(b);const g=bake(b),w=compileWalkWorld(g);let p={x:-1.92,z:.3,footY:.18,bodyYaw:-Math.PI/2,grounded:true};function go(dx,dz,n,h){for(let i=0;i<n;i++)p=resolveWalk(w,p,{dx,dz,yaw:Math.atan2(-dx,-dz),seconds:.05});assert.ok(near(p.footY,h)&&p.grounded&&!p.blocked,JSON.stringify(p));}go(.04,0,87,1.415);go(0,-.04,22,1.415);go(-.04,0,82,2.65);go(.04,0,82,1.415);go(0,.04,22,1.415);go(-.04,0,87,.18);assert.ok(near(p.x,-1.92)&&near(p.z,.30));g.geometry.dispose()});
test('POS exact source and all buffers loaded',()=>{const b=make();add(b);const g=bake(b),d=new Board('corner');assert.ok(importBoardState(d,exportBoardState(b).json,{expectedRevision:0}).ok);const z=bake(d);same(g,z);[g,z].forEach(x=>x.geometry.dispose())});
test('POS actual one-step undo restores original floor exactly',()=>{const b=make(),a=bake(b);add(b);b.undo(rev(b));const c=bake(b);same(a,c);[a,c].forEach(x=>x.geometry.dispose())});
test('POS true projected source authorizes same real selected host only',()=>{const b=make(),g=bake(b),t=target(b,g),p=ground([-1.38,.3]);p.projectedFrom={...t.host};const q=plan(b,g,p,t);assert.equal(q.turn,'u');g.geometry.dispose()});
test('POS deterministic stable identities and true thickness',()=>{const b=make();add(b);const p=b.get(sid).part,a=deriveStair(p),z=deriveStair(p);assert.deepEqual(a,z);assert.equal(new Set(a.map(c=>c.childId)).size,17);assert.ok(a.every(c=>c.part.z[1]>c.part.z[0]&&c.part.meta.height>0))});
for(const [name,patch] of [['wrong top',{topY:2.64}],['fake child',{childId:'fake'}],['stale version',{version:99}],['stale generation',{generation:99}],['different member',{id:'corner/missing'}]])test('NEG '+name,()=>{const b=make(),g=bake(b);bad(b,()=>plan(b,g,undefined,target(b,g,undefined,patch)));g.geometry.dispose()});
for(const [name,p] of [['start far',[-.5,.3]],['start upper lane',[-1.38,-.6]],['start outside',[5,5]],['start diagonal',[-1.1,1.25]],['start false support',[NaN,0]]])test('NEG '+name,()=>{const b=make(),g=bake(b);bad(b,()=>plan(b,g,ground(p)));g.geometry.dispose()});
for(const [name,c] of [['short shaft',{...cut,x1:1}],['narrow shaft',{...cut,z1:-.26}],['no upper landing',{...cut,x0:-1.8}]])test('NEG '+name,()=>{const b=make({shaft:c}),g=bake(b);bad(b,()=>plan(b,g));g.geometry.dispose()});
test('NEG no selected shaft',()=>{const b=make({cutFloor:false}),g=bake(b);bad(b,()=>plan(b,g));g.geometry.dispose()});
test('NEG odd unsupported flight height',()=>{const b=make({h:2.81}),g=bake(b);bad(b,()=>plan(b,g));g.geometry.dispose()});
test('NEG stale revision/unknown shape',()=>{const b=make(),g=bake(b);bad(b,()=>plan(b,g,undefined,undefined,{expectedRevision:99}));bad(b,()=>plan(b,g,undefined,undefined,{turn:'l'}));g.geometry.dispose()});
test('NEG different projected source / stale source version',()=>{const b=make(),g=bake(b),t=target(b,g);for(const patch of [{id:'corner/other'},{version:99},{topY:2.64}]){const p=ground([-1.38,.3]);p.projectedFrom={...t.host,...patch};bad(b,()=>plan(b,g,p,t))}g.geometry.dispose()});
for(const [name,x,z,y] of [['lower obstacle',-.7,.3,.25],['upper obstruction',-.5,-.6,2.3],['actual middle overhead',1.56,-.15,1.56],['upper exit obstacle',-1.8,-.6,2.65]])test('NEG '+name,()=>{const b=make();b.create({id:'corner/block',role:'wood',widthM:.20,depthM:.20,height:.25,baseY:y,origin:[x,z],yawRad:0},rev(b));const g=bake(b);bad(b,()=>b.previewCreateBatch([plan(b,g).spec],rev(b)).commit());g.geometry.dispose()});
test('NEG bound shaft cannot close or remove',()=>{const b=make();add(b);bad(b,()=>previewFloorShaft(b,id,null,opts(b)).commit());bad(b,()=>b.remove(id,opts(b)))});
test('NEG malformed persisted turn flags and orphan',()=>{const b=make();add(b);const e=JSON.parse(exportBoardState(b).json);for(const change of [p=>p.records=p.records.filter(r=>r.id!==id),p=>p.records.find(r=>r.id===sid).part.meta.stair.hand=0,p=>p.records.find(r=>r.id===sid).part.meta.stair.turn='l',p=>delete p.records.find(r=>r.id===sid).part.meta.stair.story]){const q=structuredClone(e);change(q);assert.equal(validateScenePacket(q,{expectedHostScope:'corner'}).ok,false)}});

test('POS true 3.90 by 3.00m exact floor with 0.58m approach and full platform',()=>{const b=make({width:3.90,shaft:{...cut,x0:-1.37}}),g=bake(b);const p=plan(b,g,ground([-1.37,.30]),target(b,g));add(b,g,p);assert.equal(b.list().length,2);});
