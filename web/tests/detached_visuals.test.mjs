import assert from "node:assert/strict";
import test from "node:test";
import { registerHooks } from "node:module";

registerHooks({
  resolve(specifier, context, next) {
    if (specifier === "three")
      return { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true };
    return next(specifier, context);
  },
});
const { Scene, PerspectiveCamera, Vector3 } = await import("three");
const { VectorArenaRenderer } = await import("../vector_renderer.js");
const { fractureCells, drawCells, familyOf } = await import("../arena/detached_cells.js");
const { DetachedBatch } = await import("../arena/detached_batch.js");

const diff = (a,b) => a.clone().sub(b);
const cross = (a,b) => new Vector3().crossVectors(a,b);

function inspect(faces) {
  const vertices = [...new Set(faces.flatMap(f => f.points))];
  const directed = new Set(), edges = [], normals = [];
  let volume = 0;
  for (const {points} of faces) {
    const [a,b,c] = points;
    const normal = cross(diff(b,a),diff(c,a)).normalize();
    normals.push(normal);
    for (const p of vertices) assert.ok(diff(p,a).dot(normal) < 1e-8);
    for (let k=0;k<points.length;k++) {
      const x = points[k], y = points[(k+1)%points.length];
      edges.push(diff(x,y));
      const key = vertices.indexOf(x)+":"+vertices.indexOf(y);
      assert.ok(!directed.has(key));
      directed.add(key);
      if (k>1) volume += a.dot(cross(points[k-1],x))/6;
    }
  }
  for (const key of directed) assert.ok(directed.has(key.split(":").reverse().join(":")));
  assert.ok(volume > 1e-9);
  return {vertices,edges,normals,volume};
}

function disjoint(a,b) {
  const separates = axis => {
    if (axis.lengthSq()<1e-18) return false;
    axis.normalize();
    const x=a.vertices.map(p=>axis.dot(p)), y=b.vertices.map(p=>axis.dot(p));
    return Math.max(...x)<=Math.min(...y)+1e-9 || Math.max(...y)<=Math.min(...x)+1e-9;
  };
  return a.normals.some(separates) || b.normals.some(separates) ||
    a.edges.some(e => b.edges.some(f => separates(cross(e,f))));
}

function partition(cells) {
  const polys = cells.map(inspect);
  assert.ok(Math.abs(polys.reduce((v,p)=>v+p.volume,0)-1)<1e-8);
  for (const [i,a] of polys.entries()) {
    for (const p of a.vertices) for (const v of p.toArray()) assert.ok(Math.abs(v)<=.50000001);
    for (const b of polys.slice(i+1)) assert.ok(disjoint(a,b));
  }
  return polys;
}

test("all palette cuts cover the parent once; displayed facets stay inside their own cells", () => {
  for (const family of ["glass","concrete"]) for (let seed=0;seed<31;seed++) {
    const cells = fractureCells(seed,family);
    assert.deepEqual(cells,fractureCells(seed,family));
    const polys = partition(cells);
    const drawn = drawCells(cells,seed,family);
    assert.ok(drawn.length>=4);
    for (const [i,faces] of drawn.entries()) {
      let volume = 0;
      const poly = polys[i];
      const displayed = inspect(faces); // validate the actual boundary, not just the source cell
      for (const {points} of faces) {
        const [a,b,c]=points,n=cross(diff(b,a),diff(c,a)).normalize();
        for (const p of points) assert.ok(Math.abs(diff(p,a).dot(n))<1e-8);
      }
      assert.ok(displayed.volume<poly.volume);
      for (const {points} of faces) {
        for (const p of points) for (const [k,n] of poly.normals.entries())
          assert.ok(diff(p,cells[i][k].points[0]).dot(n)<1e-8);
        for (let k=2;k<points.length;k++) volume+=points[0].dot(cross(points[k-1],points[k]))/6;
      }
      assert.ok(volume>1e-9 && volume<poly.volume);
    }
  }
  assert.notDeepEqual(fractureCells(3,"glass"),fractureCells(3,"concrete"));
  assert.equal(familyOf(13),null);
  const sample=fractureCells(1,"glass");
  assert.throws(()=>partition(sample.slice(1)));
  assert.throws(()=>partition(sample.map(cell=>cell.map(f=>({...f,points:f.points.slice().reverse()})))));
  assert.ok(!disjoint(inspect(sample[0]),inspect(sample[0])));
});

function fixture(n=4) {
  const arena=new VectorArenaRenderer(new Scene()), layer=arena.envLayer;
  const camera=new PerspectiveCamera(80,1,.01,500);
  const packet=new ArrayBuffer(24+n*18);
  new Uint32Array(packet,0,6).set([0x31434556,53,n,n,0,0]);
  for (let i=0;i<n;i++) {
    new Float32Array(packet,24+12*i,3).set([i%3,1,-6]);
    new Uint8Array(packet,24+12*n+4*i,4).set([51,82,114,51]);
    new Uint16Array(packet,24+16*n+2*i,1)[0]=4211;
  }
  assert.ok(arena.applyBinaryFrame(packet,"shibuya_ward_2025"));
  arena.prepareView(camera);
  assert.equal(layer.detached,undefined);
  const lod={parts:[{start:0,stop:n,tier:"destructible_entity",bldg_id:"wall"}], ownerByVoxel:new Uint8Array(n)};
  const batch=layer.detached=new DetachedBatch(layer);
  const show=groups=>{batch.set(groups,lod);arena.prepareView(camera);return batch.mesh.geometry.drawRange.count};
  return {arena,layer,camera,packet,lod,batch,show};
}

test("atomic draw replacement, repeated hits, motion, reordering, TTL, slot reuse and reset",()=>{
  const {arena,layer,camera,packet,lod,batch,show}=fixture();
  const original=layer.posArray.slice(), rows=[[0,2],[1,9]], group=["wall",0,rows];
  const count=show([group]);
  assert.ok(count>72);
  assert.equal(layer.fillMesh.geometry.instanceCount,2);
  assert.equal(layer.outlineMesh.geometry.instanceCount,2);
  const data=batch.buffer.array.slice(0,count*15), version=batch.buffer.version;
  assert.equal(show([["wall",0,rows.slice().reverse()]]),count);
  assert.deepEqual(batch.buffer.array.slice(0,count*15),data);
  assert.equal(batch.buffer.version,version);
  camera.position.x=.01; arena.prepareView(camera);
  assert.equal(batch.buffer.version,version, "panning across identical chips must not re-upload vertices");
  assert.deepEqual(layer.posArray,original);
  const delta=new ArrayBuffer(64);
  new Uint32Array(delta,0,8).set([0x31434556,0,4,2,0,0,0,1]);
  new Float32Array(delta,32,6).set([1,1,-6,2,1,-6]);
  new Uint8Array(delta,56,8).set([51,82,114,51,51,82,114,51]);
  assert.ok(arena.applyBinaryFrame(delta,"shibuya_ward_2025"));
  assert.equal(show([group]),count);
  assert.equal(batch.buffer.array[6],1);
  assert.deepEqual(batch.buffer.array.slice(0,6),data.slice(0,6));
  for (const bad of [[group,group],[["wall",0,[[0,2],[0,9]]]],[["wall",0,[[0,2],[1,127]]]],[],null]) {
    assert.equal(show(bad),0);
    assert.equal(layer.fillMesh.geometry.instanceCount,4);
    assert.equal(layer.outlineMesh.geometry.instanceCount,4);
  }
  camera.position.z=32;
  assert.equal(show([group]),0);
  camera.position.z=0;
  assert.equal(show([group]),count);
  lod.parts[0].bldg_id="other";
  assert.ok(arena.applyBinaryFrame(packet,"shibuya_ward_2025"));
  assert.equal(show([group]),0);
  assert.ok(show([["other",0,rows]])>0);
  assert.notDeepEqual(batch.buffer.array.slice(0,6),data.slice(0,6));
  arena.clear();
  assert.equal(batch.mesh.visible,false);
  assert.equal(batch.replaced.size,0);
  assert.ok(arena.applyBinaryFrame(packet,"shibuya_ward_2025"));
  arena.prepareView(camera);
  assert.equal(layer.fillMesh.geometry.instanceCount,4);
});

test("budget overflow and hidden or inactive member always preserve complete parents",()=>{
  const {layer,batch,show}=fixture(192);
  const groups=Array.from({length:12},(_,k)=>["wall",0,Array.from({length:16},(_,j)=>[k*16+j,9])]);
  layer.surveyCovered=new Uint8Array(192);
  layer.surveyCovered[1]=1;
  layer.colorArray[4*17+3]=0;
  assert.ok(show(groups)>0);
  assert.ok(batch.mesh.geometry.drawRange.count<=30000);
  assert.ok(batch.replaced.size<=96);
  assert.ok(!batch.replaced.has(0) && !batch.replaced.has(16));
  for (const [,,rows] of groups) {
    const n=rows.filter(([i])=>batch.replaced.has(i)).length;
    assert.ok(n===0 || n===16);
  }
  assert.equal(layer.fillMesh.geometry.instanceCount+batch.replaced.size,190);
});

test("one owner's frame cannot suppress another owner's fragments; vertex keys follow the slot", () => {
  const {arena, layer, batch, camera, lod, show} = fixture();
  lod.parts = [{start:0, stop:2, tier:"destructible_entity", bldg_id:"first"},
               {start:2, stop:4, tier:"destructible_entity", bldg_id:"second"}];
  lod.ownerByVoxel.set([0,0,1,1]);
  const groups = [["first",0,[[0,2],[1,9]]],["second",2,[[2,2],[3,9]]]];
  const n = show(groups);
  assert.ok(n > 0);
  assert.equal(batch.mesh.geometry.getAttribute("instanceFrame"), undefined);
  const I=[1,0,0,0,1,0,0,0,1], R=[0,0,-1,0,1,0,1,0,0];
  const set = (ranges) => {arena.setBuildingFrames({bases:[I,R],ranges,children:[]}); arena.prepareView(camera);};
  set([[2,4,1]]);
  assert.equal(batch.mesh.geometry.drawRange.count, n);
  assert.deepEqual([...batch.replaced], [0,1,2,3]);
  const attr=batch.mesh.geometry.getAttribute("instanceFrame");
  const keys = Array.from(attr.array.subarray(0,n));
  const split=keys.indexOf(1);
  assert.ok(split>0 && split<n);
  assert.ok(keys.slice(0,split).every(k=>k===0) && keys.slice(split).every(k=>k===1));
  assert.equal(batch.mesh.material,layer.fillMaterial); // identical local -> world transform to parent
  const v=attr.version;
  camera.position.x+=.01; arena.prepareView(camera);
  assert.equal(attr.version,v); // no upload on camera-only movement
  set([[0,2,1]]);
  assert.deepEqual(Array.from(attr.array.subarray(0,n)),keys.map(k=>1-k));
  set([]);
  assert.equal(batch.mesh.geometry.drawRange.count,n);
  batch.reset();
  assert.equal(batch.mesh.visible,false);
});
