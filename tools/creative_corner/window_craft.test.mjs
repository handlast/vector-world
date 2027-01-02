import test from 'node:test';import assert from 'node:assert/strict';import * as T from 'three';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {previewUpdateOpening,previewResizeWithOpenings,wallLocalBasis,validateOpeningsForPart} from './wall_openings.mjs';
import {windowCraftChildren} from './window_craft.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {compileWalkWorld} from './walk_collision.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
const id='corner/w',op={id:'win',kind:'window',u0:1.15,u1:2.35,v0:.80,v1:1.50,frameStyle:'frame',frameWidthM:.045};
const base={id,role:'wood',construction:'logWall',widthM:3.5,height:2.2,depthM:.28,baseY:.18,origin:[0,0],yawRad:0};
const make=(q={},p={},extra=[])=>{const b=new Board('corner');b.create({...base,...p,openings:[{...op,...q},...extra]});return b};
const opts=b=>({expectedRevision:b.revision,expectedVersion:b.get(id).version,expectedHead:b.historyHead});
const P=b=>b.get(id).part,O=b=>P(b).meta.openings[0],edit=(b,q)=>previewUpdateOpening(b,id,'win',q,opts(b)).commit();
const install=b=>edit(b,{craft:'timber'}),bake=b=>bakeCreativeParts(b.list().map(r=>r.part),{handcraftA:true});
const buffers=g=>Object.fromEntries([...Object.entries(g.geometry.attributes).map(([k,v])=>[k,v.array]),['index',g.geometry.index.array]]);
function withBake(b,f){const g=bake(b);try{return f(g)}finally{g.geometry.dispose()}}
function ray(g,start,dir,len){const mesh=new T.Mesh(g.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));mesh.updateMatrixWorld(true);try{return new T.Raycaster(new T.Vector3(...start),new T.Vector3(...dir),0,len).intersectObject(mesh)}finally{mesh.material.dispose()}}
const pos=(n,f)=>test('POS WC '+n,f),neg=(n,f)=>test('NEG WC '+n,f), state=b=>JSON.stringify([b.list(),b.revision,b.historyDepth,b.historyHead]);
function reject(b,f){const s=state(b);assert.throws(f,/WINDOW_CRAFT|OPENING|CREATIVE|DOOR_LEAF|STALE|INVALID|REVISION/);assert.equal(state(b),s)}
for(const [role,construction] of [['wood','logWall'],['tile','runningBond']])for(const frameStyle of ['none','frame','glazed'])pos(role+' '+frameStyle+' real both face sills & center aperture',()=>{const b=make({frameStyle},{role,construction});withBake(b,g=>{for(const z of [-.20,-.15,.15,.20])assert.equal(ray(g,[.01,1.35,z],[0,-1,0],.6).length,0)});install(b);withBake(b,g=>{for(const z of [-.20,-.15,.15,.20]){const r=ray(g,[.01,1.35,z],[0,-1,0],.6);assert.ok(r.length>=2);assert.match(g.childAt(r[0]).windowCraft,/sill/);assert.ok(Math.abs(r[0].point.y-.98)<1e-5)}const mid=ray(g,[.01,1.21,.6],[0,0,-1],1.2);assert.equal(mid.length,frameStyle==='glazed'?2:0);assert.equal(g.children.filter(c=>c.windowCraft).length,8);assert.ok(compileWalkWorld(g).solids.filter(s=>s.id.includes('/craft/')).every(s=>s.convex&&s.vertices.length===16))})});
pos('stable seeded material & local grain through rotated source',()=>{const b=make({}, {yawRad:.61,origin:[.5,-.7]});install(b);const ch=windowCraftChildren(P(b),O(b),wallLocalBasis(P(b)),8);assert.equal(new Set(ch.map(c=>c.childId)).size,8);assert.equal(ch.filter(c=>c.part.meta.grainAxis==='y').length,4);assert.deepEqual(ch,windowCraftChildren(P(b),O(b),wallLocalBasis(P(b)),8));withBake(b,g=>{const c=Math.cos(.61),s=Math.sin(.61);const p=[.5+s*.20,1.35,-.7+c*.20];assert.match(g.childAt(ray(g,p,[0,-1,0],.6)[0]).windowCraft,/sill/)})});
pos('one commit undo and remove restore exact old all buffers',()=>{const b=make(),a=withBake(b,buffers),h=b.historyDepth;install(b);assert.equal(b.historyDepth,h+1);b.undo();withBake(b,g=>assert.deepEqual(buffers(g),a));install(b);edit(b,{craft:null});assert.equal(O(b).craft,undefined);withBake(b,g=>assert.deepEqual(buffers(g),a))});
pos('saved source only and actual rebuild exact',()=>{const b=make();install(b);const a=exportBoardState(b),c=new Board('corner');assert.ok(a.ok);assert.ok(!a.json.includes('/craft/'));assert.ok(importBoardState(c,a.json,{expectedRevision:0,handcraftA:true}).ok);assert.deepEqual(P(c),P(b));withBake(b,g=>withBake(c,h=>assert.deepEqual(buffers(g),buffers(h))))});
pos('opening resize recalculates casing from same ledger',()=>{const b=make();install(b);edit(b,{u0:.95,u1:2.55});withBake(b,g=>assert.equal(g.children.filter(c=>c.windowCraft).length,8));assert.ok(Math.abs(O(b).u1-O(b).u0-1.6)<1e-9)});
pos('real thickness resize follows exact source',()=>{const b=make();install(b);previewResizeWithOpenings(b,id,{axis:'z',deltaM:.1,anchor:'center'},opts(b)).commit();const c=windowCraftChildren(P(b),O(b),wallLocalBasis(P(b)),8);assert.ok(c.find(x=>x.windowCraft==='front_sill').part.z[1]>.25)});
pos('adjacent unrelated component accepted outside trim and aperture',()=>{const b=make();install(b);b.create({id:'corner/far',role:'wood',widthM:.12,height:.12,depthM:.08,baseY:.91,origin:[2,.20],yawRad:0});withBake(b,g=>assert.equal(g.children.filter(c=>c.windowCraft).length,8))});
for(const raw of [false,true,0,{},[], 'stone','wood',NaN,Infinity])neg('reject forged or unsupported craft '+String(raw),()=>{const b=make();reject(b,()=>edit(b,{craft:raw}))});
for(const q of [{kind:'door',v0:0},{u0:.02},{u1:3.46},{v0:.03},{v1:2.15},{u1:1.4},{v1:1.01}])neg('reject edge/door/size '+JSON.stringify(q),()=>{const b=make(q);reject(b,()=>install(b))});
neg('metal host rejected',()=>{const b=make({}, {role:'metal',construction:'solid'});reject(b,()=>install(b))});
neg('same host neighboring hole within casing footprint rejected',()=>{const b=make({}, {},[{...op,id:'near',u0:2.38,u1:2.9}]);reject(b,()=>install(b))});
neg('real cross host obstacle intersects actual outer sill',()=>{const b=make();install(b);reject(b,()=>b.create({id:'corner/block',role:'wood',widthM:.1,height:.04,depthM:.05,baseY:.93,origin:[.03,.20],yawRad:0}))});
neg('insufficient actual derived child budget rejected',()=>{const b=make();install(b);assert.throws(()=>windowCraftChildren(P(b),O(b),wallLocalBasis(P(b)),7),/BUDGET/)});
function createDoor(b,z){
 b.create({id:'corner/doorwall',role:'wood',construction:'solid',widthM:3,height:2.2,depthM:.25,baseY:.18,origin:[.4,z],yawRad:0,openings:[{id:'door',kind:'door',u0:1.025,u1:1.975,v0:0,v1:1.75,frameStyle:'frame',frameWidthM:.045,frameRole:'wood',leaf:{hinge:'left',swing:1,open:false}}]});
}
pos('actual real hinged neighboring door at z1.08 has complete free sweep',()=>{const b=make();createDoor(b,1.08);install(b);withBake(b,g=>assert.equal(g.children.filter(c=>c.windowCraft).length,8))});
neg('actual whole door sweep hits new sill outside old wall; installation atomic',()=>{const b=make();createDoor(b,1.00);const s=state(b);assert.throws(()=>install(b),/DOOR_LEAF_SWEEP_BLOCKED:.*craft\/front_sill/);assert.equal(state(b),s)});
neg('reverse order also rejects door newly installed toward actual prior sill',()=>{const b=make();install(b);const s=state(b);assert.throws(()=>createDoor(b,1.00),/DOOR_LEAF_SWEEP_BLOCKED:.*craft\/front_sill/);assert.equal(state(b),s)});
