import {buildCornerJoinConsumerBundle,probeCornerBundleRays} from './wall_corner_consumer_adapter.mjs';
import {computeStableSubpartVariation,applySubpartColorVariation} from './subpart_stable_variation.mjs';
import {buildBeveledSubpartGeometry} from './subpart_bevel_geom.mjs';
const pts=[[0,0],[1,0],[1,1]], outer=[[1.05,-.05],[1.08,-.02],[1.02,-.08]];
function attrs(g){g.computeBoundingBox();return {min:g.boundingBox.min.toArray(),max:g.boundingBox.max.toArray(),aCol:Array.from(g.getAttribute('aCol').array.slice(0,3)),aSem:Array.from(g.getAttribute('aSem').array.slice(0,4))};}
let rows=[];
for(const opts of [{enableJoin:false},{},{baseY:3},{colorRgb:[.1,.8,.15]},{role:'wood',construction:'solid'},{role:'concrete',construction:'solid'}]){
 try{const b=buildCornerJoinConsumerBundle(pts,opts);rows.push({opts,base:attrs(b.baseBaked.geometry),join:b.joinGeometry?attrs(b.joinGeometry):null,probes:probeCornerBundleRays(b,outer).hits.map(x=>({hit:x.hit,y:x.y,onJoin:x.onJoin})),source:b.sourceIds,triangles:b.triangleBudget});b.dispose()}catch(e){rows.push({opts,error:e.message})}
}
let jitter=[];
for(const face of ['+x','+y','+z']){try{const r=buildBeveledSubpartGeometry({widthM:.24,height:.06,depthM:.12,bevelM:.005,exposedFaceOffsetM:{[face]:1}});r.geometry.computeBoundingBox();jitter.push({face,min:r.geometry.boundingBox.min.toArray(),max:r.geometry.boundingBox.max.toArray()})}catch(e){jitter.push({face,error:e.message})}}
let color=[];
for(let i=0;i<3;i++){const v=computeStableSubpartVariation({sourceId:'manual/a',childId:'child'+i,role:'tile',widthM:.24,depthM:.12});color.push({seed:v.seed,color:applySubpartColorVariation([.5,.5,.5],v).variedRgb});}
console.log(JSON.stringify({rows,jitter,color},null,2));
