import {ManualPartTransactionPort,buildManualPartFromSpec} from './lane/research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,bakeCreativeParts,constructionOf} from './lane/tools/creative_corner/creative_material_consumer.mjs';
import {bakeSector} from './lane/web/tw-buildings/city/bake.mjs';
import {manualTiltFrame} from './lane/tools/creative_corner/manual_tilt.mjs';
import {bevelLocalObbSlat,bevelCreativeParentPart} from './lane/tools/creative_corner_b34/bevel_local_obb_v5.mjs';
import {clipWallForDoorway} from './lane/tools/creative_corner_b34/doorway_subpart_clip_v3.mjs';
import {extractWallEnvelopeFromMeta,attachRoofInSingleLedger} from './lane/tools/creative_corner_b34/roof_real_meta_port_v3.mjs';
import {normalizeCreativePartRecord,rotateLocalXZ} from './lane/tools/creative_corner_b34/part_role_frame_guard_v3.mjs';
import fs from 'node:fs';
const make=(id,opts={})=>buildManualPartFromSpec({id,role:'wood',color:0xa09c90,origin:[0,2],widthM:4,height:2.4,depthM:.2,baseY:.18,yawRad:.43,lod:'detail',construction:'slats',...opts});
const w=make('probe/w');const child=deriveCreativeParts(w)[0].part;
const baked=bakeSector([child]).geometry, b=bevelLocalObbSlat({part:child,chamfer:.012}), zero=bevelLocalObbSlat({part:child,chamfer:0});
const uniq=(a,n)=>[...new Set(Array.from({length:a.length/n},(_,i)=>Array.from(a.slice(i*n,i*n+n)).map(x=>+x.toFixed(6)).join(',')))];
const geom=(x)=>({tri:x.index.count/3,sem:uniq(x.attributes.aSem.array,4),col:uniq(x.attributes.aCol.array,3),uvRange:[Math.min(...x.attributes.aUv.array),Math.max(...x.attributes.aUv.array)]});
const h1={orig:geom(baked),bevel:{ok:b.ok,tri:b.triCount,volume:b.volume,originalVolume:b.originalVolume,watertight:b.watertight,sem:uniq(b.aSem,4),col:uniq(b.aCol,3),uvRange:[Math.min(...b.aUv),Math.max(...b.aUv)],actualRole:child.role},zero:{same:zero.part===child,tri:zero.triCount},parentZero:bevelCreativeParentPart(w,{chamfer:0}).totalTris};
const parts=deriveCreativeParts(w).map(x=>x.part);
const area=p=>Math.abs(p.poly.reduce((s,v,i)=>{const q=p.poly[(i+1)%p.poly.length];return s+v[0]*q[1]-v[1]*q[0]},0))/2;
const volume=ps=>ps.reduce((s,p)=>s+area(p)*(p.z[1]-p.z[0]),0);
const clip=(ps,door)=>clipWallForDoorway({id:'probe/wall',subparts:ps},door);
const cl=clip(parts,{cx:-1,width:.6,yMin:.18,yMax:2.23});
const off=clip(parts,{cx:-1,width:.6,yMin:.18,yMax:2.23,zMin:50,zMax:51});
const partial=clip(parts,{cx:-1,width:.6,yMin:.18,yMax:2.23,zMin:-.1,zMax:-.09});
const tilt=make('probe/tilt',{tiltRad:.65});
const tparts=deriveCreativeParts(tilt).map(x=>x.part);
const tchild=tparts[0], xx=tchild.poly.map(p=>p[0]),yy=tchild.poly.map(p=>p[1]); 
const farcorner={cx:Math.max(...xx)-.012,width:.02,yMin:Math.max(...yy)-.025,yMax:Math.max(...yy)-.005,zMin:-.1,zMax:.1};
const tc=clip([tchild],farcorner);
const clipSummary=(r)=>({ok:r.ok,modified:r.modifiedIds?.length,untouched:r.untouchedIds?.length,total:r.totalTris,volume:r.ok?volume(r.subparts):null,realBaked:r.ok?bakeSector(r.subparts).geometry.index.count/3:null});
const h10={originalVolume:volume(parts),full:clipSummary(cl),off:clipSummary(off),partialDepth:clipSummary(partial),tiltSourceVolume:volume([tchild]),tiltCorner:clipSummary(tc),tiltPoly:tchild.poly,tiltDoor:farcorner};
const port=new ManualPartTransactionPort('probe');
const t=port.create({id:'probe/tilted',role:'wood',construction:'solid',color:0xa09c90,origin:[0,2],widthM:4,height:2.4,depthM:.2,baseY:.18,yawRad:.43,tiltRad:.65,lod:'detail'});
const frame=manualTiltFrame(t.part),env=extractWallEnvelopeFromMeta(t.part);
const r=attachRoofInSingleLedger(port,{roofId:'probe/r',wallIds:['probe/tilted']});
const p2=new ManualPartTransactionPort('probe2');
const floor=p2.create({id:'probe2/floor',role:'concrete',construction:'solid',color:0x999999,origin:[20,20],widthM:4,height:.2,depthM:4,baseY:.18,yawRad:0,lod:'detail'});
const fr=attachRoofInSingleLedger(p2,{roofId:'probe2/wrong',wallIds:[floor.id]});
const h11={actualTop:frame.topY,claimedTop:env.topY,roof:{ok:r.ok,base:r.roofBaseY,closed:r.closed2D,contact:r.contact3D,revision:port.revision},floorAsWall:{ok:fr.ok,contact:fr.contact3D,closed:fr.closed2D,revision:p2.revision}};
const fixture=JSON.parse(fs.readFileSync(new URL('./lane/tools/creative_corner/fixtures/actual-record-fixture.json',import.meta.url)));
const roles=fixture.records.map(({part})=>{let q=normalizeCreativePartRecord(part);return {role:part.role,family:q.pattern,meta:JSON.stringify(q.meta)===JSON.stringify(part.meta),poly:JSON.stringify(q.poly)===JSON.stringify(part.poly),color:q.color===part.color,seedOriginal:part.seedVal??null,seedCandidate:q.seedVal}});
const solidNoMeta=make('probe/default',{construction:undefined});const defaultResult=normalizeCreativePartRecord(solidNoMeta);
const realBadYaw=normalizeCreativePartRecord({...w,yaw:NaN,meta:{...w.meta,yawRad:NaN}});
const h12={roles,actualDefault:constructionOf(solidNoMeta),reportedDefault:defaultResult.pattern,malformedYawAccepted:realBadYaw.ok,rotation:rotateLocalXZ(1,0,.43)};


const sub=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),vec=(a,i,n=3)=>Array.from(a.slice(i*n,i*n+n));
function compareMainFaces(part){
 const g=bakeSector([part]).geometry, m=bevelLocalObbSlat({part,chamfer:.012}), P=g.attributes.position.array,N=g.attributes.normal.array,U=g.attributes.aUv.array,S=g.attributes.aSem.array,I=g.index.array;
 if(!m.ok)return m;
 let n=0,wrongUV=0,wrongSem=0,maxUV=0;
 for(let k=0;k<m.vertexCount;k++){
  const p=vec(m.position,k),norm=vec(m.normal,k);
  for(let t=0;t<I.length;t+=3){
    const [a,b,c]=[I[t],I[t+1],I[t+2]];
    if(dot(norm,vec(N,a))<.99999)continue;
    let p0=vec(P,a),p1=vec(P,b),p2=vec(P,c),v0=sub(p1,p0),v1=sub(p2,p0),v2=sub(p,p0);
    if(Math.abs(dot(v2,norm))>1e-5)continue;
    let d00=dot(v0,v0),d01=dot(v0,v1),d11=dot(v1,v1),d20=dot(v2,v0),d21=dot(v2,v1),den=d00*d11-d01*d01;
    if(Math.abs(den)<1e-12)continue;
    let y=(d11*d20-d01*d21)/den,z=(d00*d21-d01*d20)/den,x=1-y-z;
    if(Math.min(x,y,z)<-1e-5)continue;
    let uv=[0,1].map(i=>x*U[a*2+i]+y*U[b*2+i]+z*U[c*2+i]);let diff=Math.max(...sub(vec(m.aUv,k,2),uv).map(Math.abs));n++;if(diff>1e-5)wrongUV++;maxUV=Math.max(maxUV,diff);
    if(vec(S,a,4).some((v,i)=>Math.abs(v-vec(m.aSem,k,4)[i])>1e-6))wrongSem++;
    break;
  }
 }
 return {n,wrongUV,wrongSem,maxUV,origTri:g.index.count/3,newTri:m.triCount};
}
h1.sameSourceFaces={upright:compareMainFaces(child),tilted:compareMainFaces(tchild),grainX:compareMainFaces(deriveCreativeParts(make('probe/other',{construction:'solid',grainAxis:'x',widthM:2,height:.2}))[0].part)};
h10.splitIdentity=cl.subparts.filter(p=>p.meta?.clippedFrom).map(p=>{let o=parts.find(x=>x.id===p.meta.clippedFrom);let a=bakeSector([o]).geometry.attributes.aSem.array,b=bakeSector([p]).geometry.attributes.aSem.array;return {id:p.id,sourceSeed:a[1],pieceSeed:b[1]}});
h10.rejections={partial:partial.error,tiltedIntersection:clip([tchild],{cx:-2.7,width:.7,yMin:1,yMax:1.4}).error};
const bp=new ManualPartTransactionPort('open');let opened=bp.create({id:'open/w',role:'wood',construction:'solid',color:0x888888,origin:[0,0],widthM:4,height:2.4,depthM:.2,baseY:.18,yawRad:0,lod:'detail'});let rr=attachRoofInSingleLedger(bp,{roofId:'open/roof',wallIds:[opened.id]});h11.open={ok:rr.ok,closed:rr.closed2D,contact:rr.contact3D,rev:bp.revision};
const badYaw=normalizeCreativePartRecord({...w,yaw:.43,meta:{...w.meta,yawRad:-.43}});let verdict;try{bakeCreativeParts([badYaw]);verdict='bake accepted'}catch(e){verdict=e.message}h12.contradictoryYaw={ok:badYaw.ok,actual:badYaw.yaw,meta:badYaw.meta?.yawRad,verdict};


const dupIds=cl.subparts.map(x=>x.id);
const realClipBake=bakeSector(cl.subparts);
h10.uniqueIdProof={subparts:dupIds.length,unique:new Set(dupIds).size,duplicates:dupIds.filter((v,i)=>dupIds.indexOf(v)!==i),sameUniqueOwnerAtTriangles:realClipBake.memberAt({faceIndex:0})};
const duplicatePort=new ManualPartTransactionPort('dup');let q=duplicatePort.create({id:'dup/one',role:'wood',construction:'solid',color:0x887766,origin:[0,0],widthM:4,height:2.4,depthM:.2,baseY:.18,yawRad:0,lod:'detail'});const dup=attachRoofInSingleLedger(duplicatePort,{roofId:'dup/roof',wallIds:[q.id,q.id,q.id]});h11.duplicateOne={ok:dup.ok,closed:dup.closed2D,rev:duplicatePort.revision,error:dup.error};
const ringPort=new ManualPartTransactionPort('rings');let ids=[];
for(const [i,dx] of [[0,0],[1,20]])for(const [j,x,z,yaw] of [[0,0,-2,0],[1,0,2,0],[2,2,0,Math.PI/2],[3,-2,0,Math.PI/2]]){let r=ringPort.create({id:'rings/w'+i+j,role:'wood',construction:'solid',color:0x887766,origin:[x+dx,z],widthM:4,height:2.4,depthM:.2,baseY:.18,yawRad:yaw,lod:'detail'});ids.push(r.id)}
const before=ringPort.revision;const roofMulti=attachRoofInSingleLedger(ringPort,{roofId:'rings/roof',wallIds:ids});h11.disjointLoops={ok:roofMulti.ok,closed:roofMulti.closed2D,revBefore:before,rev: ringPort.revision,widthM:roofMulti.widthM,depthM:roofMulti.depthM,error:roofMulti.error};

function graphProbe(name,points){
 const port=new ManualPartTransactionPort(name); const ids=[];
 for(let i=0;i<points.length;i++){
  const a=points[i],b=points[(i+1)%points.length],dx=b[0]-a[0],dz=b[1]-a[1];
  const r=port.create({id:name+'/w'+i,role:'wood',construction:'solid',color:0x887766,origin:[(a[0]+b[0])/2,(a[1]+b[1])/2],widthM:Math.hypot(dx,dz),height:2.4,depthM:.2,baseY:.18,yawRad:Math.atan2(-dz,dx),lod:'detail'});ids.push(r.id);
 }
 const before=port.revision, result=attachRoofInSingleLedger(port,{roofId:name+'/roof',wallIds:ids});
 return {ok:result.ok,error:result.error,closed:result.closed2D,contact:result.contact3D,revBefore:before,revAfter:port.revision,width:result.widthM,depth:result.depthM,closure:result.closure};
}
h11.rect=graphProbe('rect',[[0,0],[4,0],[4,4],[0,4]]);
h11.bowtie=graphProbe('bowtie',[[0,0],[4,4],[0,4],[4,0]]);
h11.concave=graphProbe('concave',[[0,0],[4,0],[4,2],[2,2],[2,4],[0,4]]);
h11.rotated=graphProbe('rotated',[[0,0],[3,3],[0,6],[-3,3]]);
console.log(JSON.stringify({h1,h10,h11,h12},null,2));

