import * as T from 'three';
import {ManualPartTransactionPort} from '../vw-light-root-1029/lane/research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,bakeCreativeParts} from '../vw-light-root-1029/lane/tools/creative_corner/creative_material_consumer.mjs';
import {bakeSector} from '../vw-light-root-1029/lane/web/tw-buildings/city/bake.mjs';
import {buildBeveledSubpartGeometry} from '../vw-he-20261230-0120-b29/merged/tools/creative_corner/subpart_bevel_geom.mjs';
const b=new ManualPartTransactionPort('probe');
const rec=b.create({id:'probe/wood',role:'wood',construction:'slats',color:0xa09c90,origin:[0,0],widthM:2.3,height:1.7,depthM:.19,baseY:.18,yawRad:0,lod:'detail'});
const whole=bakeCreativeParts([rec.part]);const child=deriveCreativeParts(rec.part)[0],p=child.part;
const actual=bakeSector([p],{owner:'probe'}).geometry;
actual.computeBoundingBox();const {min,max}=actual.boundingBox;
const widthM=max.x-min.x,height=max.y-min.y,depthM=max.z-min.z;
const sem=actual.attributes.aSem,col=actual.attributes.aCol;
const semVec=[sem.getX(0),sem.getY(0),sem.getZ(0),sem.getW(0)];const colorRgb=[col.getX(0),col.getY(0),col.getZ(0)];
const helper0=buildBeveledSubpartGeometry({widthM,height,depthM,bevelM:0,semVec,colorRgb}).geometry;
const bev=Math.min(widthM,depthM)*.12;
const helper=buildBeveledSubpartGeometry({widthM,height,depthM,bevelM:bev,semVec,colorRgb}).geometry;
for(const g of [helper0,helper]){g.translate((min.x+max.x)/2,min.y,(min.z+max.z)/2);g.computeBoundingBox();}
const nums=(a)=>[...new Set(a)].sort((x,y)=>x-y);
function summary(g){
let n=g.attributes.normal,sem=g.attributes.aSem,uv=g.attributes.aUv,by={};
for(let i=0;i<n.count;i++){let k=[n.getX(i).toFixed(3),n.getY(i).toFixed(3),n.getZ(i).toFixed(3)].join(',');let v=by[k]??=[];v.push(sem.getW(i));}
let us=[],vs=[];for(let i=0;i<uv.count;i++){us.push(uv.getX(i));vs.push(uv.getY(i))}
return {triangles:g.index.count/3,vertexCount:g.attributes.position.count,bounds:[g.boundingBox.min.toArray(),g.boundingBox.max.toArray()],semWByNormal:Object.fromEntries(Object.entries(by).map(([k,v])=>[k,nums(v)])),uv:[Math.min(...us),Math.max(...us),Math.min(...vs),Math.max(...vs)],indexType:g.index.array.constructor.name}
}
const mat=new T.MeshBasicMaterial({side:T.DoubleSide});const ms=[actual,helper0,helper].map(g=>new T.Mesh(g,mat));
function shot(origin,dir){return ms.map(m=>new T.Raycaster(new T.Vector3(...origin),new T.Vector3(...dir),0,5).intersectObject(m).length)}
const x=(min.x+max.x)/2,z=(min.z+max.z)/2,y=(min.y+max.y)/2;
const probes={
verticalCornerFromTop:shot([max.x-bev*.15,max.y+1,max.z-bev*.15],[0,-1,0]),
topFaceNearFrontCenter:shot([x,max.y+1,max.z-bev*.15],[0,-1,0]),
frontFaceNearTopCenter:shot([x,max.y-bev*.15,max.z+1],[0,0,-1]),
middleFront:shot([x,y,max.z+1],[0,0,-1]),
centerTop:shot([x,max.y+1,z],[0,-1,0])
};
const result={scope:'isolated comparison of actual 6362b1f real wood slat vs previously returned helper; no modification to game and no new engine',actualTree:'6362b1f97723a99bd49b27b1a6cd4b782876c7af',source:rec.id,child:child.childId,realFamilyChildren:whole.children.length,bevelM:bev,actual:summary(actual),zero:summary(helper0),bevel:summary(helper),probes,boardRevision:b.revision,boardRecords:b.list().length};
console.log(JSON.stringify(result,null,2));for(const g of [whole.geometry,actual,helper0,helper])g.dispose();mat.dispose();
