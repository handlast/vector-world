import {createCornerJoinLifecycleSession} from './b25p24_join_lifecycle_cost.mjs';
import {runCrossDomainBudgetPass} from './b25p28_budget_ablation.mjs';
import {classifyContactsSpatialBroadphase,compareBroadphaseToBruteForce} from './b25p16_spatial_contact_broadphase.mjs';
import {buildCornerJoinConsumerBundle} from './wall_corner_consumer_adapter.mjs';
const s=createCornerJoinLifecycleSession();const before=s.apply([[0,0],[1,0],[1,1]]);let error;
try{s.apply([[0,0],[1,0],[0,0]])}catch(e){error=e.message}
const after=s.snapshot();let undo;try{undo=s.undo()}catch(e){undo={error:e.message}}s.dispose();
const budgets=[192,2000].map(budgetMaxTris=>{const r=runCrossDomainBudgetPass({craftEnabled:true,brickCount:16,budgetMaxTris});return {limit:budgetMaxTris,total:r.totalTris,lod:r.lodTris,join:r.joinTris,downgrade:r.budgetDowngradeCount}});
const items=[['a|b',0],['c',.24],['a',10],['b|c',10.24]].map(([id,x])=>({id,center:[x,.03,0],halfExtents:[.12,.03,.06],yawRad:0}));
const b=classifyContactsSpatialBroadphase(items);const bcmp=compareBroadphaseToBruteForce(items);
const bundle=buildCornerJoinConsumerBundle([[0,0],[1,0],[1,1]]);
function memory(g){const objects=new Set();let viewBytes=0;for(const name of ['position','normal','aCol','aUv','aSem','color']){const a=g.getAttribute(name);if(a?.array){objects.add(a.array.buffer);viewBytes+=a.array.byteLength;}}const a=g.getIndex();if(a){objects.add(a.array.buffer);viewBytes+=a.array.byteLength;}return {viewBytes,uniqueBufferBytes:[...objects].reduce((n,b)=>n+b.byteLength,0),triangles:a.count/3,alias:g.getAttribute('color')===g.getAttribute('aCol')};}
const memoryTotals={base:memory(bundle.baseBaked.geometry),join:memory(bundle.joinGeometry)};bundle.dispose();
console.log(JSON.stringify({lifecycle:{before,error,after,undo},budgets,spatial:{pairKeys:b.contactPairKeys,details:b.pairDetails,comparator:bcmp},memoryTotals},null,2));
