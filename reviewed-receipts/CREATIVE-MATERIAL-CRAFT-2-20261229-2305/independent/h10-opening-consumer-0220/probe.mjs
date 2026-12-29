import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import * as T from 'three';
import {ManualPartTransactionPort} from '../vw-craft-root-2305/lane/research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from '../vw-craft-root-2305/lane/tools/creative_corner/creative_material_consumer.mjs';
import {bakeManualWallWithOpenings} from '../vw-craft-root-2305/lane/research/vw_657/manualWallOpeningAdapter.mjs';
const board=new ManualPartTransactionPort('probe');
const spec=(id,role,construction,x)=>({id:'probe/'+id,role,construction,color:0xa09c90,origin:[x,0],widthM:2.3,height:1.7,depthM:.19,baseY:.18,yawRad:.43,lod:'detail'});
const families=[['wood','slats'],['tile','runningBond'],['concrete','precast'],['metal','openFrame'],['glass','glazedFrame']];
const host=board.create({...spec('host','concrete','solid',0),widthM:4,height:3,baseY:0,depthM:.4});
const siblings=families.map(([role,c],i)=>board.create(spec(role,role,c,8*(i+1))));
const snap=JSON.stringify(board.list()),rev=board.revision,head=board.historyHead;
const before=bakeCreativeParts(board.list().map(r=>r.part));
const adapted=bakeManualWallWithOpenings({board,hostId:host.id,openings:[{id:'door',u0:1.5,u1:2.5,v0:0,v1:2}],inner:{role:'wood',color:0xbb895c},outer:{role:'concrete',color:0xb6b6b2},core:{role:'concrete'}});
const a=adapted.sector;
const mat=new T.MeshBasicMaterial({side:T.DoubleSide});
const meshA=new T.Mesh(before.geometry,mat),meshB=new T.Mesh(a.geometry,mat);
function hits(mesh,p,x,y){const c=Math.cos(p.yaw),s=Math.sin(p.yaw);const origin=new T.Vector3(p.origin[0]+c*x+s*3,y,p.origin[1]-s*x+c*3);return new T.Raycaster(origin,new T.Vector3(-s,0,-c),0,6).intersectObject(mesh);}
const tris=(b,id)=>Array.from({length:b.geometry.index.count/3},(_,i)=>b.memberAt({faceIndex:i})).filter(x=>x===id).length;
const results=[];
for(const r of siblings){
 const p=r.part;let gaps=0,filled=0,solidBefore=0,solidAfter=0;
 for(let i=0;i<31;i++)for(let j=0;j<23;j++){
  const x=-1.15+(i+.31)*2.3/31,y=.18+(j+.37)*1.7/23;
  const ha=hits(meshA,p,x,y).length,hb=hits(meshB,p,x,y).length;
  if(!ha){gaps++;if(hb)filled++;}else{solidBefore++;if(hb)solidAfter++;}
 }
 results.push({id:r.id,childrenBefore:before.counts.get(r.id),trisBefore:tris(before,r.id),trisAfter:tris(a,r.id),gaps,filled,solidBefore,solidAfter});
}
const stateUnchanged=JSON.stringify(board.list())===snap&&board.revision===rev&&board.historyHead===head;
const out={base:'754fd43538a82a850921c900cc053cf67258cbfd',scope:'old VW657 adapter called directly against current creative board, not connected to app',results,before:{triangles:before.geometry.index.count/3,groups:before.geometry.groups,hasGlass:before.hasGlass},after:{triangles:a.geometry.index.count/3,groups:a.geometry.groups,hasGlassAttribute:!!a.geometry.getAttribute('color')},host:{doorBefore:hits(meshA,host.part,0.1,1).length,doorAfter:hits(meshB,host.part,.1,1).length,solidAfter:hits(meshB,host.part,1.5,1).length},stateUnchanged};
assert.ok(stateUnchanged);console.log(JSON.stringify(out,null,2));before.geometry.dispose();adapted.dispose();mat.dispose();
