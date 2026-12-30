import fs from 'node:fs';
import {ManualPartTransactionPort} from '../vw-craft-root-2305/lane/research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from '../vw-craft-root-2305/lane/tools/creative_corner/creative_material_consumer.mjs';
import {findReversedSmoothsteps,safeSmoothstepDescending} from './isolated/tools/creative_corner_revise/glsl_smoothstep_portability.mjs';
import {validateSceneEnvelope,exportSceneJson,importSceneJsonAtomic} from './isolated/tools/creative_corner_revise/scene_persistence_contract.mjs';
import {auditShadowReceiverHonest} from './isolated/tools/creative_corner_revise/shadow_receiver_audit_revise.mjs';
import {validateSameFloorJoin} from './isolated/tools/creative_corner_revise/same_floor_join_guard.mjs';
import {createAtomicJoinState} from './isolated/tools/creative_corner_revise/atomic_join_transaction.mjs';
import {evaluateTotalTriangleBudget,canonicalContactPairKey,boundedGridCellSpan} from './isolated/tools/creative_corner_revise/budget_and_pair_guards.mjs';
const actual=fs.readFileSync('../vw-craft-root-2305/lane/web/tw-buildings/city/shaders.mjs','utf8');
const H7={actual:findReversedSmoothsteps(actual), exponent:findReversedSmoothsteps('smoothstep(2e0,1e-1,x)'), equal:findReversedSmoothsteps('smoothstep(1.,1.,x)'), samples:[-1,0,.25,.5,.75,1,2].map(x=>[x,safeSmoothstepDescending(0,1,x)])};
const b=new ManualPartTransactionPort('probe');
for(const [i,role,construction] of [[0,'wood','slats'],[1,'tile','runningBond'],[2,'concrete','precast'],[3,'metal','openFrame'],[4,'glass','glazedFrame']]){
 b.create({id:'probe/p'+i,role,construction,color:0x999999,origin:[i*4,2],widthM:2.3,height:1.7,depthM:.19,baseY:3,yawRad:.43,tiltRad:.12,lod:'detail'});
}
const rows=b.list(), baked=bakeCreativeParts(rows.map(r=>r.part));
const p={id:'x',material:'wood',size:[1,2,.1],pos:[0,0,0],yaw:.43,construction:'slats',surfaceFinish:'planed'};
const a=validateSceneEnvelope({schemaVersion:1,seed:11,parts:rows});
const q=validateSceneEnvelope({schemaVersion:1,seed:11,parts:[{...p,hostId:'x',meshBuffers:[1,2,3]}]});
const exp=JSON.parse(exportSceneJson({seed:11,parts:[p]}));
const H14={actual:{recordKeys:Object.keys(rows[0]), partKeys:Object.keys(rows[0].part), meta:rows[0].part.meta, count:rows.length, triangles:baked.geometry.index.count/3, result:a}, selfHostAndNestedDerived:q,exportLost:Object.keys(p).filter(k=>!(k in exp.parts[0]))};
const H4=auditShadowReceiverHonest({shaderSource:'#if 0\n#define USE_SHADOWMAP\n#endif\nvoid main(){gl_FragColor=vec4(.2);}', lightsEnabled:true,receiveShadow:true,renderEvidence:{abaPassed:true,movingBlockerVerified:true,negativeControlPassed:true,contactNearFarVerified:true}});
const s=(baseY,height)=>({baseY,height,hostId:'floor'});
const H9={realElevMismatch:validateSameFloorJoin(s(0,2.4),s(0,2.4),s(3,2.4)),unequalWall:validateSameFloorJoin(s(3,1),s(3,2.4),s(3,2.4))};
const st=createAtomicJoinState({version:1,sourceIds:['a'],joinIds:['j'],triCount:12});let disposed=0;try{st.applyAtomicEdit('edit',()=>({sourceIds:['b'],joinIds:['k'],triCount:24,onDisposePrevious(){disposed++;throw Error('dispose failed')}}),()=>true)}catch(e){H9.disposalThrow={error:e.message,disposed,snapshot:st.snapshot()}}
const H6={oldBudget:evaluateTotalTriangleBudget({baseTris:192,joinTris:48,optionalDetailTris:0,totalBudgetTris:192}),pair:[canonicalContactPairKey('a|b','c'),canonicalContactPairKey('a','b|c')],unsafeCell:boundedGridCellSpan([1e16,1e16,1e16],[1e16,1e16,1e16],.05),unsafeBudget:evaluateTotalTriangleBudget({baseTris:Number.MAX_SAFE_INTEGER+1,joinTris:1,totalBudgetTris:Number.MAX_SAFE_INTEGER+1})};
console.log(JSON.stringify({H7,H14,H4,H9,H6},null,2));baked.geometry.dispose();
