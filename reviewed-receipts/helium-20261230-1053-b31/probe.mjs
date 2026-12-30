import fs from 'node:fs';
import {ManualPartTransactionPort} from '../vw-light-root-1029/lane/research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from '../vw-light-root-1029/lane/tools/creative_corner/creative_material_consumer.mjs';
import {validateScenePacket,exportScenePacket,importScenePacket} from './isolated/tools/creative_corner_b31/scene_persistence_v2.mjs';
import {auditShadowReceiver} from './isolated/tools/creative_corner_b31/shadow_receiver_audit_v2.mjs';
import {evaluateSameFloorJoin} from './isolated/tools/creative_corner_b31/same_floor_join_guard_v2.mjs';
import {createAtomicJoinStore} from './isolated/tools/creative_corner_b31/atomic_join_transaction_v2.mjs';
import {checkTriangleBudget,computeSafeGridSpan,makeSafePairKey} from './isolated/tools/creative_corner_b31/budget_and_safe_grid_v2.mjs';
const board=new ManualPartTransactionPort('probe');
for(const [i,role,construction] of [[0,'wood','slats'],[1,'tile','runningBond'],[2,'concrete','precast'],[3,'metal','openFrame'],[4,'glass','glazedFrame']]){
 const opt={id:'probe/p'+i,role,construction,color:0x999999,origin:[i*4,2],widthM:2.3,height:1.7,depthM:.19,baseY:3,yawRad:.43,tiltRad:.12,lod:'detail'};
 if(role==='wood')opt.surfaceFinish='clearcoat';
 try{board.create(opt)}catch(e){delete opt.surfaceFinish;board.create(opt)}
}
const rows=board.list(),before=JSON.stringify(rows), baked=bakeCreativeParts(rows.map(r=>r.part));
const fixture={schemaVersion:2,records:rows};
fs.writeFileSync('actual-record-fixture.json',JSON.stringify(fixture,null,2)+'\n');
const A=validateScenePacket(fixture),exported=exportScenePacket(rows),imp=importScenePacket(JSON.stringify(fixture),rows);
const fake={schemaVersion:2,records:[{id:'x',sourceId:'x',generation:0,version:1,part:{role:'not-a-real-role',color:[],poly:[[0,0],[0,0],[0,0]],z:1,origin:[0,0,0],yaw:0,lod:0,seedVal:0,meta:{}}}]};
const H14={actualRecordFields:Object.keys(rows[0].part),exampleFields:{id:rows[0].part.id,color:rows[0].part.color,z:rows[0].part.z,origin:rows[0].part.origin,lod:rows[0].part.lod,seedVal:rows[0].part.seedVal,meta:rows[0].part.meta},valid:A,exportOk:exported.ok,importOk:imp.ok,recordsUnchanged:JSON.stringify(board.list())===before,triangles:baked.geometry.index.count/3,forgedInvalidGeometry:validateScenePacket(fake)};
const H4=auditShadowReceiver('uniform sampler2D shadowMap; void main(){gl_FragColor=vec4(.2);}',Object.freeze({evidenceSource:'independent_frame_capture',frameDigestA1:'a'.repeat(64),frameDigestB:'b'.repeat(64),frameDigestA2:'a'.repeat(64),blockerMovedPx:1,nonOccludedDeltaZero:true,nearFarChecked:true,negativeControlPassed:true}));
const s=(id,hostId,baseY,height)=>({id,hostId,floorId:'floor',materialSource:'wood',baseY,height});
const H9={oldUneven:evaluateSameFloorJoin(s('a','host',0,1),s('b','host',0,2.4),{joinBaseY:0,joinHeight:2.4}),hostMismatch:evaluateSameFloorJoin(s('a','host-a',0,2.4),s('b','host-b',0,2.4),{joinBaseY:0,joinHeight:2.4}),sameLabelCrossElevation:evaluateSameFloorJoin(s('a','host',0,1),s('b','host',3,2),{joinBaseY:0,joinHeight:1})};
const state=createAtomicJoinStore({parts:[{id:'a',tris:12,meta:{k:1}}],pickIds:['a'],triCount:12});
const past=state.getState();past.parts[0].meta.k=77;
const nxt={parts:[{id:'b',tris:12,meta:{k:1}}],pickIds:['b'],triCount:12};
const commit=state.commit(nxt,{preValidate(next){next.triCount=-1;return true}});
H9.atom={shallowFrozenPast:past.parts[0].meta.k,commit,live:state.getState()};
const H6={unsafeGrid:computeSafeGridSpan({min:[1e16,1e16,1e16],max:[1e16,1e16,1e16]},.05),unsafeBudget:checkTriangleBudget(Number.MAX_SAFE_INTEGER,1,Number.MAX_SAFE_INTEGER),normalBudget:checkTriangleBudget(192,48,192),pair:[makeSafePairKey('a|b','c'),makeSafePairKey('a','b|c')],selfEmpty:makeSafePairKey('','')};
console.log(JSON.stringify({H14,H4,H9,H6},null,2));baked.geometry.dispose();
