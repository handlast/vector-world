// Read-only CPU QA against the actual published city geometry and picking implementation.
// Run on Node 24+: node --test tools/vw138_independent_qa.test.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import {createHash} from 'node:crypto';
import {registerHooks} from 'node:module';

registerHooks({resolve(specifier, context, next) {
  return specifier === 'three' ? {
    url: new URL('../web/vendor/three/build/three.module.min.js', import.meta.url).href, shortCircuit: true,
  } : next(specifier, context);
}});
const T = await import('three');
const {createCity} = await import('../web/tw-buildings/city/render.mjs');
const {bakeSector, PROP_TEMPLATES} = await import('../web/tw-buildings/city/bake.mjs');
const {parseOff} = await import('../web/tw-buildings/city/flags.mjs');
const {CityMemberIdentityOracle, makeMemberUid} = await import('./vw138_city_identity_qa.mjs');

const on = parseOff('');
const v3 = (attr, i) => [attr.getX(i), attr.getY(i), attr.getZ(i)];
const nearEq = (p, q) => p.every((x, j) => Math.abs(x - q[j]) <= 0.00002);
const digest = values => createHash('sha256').update(JSON.stringify(values)).digest('hex');
const sourceVertices = part => {
  const c = Math.cos(part.yaw), s = Math.sin(part.yaw);
  return part.z.flatMap(z => part.poly.map(([x,y]) => [
    part.origin[0] + x*c + z*s, y, part.origin[1] - x*s + z*c,
  ]));
};

// Independent geometric source matching and exact triangle ownership checks.
// Tier-local offsets are not global identities; check actual compact draws at each tier flag.
function auditCompact(baked, parts, show) {
  const g = baked.geometry, p = g.attributes.position, n = g.attributes.normal;
  const idx = g.index.array;
  const expectedParts = ['macro','detail'].filter(tier => show[tier]).flatMap(tier =>
    parts.filter(m => (m.lod === 'detail' ? 'detail' : 'macro') === tier));
  const sourceById = new Map(parts.map(m => [m.id, m]));
  assert.equal(sourceById.size, parts.length, 'duplicate source member ID');
  const rangesById = new Map(baked.ranges.map(r => [r.id, r]));
  assert.equal(rangesById.size, parts.length, 'duplicate, missing, or extra render member ID');
  assert.deepEqual(baked.ranges.map(r => r.id), parts.map(m => m.id), 'source ownership order');
  const localOffset = {macro:0,detail:0};
  for (const r of baked.ranges) {
    assert.equal(r.tier, sourceById.get(r.id).lod === 'detail' ? 'detail' : 'macro');
    assert.equal(r.start,localOffset[r.tier], 'range gap/overlap');
    assert.ok(Number.isSafeInteger(r.end) && r.end > r.start && r.end % 3 === 0, 'invalid range end');
    localOffset[r.tier] = r.end;
  }
  assert.equal(localOffset.macro,baked.lists.macro.length);
  assert.equal(localOffset.detail,baked.lists.detail.length);
  assert.equal(g.drawRange.start,0);
  assert.equal(g.drawRange.count,Number(show.macro)*localOffset.macro + Number(show.detail)*localOffset.detail);
  let cursor = 0, matched = 0;
  const measured = new Map();
  const edges = [];
  for (const q of expectedParts) {
    const r = rangesById.get(q.id), end = cursor+r.end-r.start, world = sourceVertices(q);
    const coords = [];
    for (let i=cursor; i<end; i+=3) {
      const tri = Array.from(idx.subarray(i,i+3));
      assert.ok(tri.every(x => x < p.count && x < n.count), 'out-of-range vertex index');
      const P = tri.map(x => v3(p,x));
      const normal = new T.Vector3().crossVectors(
        new T.Vector3(...P[1]).sub(new T.Vector3(...P[0])),
        new T.Vector3(...P[2]).sub(new T.Vector3(...P[0])));
      assert.ok(normal.length() > 1e-8, 'degenerate or non-finite triangle');
      normal.normalize();
      for (let j=0;j<3;j++) {
        assert.ok(world.some(w => nearEq(w,P[j])), 'triangle does not belong to source member');
        assert.ok(nearEq(normal.toArray(),v3(n,tri[j])), 'wrong vertex normal');
      }
      coords.push(...P); matched++;
    }
    edges.push([cursor/3,q.id],[(end-3)/3,q.id]);
    measured.set(q.id,digest(coords));
    cursor = end;
  }
  assert.equal(cursor, g.drawRange.count);
  for (const [faceIndex,id] of edges) assert.equal(baked.memberAt({faceIndex}),id);
  assert.equal(baked.memberAt({faceIndex:cursor/3}),null);
  return {triangles:matched, digests:measured};
}

test('actual 90 building sources: per-member triangle ownership, normal & range, LOD content and position identity', () => {
  for (const seed of [11,23,47]) {
    const c=createCity({seed,count:30,on}); const occluderIds=c.buildings.flatMap(b=>b.occluders.map(o=>o.id));
    try {
      const staticIds=c.buildings.flatMap(b=>b.parts.map(p=>p.id));
      assert.equal(new Set(staticIds).size,staticIds.length);
      const duplicateOccluders=occluderIds.length-new Set(occluderIds).size;
      assert.equal(duplicateOccluders,{11:39,23:42,47:41}[seed]);
      let nearTris=0, farTris=0;
      const cam=new T.PerspectiveCamera(46,16/9,0.25,650);
      for (const bb of c.blockBatches) {
        const parts=c.buildings.filter(b=>b.block===bb.id).flatMap(b=>b.parts);
        const position=bb.baked.geometry.attributes.position, pv=position.version;
        const [cx,cy,cz]=bb.baked.center, states=[];
        const sample=(dist) => {
          cam.position.set(cx+dist,cy,cz);cam.lookAt(cx,cy,cz);cam.updateMatrixWorld(true);c.update(cam,0);
          states.push(bb.lodFar);
        };
        sample(50);
        const a=auditCompact(bb.baked,parts,{macro:true,detail:true});
        sample(84);sample(85);sample(80);
        const b=auditCompact(bb.baked,parts,{macro:true,detail:false});
        for(const [id,hash] of b.digests) assert.equal(a.digests.get(id),hash);
        sample(76);
        const d=auditCompact(bb.baked,parts,{macro:true,detail:true});
        assert.deepEqual(d.digests,a.digests);
        assert.deepEqual(states,[false,false,true,true,false]);
        assert.equal(bb.baked.geometry.attributes.position,position);
        assert.equal(position.version,pv);
        nearTris+=a.triangles;farTris+=b.triangles;
      }
      const street=c.group.children.find(m=>m.name==='city-streetscape');
      const streetCheck=bakeSector(c.street.parts);
      try {
        assert.deepEqual(street.geometry.index.array,streetCheck.geometry.index.array);
        assert.deepEqual(street.geometry.attributes.position.array,streetCheck.geometry.attributes.position.array);
        auditCompact(streetCheck,c.street.parts,{macro:true,detail:true});
      } finally {streetCheck.geometry.dispose();}
      console.log(JSON.stringify({seed,staticMembers:staticIds.length,nearTris,farTris,duplicateOccluders}));
    } finally {c.dispose();}
  }
});

test('a near-instance vehicle surface reconstructed from actual submitted instance attributes is ignored by pickMember', () => {
  const c=createCity({seed:11,count:30,on}); const scene=c.group.children;
  const geometry=scene.find(m=>m.name==='city-inst-vehicles').geometry;
  const p=geometry.attributes.position, a=geometry.attributes.iA, b=geometry.attributes.iB;
  const g=new T.BufferGeometry(), mat=new T.MeshBasicMaterial(), proxy=new T.Mesh(g,mat);
  try {
    const instances=scene.filter(m=>m.name.startsWith('city-inst-')||m.name==='city-tree-canopies');
    assert.equal(instances.length,10);
    assert.equal(Object.values(PROP_TEMPLATES).filter(parts=>new Set(parts.map(p=>p.id)).size!==parts.length).length,5);
    c.group.updateMatrixWorld(true);
    assert.equal(geometry.instanceCount,17);
    const hits=[];
    for(let j=0;j<geometry.instanceCount;j++){
      const surface=new Float32Array(p.count*3), yaw=a.getW(j), cs=Math.cos(yaw), sn=Math.sin(yaw);
      const X=a.getX(j),Y=a.getY(j),Z=a.getZ(j);
      assert.deepEqual([X,Y,Z],c.street.instances.vehicles[j].pos.map(Math.fround));
      for(let i=0;i<p.count;i++){
        const x=p.getX(i)*b.getX(j),z=p.getZ(i)*b.getZ(j);
        surface.set([X+x*cs+z*sn,Y+p.getY(i)*b.getY(j),Z-x*sn+z*cs],i*3);
      }
      g.setAttribute('position',new T.BufferAttribute(surface,3));g.setIndex(geometry.index);
      g.boundingSphere=null;g.boundingBox=null;
      const ray=new T.Raycaster(new T.Vector3(X,10,Z),new T.Vector3(0,-1,0));
      const car=ray.intersectObject(proxy,false)[0];
      assert.ok(car?.point.y>0.5);
      const ground=ray.intersectObject(scene.find(m=>m.name==='city-streetscape'),false)[0];
      assert.ok(ground?.distance>car.distance);
      hits.push(c.pickMember(ray));
    }
    assert.ok(hits.every(x=>x?.startsWith('street/')));
    c.setFlags({...on,street:false});
    const n=new T.Raycaster(new T.Vector3(a.getX(0),10,a.getZ(0)),new T.Vector3(0,-1,0));
    assert.equal(c.pickMember(n),null); // UNKNOWN, not proof of empty world
    console.log(JSON.stringify({actualVehicleSurfaces:geometry.instanceCount,streetPicks:hits.length,firstTap:hits[0]}));
  } finally {mat.dispose();g.dispose();c.dispose();}
});

test('independent compact audit detects submitted index, range and normal mutants', () => {
  const c=createCity({seed:11,count:1,on});
  const b=c.blockBatches[0].baked, parts=c.buildings[0].parts;
  const show={macro:true,detail:true};
  try {
    const a=b.geometry.attributes.normal, index=b.geometry.index.array, r=b.ranges[0];
    const save=index[0], count=b.geometry.drawRange.count;
    index[0]=b.geometry.attributes.position.count; assert.throws(()=>auditCompact(b,parts,show),/out-of-range vertex/); index[0]=save;
    b.geometry.setDrawRange(0,count-3); assert.throws(()=>auditCompact(b,parts,show)); b.geometry.setDrawRange(0,count);
    r.start+=3; assert.throws(()=>auditCompact(b,parts,show),/range gap/);r.start-=3;
    const old=a.getY(save);a.setY(save,Number.NaN);assert.throws(()=>auditCompact(b,parts,show),/wrong vertex normal/);a.setY(save,old);
    assert.ok(auditCompact(b,parts,show).triangles>0);
  } finally {c.dispose();}
});

test('original identity prototype: normal old generation differs, but delimiter, mutable, and retired registration controls fail', () => {
  const key={districtId:'qa',seed:11,generation:1,layer:'render',ownerId:'NW',localId:'nw_01/core/main'};
  const a=makeMemberUid({...key,ownerId:'a:b',localId:'c'});
  const b=makeMemberUid({...key,ownerId:'a',localId:'b:c'});
  assert.equal(a,b,'demonstrate ambiguous delimiter-joined identities');
  const g1=new CityMemberIdentityOracle(key);
  const r=g1.register(key);
  const g2=new CityMemberIdentityOracle({...key,generation:2});
  const fresh=g2.register(key);
  assert.equal(g2.lookupByUid(r.member_uid).error,'STALE_GENERATION');
  assert.equal(g2.lookupByUid(fresh.member_uid).ok,true);
  const e=g1.lookupByUid(r.member_uid).record;
  e.authority_tier='WORLD_AUTHORITATIVE';
  e.geometry_sha256='not-a-digest';
  assert.equal(g1.lookupByUid(r.member_uid).record.authority_tier,'WORLD_AUTHORITATIVE');
  assert.equal(g1.lookupByUid(r.member_uid).record.geometry_sha256,'not-a-digest');
  g1.tombstoneAll();
  const resurrected=g1.register(key); // registration accepts inconsistent record in retired generation
  assert.equal(resurrected.member_uid,r.member_uid);
  assert.equal(g1.lookupByUid(r.member_uid).error,'DELETED_GENERATION');
  assert.equal(g1.records.size,1);
  const callerDeclared=new CityMemberIdentityOracle(key).register({...key,authorityTier:'WORLD_AUTHORITATIVE'});
  assert.equal(callerDeclared.authority_tier,'WORLD_AUTHORITATIVE');
});
