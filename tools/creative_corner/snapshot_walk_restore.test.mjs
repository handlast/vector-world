import test from 'node:test';import assert from 'node:assert/strict';
import {ManualPartTransactionPort as Board,buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {compileWalkWorld,resolveWalk,reconcileSnapshotWalk,RAT_WALK_BODY} from './walk_collision.mjs';
import {exportBoardState,importBoardState} from './scene_persistence_adapter.mjs';
const floor=(role='stone',more={})=>buildManualPartFromSpec({id:'corner/floor',role,color:0xa6a399,construction:{stone:'stoneFloor',wood:'floorPlanks',tile:'ceramicFloor'}[role],widthM:2.8,depthM:2.2,height:.18,baseY:.18,origin:[0,0],yawRad:0,...more});
const block=(more={})=>buildManualPartFromSpec({id:'corner/block',role:'wood',color:0xa6a377,construction:'solid',widthM:.9,depthM:.2,height:1.5,baseY:.18,origin:[0,0],yawRad:0,...more});
const p=(more={})=>({x:.11,z:.15,footY:.18,bodyYaw:.38,grounded:true,fallVelocity:0,...more});
function world(parts){const g=bakeCreativeParts(parts,{handcraftA:true});return {g,w:compileWalkWorld(g)}}
function run(parts,state=p(),cb){const {g,w}=world(parts);try{const before=structuredClone(state),r=reconcileSnapshotWalk(w,state);assert.deepEqual(state,before);cb(r,w);return r}finally{g.geometry.dispose()}}
function ok(r,state){assert.ok(r.ok&&r.corrected,r);assert.equal(r.state.x,state.x);assert.equal(r.state.z,state.z);assert.equal(r.state.bodyYaw,state.bodyYaw);assert.ok(r.state.grounded&&!r.state.blocked);assert.ok(r.state.footY-state.footY<=RAT_WALK_BODY.maxStepUpM+1e-8)}
for(const role of ['wood','tile','stone'])test('POS actual restored '+role+' floor safe lift and walk',()=>{const s=p();run([floor(role)],s,(r,w)=>{ok(r,s);assert.ok(r.state.footY>.33);const walk=resolveWalk(w,r.state,{dx:.05,dz:-.05,yaw:.38,seconds:.05});assert.ok(walk.grounded&&!walk.blocked&&walk.x>s.x)})});
test('POS translated rotated stone floor actual support',()=>{const s=p({x:-.24,z:.46,bodyYaw:-.8});run([floor('stone',{origin:[-.4,.4],yawRad:.5})],s,r=>ok(r,s))});
test('POS current floor height already supported no extra lift',()=>{const f=floor('wood');const s=p({footY:.36});run([f],s,r=>{assert.ok(r.ok&&!r.corrected);assert.ok(Math.abs(r.state.footY-.36)<.001)})});
test('POS empty restored ground preserves exact position',()=>{const s=p();run([],s,r=>{assert.ok(r.ok&&!r.corrected);assert.deepEqual(r.state,{...s,blocked:null})})});
test('POS roof overhead with valid body clearance allows real floor only',()=>{const s=p();run([floor('tile'),block({baseY:.91,height:.2,widthM:2,depthM:2})],s,r=>ok(r,s))});
test('POS floor high enough but nonoverlap other distant wall does not veto',()=>{const s=p();run([floor('wood'),block({origin:[1.4,0]})],s,r=>ok(r,s))});
test('POS explicit import genuine candidate preflight accepted and exact source',()=>{const a=new Board('corner'),f=floor('stone');a.create({id:f.id,role:f.role,color:f.color,construction:f.meta.construction,widthM:2.8,depthM:2.2,height:.18,baseY:.18,origin:[0,0],yawRad:0},{expectedRevision:0});const b=new Board('corner'),packet=exportBoardState(a);let verified=false;const r=importBoardState(b,packet.json,{expectedRevision:0,preValidate:(snapshot,district,candidate)=>{const w=compileWalkWorld(candidate);verified=reconcileSnapshotWalk(w,p()).ok;return verified;}});assert.ok(verified&&r.ok);assert.deepEqual(a.list().map(r=>r.part),b.list().map(r=>r.part))});
for(const [name,parts,state]of [
 ['tall wall only',[block()],p()],
 ['unmarked low block not semantic floor',[block({height:.16,widthM:2,depthM:2})],p()],
 ['glass panel',[block({role:'glass'})],p()],
 ['unsupported too high stone floor',[floor('stone',{height:.26})],p()],
 ['unsupported elevated floor does not lift through it',[floor('wood',{baseY:.25,height:.18})],p()],
 ['wall overlaps restored floor body',[floor('stone'),block()],p()],
 ['head hits low overhang',[floor('wood'),block({widthM:2,depthM:2,baseY:.65,height:.1})],p()],
 ['ceiling intersects original body',[floor('stone'),block({widthM:2,depthM:2,baseY:.42,height:.06})],p()],
 ['one floor footprint edge only',[floor('stone')],p({x:1.36,z:.1})],
 ['narrow partial plank patch insufficient footprint',[floor('wood',{widthM:.26,depthM:1.7,height:.10})],p({x:.10,z:0})],
 ['overlapping independent floor sources cannot lift through second floor',[floor('wood'),floor('tile',{id:'corner/other',origin:[.2,0],baseY:.32,height:.12})],p()],
 ['floor and unsupported low obstacle under foot',[floor('wood'),block({widthM:.4,depthM:.4,height:.1})],p()],
])test('NEG '+name,()=>run(parts,state,(r,w)=>{assert.equal(r.ok,false,r);assert.equal(r.state.blocked,'BODY_INSIDE_CONSTRUCT');assert.equal(r.state.footY,state.footY);assert.equal(r.state.x,state.x);assert.equal(r.state.z,state.z);assert.equal(r.state.bodyYaw,state.bodyYaw)}));
test('NEG ordinary gameplay call remains blocked for same initial overlap',()=>{const g=world([floor('stone')]);try{const s=p(),r=resolveWalk(g.w,s,{yaw:.38,seconds:0});assert.equal(r.blocked,'BODY_INSIDE_CONSTRUCT');assert.equal(r.footY,.18);assert.equal(RAT_WALK_BODY.maxStepUpM,.185)}finally{g.g.geometry.dispose()}});
test('NEG import unsafe wall refuses before live source ledger mutation',()=>{const a=new Board('corner');a.create({id:'corner/wall',role:'wood',widthM:1,depthM:.4,height:2,baseY:.18,origin:[0,0],yawRad:0},{expectedRevision:0});const b=new Board('corner'),state=JSON.stringify([b.list(),b.revision,b.historyDepth]),packet=exportBoardState(a);const r=importBoardState(b,packet.json,{expectedRevision:0,preValidate:(snapshot,district,candidate)=>{if(!reconcileSnapshotWalk(compileWalkWorld(candidate),p()).ok)throw Error('SNAPSHOT_PLAYER_BLOCKED');return true;}});assert.equal(r.ok,false);assert.equal(JSON.stringify([b.list(),b.revision,b.historyDepth]),state);assert.ok(r.errors.some(x=>x.includes('SNAPSHOT_PLAYER_BLOCKED')));});

// Real 3.2m house built by native input, saved from the web player.
const actualStoneFloor={"id":"corner/地板 29/1","role":"stone","color":10263436,"poly":[[-1.3800002216896723,0.18],[1.3800002216896723,0.18],[1.3800002216896723,0.36],[-1.3800002216896723,0.36]],"z":[-0.8149997320540592,0.8149997320540592],"origin":[1.2000001055764402,-0.4150000506734972],"yaw":-0.2722713633111158,"lod":"detail","seedVal":0.1,"meta":{"yawRad":-0.2722713633111158,"widthM":2.7600004433793446,"depthM":1.6299994641081184,"height":0.18,"baseY":0.18,"origin":[1.2000001055764402,-0.4150000506734972],"construction":"stoneFloor"}};
test('POS exact native stopped near rear edge of irregular stone paving restores normal grounded support',()=>{const s=p({x:.9674583247432665,z:.23182097377981514,bodyYaw:.38});run([actualStoneFloor],s,(r,w)=>{const stood=resolveWalk(w,{...s,footY:.3595285713672638},{seconds:0});assert.ok(stood.grounded&&!stood.blocked);ok(r,s);assert.equal(r.state.footY,stood.footY);assert.equal(r.state.footY,.3595285713672638);});});
test('NEG centre outside genuine slab with only leading foot overlap rejects restore',()=>{const s=p({x:1.47,z:.1});run([floor('stone')],s,r=>assert.equal(r.ok,false))});
test('NEG recorded native edge still rejects wall through body',()=>{const s=p({x:.9674583247432665,z:.23182097377981514,bodyYaw:.38});run([actualStoneFloor,block({origin:[s.x,s.z]})],s,r=>assert.equal(r.ok,false))});
