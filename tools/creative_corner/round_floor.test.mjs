import test from 'node:test';import assert from 'node:assert/strict';import * as T from 'three';
import {ManualPartTransactionPort as Board,buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {planGesture} from './gesture.mjs';
import {roundFloorSpecAt,roundFloorLoops,previewRoundFloor,deriveRoundFloor,insideRoundFloor} from './round_floor.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {previewRoundAperture} from './round_aperture.mjs';
import {buildRoofSpecFromLoop,detectDomeWallLoops} from './roof_generator.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
const opts=b=>({expectedRevision:b.revision,expectedHead:b.historyHead});
const pts=(n=24,r=2.2,center=[0,0],a=0)=>Array.from({length:n+1},(_,i)=>[center[0]+r*Math.cos(i*2*Math.PI/n+a),center[1]+r*Math.sin(i*2*Math.PI/n+a)]);
function make(n=24,p=pts(n),extra={}){const b=new Board('corner'),g=planGesture(p,{parts:[],role:'wood',construction:'logWall',height:1.75,depthM:.19,baseY:.18,color:0x9e6b46,idPrefix:'corner/w',mode:'commit',simplifyTolM:0,...extra});b.previewCreateBatch(g.specs,opts(b)).commit();return b}
const spec=(b,o={})=>roundFloorSpecAt(b.list(),o.point??[0,0],{id:'corner/f',...o});
const add=(b,o={})=>b.create(spec(b,o),opts(b));
const state=b=>[JSON.stringify(b.list()),b.revision,b.historyDepth,b.historyHead];
const reject=(b,fn,re=/ROUND_FLOOR|STALE|INVALID|BUDGET|CROSS/)=>{const s=state(b);assert.throws(fn,re);assert.deepEqual(state(b),s)};
const bake=b=>bakeCreativeParts(b.list().map(r=>r.part),{handcraftA:true});
const arrays=g=>Object.fromEntries([...Object.entries(g.geometry.attributes).map(([k,v])=>[k,Array.from(v.array)]),['index',Array.from(g.geometry.index.array)]]);
function rayProof(p){const g=bakeCreativeParts([p]),m=new T.Mesh(g.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));m.updateMatrixWorld(true);let a=0,b=0;
 for(let i=0;i<80;i++)for(let j=0;j<80;j++){const q=[(i+.5)/80*p.meta.widthM-p.meta.widthM/2,(j+.5)/80*p.meta.depthM-p.meta.depthM/2],inside=insideRoundFloor(p.meta.roundFloor.inner,q),hit=new T.Raycaster(new T.Vector3(q[0]+p.origin[0],1,q[1]+p.origin[1]),new T.Vector3(0,-1,0)).intersectObject(m)[0];assert.equal(!!hit,inside);if(hit){a++;assert.ok(Math.abs(hit.point.y-.30)<1e-6)}else b++}
 assert.equal(a+b,6400);assert.ok(a>4000&&b>800);assert.equal(g.children.length,1);assert.equal(g.geometry.index.count/3,4*p.meta.roundFloor.inner.length-4);g.geometry.dispose();m.material.dispose();}
for(const role of ['wood','tile'])test('POS RF true 6400 indexed rays '+role,()=>{const b=make(),r=add(b,{role});rayProof(r.part)});
for(const n of [12,24,32])test('POS RF closed convex exact manifold '+n,()=>{const b=make(n),p=add(b).part,f=deriveRoundFloor(p)[0].part.roundFloorFaces,edges=new Map();for(const t of f)for(let i=0;i<3;i++){const a=t[i].join(','), z=t[(i+1)%3].join(','),key=[a,z].sort().join('|');edges.set(key,(edges.get(key)??0)+(a<z?1:-1));}assert.ok([...edges.values()].every(x=>x===0))});
test('POS RF translated rotated ring and actual point proof',()=>{const b=make(24,pts(24,2,[.3,-.6],.3));const p=add(b,{point:[.3,-.6]}).part;assert.ok(Math.hypot(p.origin[0]-.3,p.origin[1]+.6)<1e-5)});
test('POS RF preview no source writes and one undo',()=>{const b=make(),s=state(b),d=previewRoundFloor(b,[0,0],{id:'corner/f'},opts(b));assert.deepEqual(state(b),s);d.commit();assert.equal(b.historyDepth,s[2]+1);b.undo();assert.equal(b.list().length,24)});
test('POS RF canceled draft no source writes',()=>{const b=make(),s=state(b),d=previewRoundFloor(b,[0,0],{id:'corner/f'},opts(b));d.cancel();assert.deepEqual(state(b),s)});
test('POS RF accepted tone material edit preserves exact boundary',()=>{const b=make(),r=add(b),s=JSON.stringify(r.part.meta.roundFloor);b.previewControlledEdit(r.id,{...opts(b),expectedVersion:r.version,transform:p=>({...p,color:0xc3bfa1,role:'tile'})}).commit();assert.equal(JSON.stringify(b.get(r.id).part.meta.roundFloor),s)});
test('POS RF real shared doorway step up then out and actual dome',()=>{const b=make(),r=b.list()[0],p=previewRoundAperture(b,r.id,{side:'right',id:'door'}, {...opts(b),expectedVersion:r.version});p.draft.commit();const roof=buildRoofSpecFromLoop(detectDomeWallLoops(b.list())[0],{id:'corner/roof',style:'dome'});b.create(roof);add(b);const g=bake(b),w=compileWalkWorld(g),n=p.plan.normal,s=p.plan.seam;let st={x:s[0]+n[0]*.8,z:s[1]+n[1]*.8,footY:.18,bodyYaw:Math.atan2(n[0],n[1])};for(let i=0;i<36;i++)st=resolveWalk(w,st,{dx:-n[0]*.05,dz:-n[1]*.05,yaw:st.bodyYaw,seconds:.05});assert.ok(Math.abs(st.footY-.30)<1e-6&&!st.blocked);for(let i=0;i<40;i++)st=resolveWalk(w,st,{dx:n[0]*.05,dz:n[1]*.05,yaw:st.bodyYaw,seconds:.05});assert.ok(Math.abs(st.footY-.18)<1e-6&&!st.blocked);g.geometry.dispose()});
test('POS RF save import exact floor and whole real buffers',()=>{const b=make();add(b,{role:'tile'});const g=bake(b),s=exportBoardState(b),a=new Board('corner');const result=importBoardState(a,s.json,{expectedRevision:a.revision,handcraftA:true});assert.ok(result.ok);const h=bake(a);assert.deepEqual(arrays(g),arrays(h));g.geometry.dispose();h.geometry.dispose()});
test('POS RF explicitly remove floor then remove wall',()=>{const b=make(),r=add(b);b.remove(r.id);b.remove(b.list()[0].id);assert.equal(b.list().length,23)});
for(const [name,fn] of [
 ['outside',b=>spec(b,{point:[2.3,0]})],['NaN point',b=>spec(b,{point:[NaN,0]})],['glass',b=>spec(b,{role:'glass'})],['metal',b=>spec(b,{role:'metal'})],['too high',b=>spec(b,{height:.17})],['too thin',b=>spec(b,{height:.01})],
 ['forged altered ring',b=>{const s=spec(b);s.roundFloor.inner[0][0]+=.04;b.create(s)}],['forged duplicate host',b=>{const s=spec(b);s.roundFloor.wallIds[1]=s.roundFloor.wallIds[0];b.create(s)}],
 ['forged unknown host',b=>{const s=spec(b);s.roundFloor.wallIds[0]='corner/false';b.create(s)}],['cross-scope host',b=>{const s=spec(b);s.roundFloor.wallIds[0]='foreign/w';b.create(s)}],
 ['wrong construction',b=>{const s=spec(b);s.construction='solid';b.create(s)}],['missing config',b=>{const s=spec(b);delete s.roundFloor;b.create(s)}],['altered bounds',b=>{const s=spec(b);s.widthM+=.05;b.create(s)}],
 ['nonconvex',b=>{const s=spec(b);s.roundFloor.inner[0]=[.01,.01];b.create(s)}],['tilt',b=>{const s=spec(b);s.tiltRad=.1;b.create(s)}],['yaw',b=>{const s=spec(b);s.yawRad=.1;b.create(s)}],
 ['base wrong',b=>{const s=spec(b);s.baseY=.19;b.create(s)}],['stale request',b=>previewRoundFloor(b,[0,0],{id:'corner/f'},{expectedRevision:0,expectedHead:null})],
 ['roof field trick',b=>{const s=spec(b);s.roof={};b.create(s)}],
 ])test('NEG RF '+name,()=>{const b=make();reject(b,()=>fn(b))});
test('NEG RF open ring',()=>{const b=make();b.remove(b.list()[0].id);reject(b,()=>spec(b))});
test('NEG RF wrong height ring',()=>{const b=make(),r=b.list()[0];b.previewControlledEdit(r.id,{expectedRevision:b.revision,expectedVersion:r.version,transform:p=>({...p,poly:p.poly.map(([x,y])=>[x,y+.02])})}).commit();reject(b,()=>spec(b))});
test('NEG RF duplicate floor zero writes',()=>{const b=make();add(b);reject(b,()=>b.create({...spec(b),id:'corner/f2'}))});
test('NEG RF cannot silently detach by removing wall',()=>{const b=make();add(b);reject(b,()=>b.remove(b.list()[0].id))});
test('NEG RF stale two-frame commit',()=>{const b=make(),d=previewRoundFloor(b,[0,0],{id:'corner/f'},opts(b));b.remove(b.list()[0].id);reject(b,()=>d.commit())});
test('NEG RF cannot copy fixed bound source',()=>{const b=make(),r=add(b);reject(b,()=>b.copy(r.id,'corner/f2',[.2,0]))});
test('NEG RF source-only forged import zero write',()=>{const b=make();add(b);const s=JSON.parse(exportBoardState(b).json);s.records.at(-1).part.meta.roundFloor.inner[0][0]+=.02;const old=state(b);const r=importBoardState(b,JSON.stringify(s),{expectedRevision:b.revision});assert.equal(r.ok,false);assert.deepEqual(state(b),old)});
test('NEG RF extra branch attached to ring',()=>{const b=make();b.create({id:'corner/branch',role:'wood',construction:'logWall',widthM:1,height:1.75,depthM:.19,baseY:.18,origin:[2.7,0],yawRad:0});reject(b,()=>spec(b))});
test('NEG RF arbitrary rectangular floor host',()=>{const b=make(4);reject(b,()=>spec(b))});
test('NEG RF exact board capacity prospect rejects single added child',()=>{const b=make(),g=bake(b),missing=1024-g.totalChildren;g.geometry.dispose();const batch=Array.from({length:missing},(_,i)=>({id:'corner/filler'+i,role:'wood',widthM:.2,depthM:.2,height:.1,baseY:.18,origin:[4,4],construction:'solid'}));b.previewCreateBatch(batch,opts(b)).commit();reject(b,()=>add(b))});
test('POS RF optional real bevel never reconstructs enclosing box',()=>{const b=make(),p=add(b).part,a=bakeCreativeParts([p]),g=bakeCreativeParts([p],{bevelMeters:.012});assert.equal(g.geometry.index.count,a.geometry.index.count);const m=new T.Mesh(g.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));m.updateMatrixWorld(true);assert.equal(new T.Raycaster(new T.Vector3(2,1,2),new T.Vector3(0,-1,0)).intersectObject(m).length,0);a.geometry.dispose();g.geometry.dispose();m.material.dispose()});
