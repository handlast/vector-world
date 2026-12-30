import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {ManualPartTransactionPort} from '../vw-light-root-1029/lane/research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,bakeCreativeParts} from '../vw-light-root-1029/lane/tools/creative_corner/creative_material_consumer.mjs';
import {bakeSector} from '../vw-light-root-1029/lane/web/tw-buildings/city/bake.mjs';
import {validateScenePacket,exportScenePacket,importScenePacket} from './isolated/tools/creative_corner_b33/scene_persistence_v3.mjs';
import {auditShadowReceiver} from './isolated/tools/creative_corner_b33/shadow_receiver_audit_v3.mjs';
import {evaluateSameFloorJoin} from './isolated/tools/creative_corner_b33/same_floor_join_guard_v3.mjs';
import {createAtomicJoinStore} from './isolated/tools/creative_corner_b33/atomic_join_transaction_v3.mjs';
import {checkTriangleBudget,computeSafeGridSpan,makeSafePairKey} from './isolated/tools/creative_corner_b33/budget_and_safe_grid_v3.mjs';
import {buildManifoldChamferSlat,auditManifoldAndAttributes,checkRealMeshTriangleBudget,countRayHits} from './isolated/tools/creative_corner_b33/bevel_manifold_slat_v3.mjs';
const sha=x=>createHash('sha256').update(Buffer.from(x.buffer,x.byteOffset,x.byteLength)).digest('hex');
const hashes=g=>Object.fromEntries(['position','normal','aUv','aCol','aSem'].map(k=>[k,sha(g.attributes[k].array)]).concat([['index',sha(g.index.array)]]));
const fixture=JSON.parse(fs.readFileSync('../vw-he-20261230-1053-b31/actual-record-fixture.json','utf8'));
const row=fixture.records, orig=bakeCreativeParts(row.map(r=>r.part)), exp=exportScenePacket(row), imp=importScenePacket(exp.json,[]);
const rebuild=bakeCreativeParts(imp.records.map(r=>r.part));
const bad=structuredClone(fixture);bad.records[0].part.meta.construction='not-a-real-recipe';
let badActual;try{const g=bakeCreativeParts(bad.records.map(r=>r.part));badActual={triangles:g.geometry.index.count/3};g.geometry.dispose()}catch(e){badActual=String(e)}
const badPoly=structuredClone(fixture);badPoly.records[0].part.poly=[[0,0],[2,0],[0,2],[3,2],[0,3]];
let polyActual;try{const g=bakeCreativeParts(badPoly.records.map(r=>r.part));polyActual={triangles:g.geometry.index.count/3};g.geometry.dispose()}catch(e){polyActual=String(e)}
const H14={fixtureByteEqual:fs.readFileSync('../vw-he-20261230-1053-b31/actual-record-fixture.json').equals(fs.readFileSync('isolated/tools/creative_corner_b33/actual-record-fixture.json')),valid:validateScenePacket(fixture),exportOK:exp.ok,importOK:imp.ok,sameRecords:JSON.stringify(row)===JSON.stringify(imp.records),beforeTriangles:orig.geometry.index.count/3,rebuildTriangles:rebuild.geometry.index.count/3,sixHashExact:JSON.stringify(hashes(orig.geometry))===JSON.stringify(hashes(rebuild.geometry)),packetKeys:Object.keys(JSON.parse(exp.json)),badRecipeCheck:validateScenePacket(bad),badRecipeActual:badActual,badPolyCheck:validateScenePacket(badPoly),badPolyActual:polyActual};
const pixA=new Uint8Array([8,8,8,255]),pixB=new Uint8Array([7,8,8,255]);
const H4={old:auditShadowReceiver('uniform sampler2D shadowMap; void main(){gl_FragColor=vec4(.2);}'),fake:auditShadowReceiver('uniform sampler2D shadowMap; void main(){gl_FragColor=vec4(.2)+texture2D(shadowMap,vec2(0.0))*0.0;}',{pixelsA1:pixA,pixelsB:pixB,pixelsA2:pixA,occlusionMask:new Uint8Array([1,0,0,0]),blockerMovedPx:1,nearFarChecked:true,negativeControlPassed:true})};
const s=(id,hostId,baseY,height)=>({id,hostId,floorId:'floor',materialSource:'wood',baseY,height});
const H9={oldUneven:evaluateSameFloorJoin(s('a','host',0,1),s('b','host',0,2.4),{joinBaseY:0,joinHeight:2.4}),hostMismatch:evaluateSameFloorJoin(s('a','host-a',0,2.4),s('b','host-b',0,2.4),{joinBaseY:0,joinHeight:2.4}),sameLabelCrossElevation:evaluateSameFloorJoin(s('a','host',0,1),s('b','host',3,2),{joinBaseY:0,joinHeight:1}),overflow:evaluateSameFloorJoin(s('a','host',1e308,1e308),s('b','host',1e308,1e308),{joinBaseY:1e308,joinHeight:1e308})};
const state=createAtomicJoinStore({parts:[{id:'a',tris:12,meta:{k:1}}],pickIds:['a'],triCount:12});let frozen=false;try{state.getState().parts[0].meta.k=77}catch{frozen=true}
const nxt={parts:[{id:'b',tris:12,meta:{k:1}}],pickIds:['b'],triCount:12};
const commit=state.commit(nxt,{preValidate(candidate){candidate.triCount=-1;return true}});
const nested=state.commit(nxt,{preValidate(){state.commit({parts:[{id:'c',tris:12}],pickIds:['c'],triCount:12});return false}});
H9.atomic={frozen,firstCommit:commit,nested,nestedSideEffect:state.getState(),history:state.getHistoryLength()};
const H6={unsafeGrid:computeSafeGridSpan({min:[1e16,1e16,1e16],max:[1e16,1e16,1e16]},.05),unsafeBudget:checkTriangleBudget(Number.MAX_SAFE_INTEGER,1,Number.MAX_SAFE_INTEGER),normalBudget:checkTriangleBudget(192,48,192),callerMax:computeSafeGridSpan({min:[0,0,0],max:[1,1,1]},.1,{maxCells:100001}),keyDistinct:makeSafePairKey('a|b','c')!==makeSafePairKey('a','b|c')};try{makeSafePairKey('','')}catch(e){H6.empty=String(e)}
const board=new ManualPartTransactionPort('probe'),r=board.create({id:'probe/wood',role:'wood',construction:'slats',color:0xa09c90,origin:[0,0],widthM:2.3,height:1.7,depthM:.19,baseY:.18,yawRad:0,lod:'detail'});
const child=deriveCreativeParts(r.part)[0],g=bakeSector([child.part],{owner:'probe'}).geometry;
g.computeBoundingBox();const {min,max}=g.boundingBox;const a=g.attributes.aCol,sem=g.attributes.aSem;
const actual={positions:g.attributes.position.array,normals:g.attributes.normal.array,uvs:g.attributes.aUv.array,aCol:g.attributes.aCol.array,aSem:g.attributes.aSem.array,indices:g.index.array};
const spec={width:max.x-min.x,height:max.y-min.y,depth:max.z-min.z,role:child.part.role,lod:child.part.lod,semRoleId:sem.getX(0),semSeed:sem.getY(0),color:[a.getX(0),a.getY(0),a.getZ(0)]};
const m=buildManifoldChamferSlat(spec),z=buildManifoldChamferSlat({...spec,bevelWidth:0}),locked=buildManifoldChamferSlat({...spec,lockedEdges:['top_front']});
const rays=x=>({vertical:countRayHits(x,[.069,2,.094],[0,-1,0]),top:countRayHits(x,[.5,1.699,.094],[-1,0,0]),bottom:countRayHits(x,[.5,.001,.094],[-1,0,0]),center:countRayHits(x,[0,.85,.5],[0,0,-1])});
const badMesh={...m,aSem:new Float32Array([NaN]),uvs:new Float32Array(0)};
const reverse={...m,indices:new Uint32Array(m.indices)};[reverse.indices[0],reverse.indices[1]]=[reverse.indices[1],reverse.indices[0]];
const H1={actual:auditManifoldAndAttributes(actual),updated:auditManifoldAndAttributes(m),zero:auditManifoldAndAttributes(z),zeroHashesEqual:Object.fromEntries(['positions','normals','uvs','aCol','aSem','indices'].map(k=>[k,sha(actual[k])===sha(z[k])])),rays:rays(m),lockedRays:rays(locked),lockChanged:sha(m.positions)!==sha(locked.positions),actualSem:Array.from(actual.aSem.slice(0,4)),candidateSem:Array.from(m.aSem.slice(0,4)),badAttributes:auditManifoldAndAttributes(badMesh),reversedOneTriangle:auditManifoldAndAttributes(reverse),bigShape:(()=>{const h=buildManifoldChamferSlat({...spec,height:30});return {audit:auditManifoldAndAttributes(h)}})(),budget:checkRealMeshTriangleBudget(m,m.indices.length/3-1)};
console.log(JSON.stringify({H14,H4,H9,H6,H1},null,2));orig.geometry.dispose();rebuild.geometry.dispose();g.dispose();
