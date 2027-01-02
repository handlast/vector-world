import test from 'node:test';import assert from 'node:assert/strict';
import {ManualPartTransactionPort as Board,buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {deriveFurnitureTable,tableFootprints,tableSupport,furnitureHostEligible} from './furniture_table.mjs';
import {bakeCreativeParts,defaultConstruction,constructionOf} from './creative_material_consumer.mjs';
import {previewShaftRail} from './floor_shaft.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
import {Mesh,MeshBasicMaterial,Raycaster,Vector3,DoubleSide} from 'three';
const S={id:'corner/stool',role:'wood',color:0xd28a49,construction:'woodStool',furnitureHost:'platform',widthM:.42,height:.16,depthM:.36,baseY:.18,origin:[0,0],yawRad:0};
const T={...S,id:'corner/table',construction:'woodTable',widthM:.8,height:.65,depthM:.55,origin:[0,-.7]};
const F={id:'corner/deck',role:'wood',construction:'floorPlanks',widthM:4,height:.12,depthM:4,baseY:2.53,origin:[0,0],yawRad:0};
const U={...S,baseY:2.65,furnitureHost:F.id},shaft={x0:-.85,x1:.85,z0:-.85,z1:.85};
const opts=(b,id)=>({expectedRevision:b.revision,expectedHead:b.historyHead,expectedVersion:b.get(id).version});
const make=x=>buildManualPartFromSpec({...S,...x}),snap=b=>JSON.stringify([b.list(),b.revision,b.historyHead,b.historyDepth]);
function bad(b,fn,re=/FURNITURE|STAIR|INVALID|UNKNOWN/){const a=snap(b);assert.throws(fn,re);assert.equal(snap(b),a);}
function baked(b,fn){const g=bakeCreativeParts(b.list().map(r=>r.part),{handcraftA:true});try{return fn(g)}finally{g.geometry.dispose()}}
function deck(f={}){const b=new Board('corner');b.create({...F,...f});return b}
function state(b){return baked(b,g=>Object.fromEntries([...Object.entries(g.geometry.attributes).map(([k,a])=>[k,Buffer.from(a.array.slice().buffer)]),['index',Buffer.from(g.geometry.index.array.slice().buffer)]]))}
function restore(b){const q=new Board('corner'),r=importBoardState(q,exportBoardState(b).json,{expectedRevision:0,handcraftA:true});assert(r.ok,r.errors);r.baked?.geometry.dispose();assert.deepEqual(b.list().map(r=>r.part),q.list().map(r=>r.part));assert.deepEqual(state(b),state(q));return q;}
const pos=(n,f)=>test('POS STOOL '+n,f),neg=(n,f)=>test('NEG STOOL '+n,f);
pos('canonical independent recipe, wood only default',()=>{assert.equal(defaultConstruction('wood-stool','wood'),'woodStool');assert.equal(constructionOf(make()),'woodStool');assert.equal(defaultConstruction('wood-table','wood'),'woodTable')});
pos('seat and four real separate tapered legs, stable wood axis',()=>{const p=make(),a=deriveFurnitureTable(p),f=tableFootprints(p);assert.equal(a.length,5);assert.equal(a[0].furniturePart,'seat');assert.equal(a[0].part.meta.grainAxis,'x');assert.equal(new Set(a.map(q=>q.childId)).size,5);for(let i=0;i<4;i++){const q=a[i+1].part;assert.equal(q.meta.grainAxis,'y');assert.deepEqual([q.poly[0][0],q.poly[1][0],...q.z],[f[i].x0,f[i].x1,f[i].z0,f[i].z1]);}assert.deepEqual(a,deriveFurnitureTable(p))});
pos('actual seat top hits down ray, lower empty center',()=>{const b=new Board('corner');b.create(S);baked(b,g=>{const m=new Mesh(g.geometry,new MeshBasicMaterial({side:DoubleSide}));m.updateMatrixWorld(true);const h=new Raycaster(new Vector3(0,1,0),new Vector3(0,-1,0),0,2).intersectObject(m)[0];assert.equal(g.childAt(h).furniturePart,'seat');assert(Math.abs(h.point.y-.34)<1e-6);assert.equal(new Raycaster(new Vector3(0,.235,-.6),new Vector3(0,0,1),0,1.2).intersectObject(m).length,0);m.material.dispose()})});
pos('platform true four feet',()=>{const b=new Board('corner');b.create(S);baked(b,g=>assert.deepEqual(tableSupport(b.get(S.id).part,b.list(),g),[1,1,1,1]))});
pos('wood plank deck support seam union',()=>{const b=deck();b.create(U);baked(b,g=>assert(tableSupport(b.get(S.id).part,b.list(),g).every(v=>v>=.8)))});
pos('rotated wooden host and stool',()=>{const b=deck({construction:'solid',yawRad:.73,origin:[.7,.8]});b.create({...U,origin:[.7,.8],yawRad:1.2});baked(b,g=>assert(tableSupport(b.get(S.id).part,b.list(),g).every(v=>v>.999)))});
pos('canonical resize and rotate',()=>{const b=new Board('corner');b.create(S);b.resize(S.id,{axis:'x',deltaM:.08});b.previewControlledEdit(S.id,{op:'yaw',transform:p=>({...p,yaw:.42,meta:{...p.meta,yawRad:.42}})}).commit();assert.equal(b.get(S.id).part.meta.widthM,.5);assert.equal(b.get(S.id).part.yaw,.42)});
pos('canonical move on deck and remove undo exact',()=>{const b=deck();b.create(U);b.move(S.id,{dxM:.28,dzM:.2});const h=state(b);b.remove(S.id);b.undo();assert.deepEqual(state(b),h)});
pos('save exact source and buffers',()=>{const b=deck();b.create(U);restore(b)});
pos('same host can move slightly while support retained',()=>{const b=deck();b.create(U);b.move(F.id,{dxM:.05});baked(b,g=>assert(tableSupport(b.get(S.id).part,b.list(),g).every(v=>v>=.8)))});
pos('old ordinary building retains cantilever',()=>{const b=deck();b.create({...F,id:'corner/ordinary',construction:'solid',widthM:1,depthM:.4,baseY:2.65,origin:[2.3,0]});assert.equal(b.list().length,2)});
pos('wood stool seed stable during translation',()=>{const p=make(),q={...p,origin:[1,2]};assert.deepEqual(deriveFurnitureTable(p).map(c=>[c.part.poly,c.part.seedVal,c.part.color]),deriveFurnitureTable(q).map(c=>[c.part.poly,c.part.seedVal,c.part.color]))});
pos('low stool uses genuine unmodified step physics',()=>{const b=new Board('corner');b.create({...S,height:.12,widthM:.55,depthM:.55});baked(b,g=>{const w=compileWalkWorld(g);let p={x:0,z:1,footY:.18,bodyYaw:0,grounded:true};for(let i=0;i<35;i++)p=resolveWalk(w,p,{dx:0,dz:-.03,yaw:0,seconds:.05});assert(Math.abs(p.footY-.30)<.002&&p.grounded,JSON.stringify(p));for(let i=0;i<40;i++)p=resolveWalk(w,p,{dx:0,dz:.03,yaw:0,seconds:.05});assert(Math.abs(p.footY-.18)<.002&&p.grounded,JSON.stringify(p))})});
for(const [n,v] of Object.entries({glass:{role:'glass'},stone:{role:'stone'},tile:{role:'tile'},thin:{widthM:.27},wide:{widthM:.63},shallow:{depthM:.27},deep:{depthM:.56},short:{height:.11},tall:{height:.29},tilted:{tiltRad:.1},nan:{height:NaN},negative:{height:-.6},missing:{furnitureHost:undefined},foreign:{furnitureHost:'other/deck'},self:{furnitureHost:S.id},openings:{openings:[]},wrongRecipe:{construction:'solid'},roof:{roof:{}},unsupported:{floorFit:{}}}))neg(n,()=>assert.throws(()=>make(v)));
neg('platform edge or floating',()=>{const b=new Board('corner');bad(b,()=>b.create({...S,baseY:.2}));bad(b,()=>b.create({...S,origin:[5,0]}))});
neg('absent host and wrong host height',()=>{const b=new Board('corner');bad(b,()=>b.create(U));b.create(F);bad(b,()=>b.create({...U,baseY:2.7}))});
neg('cannot stack another furniture as host',()=>{const b=new Board('corner');b.create(S);assert(!furnitureHostEligible(b.get(S.id).part));bad(b,()=>b.create({...S,id:'corner/stacked',baseY:.34,furnitureHost:S.id}))});
neg('foot over edge',()=>{const b=deck();bad(b,()=>b.create({...U,origin:[1.96,0]}),/FURNITURE_FOOT_OUTSIDE/)});
neg('shaft true foot missing',()=>{const b=deck({floorShaft:shaft});bad(b,()=>b.create({...U,origin:[.9,0]}),/FURNITURE_FOOT_IN_SHAFT/)});
neg('host removal, moving or lifting leaves no floating stool',()=>{const b=deck();b.create(U);bad(b,()=>b.remove(F.id));bad(b,()=>b.move(F.id,{dxM:3}));bad(b,()=>b.move(F.id,{dyM:.1}))});
neg('support cut after stool rejects',()=>{const b=deck();b.create(U);bad(b,()=>b.previewControlledEdit(F.id,{op:'shaft',transform:p=>({...p,meta:{...p.meta,floorShaft:shaft}})}).commit(),/FURNITURE_FOOT_IN_SHAFT/)});
neg('duplicate physical geometry rejects',()=>{const b=new Board('corner');b.create(S);bad(b,()=>b.create({...S,id:'corner/duplicate'}),/FURNITURE_OBSTRUCTED/)});
neg('forged saved host no writes',()=>{const b=deck();b.create(U);const raw=exportBoardState(b).packet;raw.records.find(r=>r.id===S.id).part.meta.furnitureHost='corner/missing';const a=snap(b);assert(!importBoardState(b,JSON.stringify(raw),{expectedRevision:b.revision}).ok);assert.equal(snap(b),a)});
neg('high stool still blocks normal step, no teleport',()=>{const b=new Board('corner');b.create({...S,height:.28});baked(b,g=>{const w=compileWalkWorld(g);let p={x:0,z:1,footY:.18,bodyYaw:0,grounded:true};for(let i=0;i<45;i++)p=resolveWalk(w,p,{dx:0,dz:-.03,yaw:0,seconds:.05});assert(p.z>0&&p.blocked?.includes(S.id)&&Math.abs(p.footY-.18)<.002,JSON.stringify(p))})});
const JP=(n,f)=>test('POS JOINT STOOL '+n,f),JN=(n,f)=>test('NEG JOINT STOOL '+n,f);
function whole(){const b=deck({floorShaft:shaft});b.create(T);b.create({...S,origin:[.65,-.1]});b.create({...T,id:'corner/upper-table',origin:[1.4,1.4],baseY:2.65,furnitureHost:F.id});b.create({...U,id:'corner/upper-stool',origin:[1.45,.4]});previewShaftRail(b,F.id,['x1'],opts(b,F.id)).commit();return b;}
JP('two levels same board with actual separate existing tables and stools',()=>{const b=whole();baked(b,g=>{assert.equal(b.list().length,5);for(const r of b.list().filter(x=>x.part.meta.furnitureHost))assert.equal(g.children.filter(c=>c.sourceId===r.id).length,5);assert(g.children.some(c=>c.shaftRail))})});
JP('two floors all actual feet',()=>{const b=whole();baked(b,g=>{for(const r of b.list().filter(x=>x.part.meta.furnitureHost))assert(tableSupport(r.part,b.list(),g).every(v=>v>=.8))})});
JP('mixed save exact geometry',()=>restore(whole()));
JP('remove stool then undo preserves table and rail',()=>{const b=whole(),a=state(b);b.remove('corner/upper-stool');b.undo();assert.deepEqual(state(b),a)});
JP('remove table then undo preserves stool',()=>{const b=whole(),a=state(b);b.remove(T.id);b.undo();assert.deepEqual(state(b),a)});
JP('safe rail removal undo',()=>{const b=whole(),a=state(b);previewShaftRail(b,F.id,[],opts(b,F.id)).commit();b.undo();assert.deepEqual(state(b),a)});
JP('edit upper stool independent ground stool',()=>{const b=whole(),p=b.get(S.id);b.move('corner/upper-stool',{dzM:.1});assert.deepEqual(b.get(S.id),p)});
JP('edit ground table independent upper stool',()=>{const b=whole(),p=b.get('corner/upper-stool');b.resize(T.id,{axis:'x',deltaM:.05});assert.deepEqual(b.get('corner/upper-stool'),p)});
JN('overlap stool table leg',()=>{const b=new Board('corner');b.create(T);const f=tableFootprints(b.get(T.id).part)[0];bad(b,()=>b.create({...S,origin:[(f.x0+f.x1)/2,T.origin[1]+(f.z0+f.z1)/2]}),/FURNITURE_OBSTRUCTED/)});
JN('inverse furniture order collision',()=>{const b=new Board('corner');b.create(S);bad(b,()=>b.create({...T,origin:[.3,.18]}),/FURNITURE_OBSTRUCTED/)});
JN('rail post not treated as support or ignored obstruction',()=>{const b=deck({floorShaft:shaft});previewShaftRail(b,F.id,['x1'],opts(b,F.id)).commit();bad(b,()=>b.create({...U,origin:[1.035,0]}),/FURNITURE_OBSTRUCTED|FURNITURE_FOOT_IN_SHAFT/)});
JN('inverse rail order must preserve genuine obstruction',()=>{const b=deck({floorShaft:shaft});b.create({...U,origin:[1.035,0]});bad(b,()=>previewShaftRail(b,F.id,['x1'],opts(b,F.id)).commit(),/FURNITURE_OBSTRUCTED/)});
for(const [i,patch] of [{baseY:.18},{furnitureHost:'corner/table'},{origin:[0,0]},{origin:[1.95,0]},{role:'tile'},{height:.4},{construction:'solid'}].entries())JN('mixed invalid new upper '+i,()=>{const b=whole();bad(b,()=>b.create({...U,id:'corner/bad',...patch}))});
JN('mixed invalid support removal',()=>{const b=whole();bad(b,()=>b.remove(F.id))});
