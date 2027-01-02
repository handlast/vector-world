import test from 'node:test';import assert from 'node:assert/strict';import * as T from 'three';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,bakeCreativeParts,validateCreativeCandidate,MAX_PARENT_CHILDREN,MAX_BOARD_CHILDREN} from './creative_material_consumer.mjs';
import {derivePanelFamily} from './material_panel_family.mjs';
import {deriveBrickMortar,deriveBondWithMortar} from './brick_mortar.mjs';
import {MATERIAL_CONSTRUCTION_PRESETS} from './framed_panel_family.mjs';
import {wallLocalBasis,buildDefaultOpeningSpec,previewAddOpening} from './wall_openings.mjs';
import {previewRoundAperture,validateSharedOpeningGroups} from './round_aperture.mjs';
import {planGesture} from './gesture.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
const spec={id:'corner/brick',role:'tile',construction:'runningBond',origin:[0,0],widthM:3.5,height:2.2,depthM:.18,color:0xbe6c43,baseY:.18,yawRad:0};
const make=(p={})=>{const b=new Board('corner');b.create({...spec,...p},{expectedRevision:b.revision});return b};
const part=b=>b.list()[0].part,raw=p=>derivePanelFamily(p,MATERIAL_CONSTRUCTION_PRESETS.runningBond.recipe,{maxChildren:256}).children;
const withBake=(p,fn,opts={})=>{const g=bakeCreativeParts([p],opts);try{return fn(g)}finally{g.geometry.dispose()}};
const area=p=>Math.abs(p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-b[0]*a[1]},0))/2;
const hash=g=>Object.fromEntries([...Object.entries(g.geometry.attributes).map(([k,v])=>[k,v.array]),['index',g.geometry.index.array]]);
const pos=(n,f)=>test('POS '+n,f),neg=(n,f)=>test('NEG '+n,f);
function ray(p,g,u,v,side=1){
 const f=wallLocalBasis(p),[x,y]=f.toLocalXY(u,v),c=Math.cos(p.yaw),s=Math.sin(p.yaw),z=(p.z[0]+p.z[1])/2+side*(f.depth+.5);
 const mesh=new T.Mesh(g.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));mesh.updateMatrixWorld(true);
 try{return new T.Raycaster(new T.Vector3(p.origin[0]+c*x+s*z,y,p.origin[1]-s*x+c*z),new T.Vector3(-s*side,0,-c*side),0,2*(f.depth+.5)).intersectObject(mesh)}
 finally{mesh.material.dispose()}
}
function withOpen(p,kind='window',frameStyle='none'){const op=buildDefaultOpeningSpec(p,{kind,widthM:1.2,heightM:kind==='door'?1.5:.7,centerU:1.75,sillV:.8,frameStyle});return {...p,meta:{...p.meta,openings:[op]}}}
function grid(p,g,step=.067){const f=wallLocalBasis(p),ops=p.meta.openings??[];let n=0;for(let v=.009;v<f.height-.004;v+=step)for(let u=.009;u<f.width-.004;u+=step){const inside=ops.some(o=>u>o.u0&&u<o.u1&&v>o.v0&&v<o.v1);for(const side of [1,-1])assert.equal(ray(p,g,u,v,side).length>0,!inside,JSON.stringify({u,v,side}));n++;}return n}
function walk(g,x=0){const w=compileWalkWorld(g);let p={x,z:1,footY:.18,bodyYaw:0};for(let i=0;i<45;i++)p=resolveWalk(w,p,{dx:0,dz:-.05,yaw:0,seconds:.05});return p}
pos('original brick geometry/identity retained and separate mortar real prisms',()=>{const p=part(make()),old=raw(p),a=deriveCreativeParts(p);assert.deepEqual(a.filter(c=>c.masonryBrick).map(c=>c.part),old.map(c=>c.part));assert.ok(a.some(c=>c.masonryMortar));assert.ok(a.filter(c=>c.masonryMortar).every(c=>c.part.role==='concrete'&&c.part.meta.isSubpart&&c.part.z[0]>p.z[0]&&c.part.z[1]<p.z[1]));assert.equal(new Set(a.map(c=>c.childId)).size,a.length)});
pos('old 25mm vertical and 20mm horizontal transparent seams physically opaque from both sides',()=>{const p=part(make());withBake(p,g=>{for(const [u,v] of [[.4625,.1],[.2,.23]])for(const side of [1,-1]){const h=ray(p,g,u,v,side);assert.equal(h.length,2);assert.ok(h.every(a=>g.childAt(a).masonryMortar&&g.memberAt(a)===p.id));assert.ok(Math.abs(Math.abs(h[0].point.z)-.082)<1e-6)}})});
pos('true continuous projected coverage on rectangular old wall and no overlap',()=>{const p=part(make()),a=deriveCreativeParts(p);assert.ok(Math.abs(a.reduce((s,c)=>s+area(c.part.poly),0)-3.5*2.2)<1e-8);for(let i=0;i<a.length;i++)for(let j=i+1;j<a.length;j++){const x=a[i].part.poly,y=a[j].part.poly;assert.ok(Math.min(x[2][0],y[2][0])-Math.max(x[0][0],y[0][0])<1e-8||Math.min(x[2][1],y[2][1])-Math.max(x[0][1],y[0][1])<1e-8)}});
pos('dense real bidirectional rays preserve true unframed window',()=>{const p=withOpen(part(make()));withBake(p,g=>assert.ok(grid(p,g) > 1600))});
pos('real door passage while adjacent brick and gray joint block character',()=>{const p=part(make());withBake(p,g=>assert.ok(walk(g).z>0));withBake(withOpen(p,'door'),g=>{assert.ok(walk(g).z<-.7);assert.ok(walk(g,-1.25).z>0)})});
pos('rotated translated wall and opening retain exact ray blocking',()=>{const p=withOpen(part(make({origin:[1,-1],yawRad:1.07})));withBake(p,g=>assert.ok(grid(p,g,.11)>600))});
pos('tilted wall local basis keeps continuous coverage and true opening',()=>{const p=withOpen(part(make({tiltRad:.21})));withBake(p,g=>assert.ok(grid(p,g,.115)>500))});
pos('thin wall positive mortar depth and dense coverage',()=>{const p=part(make({depthM:.035}));withBake(p,g=>assert.ok(grid(p,g,.15)>300))});
pos('true face-chamfer has new normals and sealed brick corner line, mortar not beveled',()=>{const p=part(make());withBake(p,a=>withBake(p,b=>{assert.ok(b.tris()>a.tris());assert.equal(a.children.filter(c=>c.masonryMortar).length,b.children.filter(c=>c.masonryMortar).length);for(const [u,v] of [[.445,.215],[.005,.005],[.4625,.23],[.4751,.2401]])for(const side of [1,-1])assert.ok(ray(p,b,u,v,side).length>0);assert.ok(grid(p,b,.12)>500)},{bevelMeters:.018}))});
pos('no derived mortar saved, real old source imports and buffers exact',()=>{const b=make(),p=part(b),op=buildDefaultOpeningSpec(p,{kind:'window',frameStyle:'none'});previewAddOpening(b,p.id,op,{expectedRevision:b.revision,expectedHead:b.historyHead,expectedVersion:b.get(p.id).version}).commit();const save=exportBoardState(b);assert.ok(save.ok&&!save.json.includes('masonryMortar')&&!save.json.includes('/derived/mortar'));const c=new Board('corner');assert.ok(importBoardState(c,save.json,{expectedRevision:c.revision}).ok);assert.deepEqual(part(b),part(c));withBake(part(b),g=>withBake(part(c),h=>assert.deepEqual(hash(g),hash(h))))});
pos('large parent coarsens bounded without hole or persisted schema change',()=>{const p=part(make({widthM:7.8,height:2.9})),a=deriveCreativeParts(p);assert.ok(a.length<=MAX_PARENT_CHILDREN&&a.some(c=>c.masonryCoarse>1));withBake(p,g=>assert.ok(grid(p,g,.19)>500))});
pos('brick course mortar and true shared circular door use same ledger',()=>{const b=new Board('corner'),pts=Array.from({length:25},(_,i)=>[2.2*Math.cos(i*Math.PI/12),2.2*Math.sin(i*Math.PI/12)]),plan=planGesture(pts,{parts:[],role:'tile',construction:'runningBond',height:1.75,depthM:.19,baseY:.18,color:0xbe6c43,idPrefix:'corner/w',mode:'commit',simplifyTolM:0});b.previewCreateBatch(plan.specs,{expectedRevision:b.revision,expectedHead:b.historyHead}).commit();const id=b.list()[0].id;const p=previewRoundAperture(b,id,{side:'right',id:'shared-brick-door',widthM:.85,heightM:1.1,frameStyle:'none'},{expectedRevision:b.revision,expectedHead:b.historyHead,expectedVersion:b.get(id).version});p.draft.commit();assert.equal(validateSharedOpeningGroups(b.list()).length,1);const g=bakeCreativeParts(b.list().map(r=>r.part));try{assert.ok(g.children.some(c=>c.masonryMortar));assert.ok(g.totalChildren<=MAX_BOARD_CHILDREN)}finally{g.geometry.dispose()}});
for(const [role,construction] of [['wood','slats'],['glass','glazedFrame'],['metal','openFrame'],['tile','solid'],['concrete','precast'],['wood','solid']])neg('unrelated free construction unchanged '+role+' '+construction,()=>{const p=part(make({role,construction})),a=deriveCreativeParts(p);assert.ok(a.every(c=>!c.masonryMortar&&!c.masonryBrick));});
for(const n of [0,-1,257,NaN,Infinity,1.2,'100'])neg('invalid mortar budget '+String(n),()=>{const p=part(make());assert.throws(()=>deriveBrickMortar(p,raw(p),{maxChildren:n}),/MORTAR_INVALID_BUDGET/)});
neg('wrong source material cannot derive hidden mortar',()=>{const p=part(make());assert.throws(()=>deriveBrickMortar({...p,role:'wood'},raw(p)),/MORTAR_REQUIRES/)});
neg('forged row cannot escape true wall',()=>{const p=part(make()),a=structuredClone(raw(p));a[0].x0=-99;assert.throws(()=>deriveBrickMortar(p,a),/MORTAR_INVALID_BRICK/)});
neg('overlapping bricks cannot silently build a joint',()=>{const p=part(make()),a=structuredClone(raw(p));a[1].x0=a[0].x0+.01;assert.throws(()=>deriveBrickMortar(p,a),/MORTAR_OVERLAPPING_BRICKS/)});
neg('empty brick family rejected',()=>assert.throws(()=>deriveBrickMortar(part(make()),[]),/MORTAR_INVALID_BUDGET/));
neg('board cap includes physical mortar children, not just visible bricks',()=>assert.throws(()=>validateCreativeCandidate(part(make()),{counts:new Map(),totalChildren:1000}),/BOARD_CHILD_BUDGET/));
neg('too low strict budget cannot return missing joints',()=>{const p=part(make());assert.throws(()=>deriveBondWithMortar(p,MATERIAL_CONSTRUCTION_PRESETS.runningBond.recipe,{maxChildren:1}),/PARENT_CHILD_BUDGET/)});
neg('outside wall and intentional opening do not gain invisible blocker',()=>{const p=withOpen(part(make()));withBake(p,g=>{for(const side of [1,-1]){assert.equal(ray(p,g,-.01,.5,side).length,0);assert.equal(ray(p,g,p.meta.openings[0].u0+.003,1,side).length,0)}})});
