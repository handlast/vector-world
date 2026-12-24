// Run on Node 24 with the vendored Three. No network or browser.
import {registerHooks} from 'node:module';
import assert from 'node:assert/strict';
import test from 'node:test';
registerHooks({resolve(s,c,n){return s==='three'?{url:new URL('../web/vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true}:n(s,c)}});
const T=await import('three'),{openDisplaySession,tuple}=await import('./vw138143_city_adapter.mjs');
const {parseOff}=await import('../web/tw-buildings/city/flags.mjs');
const {createCity}=await import('../web/tw-buildings/city/render.mjs');
const {PROP_TEMPLATES}=await import('../web/tw-buildings/city/bake.mjs');
const ref=(seed=11,count=30)=>createCity({seed,count,on:parseOff(''),presetKey:'night'});
const close=s=>s.unload(s.ticket()), dupe=xs=>xs.length-new Set(xs).size;
const slice=(list,u)=>{for(const s of list){const m=s.members.find(r=>r.uid===u);if(m)return Array.from(s.indices.subarray(m.start,m.start+m.count));}return null;};
function normalRay(p){const [u,y]=p.poly.reduce((a,q)=>a.map((x,i)=>x+q[i]/p.poly.length),[0,0]);
  const [ox,oz]=p.origin,z=p.z[1]+.8,c=Math.cos(p.yaw),s=Math.sin(p.yaw);
  return [[ox+c*u+s*z,y,oz-s*u+c*z],[-s,0,-c],{far:4}];}
test('tuple boundaries; every real surface and every non-rendered volume is unique',()=>{
  assert.notEqual(tuple('a/b','c'),tuple('a','b/c'));assert.notEqual(tuple(1),tuple('1'));assert.throws(()=>tuple(NaN));
  assert.equal(Object.values(PROP_TEMPLATES).filter(p=>dupe(p.map(x=>x.id))).length,5);
  for(const [seed,expected] of [[11,39],[23,42],[47,41]]){
    const t=performance.now(),s=openDisplaySession({seed});try{
      const ms=performance.now()-t,{members,occluders,placements}=s.inventory();
      assert.equal(dupe(occluders.map(o=>o.source)),expected);
      assert.equal(dupe([...members,...occluders].map(o=>o.uid)),0);
      assert.equal(new Set(members.filter(m=>m.kind!=='static').map(m=>m.kind)).size,10);
      assert.ok(members.every(m=>m.authority==='DISPLAY_ONLY'&&m.presentedPixels==='UNKNOWN'));
      const streams=s.streams(),ids=streams.flatMap(b=>b.members.map(r=>r.uid));
      assert.equal(dupe(ids),0);assert.deepEqual(new Set(ids),new Set(members.filter(r=>r.cpuDrawEligible).map(r=>r.uid)));
      assert.ok(occluders.every(o=>!ids.includes(o.uid)));
      console.log(JSON.stringify({seed,buildMs:+ms.toFixed(1),members:members.length,occluders:occluders.length,placements,duplicateLegacyVolumeLabels:expected,triangles:streams.reduce((a,b)=>a+b.indices.length/3,0)}));
    }finally{close(s);}
  }
});
test('all 17 vehicles: distance agrees with separate Three transformed template raycast; street remains underneath',()=>{
  const s=openDisplaySession({seed:11}),c=ref(),m=c.group.getObjectByName('city-inst-vehicles'),g=m.geometry,a=g.attributes.iA,b=g.attributes.iB;
  const times=[];try{
    c.group.updateMatrixWorld(true);
    assert.equal(g.instanceCount,17);
    for(let j=0;j<g.instanceCount;j++){
      const O=[a.getX(j),10,a.getZ(j)],D=[0,-1,0],ray=new T.Raycaster(new T.Vector3(...O),new T.Vector3(...D));
      const mesh=new T.Mesh(g,new T.MeshBasicMaterial());try{
        mesh.position.set(a.getX(j),a.getY(j),a.getZ(j));mesh.rotation.y=a.getW(j);mesh.scale.set(b.getX(j),b.getY(j),b.getZ(j));mesh.updateMatrixWorld(true);
        const expected=ray.intersectObject(mesh,false)[0]; assert.ok(expected);
        const t=performance.now(),got=s.project(O,D);times.push(performance.now()-t);
        assert.equal(got.kind,'vehicles');assert.equal(got.instance,j);assert.ok(Math.abs(got.distance-expected.distance)<1e-5);
        assert.ok(c.pickMember(ray)?.startsWith('street/'));
      }finally{mesh.material.dispose();}
    }
    times.sort((a,b)=>a-b);console.log(JSON.stringify({vehicleRays:times.length,oldReturnedStreet:17,cpuProjectMedianMs:times[8],cpuProjectMaxMs:times.at(-1)}));
    assert.ok(s.setFlags(s.ticket(),{props:false}));const ground=s.project([a.getX(0),10,a.getZ(0)],[0,-1,0]);assert.ok(ground.label.startsWith('street/'));
    assert.ok(s.setFlags(s.ticket(),{street:false}));assert.equal(s.project([a.getX(0),10,a.getZ(0)],[0,-1,0]),null);
  }finally{close(s);c.dispose();}
});
test('held hits/callbacks are single-use; LOD, unload and revisit cannot reinsert removed triangles or erase the neighbor',()=>{
  const c=ref(),s=openDisplaySession(),other=openDisplaySession({count:1});try{
    const lot=c.buildings.find(b=>b.id==='nw_01'),part=lot.parts.find(p=>p.id.endsWith('/gf/front/col1')),nb=lot.parts.find(p=>p.id.endsWith('/gf/front/col2'));
    const ray=normalRay(part),nr=normalRay(nb),block=c.blockBatches.find(b=>b.id===lot.block),[x,y,z]=block.baked.center;
    const h=s.project(...ray),neighbor=s.project(...nr);assert.equal(h.label,part.id);assert.equal(neighbor.label,nb.id);assert.ok(Math.abs(h.distance-.8)<.0001);
    const before=s.streams(),old= slice(before,h.uid),keep=slice(before,neighbor.uid);assert.ok(old.length>0&&keep.length>0);
    const ticket=s.ticket();assert.equal(s.removeObservation({...h,presentedPixels:'VISIBLE'}),false);assert.equal(other.removeObservation(h),false);
    assert.equal(s.cameraAt({...ticket},x+20,y,z),false);
    assert.ok(s.removeObservation(h));assert.equal(s.removeObservation(h),false);assert.equal(s.unload(ticket),false);
    const assertWall=()=>{const next=s.project(...ray);assert.ok(next&&next.label!==h.label&&next.distance>.8);assert.match(next.label,/core|mass/i);
      assert.equal(s.project(...nr).uid,neighbor.uid);const stream=s.streams();assert.equal(slice(stream,h.uid),null);assert.deepEqual(slice(stream,neighbor.uid),keep);return next;};
    const core=assertWall();let tris=[];
    for(const dx of [50,85,76]){const t=s.ticket();assert.ok(s.cameraAt(t,x+dx,y,z));assert.equal(s.cameraAt(t,x+dx,y,z),false);
      assertWall();tris.push(s.streams().find(b=>b.batch===h.batch).indices.length/3);}
    assert.ok(tris[1]<tris[0]);assert.equal(tris[2],tris[0]);
    const last=s.project(...nr),gen=s.generation,oldTicket=s.ticket();assert.ok(close(s));assert.equal(s.revisit(oldTicket),false);
    assert.throws(()=>s.project(...ray),/unloaded/);const t=s.ticket();assert.ok(s.revisit(t));assert.ok(s.generation>gen);assert.equal(s.revisit(t),false);
    assert.equal(s.removeObservation(last),false);assertWall();assert.ok(s.inventory().members.some(m=>m.uid===h.uid&&!m.cpuDrawEligible));
    console.log(JSON.stringify({removed:h.label,depth:h.distance,nextSurface:core.label,nextDepth:core.distance,neighbor:neighbor.label,blockTriangles:tris,generation:s.generation,presentedPixels:'UNKNOWN',authority:'DISPLAY_ONLY'}));
  }finally{close(s);close(other);c.dispose();}
});
test('per-instance subpart deletion does not delete the shared mesh, and unsupported pixel reports cannot change flags',()=>{
  const c=ref(),s=openDisplaySession();try{
    const cars=c.street.instances.vehicles,ray=j=>[[cars[j].pos[0],10,cars[j].pos[2]],[0,-1,0]],h=s.project(...ray(0)),n=s.project(...ray(1));
    assert.notEqual(h.placement,n.placement);assert.equal(h.batch,n.batch);
    const t=s.ticket();assert.equal(s.setFlags(t,{presentedPixels:'VISIBLE'}),false);
    const orig=s.streams(),keep=slice(orig,n.uid);assert.ok(keep.length);assert.ok(s.removeObservation(h));
    const out=s.streams();assert.equal(slice(out,h.uid),null);assert.deepEqual(slice(out,n.uid),keep);
    assert.equal(s.project(...ray(1)).uid,n.uid);assert.notEqual(s.project(...ray(0))?.uid,h.uid);
    assert.ok(s.setFlags(s.ticket(),{props:false}));assert.ok(s.setFlags(s.ticket(),{props:true}));assert.equal(slice(s.streams(),h.uid),null);
    const leaf=c.street.instances.treeCanopies.find(p=>{const h=s.project([p.pos[0],p.pos[1]+p.radius*3,p.pos[2]],[0,-1,0]);return h?.kind==='treeCanopies';});
    assert.ok(leaf);console.log(JSON.stringify({vehiclePart:h.label,siblingVehiclePart:n.label,canopyCPUHit:true}));
  }finally{close(s);c.dispose();}
});
