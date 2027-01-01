import test from 'node:test';
import assert from 'node:assert/strict';
import {woodlandSample} from './woodland_sample.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {cutExposedCorner,craftDecorativeChildren} from './handcraft_geometry.mjs';
import {timberRoofFinish,timberRoofReserve} from './timber_roof_finish.mjs';
import {previewRoofParamEdit} from './roof_generator.mjs';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {importBoardState,exportBoardState} from './scene_persistence_adapter.mjs';
const parts=woodlandSample.records.map(r=>r.part), quad=[[0,0],[2,0],[2,1],[0,1]];
const a=bakeCreativeParts(parts),b=bakeCreativeParts(parts,{handcraftA:true}),again=bakeCreativeParts(parts,{handcraftA:true}),restore=bakeCreativeParts(parts);
const buffers=g=>Object.fromEntries([...Object.entries(g.attributes).map(([k,v])=>[k,v.array]),['index',g.index.array]]);
const area=p=>p.reduce((s,q,i)=>{const r=p[(i+1)%p.length];return s+q[0]*r[1]-q[1]*r[0];},0)/2;
const byId=new Map(a.children.map(c=>[c.childId,c]));
const changed=b.children.filter(c=>c.craftFacet);
test('convex cut removes real area, zero uses original identity',()=>{const p=cutExposedCorner(quad,2,.02);assert.equal(p.length,5);assert.ok(area(p)<area(quad));assert.equal(cutExposedCorner(quad,2,0),quad)});
test('existing child identity retained; gable boards count against actual budget',()=>{const ids=new Set(b.children.map(c=>c.childId));assert.equal(ids.size,b.totalChildren);assert.ok(a.children.every(c=>ids.has(c.childId)));assert.equal(a.counts.size,b.counts.size);assert.ok(b.totalChildren<=1024);assert.ok([...b.counts.values()].every(n=>n<=256));assert.equal(b.totalChildren-a.totalChildren,b.children.filter(c=>c.timberGableBoard).length)});
test('actual sparse selected tiles yield changed geometry and triangles',()=>{assert.ok(changed.length>5&&changed.length<a.children.filter(c=>c.shingle).length*.6);assert.ok(b.tris()>a.tris()+4*(changed.length+changed.filter(c=>c.craftPlane).length))});
test('no edit to raw wood or chinking',()=>{for(const c of b.children.filter(c=>c.logWallPart))assert.deepEqual(c,byId.get(c.childId))});
test('facet preserves original source and UV frame metadata',()=>{for(const c of changed){const old=byId.get(c.childId);assert.deepEqual(c.part.meta,old.part.meta);assert.deepEqual(c.shingle,old.shingle);assert.ok(c.part.poly.length>=5);assert.ok(c.part.z[0]<=old.part.z[0]&&c.part.z[1]>=old.part.z[1])}});
test('ridge protected exactly, eave projection is locally seeded and bounded',()=>{
 const eave=[];for(const c of b.children.filter(x=>x.shingle)){
  const old=byId.get(c.childId),rows=b.children.filter(d=>d.shingle?.face===c.shingle.face),last=Math.max(...rows.map(d=>d.shingle.row));
  if(c.shingle.row===last)assert.deepEqual(c,old);
  else {assert.ok(c.part.z[0]>=old.part.z[0]-.066&&c.part.z[1]<=old.part.z[1]+.066);if(c.shingle.row===0){const a0=Math.min(...old.part.poly.map(q=>q[0])),x0=Math.min(...c.part.poly.map(q=>q[0])),a1=Math.max(...old.part.poly.map(q=>q[0])),x1=Math.max(...c.part.poly.map(q=>q[0]));eave.push(Math.max(a0-x0,x1-a1));}}
 }
 assert.ok(Math.max(...eave)>.04&&new Set(eave).size>6);
});
test('timber roof support prisms unchanged in geometry, only genuine wood surface changes',()=>{const deck=b.children.filter(c=>c.timberUnderlay);assert.equal(deck.length,2);for(const c of deck){const old=byId.get(c.childId);assert.equal(c.part.role,'wood');assert.deepEqual(c.part.poly,old.part.poly);assert.deepEqual(c.part.z,old.part.z)}});
test('gable real wood boards occupy only the original prism thickness',()=>{const boards=b.children.filter(c=>c.timberGableBoard);assert.ok(boards.length>12);for(const c of boards){const id=c.childId.split('/board/')[0],old=byId.get(id),back=b.children.find(c=>c.childId===id);assert.equal(c.part.role,'wood');assert.ok(c.part.z[0]>=old.part.z[0]&&c.part.z[1]<=old.part.z[1]);assert.ok(Math.abs(c.part.z[0]-back.part.z[1])<1e-8||Math.abs(c.part.z[1]-back.part.z[0])<1e-8);assert.ok(area(c.part.poly)>0);}});
test('missing or mixed timber host does not invent wood roof',()=>{const missing=parts.filter(p=>!p.id.includes('南墙'));assert.ok(timberRoofFinish(a.children,missing).every((c,i)=>c===a.children[i]));const mixed=parts.map((p,i)=>i===0?{...p,role:'tile'}:p);assert.ok(timberRoofFinish(a.children,mixed).every((c,i)=>c===a.children[i]))});
test('budget fallback adds no gable boards and keeps timber underlay',()=>{const r=timberRoofFinish(a.children,parts,a.totalChildren,206);assert.equal(r.length,a.totalChildren);assert.equal(r.filter(c=>c.timberUnderlay).length,2);assert.equal(r.filter(c=>c.timberGableBoard).length,0)});
const cross=(a,b,p)=>(b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]);
function intersect(p,q){for(let j=0;j<q.length&&p.length;j++){const a=q[j],b=q[(j+1)%q.length],out=[];for(let i=0;i<p.length;i++){const x=p[i],y=p[(i+1)%p.length],dx=cross(a,b,x),dy=cross(a,b,y);if(dx>=-1e-10)out.push(x);if((dx>=-1e-10)!=(dy>=-1e-10)){let t=dx/(dx-dy);out.push(x.map((v,k)=>v+(y[k]-v)*t))}}p=out}return p}
test('actual roof tiles remain non-overlapping convex prisms before local chip',()=>{const t=b.children.filter(c=>c.shingle);for(let i=0;i<t.length;i++)for(let j=i+1;j<t.length;j++){const a=t[i],c=t[j];if(a.shingle.face!==c.shingle.face)continue;const depth=Math.min(a.part.z[1],c.part.z[1])-Math.max(a.part.z[0],c.part.z[0]);if(depth>1e-8)assert.ok(depth*Math.abs(area(intersect(a.part.poly,c.part.poly)))<1e-8,a.childId+' vs '+c.childId)}});
test('real 3D chips on an irregular subset, each cut mesh stays closed',()=>{
 const chipped=changed.filter(c=>c.craftPlane);assert.ok(chipped.length>5&&chipped.length<changed.length);
 for(const c of chipped){
  const r=b.ranges.find(x=>x.id===c.childId),g=b.geometry.attributes.position,ids=b.lists[r.tier].slice(r.start,r.end),edges=new Map();
  const key=i=>[g.getX(i),g.getY(i),g.getZ(i)].map(x=>Math.round(x*1e6)).join(',');
  for(let i=0;i<ids.length;i+=3){
   const v=Array.from(ids.slice(i,i+3),key);assert.equal(new Set(v).size,3);
   for(let j=0;j<3;j++){const e=[v[j],v[(j+1)%3]].sort().join('|');edges.set(e,(edges.get(e)??0)+1);}
  }
  assert.ok([...edges.values()].every(n=>n===2),c.childId);
 }
});
test('actual deterministic repeat bake all buffers identical',()=>assert.deepEqual(buffers(b.geometry),buffers(again.geometry)));
test('zero intensity exact all buffers restoration',()=>assert.deepEqual(buffers(a.geometry),buffers(restore.geometry)));
test('unchanged raw wall source vertices on unchanged child ranges',()=>{for(const c of a.children.filter(x=>x.logWallPart)){const r0=a.ranges.find(r=>r.id===c.childId),r1=b.ranges.find(r=>r.id===c.childId);assert.equal(r0.end-r0.start,r1.end-r1.start);const coords=(x,r)=>Array.from(x.lists[r.tier].slice(r.start,r.end),i=>Array.from(x.geometry.attributes.position.array.slice(i*3,i*3+3)));assert.deepEqual(coords(a,r0),coords(b,r1))}});
test('real modified geometry finite, triangle ownership all actual source',()=>{for(const arr of Object.values(buffers(b.geometry)))assert.ok(arr.every(Number.isFinite));for(let i=0;i<b.tris();i++)assert.ok(b.memberAt({faceIndex:i}))});
test('moved source keeps same facet identities and polygon local coordinates',()=>{const shifted=parts.map(p=>({...p,origin:[p.origin[0]+1,p.origin[1]+.3]}));let c=bakeCreativeParts(shifted,{handcraftA:true});try{assert.deepEqual(c.children.filter(x=>x.craftFacet).map(x=>[x.childId,x.part.poly]),changed.map(x=>[x.childId,x.part.poly]))}finally{c.geometry.dispose()}});
test('actual import uses A preflight, source records and exact restored geometry',()=>{const board=new Board('corner');let out;const result=importBoardState(board,JSON.stringify(woodlandSample),{expectedRevision:board.revision,handcraftA:true,publish(next){out=next}});assert.equal(result.ok,true);assert.deepEqual(buffers(out.geometry),buffers(b.geometry));out.geometry.dispose()});
for(const input of [-1,NaN,Infinity,.041,'0.02'])test('reject invalid distance '+input,()=>assert.throws(()=>cutExposedCorner(quad,2,input)));
for(const input of [-1,4,.2,NaN])test('reject invalid corner index '+input,()=>assert.throws(()=>cutExposedCorner(quad,input,.02)));
test('reject degenerate and concave polygons',()=>{assert.throws(()=>cutExposedCorner([[0,0],[1,0],[2,0]],0,.02));assert.throws(()=>cutExposedCorner([[0,0],[2,0],[1,.2],[2,1],[0,1]],2,.02))});
test('reject string false instead of silently enabling geometry',()=>assert.throws(()=>craftDecorativeChildren(a.children,'false')));
test('ordinary mode original child list identity and exact authored source untouched',()=>{assert.equal(craftDecorativeChildren(a.children,false),a.children);assert.deepEqual(parts,woodlandSample.records.map(r=>r.part))});
test('real edited steep/enlarged roof reserves gable wood boards within parent budget',()=>{
 const board=new Board('corner');const imported=importBoardState(board,JSON.stringify(woodlandSample),{expectedRevision:board.revision});assert.equal(imported.ok,true);
 const roof=board.list().find(r=>r.part.meta.roof);
 for(const [pitchDeg,overhangM] of [[34,.45],[52,.70],[15,.15]]){
  const current=board.get(roof.id);const edit=previewRoofParamEdit(board,roof.id,{pitchDeg,overhangM},{expectedRevision:board.revision,expectedVersion:current.version});edit.commit();
  const records=board.list().map(r=>r.part),result=bakeCreativeParts(records,{handcraftA:true});
  try{assert.ok(result.children.filter(c=>c.timberGableBoard).length>=12);assert.ok(result.counts.get(roof.id)<=256);assert.ok(timberRoofReserve(board.get(roof.id).part,records)>0)}finally{result.geometry.dispose()}
 }
});
test('opposite gable colors are selected from distinct signed actual wall ends',()=>{
 const modified=parts.map((p,i)=>p.meta.construction==='logWall'?{...p,color:[0x412518,0x8c452b,0x39604c,0xa6a252][i]}:p);
 const result=bakeCreativeParts(modified,{handcraftA:true});
 try{
  const ends=result.children.filter(c=>c.timberGable);
  assert.equal(ends.length,2);assert.notEqual(ends[0].part.color,ends[1].part.color);
 }finally{result.geometry.dispose()}
});
test.after(()=>[a,b,again,restore].forEach(x=>x.geometry.dispose()));
