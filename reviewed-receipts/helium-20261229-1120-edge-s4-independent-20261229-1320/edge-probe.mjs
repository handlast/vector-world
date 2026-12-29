import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const root=process.env.VW_CHECKOUT,patch=process.env.VW_RECEIPT;
const get=(base,p)=>import(pathToFileURL(resolve(base,p)));
const {ManualPartTransactionPort:P}=await get(root,'research/vw_636/manualPartTransaction.mjs');
const {bakeCreativeParts}=await get(root,'tools/creative_corner/creative_material_consumer.mjs');
const {classifyEdgeWeight}=await get(patch,'exposedEdgeWeight.mjs');
function edgeMap(g,part,yaw){const out=new Map(),a=g.geometry.attributes.position,n=g.geometry.attributes.normal,ind=g.geometry.index.array,co=Math.cos(yaw),si=Math.sin(yaw);
 const pos=i=>{let x=a.getX(i),y=a.getY(i),z=a.getZ(i);return [co*x-si*z,y,si*x+co*z].map(v=>Math.round(v*1e5)/1e5);}
 const key=p=>p.map(v=>v.toFixed(5)).join(',');
 for(let q=0;q<ind.length;q+=3){const tri=[ind[q],ind[q+1],ind[q+2]];let normal=[n.getX(tri[0]),n.getY(tri[0]),n.getZ(tri[0])];for(let k=0;k<3;k++){const a=pos(tri[k]),b=pos(tri[(k+1)%3]),p=[key(a),key(b)].sort().join('|');let e=out.get(p)??{a,b,normals:[]};e.normals.push(normal);out.set(p,e);}}
 return out;
}
let rows=[];
for(let yaw of [0,.37,Math.PI/2])for(let gap of [0,.02]){
 const p=new P('probe'),co=Math.cos(yaw),si=Math.sin(yaw);
 for(let i=0;i<2;i++){let x=i*(.28+gap);p.create({id:'probe/'+i,role:'wood',construction:'solid',color:0x9a6b42,widthM:.28,height:2.4,depthM:.28,baseY:0,origin:[x*co,-x*si],yawRad:yaw});}
 const before=p.list(),g0=bakeCreativeParts([before[0].part]),g1=bakeCreativeParts([before[1].part]),a=edgeMap(g0,before[0].part,yaw),b=edgeMap(g1,before[1].part,yaw);
 const actual=[];for(const [key,e]of a){if(e.normals.length!==2)throw Error('not exactly two triangles');
 const cos=e.normals[0].reduce((s,v,i)=>s+v*e.normals[1][i],0);
 const internal=cos<.999 && b.has(key);
 const info={edgeId:key,normalA:e.normals[0],normalB:e.normals[1],localMidpointM:e.a.map((x,i)=>(x+e.b[i])/2),family:'wood',wearIntensity:.65};
 const untagged=classifyEdgeWeight(info),correctlyTagged=classifyEdgeWeight({...info,isInternalSeam:internal});
 actual.push({key,cos,internal,untagged:untagged.kind,untaggedWeight:untagged.weight,tagged:correctlyTagged.kind,taggedWeight:correctlyTagged.weight});
 }
 rows.push({yaw,gap,triangles:g0.geometry.index.count/3+g1.geometry.index.count/3,actualEdges:actual.length,coplanar:actual.filter(x=>x.cos>=.999).length,contactEdgeCount:actual.filter(x=>x.internal).length,untaggedFalseWear:actual.filter(x=>x.internal&&x.untaggedWeight>0).length,taggedFalseWear:actual.filter(x=>x.internal&&x.taggedWeight>0).length,exposedNonzero:actual.filter(x=>x.cos<.999&&!x.internal&&x.taggedWeight>0).length,actual,boardUnchanged:p.revision===2&&before.every(x=>p.get(x.id)===x)});g0.geometry.dispose();g1.geometry.dispose();
}
console.log(JSON.stringify(rows,null,2));
