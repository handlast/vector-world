import test from 'node:test';
import assert from 'node:assert/strict';
import {makeShapeEye,readBatch,page} from '../arena/typed_shape_eye.js';
const attr=(rows)=>Object.fromEntries(['getX','getY','getZ','getW'].map((k,j)=>[k,i=>rows[i][j]]));
function fixtures(rows) {
 const geo={instanceCount:rows.length,attributes:{instancePos:attr(rows.map(r=>r.slice(2,5))),
 instanceBox:attr(rows.map(r=>r.slice(5,9).map(Math.fround))),instanceMaterial:attr(rows.map(r=>[r[9]]))}};
 const mesh={geometry:geo,material:{uniforms:{}},onAfterRender(){}};
 return {mesh,eng:{boxBatch:{meshes:[{mesh}]},boxRows:rows,envLayer:{}}};
}
const row=(m,y,h)=>['匿名',m,0,y,0,8,h,.3,Math.PI/4,2,1];
test('upright floor column: frame surfaces, not detected floors or doors',()=>{
 const {mesh,eng}=fixtures([row('a',0,.2),row('b',3,.2),row('c',6,.2)]);
 assert.deepEqual(readBatch(mesh,'box',eng,{column:[0,0]}).records.map(r=>+r.faceY[1].toFixed(1)),[.1,3.1,6.1]);
 assert.equal(readBatch(mesh,'box',eng,{column:[2,2]}).matched,0);// AABB false-positive
 assert.equal(readBatch(mesh,'box',eng,{column:[2,-2]}).matched,3);
 assert.equal(readBatch(mesh,'box',eng,{member:'b'}).matched,1);
 eng.boxRows[1]=[...eng.boxRows[1]];eng.boxRows[1][5]=9;
 assert.equal(readBatch(mesh,'box',eng,{}).unknown,1);
});
test('compacted legacy cube (and broad ground) from normalized attribute, hidden discarded',()=>{
 const mesh={material:{uniforms:{uMaxScale:{value:6},uFlattenGround:{value:1}}},geometry:{instanceCount:3,
 attributes:{instancePos:attr([[0,2,0],[0,0,0],[1,2,3]]),instanceColorScale:attr([[0,0,0,.5],[0,0,0,.5],[0,0,0,0]]),
 instanceMaterial:attr([[1],[2],[3]]),instanceOuterFloor:attr([[0],[2],[0]])}}};
 const r=readBatch(mesh,'scalar',{},{});assert.equal(r.matched,2);assert.deepEqual(r.records[0].size,[3,3,3]);
 assert.ok(Math.abs(r.records[1].size[1]-.84)<1e-8);assert.equal(r.records[1].size[0],11.9);
});
test('real submitted clipped triangles read actual vertex buffer; do not invent triangles for missing draw',()=>{
 const mesh={material:{uniforms:{uMaxScale:{value:2}}},geometry:{drawRange:{start:0,count:3},
 attributes:{position:{...attr([[0,0,0],[.5,0,0],[0,0,.5]]),count:3},instancePos:attr([[8,0,1],[8,0,1],[8,0,1]]),instanceColorScale:attr(Array(3).fill([0,0,0,.5]))}}};
 assert.deepEqual(readBatch(mesh,'fracture',{},{}).records[0].vertices,[[8,0,1],[8.5,0,1],[8,0,1.5]]);
 mesh.geometry.drawRange.count=0;assert.equal(readBatch(mesh,'fracture',{},{}).matched,0);
});
test('actual camera/pass receipt, no invented walls or user visibility, stable/rejected cursor, UTF-8 cap',async()=>{
 const {mesh,eng}=fixtures(Array.from({length:40},(_,i)=>row('内层'+i,3,.1)));
 const eye=makeShapeEye(eng),cam={position:{toArray:()=>[1,2,3]},quaternion:{toArray:()=>[0,0,0,1]},fov:60,aspect:2};
 let p=eye.capture({kind:'box'});eye.begin('s',cam);mesh.onAfterRender(null,null,{});eye.end();
 const id=await p;assert.equal(eye.read(id).batch,'not_observed');
 p=eye.capture({maxItems:28});eye.begin('s',cam);mesh.onAfterRender(null,null,cam);eye.end();const n=await p;
 assert.throws(()=>eye.read(id));let cursor=0,records=[];
 do{const x=eye.read(n,{cursor,maxBytes:1024});assert.ok(Buffer.byteLength(JSON.stringify(x))<=1024);
 assert.equal(x.batch,'submitted');assert.equal(x.walkability,'unknown');assert.equal(x.pixels,'unknown');
 assert.equal(x.matched,40);assert.equal(x.truncated,true);records.push(...x.records);cursor=x.next;
 x.records.forEach(r=>r.member='wrong');}while(cursor!==null);
 assert.equal(records.length,28);assert.notEqual(eye.read(n).records[0].member,'wrong');
 await assert.rejects(eye.capture({region:[3,0,0,1,0,0]}));await assert.rejects(eye.capture({kind:'fracture',column:[0,0]}));
});
