import * as T from 'three';
import {ManualPartTransactionPort} from './checkout/research/vw_636/manualPartTransaction.mjs';
import {testBoardSurfaceSupport,extractPartFootprint,computeFootprintRelation} from './checkout/tools/creative_corner/connection_advisor.mjs';
import {bakeCreativeParts,validateCreativeCandidate} from './checkout/tools/creative_corner/creative_material_consumer.mjs';
import {wallLocalBasis,previewAddOpening,resolveOpeningHostFromHit,buildDefaultOpeningSpec,validateOpeningsForPart} from './checkout/tools/creative_corner/wall_openings.mjs';
import {detectClosedWallLoops,buildRoofSpecFromLoop,previewRoofParamEdit,deriveRoofParts} from './checkout/tools/creative_corner/roof_generator.mjs';
import {exportCreativeScene,restoreCreativeSceneToNewBoard} from './checkout/tools/creative_corner/scene_persistence.mjs';
import {createHash} from 'node:crypto';
const result=(label,val)=>console.log(label,JSON.stringify(val));
const mk=(b,id,opts={})=>b.create({id:'t/'+id,origin:[0,0],baseY:.18,widthM:4,height:2.4,depthM:.2,yawRad:0,role:'tile',color:0xdc6041,...opts});
const withBake=(parts,fn)=>{const b=bakeCreativeParts(parts),m=new T.Mesh(b.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));try{return fn(b,m)}finally{m.material.dispose();b.geometry.dispose()}};
const ray=(m,p,d)=>new T.Raycaster(new T.Vector3(...p),new T.Vector3(...d)).intersectObject(m);
const hashGeometry=part=>withBake([part],b=>createHash('sha256').update(Buffer.from(b.geometry.attributes.position.array.buffer)).digest('hex'));

{
 const b=new ManualPartTransactionPort('t'), r=mk(b,'tilted',{widthM:4,height:.2,depthM:2,tiltRad:Math.PI/6});
 const fp=extractPartFootprint(r);
 const [x,z]=fp.center;
 result('A-tilt false support',withBake([r.part],(_,m)=>{
  const hit=ray(m,[x,fp.topY+1,z],[0,-1,0])[0];
  return {input:[x,fp.topY,z],actualY:hit?.point.y,actualNormal:hit?.face.normal.toArray(),diag:testBoardSurfaceSupport(b,{hostId:r.id,expectedVersion:r.version,expectedGeneration:r.generation,expectedRevision:b.revision,pointXZ:[x,z],y:fp.topY}),expected:'no horizontal support at claimed elevation'};
 }));
 const top=mk(b,'floating',{origin:fp.center,baseY:fp.topY,widthM:.4,height:.4,depthM:.4});
 result('A-tilt false stack diagnostic',computeFootprintRelation(fp,extractPartFootprint(top)));
}
{
 const b=new ManualPartTransactionPort('t'),r=mk(b,'wall');
 const beforeRev=b.revision, old=bakeCreativeParts([r.part]), mat=new T.MeshBasicMaterial({side:T.DoubleSide}), m=new T.Mesh(old.geometry,mat);
 const hit=ray(m,[0,1.3,4],[0,0,-1])[0];
 const d=previewAddOpening(b,r.id,{id:'hole',kind:'window',u0:1.4,u1:2.6,v0:.6,v1:1.6,frameStyle:'none'},{expectedRevision:b.revision,expectedVersion:r.version});
 d.commit();
 const rr=b.get(r.id);
 result('B-stale ray admitted as current',withBake([rr.part],(_,newM)=>({oldHit:hit.point.toArray(),nowHits:ray(newM,[0,1.3,4],[0,0,-1]).length,versionOld:r.version,versionNew:rr.version,revOld:beforeRev,revNew:b.revision,rejectedExplicitOldRevision:resolveOpeningHostFromHit(b,old,hit,{expectedRevision:beforeRev})===null,currentLookupOnStaleBake:resolveOpeningHostFromHit(b,old,hit,{expectedRevision:b.revision})})));
 const op1=buildDefaultOpeningSpec(r.part,{kind:'window'}), op2=buildDefaultOpeningSpec({...r.part,meta:{...r.part.meta,openings:[op1]}},{kind:'window'});
 try {validateOpeningsForPart(r.part,[op1,op2]);result('B-second default opening','unexpected accepted');}catch(e){result('B-second default opening',e.message)}
 m.material.dispose();old.geometry.dispose();
}
{
 const b=new ManualPartTransactionPort('t'),d=.2,w=3.5;
 [ ['n',[0,-2],0],['s',[0,2],0],['w',[-2,0],Math.PI/2],['e',[2,0],Math.PI/2] ].forEach(([id,origin,yawRad])=>mk(b,id,{origin,yawRad,widthM:w,depthM:d}));
 const gap = 2-w/2-d/2;
 const fps=b.list().map(extractPartFootprint);
 result('C-open gaps promoted to closed wall loop',{gapEachAxis:gap,cornerMinGap:Math.hypot(gap,gap),nWestRelation:computeFootprintRelation(fps[0],fps[2]),validLoops:detectClosedWallLoops(b.list()).map(l=>[l.footprintKind,l.wallIds])});
}
{
 const b=new ManualPartTransactionPort('t');
 const segs=[['1',[2,0],4,0],['2',[4,1],2,Math.PI/2],['3',[3,2],2,0],['4',[2,3],2,Math.PI/2],['5',[1,4],2,0],['6',[0,2],4,Math.PI/2]];
 segs.forEach(([id,origin,widthM,yawRad])=>mk(b,id,{origin,widthM,yawRad}));
 const loop=detectClosedWallLoops(b.list())[0], roof=mk(b,'roof',buildRoofSpecFromLoop(loop,{id:'t/roof',ridgeAxis:'x'}));
 const edit=previewRoofParamEdit(b,roof.id,{ridgeAxis:'z'},{expectedRevision:b.revision,expectedVersion:roof.version}); const oldHash=hashGeometry(roof.part), newHash=hashGeometry(edit.part); edit.commit();
 result('C-L ridge edit no rendered change',{type:loop.footprintKind,storedAxisFrom:roof.part.meta.roof.ridgeAxis,storedAxisTo:b.get(roof.id).part.meta.roof.ridgeAxis,oldHash,newHash,identical:oldHash===newHash,children:deriveRoofParts(b.get(roof.id).part).length});
}
{
 const b=new ManualPartTransactionPort('t');
 for(let i=0;i<513;i++)mk(b,'p'+i,{origin:[i%32,Math.floor(i/32)],widthM:.25,height:.2,depthM:.1});
 result('S-513 accepted current board budget',withBake(b.list().map(x=>x.part),g=>({children:g.totalChildren,parts:b.list().length})));
 const save=exportCreativeScene(b);
 try{restoreCreativeSceneToNewBoard(save);result('S-valid save restoration','unexpected successful');}catch(e){result('S-valid save restoration',{error:e.message,saveLength:save.length})}
}
{
 const b=new ManualPartTransactionPort('t');
 const origin=mk(b,'p'),copy=b.copy(origin.id,'t/copy',[3,0],{expectedRevision:b.revision,expectedVersion:origin.version});
 const restored=restoreCreativeSceneToNewBoard(exportCreativeScene(b)).board;
 result('S-copy loses pre-save source identity',{before:copy.sourceId,after:restored.get(copy.id).sourceId});
}
