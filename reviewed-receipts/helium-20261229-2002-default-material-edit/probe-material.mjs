import {ManualPartTransactionPort} from './research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './tools/creative_corner/creative_material_consumer.mjs';
import {resolvePartLocalFrame,defaultGrainAxis,decodeSurfaceMode,SURFACE_FINISH_CATALOG} from './web/tw-buildings/city/material_local.mjs';
import {assertSurfaceFinishForRole,listSurfaceFinishes} from './tools/creative_corner/material_realism.mjs';
const results=[];
for (const [grainAxis,tiltRad,yawRad] of [['x',0,0],['x',0,.47],['y',0,0],['y',Math.PI/3,.47]]) {
 const b=new ManualPartTransactionPort('test');
 const r=b.create({id:'test/wood',role:'wood',color:0xa09c90,origin:[1,1],baseY:0.18,widthM:2,height:1.6,depthM:.2,yawRad,tiltRad,grainAxis,construction:'solid',surfaceFinish:'planed_varnish'},{expectedRevision:0});
 const p=r.part;
 const f=resolvePartLocalFrame(p);
 const dir=defaultGrainAxis(p)==='x'?f.Lx:f.Ly;
 const geom=bakeCreativeParts([p]).geometry;
 const N=geom.attributes.normal, S=geom.attributes.aSem;
 const faces={};
 for(let i=0;i<N.count;i++){const n=[N.getX(i),N.getY(i),N.getZ(i)];const correct=Math.abs(n.reduce((s,x,j)=>s+x*dir[j],0))>.72;const shader=Math.abs(n[1])>.72; const k=n.map(x=>+x.toFixed(5)).join(',');faces[k]={n,correct,shader,finish:decodeSurfaceMode(S.getW(i))};}
 results.push({grainAxis,tiltRad,yawRad,dir,faces:Object.values(faces),mismatchFaces:Object.values(faces).filter(f=>f.correct!==f.shader).length});
}
let unavailable;
try{assertSurfaceFinishForRole('wood','varnished');unavailable=false;}catch(e){unavailable=e.message}
console.log(JSON.stringify({woodFinishOptions:listSurfaceFinishes('wood'),unavailable,results},null,2));
