import test from 'node:test';import assert from 'node:assert/strict';
import {Raycaster,Mesh,MeshBasicMaterial,Vector3,DoubleSide} from 'three';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {upperRoomWallSupport} from './upper_wall_support.mjs';
import {previewFloorShaft,previewShaftRail} from './floor_shaft.mjs';
import {planRoomBrush} from './room_brush.mjs';
import {planDirectStair,validateStairClearance} from './direct_stair.mjs';
import {detectClosedWallLoops,buildRoofSpecFromLoop} from './roof_generator.mjs';
import {buildDefaultOpeningSpec,previewAddOpening} from './wall_openings.mjs';
import {previewWindowSash} from './window_sash.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
import {exportBoardState,importBoardState,validateScenePacket} from './scene_persistence_adapter.mjs';
const id='corner/deck',cut={x0:-.75,x1:.75,z0:-.75,z1:.75},rev=b=>({expectedRevision:b.revision,expectedHead:b.historyHead}),opts=(b,i)=>({...rev(b),expectedVersion:b.get(i).version}),bake=b=>bakeCreativeParts(b.list().map(r=>r.part)),state=b=>JSON.stringify([b.list(),b.revision,b.historyDepth]),near=(a,b)=>Math.abs(a-b)<.001;
const rot=(a,b,yaw)=>[Math.cos(yaw)*a+Math.sin(yaw)*b,-Math.sin(yaw)*a+Math.cos(yaw)*b];
function floor(b,i=id,y=2.65,yaw=0,c=cut,w=4,d=4){b.create({id:i,role:'wood',color:0xb88955,construction:'floorPlanks',widthM:w,depthM:d,height:.12,baseY:y-.12,origin:[0,0],yawRad:yaw},rev(b));if(c)previewFloorShaft(b,i,c,opts(b,i)).commit();return b}
function ray(g,x,z,y){const m=new Mesh(g.geometry,new MeshBasicMaterial({side:DoubleSide}));m.updateMatrixWorld(true);const hit=new Raycaster(new Vector3(x,y+.004,z),new Vector3(0,-1,0),0,.008).intersectObject(m)[0];m.material.dispose();return hit&&g.childAt(hit)}
function host(b,g,i=id,p=null){const r=b.get(i),top=r.part.meta.baseY+r.part.meta.height,c=p?ray(g,...p,top):g.children.find(c=>c.sourceId===i&&c.floorPlank);assert.ok(c);return {kind:'member',id:i,childId:c.childId,version:r.version,generation:r.generation,topY:top}}
const spec=patch=>({id:'corner/wall',role:'wood',construction:'solid',origin:[0,1.5],widthM:3.4,depthM:.12,height:2,baseY:2.65,yawRad:0,...patch});
const bad=(b,f)=>{const s=state(b);assert.throws(f);assert.equal(state(b),s)};
function same(a,b){for(const k in a.geometry.attributes)assert.deepEqual(a.geometry.attributes[k].array,b.geometry.attributes[k].array);assert.deepEqual(a.geometry.index.array,b.geometry.index.array)}
const d1='corner/deck2',d2='corner/deck3',s1='corner/stair1',s2='corner/stair2',c1={x0:-1.38,x1:1.79,z0:-2.15,z1:-1.15},c2={x0:-1.38,x1:1.79,z0:1.05,z1:2.05};
function landing(b,g,i,p){return {pointXZ:p,host:host(b,g,i,p)}}
function stairs(){const b=new Board('corner');floor(b,d1,2.65,0,c1,3.92,5.5);floor(b,d2,4.81,0,c2,3.92,5.5);let g=bake(b);let p=planDirectStair(b,g,{host:{kind:'platform',id:'platform',topY:.18},pointXZ:[-1.38,-.75]},landing(b,g,d1,[-1.72,-1.65]),{id:s1,expectedRevision:b.revision,turn:'u'});b.previewCreateBatch([p.spec],rev(b)).commit();g.geometry.dispose();g=bake(b);p=planDirectStair(b,g,landing(b,g,d1,[-1.38,.65]),landing(b,g,d2,[-1.72,1.55]),{id:s2,expectedRevision:b.revision,turn:'u'});b.previewCreateBatch([p.spec],rev(b)).commit();g.geometry.dispose();for(const i of [d1,d2])previewShaftRail(b,i,['x1','z0','z1'],opts(b,i)).commit();b.resize(d2,{axis:'x',deltaM:.32,anchor:'center'},opts(b,d2));return b}
function room(b,points=[[-2.04,-2.64],[2.04,2.64]],i=d2){let g=bake(b);try{const h=host(b,g,i),p=planRoomBrush(points,{idPrefix:'corner/top',role:'wood',color:0xc79a63,construction:'solid',height:2,depthM:.12,baseY:h.topY,boardChildren:g.totalChildren,support:s=>!!upperRoomWallSupport(b,g,s,h)});b.previewCreateBatch(p.specs,rev(b)).commit();return p.specs.map(s=>s.id)}finally{g.geometry.dispose()}}
function roof(b,w){const l=detectClosedWallLoops(b.list()).find(l=>w.every(i=>l.wallIds.includes(i)));assert.ok(l&&near(l.eaveY,6.81));const r=buildRoofSpecFromLoop(l,{id:'corner/toproof',role:'tile',style:'gable',cladding:'craft',pitchDeg:28,overhangM:.25,thicknessM:.14});b.create(r,rev(b));return r}
function window(b,i,shape='rect'){const p=b.get(i).part,o={...buildDefaultOpeningSpec(p,{kind:'window',id:'win',widthM:.9,heightM:.9,sillV:.65,frameStyle:'glazed'}),...(shape==='rect'?{}:{shape}),frameWidthM:.045,frameRole:'wood'};previewAddOpening(b,i,o,opts(b,i)).commit()}
function full(){const b=stairs(),w=room(b);window(b,w[0],'circle');window(b,w[1]);previewWindowSash(b,w[1],'win',{hinge:'left',outward:-1,angleDeg:35},opts(b,w[1])).commit();roof(b,w);return b}
function wholePath(b){const g=bake(b),w=compileWalkWorld(g);let p={x:-2.10,z:-.75,footY:.18,bodyYaw:-Math.PI/2,grounded:true};for(const [dx,dz,n,y] of [[.04,0,91,1.415],[0,-.04,22,1.415],[-.04,0,82,2.65],[0,.04,58,2.65],[.04,0,74,3.73],[0,.04,22,3.73],[-.04,0,74,4.81],[.04,0,74,3.73],[0,-.04,22,3.73],[-.04,0,74,2.65],[0,-.04,58,2.65],[.04,0,82,1.415],[0,.04,22,1.415],[-.04,0,91,.18]]){for(let i=0;i<n;i++)p=resolveWalk(w,p,{dx,dz,yaw:-Math.PI/2,seconds:.05});assert.ok(near(p.footY,y)&&p.grounded&&!p.blocked,JSON.stringify(p))}g.geometry.dispose();return p}
import {tableSupport} from './furniture_table.mjs';
function addSeat(b,id,origin,baseY=.18,furnitureHost='platform',extra={}){return b.create({id:'corner/'+id,role:'wood',construction:'woodStool',furnitureHost,origin,widthM:.42,height:.16,depthM:.36,baseY,yawRad:0,...extra},rev(b));}
function addDesk(b,id,origin,baseY=.18,furnitureHost='platform',extra={}){return b.create({id:'corner/'+id,role:'wood',construction:'woodTable',furnitureHost,origin,widthM:.55,height:.65,depthM:.42,baseY,yawRad:0,...extra},rev(b));}
function checkSupports(b){const g=bake(b);try{for(const r of b.list().filter(r=>r.part.meta?.furnitureHost)){assert.equal(g.children.filter(c=>c.sourceId===r.id).length,5);assert(tableSupport(r.part,b.list(),g).every(v=>v>=.8));}}finally{g.geometry.dispose()}}
const topSeat=[1.55,.1],midSeat=[1.55,-.1],groundSeat=[1.6,2.2],topDesk=[.8,-1.5],midDesk=[-.4,-.1];
const P=(n,f)=>test('POS HOUSE SEAT '+n,f),N=(n,f)=>test('NEG HOUSE SEAT '+n,f);
// Pure generated anonymous house, never a copied player save.
const blank=exportBoardState(full()).json;
function newHouse(){const b=new Board('corner');let r=importBoardState(b,blank,{expectedRevision:0});assert(r.ok,r.errors);r.baked?.geometry.dispose();return b;}
function withFurn(){let b=newHouse();addSeat(b,'ground-seat',groundSeat);addSeat(b,'mid-seat',midSeat,2.65,d1);addSeat(b,'top-seat',topSeat,4.81,d2);addDesk(b,'mid-desk',midDesk,2.65,d1);addDesk(b,'top-desk',topDesk,4.81,d2);return b;}
P('three story enclosure and distinct wood stools and tables',()=>checkSupports(withFurn()));
P('all two staircase flights maintain fourteen actual runtime legs',()=>assert(near(wholePath(withFurn()).footY,.18)));
P('exact mixed saved source and all geometry arrays',()=>{let b=withFurn(),q=new Board('corner'),r=importBoardState(q,exportBoardState(b).json,{expectedRevision:0});assert(r.ok,r.errors);r.baked?.geometry.dispose();assert.deepEqual(b.list().map(r=>r.part),q.list().map(r=>r.part));const a=bake(b),z=bake(q);try{same(a,z)}finally{a.geometry.dispose();z.geometry.dispose()}});
P('furniture removal undo exact',()=>{const b=withFurn(),a=bake(b);b.remove('corner/top-seat');b.undo();const z=bake(b);try{same(a,z)}finally{a.geometry.dispose();z.geometry.dispose()}});
P('roof remains when editing seat',()=>{const b=withFurn(),a=b.get('corner/toproof');b.move('corner/top-seat',{dzM:.12});assert.deepEqual(b.get('corner/toproof'),a);checkSupports(b)});
P('upper window source exact even after desk resizing',()=>{const b=withFurn(),a=b.list().filter(r=>r.part.meta.openings);b.resize('corner/top-desk',{axis:'x',deltaM:.08});assert.deepEqual(b.list().filter(r=>r.part.meta.openings),a)});
P('both shaft rails and stairs exact after furniture move',()=>{const b=withFurn(),a=[d1,d2,s1,s2].map(i=>b.get(i));b.move('corner/top-seat',{dzM:.12});assert.deepEqual([d1,d2,s1,s2].map(i=>b.get(i)),a)});
P('window opens with furniture unchanged',()=>{const b=withFurn(),w=b.list().find(r=>r.part.meta.openings?.some(o=>o.sash)),a=b.list().filter(r=>r.part.meta.furnitureHost);previewWindowSash(b,w.id,'win',{hinge:'left',outward:-1,angleDeg:0},opts(b,w.id)).commit();assert.deepEqual(b.list().filter(r=>r.part.meta.furnitureHost),a)});
P('top wall still has aggregate support when nearby furniture present',()=>{const b=withFurn(),g=bake(b);try{assert(upperRoomWallSupport(b,g,spec({origin:[0,-2.5],baseY:4.81}),host(b,g,d2)).substrate>.999)}finally{g.geometry.dispose()}});
P('second level room support with stool present unchanged',()=>{const b=withFurn(),g=bake(b);try{assert(upperRoomWallSupport(b,g,spec({origin:[0,2.5],baseY:2.65}),host(b,g,d1)).substrate>.999)}finally{g.geometry.dispose()}});
N('middle desk intersects upper staircase exactly',()=>{const b=newHouse();bad(b,()=>addDesk(b,'blocked-desk',[.8,1.95],2.65,d1))});
N('stool directly in top shaft has no actual feet',()=>{const b=newHouse();bad(b,()=>addSeat(b,'bad-seat',[0,1.55],4.81,d2))});
N('stool directly in lower shaft',()=>{const b=newHouse();bad(b,()=>addSeat(b,'bad-seat',[0,-1.65],2.65,d1))});
N('outer edge off deck has no support',()=>{const b=newHouse();bad(b,()=>addSeat(b,'bad-seat',[2.05,0],4.81,d2))});
N('stool intersects top wall',()=>{const b=newHouse();bad(b,()=>addSeat(b,'bad-seat',[1.96,0],4.81,d2))});
N('wrong floor height cannot be accepted',()=>{const b=newHouse();bad(b,()=>addSeat(b,'bad-seat',[.8,0],4.81,d1))});
N('wrong floor top selected stair',()=>{const b=newHouse();bad(b,()=>addSeat(b,'bad-seat',[.8,0],4.81,s2))});
N('roof cannot host stool',()=>{const b=newHouse();bad(b,()=>addSeat(b,'bad-seat',[.8,0],4.81,'corner/toproof'))});
N('stool cannot host desk',()=>{const b=withFurn();bad(b,()=>addDesk(b,'bad-desk',topSeat,4.97,'corner/top-seat'))});
N('same actual top stool overlap rejects',()=>{const b=withFurn();bad(b,()=>addSeat(b,'bad-seat',topSeat,4.81,d2))});
N('same actual desk overlap rejects',()=>{const b=withFurn();bad(b,()=>addDesk(b,'bad-desk',topDesk,4.81,d2))});
N('remove occupied bearing floor rejects',()=>{const b=withFurn();bad(b,()=>b.remove(d2,opts(b,d2)))});
N('cut occupied deck cannot bypass true feet',()=>{const b=withFurn();bad(b,()=>previewFloorShaft(b,d2,{x0:.7,x1:1.9,z0:-.6,z1:.6},opts(b,d2)).commit())});
N('rail cannot be selected as room-support surface',()=>{const b=withFurn(),g=bake(b),c=g.children.find(c=>c.sourceId===d2&&c.shaftRail);try{bad(b,()=>upperRoomWallSupport(b,g,spec({baseY:4.81}),{...host(b,g,d2),childId:c.childId}))}finally{g.geometry.dispose()}});
N('stool cannot be selected as room-support surface',()=>{const b=withFurn(),g=bake(b),r=b.get('corner/top-seat'),c=g.children.find(c=>c.sourceId===r.id);try{bad(b,()=>upperRoomWallSupport(b,g,spec({baseY:4.97}),{kind:'member',id:r.id,childId:c.childId,version:r.version,generation:r.generation,topY:4.97}))}finally{g.geometry.dispose()}});
N('forged stool saved host rejects atomically',()=>{const b=withFurn(),p=JSON.parse(exportBoardState(b).json),a=state(b);p.records.find(r=>r.id==='corner/top-seat').part.meta.furnitureHost='corner/ghost';assert(!importBoardState(b,JSON.stringify(p),{expectedRevision:b.revision}).ok);assert.equal(state(b),a)});
N('invalid new stool rotated through upper wall is refused',()=>{const b=withFurn();bad(b,()=>addSeat(b,'bad-seat',[1.94,0],4.81,d2,{yawRad:.5}))});
N('invalid new top stool cannot rise unsupported',()=>{const b=withFurn();bad(b,()=>addSeat(b,'bad-seat',[.2,0],4.84,d2))});
