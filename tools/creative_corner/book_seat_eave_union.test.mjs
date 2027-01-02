import test from 'node:test';import assert from 'node:assert/strict';
import {Raycaster,Mesh,MeshBasicMaterial,Vector3,DoubleSide} from 'three';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {upperRoomWallSupport} from './upper_wall_support.mjs';
import {previewFloorShaft,previewShaftRail} from './floor_shaft.mjs';
import {planRoomBrush} from './room_brush.mjs';
import {planDirectStair,validateStairClearance} from './direct_stair.mjs';
import {detectClosedWallLoops,buildRoofSpecFromLoop,previewRoofParamEdit} from './roof_generator.mjs';
import {buildDefaultOpeningSpec,previewAddOpening} from './wall_openings.mjs';
import {previewWindowSash} from './window_sash.mjs';
import {compileWalkWorld,resolveWalk} from './walk_collision.mjs';
import {exportBoardState,importBoardState,validateScenePacket} from './scene_persistence_adapter.mjs';
const id='corner/deck',cut={x0:-.75,x1:.75,z0:-.75,z1:.75},rev=b=>({expectedRevision:b.revision,expectedHead:b.historyHead}),opts=(b,i)=>({...rev(b),expectedVersion:b.get(i).version}),bake=b=>bakeCreativeParts(b.list().map(r=>r.part),{handcraftA:true}),state=b=>JSON.stringify([b.list(),b.revision,b.historyDepth]),near=(a,b)=>Math.abs(a-b)<.001;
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
const P=(n,f)=>test('POS BOOK SEAT EAVE '+n,f),N=(n,f)=>test('NEG BOOK SEAT EAVE '+n,f);
// Pure generated anonymous house, never a copied player save.
const blank=exportBoardState(full()).json;
function newHouse(){const b=new Board('corner');let r=importBoardState(b,blank,{expectedRevision:0,handcraftA:true});assert(r.ok,r.errors);r.baked?.geometry.dispose();return b;}
function withFurn(){let b=newHouse();addSeat(b,'ground-seat',groundSeat);addSeat(b,'mid-seat',midSeat,2.65,d1);addSeat(b,'top-seat',topSeat,4.81,d2);addDesk(b,'mid-desk',midDesk,2.65,d1);addDesk(b,'top-desk',topDesk,4.81,d2);return b;}
const R='corner/toproof', change=(b,patch)=>previewRoofParamEdit(b,R,patch,opts(b,R)).commit(), wood=b=>change(b,{rafters:'underlay'}), timber=()=>{const b=withFurn();wood(b);return b};
const all=b=>b.list().map(r=>r.part),withBake=(b,f)=>{const g=bake(b);try{return f(g)}finally{g.geometry.dispose()}},buffer=(g,k)=>k==='index'?g.geometry.index.array:g.geometry.attributes[k].array;
const states=b=>b.list().filter(r=>r.id!==R), reject=(b,f,pattern)=>{const s=state(b);assert.throws(f,pattern);assert.equal(state(b),s)};
import {bookAnchor,bookHost,validateBookAgainst} from './desk_book.mjs';
import {planSeatInteraction,seatPlanLive,beginSeatMotion,advanceSeatMotion,requestSeatMotionExit} from './seat_interaction.mjs';
const M='corner/mid-desk',T='corner/top-desk',MB='corner/mid-book',TB='corner/top-book',MS='corner/mid-seat',TS='corner/top-seat';
function book(b,id,host,u=.08,v=0,dyaw=0,extra={}){const h=b.get(host),q=h.part,origin=[q.origin[0]+Math.cos(q.yaw)*u+Math.sin(q.yaw)*v,q.origin[1]-Math.sin(q.yaw)*u+Math.cos(q.yaw)*v],yaw=q.yaw+dyaw;return {id,role:'wood',construction:'deskBook',origin,yawRad:yaw,baseY:q.meta.baseY+q.meta.height,widthM:.22,height:.04,depthM:.16,color:0x426e63,deskAnchor:bookAnchor(h,...origin,yaw),...extra}}
const pre=timber();pre.create(book(pre,MB,M));pre.create(book(pre,TB,T));const packet=exportBoardState(pre).json;
function complete(){let b=new Board('corner');let q=importBoardState(b,packet,{expectedRevision:0,handcraftA:true});assert(q.ok,q.errors);q.baked?.geometry.dispose();return b}
function coverage(b,id){return withBake(b,g=>validateBookAgainst(b.get(id).part,b.list(),g))}
function clone(b){const q=new Board('corner'),r=importBoardState(q,exportBoardState(b).json,{expectedRevision:0,handcraftA:true});assert(r.ok,r.errors);r.baked?.geometry.dispose();return q}
function nearSeat(b,id,f){return withBake(b,g=>{const w=compileWalkWorld(g),s=b.get(id).part,baseY=s.meta.baseY;let chosen;
 for(const [dx,dz] of [[0,.65],[0,.75],[0,-.65],[0,-.75],[.65,0],[-.65,0]]){const p={active:true,x:s.origin[0]+dx,z:s.origin[1]+dz,footY:baseY,bodyYaw:Math.atan2(dx,dz),yaw:Math.atan2(dx,dz),grounded:true};try{chosen={p,q:planSeatInteraction(b,g,w,p,id)};break}catch{}}
 assert(chosen,'no real seat path '+id);return f(g,w,chosen.p,chosen.q)
})}
function motion(session,w,p,target){let n=0,trace=[];while(session&&session.phase!==target){assert(++n<120);const a=advanceSeatMotion(session,w,p,.05);session=a.session;p=a.walk;trace.push([p.footY,session?.weight??0])}return {session,p,trace}}
P('real complete upper roof and two independent books, tables/stools',()=>{const b=complete();withBake(b,g=>{assert.equal(g.children.filter(c=>c.bookPart).length,10);assert.equal(g.children.filter(c=>c.timberUnderlay).length,2);assert.equal(g.children.filter(c=>c.timberGable).length,2);assert.equal(g.children.filter(c=>c.furniturePart==='top').length,2);assert.equal(g.children.filter(c=>c.furniturePart==='seat').length,3);assert(g.children.some(c=>c.shaftRail));assert.ok(g.totalChildren<=1024)})});
P('both books true full support and independent bound identities',()=>{const b=complete();assert(coverage(b,MB)>.9999&&coverage(b,TB)>.9999);assert.notEqual(bookHost(b.get(MB).part,b.list()).id,bookHost(b.get(TB).part,b.list()).id)});
P('actual 14-leg stairs stay walkable after both books',()=>assert(near(wholePath(complete()).footY,.18)));
P('mixed source and all arrays exact roundtrip',()=>{const b=complete(),q=clone(b);assert.deepEqual(all(b),all(q));withBake(b,a=>withBake(q,g=>same(a,g)))});
P('actual roof change leaves both exact book anchors and furniture source',()=>{const b=complete(),a=[MB,TB,MS,TS,M,T].map(id=>b.get(id));change(b,{rafters:undefined});assert.deepEqual(a,[MB,TB,MS,TS,M,T].map(id=>b.get(id)));wood(b);assert(coverage(b,MB)>.9999&&coverage(b,TB)>.9999)});
P('upper desk real move follows its book, not other book, one undo restores',()=>{const b=complete(),q=clone(b),old=b.get(MB),n=b.historyDepth;b.move(T,{dxM:.08});assert.equal(b.historyDepth,n+1);assert.deepEqual(old,b.get(MB));assert(coverage(b,TB)>.9999);assert.equal(b.get(TB).part.meta.deskAnchor.hostVersion,b.get(T).version);b.undo();withBake(b,a=>withBake(q,g=>same(a,g)))});
P('middle desk real rotation follows independent book one undo',()=>{const b=complete(),q=clone(b),old=b.get(TB);b.previewControlledEdit(M,{op:'yaw',transform:p=>({...p,yaw:.1,meta:{...p.meta,yawRad:.1}})}).commit();assert.deepEqual(b.get(TB),old);assert(coverage(b,MB)>.9999);b.undo();withBake(b,a=>withBake(q,g=>same(a,g)))});
P('mid stool real physical sit and stand with book/roof no authored write',()=>{const b=complete(),a=state(b);nearSeat(b,MS,(g,w,p,q)=>{const s=motion(beginSeatMotion(q),w,p,'seated');assert(s.session.weight===1&&Math.abs(s.p.footY-q.top)<.003);const e=motion(requestSeatMotionExit(s.session,w,s.p),w,s.p,null);assert(!e.session&&Math.hypot(e.p.x-p.x,e.p.z-p.z)<.002)});assert.equal(state(b),a)});
P('top stool real physical sit/stand with wood roof and other table book',()=>{const b=complete(),a=state(b);nearSeat(b,TS,(g,w,p,q)=>{const s=motion(beginSeatMotion(q),w,p,'seated');assert(s.session.weight===1&&Math.abs(s.p.footY-q.top)<.003);const e=motion(requestSeatMotionExit(s.session,w,s.p),w,s.p,null);assert(!e.session&&Math.hypot(e.p.x-p.x,e.p.z-p.z)<.002)});assert.equal(state(b),a)});
P('seated transient does not serialize; source save stays exact',()=>{const b=complete(),a=exportBoardState(b).json;nearSeat(b,MS,(g,w,p,q)=>{const s=motion(beginSeatMotion(q),w,p,'seated');assert(s.session.weight===1);assert.equal(exportBoardState(b).json,a);const restored=clone(b);assert.deepEqual(all(restored),all(b));});});
N('table with book cannot delete',()=>{const b=complete();reject(b,()=>b.remove(T),/BOOK/)});
N('book must not host another book on same top',()=>{const b=complete();reject(b,()=>b.create(book(b,'corner/bad',TB)),/BOOK_NEEDS_TABLE/)});
N('stool cannot host a book',()=>{const b=complete();reject(b,()=>b.create(book(b,'corner/bad',TS)),/BOOK_NEEDS_TABLE/)});
N('roof cannot host a book',()=>{const b=complete();reject(b,()=>b.create(book(b,'corner/bad',R)),/BOOK_NEEDS_TABLE/)});
N('book cannot use same top space as existing book',()=>{const b=complete();reject(b,()=>b.create(book(b,'corner/bad',T)),/BOOK_OBSTRUCTED/)});
N('table shrinking through book rejects in same complete house',()=>{const b=complete();b.move(TB,{dxM:.07});reject(b,()=>b.resize(T,{axis:'x',deltaM:-.22,anchor:'center'}),/BOOK|FURNITURE/)});
N('book false height source cannot float',()=>{const b=complete();reject(b,()=>b.create(book(b,'corner/bad',T,-.1,0,0,{baseY:7})),/BOOK/)});
N('roof cannot remove host wall/raise exposed low clearance',()=>{const b=complete();reject(b,()=>change(b,{rafters:'exposed'}),/RAFTERS/);reject(b,()=>b.remove(b.get(R).part.meta.roof.wallIds[0]))});
N('forged book generation rejects actual full imported source without writes',()=>{const b=complete(),q=JSON.parse(exportBoardState(b).json),s=state(b);q.records.find(r=>r.id===TB).part.meta.deskAnchor.hostGeneration++;assert(!importBoardState(b,JSON.stringify(q),{expectedRevision:b.revision,handcraftA:true}).ok);assert.equal(state(b),s)});
N('forged book child rail rejects all source writes',()=>{const b=complete(),q=JSON.parse(exportBoardState(b).json),s=state(b);q.records.find(r=>r.id===TB).part.meta.deskAnchor.childId='corner/deck3/shaft-rail/x1/post/1';assert(!importBoardState(b,JSON.stringify(q),{expectedRevision:b.revision,handcraftA:true}).ok);assert.equal(state(b),s)});
N('actual same-level seat plan stale after unrelated book edit',()=>{const b=complete();nearSeat(b,MS,(g,w,p,q)=>{b.move(TB,{dzM:.03});assert(!seatPlanLive(q,b,g,w))})});
N('actual same-level seat plan stale after roof edit',()=>{const b=complete();nearSeat(b,MS,(g,w,p,q)=>{change(b,{rafters:undefined});assert(!seatPlanLive(q,b,g,w))})});
N('actual book is not low stool even when same level',()=>{const b=complete();nearSeat(b,MS,(g,w,p)=>assert.throws(()=>planSeatInteraction(b,g,w,p,MB),/SEAT_NOT_STOOL/))});
N('actual high floor stool cannot sit from different floor',()=>{const b=complete();nearSeat(b,MS,(g,w,p)=>assert.throws(()=>planSeatInteraction(b,g,w,p,TS),/SEAT_SAME_LEVEL/))});
N('actual rail entrance unsafe edit denied while books and roof present',()=>{const b=complete();reject(b,()=>previewShaftRail(b,d2,['x0','x1','z0','z1'],opts(b,d2)).commit(),/STAIR_OBSTRUCTED/)});
N('global true children cap includes both books and roof, no partial commit',()=>{const b=complete();let blocked=false;for(let i=0;i<16;i++){const s=state(b);try{b.create({id:'corner/budget'+i,role:'wood',construction:'floorPlanks',origin:[0,0],yawRad:0,widthM:5.2,depthM:5.2,height:.12,baseY:8+i*2})}catch(e){assert.match(e.message,/CREATIVE_BOARD_CHILD_BUDGET/);assert.equal(state(b),s);blocked=true;break}}assert(blocked);withBake(b,g=>assert(g.children.length<=1024&&g.children.length>900))});
