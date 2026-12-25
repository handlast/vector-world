// Node 24. Fresh disposable city, original static draw buffers, no renderer.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
import {performance} from 'node:perf_hooks';

const root = new URL('../../', import.meta.url);
const paths = [
  'tools/vw138143_city_adapter.mjs',
  ...['three.module.min','three.core.min'].map(x => 'web/vendor/three/build/'+x+'.js'),
  ...['render','district','flags','grammar','palette','light','shaders','bake','volumes','streetscape']
    .map(x => 'web/tw-buildings/city/'+x+'.mjs'),
  ...['light','shaders','volumes','rng','palette'].map(x => 'web/tw-buildings/finish/'+x+'.mjs')
];
const hash = createHash('sha256');
for (const p of paths) {
  const b = readFileSync(new URL(p, root));
  hash.update(p+'\0'+b.length+'\0').update(b);
}
const sources = hash.digest('hex');
assert.equal(sources, '10206fa9a734c569788fb977db6309025fac43127824d4f4798ac72d157a38b0', 'display source drift');
registerHooks({resolve(s,c,next) {
  return s==='three' ? {url:new URL(paths[1],root).href,shortCircuit:true} : next(s,c);
}});
const T = await import('three');
const {createCity} = await import('../../web/tw-buildings/city/render.mjs');
const {parseOff} = await import('../../web/tw-buildings/city/flags.mjs');
const {openDisplaySession} = await import('../vw138143_city_adapter.mjs');
const layout = {seed:11,count:1};
const start = performance.now(), startCPU = process.cpuUsage();
const city = createCity({...layout,on:parseOff(''),presetKey:'night'});
const session = openDisplaySession(layout);
try {
  const [{mesh,baked}] = city.blockBatches, [building] = city.buildings;
  const g = mesh.geometry, a = g.attributes, idx = g.index.array;
  assert.equal(city.blockBatches.length,1);
  assert.equal(mesh.name,'city-block-NW');
  assert(mesh.visible && mesh.material.side===T.FrontSide);
  assert(g.drawRange.start===0 && g.drawRange.count===idx.length && idx.length===13932);
  assert(mesh.matrixWorld.equals(new T.Matrix4()) && mesh.matrix.equals(new T.Matrix4()));
  const stream = session.streams().find(s => s.batch===mesh.name && s.instance===0);
  const inventory = session.inventory();
  const members = inventory.members.filter(m => m.batch===mesh.name);
  assert.equal(members.length,387);
  assert.equal(stream.members.length,members.length);
  const ids = [], triangles = Array(idx.length/3).fill(null);
  for (const [i,m] of members.entries()) {
    const p=building.parts[i], range=baked.ranges[i], s=stream.members[i];
    assert(m.kind==='static' && m.cpuDrawEligible && m.authority==='DISPLAY_ONLY' &&
           m.presentedPixels==='UNKNOWN' && m.owner===building.id &&
           m.label===p.id && range.id===p.id && s.uid===m.uid);
    assert.equal(s.count,36);
    const offset = range.start + (range.tier==='macro'?0:baked.lists.macro.length);
    assert.equal(range.end-range.start,s.count);
    assert.deepEqual(idx.slice(offset,offset+s.count),stream.indices.slice(s.start,s.start+s.count));
    ids.push(m.uid);
    for (let j=offset;j<offset+s.count;j+=3) {
      const face=j/3;
      assert.equal(triangles[face],null);
      const vertices=Array.from(idx.slice(j,j+3));
      const rgb=k=>[a.aCol.getX(k),a.aCol.getY(k),a.aCol.getZ(k)];
      const color=rgb(vertices[0]);
      for (const k of vertices) assert.deepEqual(rgb(k),color);
      // Each bakeSector rectangular face is an unshared four-vertex fan.
      assert.deepEqual(Array.from(idx.slice(j-j%6,j-j%6+6)),
        [0,1,2,0,2,3].map(k=>idx[j-j%6]+k));
      triangles[face]=[i,vertices,color];
    }
  }
  assert(triangles.every(Boolean) && new Set(ids).size===ids.length);
  const camera={projection:'symmetric-ortho',eye:[5,14,15],target:[-19,14,-17],
    up:[0,1,0],width:65,height:65,span:32,near:1,far:80,reverseZ:false,
    units:'m Y-up',depth:'normalized01',clear:1,pixels:'top-left centers'};
  const cam=new T.OrthographicCamera(-16,16,16,-16,camera.near,camera.far);
  cam.position.fromArray(camera.eye);
  cam.lookAt(...camera.target);
  cam.updateMatrixWorld(true);
  const ray=new T.Raycaster();
  ray.near=camera.near;
  ray.far=camera.far;
  const oracle=[], observer=[];
  const loaded=performance.now(), loadedCPU=process.cpuUsage();
  for (let y=0;y<camera.height;y++) for (let x=0;x<camera.width;x++) {
    ray.setFromCamera(new T.Vector2((2*x+1)/camera.width-1,1-(2*y+1)/camera.height),cam);
    const hits=ray.intersectObject(mesh,false), h=hits[0];
    const ties=hits.filter(v=>v.distance-h.distance<=1e-9).map(v=>v.faceIndex).sort((a,b)=>a-b);
    oracle.push(h ? [h.faceIndex,h.distance,h.point.clone().applyMatrix4(cam.matrixWorldInverse).toArray(),
      h.face.normal.clone().transformDirection(cam.matrixWorldInverse).toArray(),ties] : null);
    if (x%8===0 && y%8===0) {
      const hit=session.project(ray.ray.origin.toArray(),ray.ray.direction.toArray(),{near:1,far:80});
      if (hit) assert(hit.authority==='DISPLAY_ONLY' && hit.presentedPixels==='UNKNOWN');
      observer.push([x,y,hit?.uid??null,hit?.distance??null]);
    }
  }
  const end=performance.now(), raysCPU=process.cpuUsage(loadedCPU);
  const bytes=Object.fromEntries(['position','aCol','normal','aSem','aUv'].map(k=>[k,a[k].array.byteLength]));
  bytes.index=idx.byteLength;
  process.stdout.write(JSON.stringify({base:'b93a871c35bd0dce1042d9039769348a818dca87',
    sources,layout,batch:mesh.name,authority:'DISPLAY_ONLY',presentedPixels:'UNKNOWN',
    camera,ids,positions:Array.from(a.position.array),triangles,oracle,observer,bytes}));
  console.error(JSON.stringify({node:process.version,setupAndJoinWallMs:loaded-start,rayWallMs:end-loaded,
    setupAndJoinCpuMs:(loadedCPU.user+loadedCPU.system-startCPU.user-startCPU.system)/1000,
    rayCpuMs:(raysCPU.user+raysCPU.system)/1000}));
} finally {
  session.unload(session.ticket());
  city.dispose();
}
