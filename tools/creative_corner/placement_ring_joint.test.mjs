import test from 'node:test';import assert from 'node:assert/strict';
import {buildManualPartFromSpec,ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {tableSupport} from './furniture_table.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
import {armFurnitureCenterClick,confirmFurnitureCenterClick} from './placement_ring_intent.mjs';
const P=(n,f)=>test('POS RING JOINT '+n,f),N=(n,f)=>test('NEG RING JOINT '+n,f);
const F={id:'corner/deck',role:'wood',construction:'floorPlanks',widthM:4,depthM:4,height:.12,baseY:2.53,origin:[0,0],yawRad:0};
const table={id:'corner/table',role:'wood',construction:'woodTable',furnitureHost:F.id,widthM:.55,depthM:.42,height:.65,baseY:2.65,origin:[1.2,0],yawRad:0};
const stool={...table,id:'corner/stool',construction:'woodStool',widthM:.42,depthM:.36,height:.16,origin:[1.2,1]};
const down={pointerType:'mouse',pointerId:1,isTrusted:true,isPrimary:true,button:0,buttons:1},up={...down,buttons:0},point={x:480,y:340};
const snap=b=>JSON.stringify([b.revision,b.historyDepth,b.historyHead,b.list()]);
function setup(spec=table,{cut=false}={}){
 const b=new Board('corner');b.create({...F,...(cut?{floorShaft:{x0:-.7,x1:.7,z0:-.7,z1:.7}}:{})});const g=bakeCreativeParts(b.list().map(r=>r.part));const host=b.get(F.id),kid=g.children.find(c=>c.sourceId===F.id&&c.floorPlank);g.geometry.dispose();
 const support={kind:'member',id:F.id,childId:kid.childId,version:host.version,generation:host.generation,topY:2.65};const p=buildManualPartFromSpec(spec);const preview={valid:true,revision:b.revision,part:p,spec,rawSpec:spec,anchor:[spec.origin[0],spec.baseY,spec.origin[1]],support};const a={part:p,axis:'yaw_world_y',pointer:point,center:point,event:down,preview,revision:b.revision,head:b.historyHead,cameraKey:'valid'};
 const intent=armFurnitureCenterClick(a);
 const action={event:up,pointer:point,moved:false,captured:true,onCanvas:true,revision:b.revision,head:b.historyHead,cameraKey:'valid',preview,verifiedSupport:support};return {b,preview,intent,action};
}
// Mirrors only the caller's guard+authoritative create. This does not claim
// real browser event dispatch; the latter is separately tested in Chromium.
function release(q,changes={}){
 const a={...q.action,revision:q.b.revision,head:q.b.historyHead,...changes};if(!confirmFurnitureCenterClick(q.intent,a))return false;
 try{q.b.create(q.preview.spec,{expectedRevision:q.preview.revision});return true}catch{return false}
}
function buffers(b){const g=bakeCreativeParts(b.list().map(r=>r.part));try{return [...Object.values(g.geometry.attributes).map(a=>a.array.slice()),g.geometry.index.array.slice()]}finally{g.geometry.dispose()}}
P('legal real elevated table single create keeps exact source',()=>{const q=setup();assert(release(q));assert.equal(q.b.revision,2);assert.deepEqual(q.b.get(table.id).part,q.preview.part)});
P('legal real elevated stool single create keeps exact source',()=>{const q=setup(stool);assert(release(q));assert.deepEqual(q.b.get(stool.id).part,q.preview.part)});
P('real shelf support four feet unchanged',()=>{const q=setup();assert(release(q));const g=bakeCreativeParts(q.b.list().map(r=>r.part));assert(tableSupport(q.b.get(table.id).part,q.b.list(),g).every(x=>x>=.8));g.geometry.dispose()});
P('valid release one history entry, duplicate release no second write',()=>{const q=setup();let d=q.b.historyDepth;assert(release(q));assert.equal(q.b.historyDepth,d+1);const a=snap(q.b);assert(!release(q));assert.equal(snap(q.b),a)});
P('after placement undo exactly preserves old geometry',()=>{const q=setup(),a=buffers(q.b);assert(release(q));q.b.undo();assert.deepEqual(buffers(q.b),a)});
P('exact saved new actual seat and support geometry after restore',()=>{const q=setup(stool);assert(release(q));const b=new Board('corner'),r=importBoardState(b,exportBoardState(q.b).json,{expectedRevision:0});assert(r.ok,r.errors);r.baked?.geometry.dispose();assert.deepEqual(buffers(b),buffers(q.b))});
P('physical shaft outside chosen support remains legal',()=>{const q=setup(stool,{cut:true});assert(release(q));assert.equal(q.b.get(F.id).part.meta.floorShaft.x1,.7)});
P('rotated legal short click still one canonical placement',()=>{const q=setup({...table,yawRad:Math.PI/3});assert(release(q));assert.equal(q.b.get(table.id).part.yaw,Math.PI/3)});
for(const [n,v] of Object.entries({moved:{moved:true},noCapture:{captured:false},camera:{cameraKey:'changed'},overlay:{onCanvas:false},touch:{event:{...up,pointerType:'touch'}},pointerOwner:{event:{...up,pointerId:3}},rightChord:{event:{...up,buttons:2}},offCenter:{pointer:{x:485,y:340}}}))N('real board zero writes '+n,()=>{const q=setup(),a=snap(q.b);assert(!release(q,v));assert.equal(snap(q.b),a)});
N('real board host changed after press, no stale confirmation',()=>{const q=setup();q.b.move(F.id,{dxM:.2});const a=snap(q.b);assert(!release(q));assert.equal(snap(q.b),a)});
N('actual physical shaft still rejects forged valid center preview',()=>{const q=setup({...table,origin:[0,0]},{cut:true}),a=snap(q.b);assert(!release(q));assert.equal(snap(q.b),a)});
N('actual edge unsupported feet still rejects forged valid center preview',()=>{const q=setup({...table,origin:[1.96,0]}),a=snap(q.b);assert(!release(q));assert.equal(snap(q.b),a)});
N('actual unsupported height still rejects forged valid center preview',()=>{const q=setup({...table,baseY:2.85}),a=snap(q.b);assert(!release(q));assert.equal(snap(q.b),a)});
