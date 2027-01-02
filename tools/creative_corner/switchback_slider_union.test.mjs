import test from 'node:test';import assert from 'node:assert/strict';
import {Mesh,MeshBasicMaterial,Raycaster,Vector3,DoubleSide} from 'three';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {previewFloorShaft} from './floor_shaft.mjs';
import {previewWindowSash} from './window_sash.mjs';
import {previewWindowSlider} from './window_slider.mjs';
import {planDirectStair} from './direct_stair.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
const D='corner/deck',W='corner/w',S='corner/stair',shaft={x0:-1.38,x1:1.79,z0:-1.1,z1:-.1},slider={moving:'right',inside:1,fraction:0},sash={hinge:'left',outward:1,angleDeg:0};
const opts=(b,id)=>({expectedRevision:b.revision,expectedHead:b.historyHead,expectedVersion:b.get(id).version}),bake=b=>bakeCreativeParts(b.list().map(r=>r.part)),state=b=>JSON.stringify([b.list(),b.revision,b.historyHead,b.historyDepth]),buffers=g=>[...Object.values(g.geometry.attributes).map(v=>v.array),g.geometry.index.array];
function make(){const b=new Board('corner');b.create({id:D,role:'wood',construction:'floorPlanks',widthM:3.92,depthM:3,height:.12,baseY:2.53,origin:[0,0],yawRad:0});b.create({id:W,role:'wood',construction:'solid',widthM:3,depthM:.24,height:2,baseY:.18,origin:[-3.6,2.5],yawRad:0,openings:[{id:'win',kind:'window',u0:.85,u1:2.15,v0:.1,v1:1.3,frameStyle:'glazed',frameRole:'wood'}]});return b}
const cut=(b,q=shaft)=>previewFloorShaft(b,D,q,opts(b,D)).commit(),win=(b,q=slider)=>previewWindowSlider(b,W,'win',q,opts(b,W)).commit(),fraction=(b,f)=>win(b,{...slider,fraction:f}),op=b=>b.get(W).part.meta.openings[0];
function stairPlan(b,g){const mesh=new Mesh(g.geometry,new MeshBasicMaterial({side:DoubleSide}));mesh.updateMatrixWorld(true);try{const h=new Raycaster(new Vector3(-1.72,2.66,-.6),new Vector3(0,-1,0),0,.02).intersectObject(mesh)[0],r=b.get(D);return planDirectStair(b,g,{pointXZ:[-1.38,.3],host:{kind:'platform',id:'platform',topY:.18}},{pointXZ:[-1.72,-.6],host:{kind:'member',id:D,childId:h?g.childAt(h).childId:'fake',version:r.version,generation:r.generation,topY:2.65}},{id:S,expectedRevision:b.revision,turn:'u'})}finally{mesh.material.dispose()}}
function stairs(b){const g=bake(b);try{const p=stairPlan(b,g);b.previewCreateBatch([p.spec],{expectedRevision:b.revision,expectedHead:b.historyHead}).commit();return p}finally{g.geometry.dispose()}}
const both=()=>{const b=make();cut(b);win(b);fraction(b,1);stairs(b);return b},reject=(b,f)=>{const s=state(b);assert.throws(f);assert.equal(state(b),s)},compare=(a,b)=>{const x=bake(a),y=bake(b);try{assert.deepEqual(buffers(x),buffers(y))}finally{x.geometry.dispose();y.geometry.dispose()}};
test('POS folded stair actual 17 and slider actual 16 parts coexist',()=>{const b=both(),g=bake(b);try{assert.equal(b.list().length,3);assert.equal(g.children.filter(c=>c.sourceId===S).length,17);assert.equal(g.children.filter(c=>c.windowSlider).length,16)}finally{g.geometry.dispose()}});
test('POS actual compact deck and window independent source edits',()=>{const b=make(),w=b.get(W);cut(b);assert.deepEqual(b.get(W),w);const d=b.get(D);win(b);fraction(b,1);assert.deepEqual(b.get(D),d)});
test('POS true exact combined serialization and six attrs/index',()=>{const b=both(),c=new Board('corner');assert.ok(importBoardState(c,exportBoardState(b).json,{expectedRevision:0}).ok);assert.deepEqual(c.list().map(r=>r.part),b.list().map(r=>r.part));compare(b,c)});
test('POS edit order independent geometry exact',()=>{const a=both(),b=make();win(b);fraction(b,1);cut(b);stairs(b);compare(a,b)});
test('POS shared undo one stair then slider preserves shaft',()=>{const b=both();b.undo();assert.equal(b.has(S),false);assert.equal(op(b).slider.fraction,1);b.undo();assert.equal(op(b).slider.fraction,0);assert.deepEqual(b.get(D).part.meta.floorShaft,shaft)});
test('POS remove slider keeps folded stair and actual opening',()=>{const b=both();win(b,null);assert.ok(b.has(S));assert.equal(op(b).slider,undefined);assert.equal(op(b).kind,'window')});
test('POS remove folded stair can fill deck while slider remains',()=>{const b=both();b.remove(S,opts(b,S));cut(b,null);assert.equal(op(b).slider.fraction,1);assert.equal(b.get(D).part.meta.floorShaft,undefined)});
test('POS prior outward window preserved as alternate with new folded stair',()=>{const b=make();cut(b);previewWindowSash(b,W,'win',sash,opts(b,W)).commit();stairs(b);assert.equal(op(b).sash.angleDeg,0);assert.ok(b.has(S));const g=bake(b);try{assert.equal(g.children.filter(c=>c.windowSash||c.windowSashFixed).length,11)}finally{g.geometry.dispose()}});
test('POS combined real collision walk up and return',()=>{const b=both(),g=bake(b);try{const world=compileWalkWorld(g);let p={x:-1.92,z:.3,footY:.18,bodyYaw:-Math.PI/2,grounded:true};function go(dx,dz,n,h){for(let i=0;i<n;i++)p=resolveWalk(world,p,{dx,dz,yaw:Math.atan2(-dx,-dz),seconds:.05});assert.ok(Math.abs(p.footY-h)<.001&&p.grounded&&!p.blocked,JSON.stringify(p))}go(.04,0,87,1.415);go(0,-.04,22,1.415);go(-.04,0,82,2.65);go(.04,0,82,1.415);go(0,.04,22,1.415);go(-.04,0,87,.18)}finally{g.geometry.dispose()}});
test('POS shared preview stale after another feature commits',()=>{const b=make(),a=previewFloorShaft(b,D,shaft,opts(b,D)),c=previewWindowSlider(b,W,'win',slider,opts(b,W)),r=b.revision;a.commit();reject(b,()=>c.commit());win(b);assert.equal(b.revision,r+2)});
test('NEG cannot fill dependent shaft',()=>{let b=both();reject(b,()=>cut(b,null))});
test('NEG cannot delete dependent floor',()=>{let b=both();reject(b,()=>b.remove(D,opts(b,D)))});
test('NEG slider to outward cannot coexist',()=>{const b=both();reject(b,()=>previewWindowSash(b,W,'win',sash,opts(b,W)).commit())});
for(const [n,q] of [['below zero',{...slider,fraction:-1}],['above one',{...slider,fraction:2}],['invalid direction',{...slider,moving:'top'}],['invalid track',{...slider,inside:0}],['forged key',{...slider,fake:1}]])test('NEG joint '+n,()=>{const b=both();reject(b,()=>win(b,q))});
for(const [n,q] of [['too narrow',{...shaft,x1:-1}],['outside',{...shaft,x0:-5}],['forged key',{...shaft,fake:1}]])test('NEG joint '+n,()=>{const b=both();reject(b,()=>cut(b,q))});
test('NEG slider stale after another source edit',()=>{const b=make(),x=opts(b,W);cut(b);reject(b,()=>previewWindowSlider(b,W,'win',slider,x))});
test('NEG shaft stale after slider edit',()=>{const b=make(),x=opts(b,D);win(b);reject(b,()=>previewFloorShaft(b,D,shaft,x))});
test('NEG forged combined import zero-write',()=>{const b=both(),c=make(),e=JSON.parse(exportBoardState(b).json);e.records.find(r=>r.id===W).part.meta.openings[0].slider.fraction=999;const old=state(c);assert.equal(importBoardState(c,JSON.stringify(e),{expectedRevision:c.revision}).ok,false);assert.equal(state(c),old)});
