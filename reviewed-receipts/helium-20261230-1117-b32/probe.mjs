import * as T from 'three';
import {ManualPartTransactionPort} from '../vw-light-root-1029/lane/research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,bakeCreativeParts} from '../vw-light-root-1029/lane/tools/creative_corner/creative_material_consumer.mjs';
import {bakeSector} from '../vw-light-root-1029/lane/web/tw-buildings/city/bake.mjs';
import {buildOriginalWoodSlat,resolveBevelPassthrough} from './isolated/tools/creative_corner_b32/bevel_zero_passthrough.mjs';
import {buildChamferedWoodSlat3D,countRayHits} from './isolated/tools/creative_corner_b32/bevel_3d_chamfer_slat.mjs';
import {classifyBevelEdges,validateBevelOwnershipAndAttributes} from './isolated/tools/creative_corner_b32/bevel_exposure_and_attribute_guard.mjs';
import {selectBevelRecipe,checkBevelBudget} from './isolated/tools/creative_corner_b32/bevel_material_recipe_budget.mjs';
const board=new ManualPartTransactionPort('probe'),r=board.create({id:'probe/wood',role:'wood',construction:'slats',color:0xa09c90,origin:[0,0],widthM:2.3,height:1.7,depthM:.19,baseY:.18,yawRad:0,lod:'detail'});
const child=deriveCreativeParts(r.part)[0],actual=bakeSector([child.part],{owner:'probe'}).geometry;
actual.computeBoundingBox();const {min,max}=actual.boundingBox;
const B={positions:actual.attributes.position.array,normals:actual.attributes.normal.array,uvs:actual.attributes.aUv.array,aCol:actual.attributes.aCol.array,aSem:actual.attributes.aSem.array,indices:actual.index.array};
const fake=buildOriginalWoodSlat({width:max.x-min.x,height:max.y-min.y,depth:max.z-min.z});
const a=actual.attributes.aCol,sem=actual.attributes.aSem;
const spec={width:max.x-min.x,height:max.y-min.y,depth:max.z-min.z,bevelWidth:.0168,color:[a.getX(0),a.getY(0),a.getZ(0)]};
let invoked=0;const z=resolveBevelPassthrough(B,{width:0},()=>{invoked++});const direct=resolveBevelPassthrough(actual,{width:0});const m=buildChamferedWoodSlat3D(spec);
const positive=resolveBevelPassthrough(B,{width:.0168},()=>m);
function dg(g){
 const v=(i)=>[g.positions[i*3],g.positions[i*3+1],g.positions[i*3+2]];
 let deg=0,opposed=0,vol=0,openEdges=0,counts=new Map();
 const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],sub=(a,b)=>a.map((n,i)=>n-b[i]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
 function edge(a,b){let x=a.map(v=>v.toFixed(6)).join(','),y=b.map(v=>v.toFixed(6)).join(',');let k=[x,y].sort().join('|');counts.set(k,(counts.get(k)||0)+1)}
 for(let j=0;j<g.indices.length;j+=3){let ia=g.indices[j],ib=g.indices[j+1],ic=g.indices[j+2],a=v(ia),b=v(ib),c=v(ic);let n=cross(sub(b,a),sub(c,a));if(Math.hypot(...n)<1e-10){deg++;continue}let nn=[g.normals[ia*3],g.normals[ia*3+1],g.normals[ia*3+2]];if(dot(n,nn)<0)opposed++;vol+=dot(a,cross(b,c))/6;edge(a,b);edge(b,c);edge(c,a)}
 for(const n of counts.values())if(n!==2)openEdges++;
 return {tris:g.indices.length/3,vertices:g.positions.length/3,degenerateTris:deg,windingVsStoredNormalOpposed:opposed,signedVolume:vol,nonManifoldOrBoundaryEdges:openEdges};
}
function sems(g){let a=[];for(let i=0;i<g.aSem.length;i+=4)a.push(Array.from(g.aSem.slice(i,i+4)).join(','));return [...new Set(a)].sort()}
const bad={...m,indices:new Int32Array([-1,0,1]),positions:new Float32Array(m.positions)};bad.positions[0]=NaN;
const meta={sourceId:child.sourceId,childId:child.childId,pickId:child.childId,lod:'detail'};
const locks=classifyBevelEdges([{edgeId:'top-front',touchesFloor:true,exposed:true},{edgeId:'back',exposed:true}]);
const lockedGeom=buildChamferedWoodSlat3D({...spec,lockedEdges:['top-front','bottom-front']});
const res={scope:'actual 6362b1f first derived wood slat vs B32 isolated helpers, not actual app',
actual:{...dg(B),sem:sems(B),indexType:B.indices.constructor.name,semType:B.aSem.constructor.name,role:child.part.role,lod:child.part.lod},originalFake:{...dg(fake),sem:sems(fake),semType:fake.aSem.constructor.name},zeroRawWrapper:{ok:z.ok,sameRef:z.mesh===B,helperInvoked:invoked},zeroDirectGeometry:{ok:direct.ok,errors:direct.errors},positiveJoint:{ok:positive.ok,errors:positive.errors},candidate:{...dg(m),sem:sems(m),semType:m.aSem.constructor.name},rays:{verticalCorner:countRayHits(m,[.069,2,.094],[0,-1,0]),topEdge:countRayHits(m,[.5,1.699,.094],[-1,0,0]),bottomEdge:countRayHits(m,[.5,.001,.094],[-1,0,0]),center:countRayHits(m,[0,.85,.5],[0,0,-1])},lockClassification:locks,lockIgnored:Array.from(m.positions).every((v,i)=>v===lockedGeom.positions[i]),invalidParallelGuard:validateBevelOwnershipAndAttributes(meta,meta,bad),recipes:['wood','tile','concrete','metal','glass'].map(role=>[role,selectBevelRecipe(role,'detail').ok]),budget:{suppliedActual80:checkBevelBudget(12,12,15,999999,m),realCandidateTris:m.triCount}};
console.log(JSON.stringify(res,null,2));actual.dispose();
