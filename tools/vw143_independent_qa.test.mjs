// Independent CPU submission/geometry QA. No GPU, real viewport pixels or production city damage.
import assert from 'node:assert/strict';
import test from 'node:test';
import {createHash} from 'node:crypto';
import {registerHooks} from 'node:module';
import {readFileSync,writeFileSync,mkdtempSync,rmSync,cpSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {join} from 'node:path';
import {tmpdir} from 'node:os';

registerHooks({resolve(specifier, context, next) {
  return specifier === 'three' ? {
    url:new URL('../web/vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true,
  }:next(specifier,context);
}});
const T=await import('three');
const {createCity}=await import('../web/tw-buildings/city/render.mjs');
const {bakeSector}=await import('../web/tw-buildings/city/bake.mjs');
const {parseOff}=await import('../web/tw-buildings/city/flags.mjs');
const {readBatch,makeShapeEye}=await import('../web/arena/typed_shape_eye.js');
const digest = bufferView => createHash('sha256').update(Buffer.from(
  bufferView.buffer,bufferView.byteOffset,bufferView.byteLength)).digest('hex');
const on=parseOff('');

function normalRay(part) {
  const [u,y]=part.poly.reduce((xy,p)=>xy.map((v,i)=>v+p[i]/part.poly.length),[0,0]);
  const [ox,oz]=part.origin, c=Math.cos(part.yaw),s=Math.sin(part.yaw),z=part.z[1]+.8;
  return new T.Raycaster(new T.Vector3(ox+c*u+s*z,y,oz-s*u+c*z),new T.Vector3(-s,0,-c),0,4);
}
function hitFor(baked,ray) {
  const mat=new T.MeshBasicMaterial();
  try {
    const raw=ray.intersectObject(new T.Mesh(baked.geometry,mat),false)[0];
    return raw ? {id:baked.memberAt(raw),distance:raw.distance}:null;
  } finally {mat.dispose();}
}

test('real city faces: near/far retains actual macro surface; independently rebaked deletion still leaves solid core behind', () => {
  const city=createCity({seed:11,count:30,on,presetKey:'night'});
  try {
    city.group.updateMatrixWorld(true);
    const lot=city.buildings.find(b=>b.id==='nw_01') ?? city.buildings.find(b=>b.parts.some(p=>p.id==='nw_01/gf/front/col1'));
    const target=lot.parts.find(p=>p.id==='nw_01/gf/front/col1');
    const neighbor=lot.parts.find(p=>p.id==='nw_01/gf/front/col2');
    const ray=normalRay(target), adjacent=normalRay(neighbor);
    const block=city.blockBatches.find(b=>b.id===lot.block);
    const parts=city.buildings.filter(b=>b.block===lot.block).flatMap(b=>b.parts);
    const initial=hitFor(block.baked,ray);
    assert.equal(initial.id,target.id);
    assert.equal(city.pickMember(ray),target.id);
    assert.equal(city.pickMember(adjacent),neighbor.id);

    const cam=new T.PerspectiveCamera(46,16/9,.25,650);
    const [cx,cy,cz]=block.baked.center, lod=[];
    const near=block.baked.geometry.drawRange.count/3;
    const posDigest=digest(block.baked.geometry.attributes.position.array);
    const {uShadow,uAO,uLightField}=city.uniforms;
    const textures=[uShadow,uAO,uLightField].map(s=>s.value);
    const checksums=()=>[uShadow,uAO,uLightField].map(s=>digest(s.value.image.data));
    const before=checksums(), drawTris=[];
    for(const dist of [50,84,85,80,76]){
      cam.position.set(cx+dist,cy,cz);cam.lookAt(cx,cy,cz);cam.updateMatrixWorld();
      city.update(cam,0);lod.push(block.lodFar);drawTris.push(block.baked.geometry.drawRange.count/3);
      assert.equal(city.pickMember(ray),target.id);
      assert.equal(city.pickMember(adjacent),neighbor.id);
    }
    assert.deepEqual(lod,[false,false,true,true,false]);
    assert.ok(drawTris[2]<near);
    assert.equal(drawTris[4],near);
    assert.equal(digest(block.baked.geometry.attributes.position.array),posDigest);
    assert.deepEqual(checksums(),before);
    for(let i=0;i<3;i++) assert.equal([uShadow,uAO,uLightField][i].value,textures[i]);
    city.setPreset('day');
    assert.notEqual(uShadow.value,textures[0]);
    const day=checksums();
    assert.notEqual(day[0],before[0]);
    assert.deepEqual(day.slice(1),before.slice(1));
    city.setPreset('night');
    assert.deepEqual(checksums(),before);

    // Counterfactual, not runtime damage: independent source re-bake without the member.
    // Verify absent target *and* actual still-occluding core; an absent ID is not a traversable breach.
    const altered=bakeSector(parts.filter(p=>p.id!==target.id));
    const naiveReload=bakeSector(parts);
    try {
      assert.ok(!altered.ranges.some(r=>r.id===target.id));
      assert.equal(altered.geometry.drawRange.count/3,near-12);
      const backing=[];
      for(const detail of [true,false,true]) {
        altered.apply({macro:true,detail});naiveReload.apply({macro:true,detail});
        const hit=hitFor(altered,ray);
        assert.equal(hit.id,'nw_01/core/main');assert.ok(hit.distance>initial.distance+.4);
        backing.push(hit.distance);
        assert.equal(hitFor(altered,adjacent).id,neighbor.id);
        assert.equal(hitFor(naiveReload,ray).id,target.id);
      }
      console.log(JSON.stringify({target:target.id,neighbor:neighbor.id,firstHitMeters:initial.distance,
        afterFilteredRebakeMeters:backing[0],backing:'nw_01/core/main',drawTris,shadowPresetRebake:true,
        restorableShadowDigest:before[0],aoDigest:before[1],lightDigest:before[2],
        cityRuntime:'WAIT_INPUT',browserPixels:'UNKNOWN'}));
    } finally {altered.geometry.dispose();naiveReload.geometry.dispose();}
  } finally {city.dispose();}
});

test('actual shape-eye readBatch on Three buffers stays frame-local and capture never claims pixels',async()=>{
  const g=new T.BufferGeometry();
  const buf=(key,values,width)=>g.setAttribute(key,new T.Float32BufferAttribute(values,width));
  buf('position',[0,0,0,1,0,0,0,1,0,0,0,0,1,0,0,0,0,1],3);
  buf('instancePos',[4,2,8,4,2,8,4,2,8,4,2,8,4,2,8,4,2,8],3);
  buf('instanceColorScale',Array.from({length:6},()=>[0,0,0,.5]).flat(),4);
  g.setDrawRange(0,3);
  const mat=new T.ShaderMaterial({uniforms:{uMaxScale:{value:2}}});
  const m=new T.Mesh(g,mat),e={envLayer:{detached:{mesh:m}}};
  try {
    const tri=readBatch(m,'fracture',e,{});
    assert.equal(tri.matched,1);
    assert.deepEqual(tri.records[0],{type:'triangle',index:0,vertices:[[4,2,8],[5,2,8],[4,3,8]],
      owner:null,member:null,identity:'frame-local'});
    assert.equal(readBatch(m,'fracture',e,{member:'nw_01/gf/front/col1'}).matched,0);
    const eye=makeShapeEye(e), cam=new T.PerspectiveCamera(46,16/9,.25,650);
    let p=eye.capture({kind:'fracture'});eye.begin('qa',cam);m.onAfterRender(null,null,new T.Camera());eye.end();
    const absent=eye.read(await p);assert.equal(absent.batch,'not_observed');assert.equal(absent.pixels,'unknown');
    p=eye.capture({kind:'fracture'});eye.begin('qa',cam);m.onAfterRender(null,null,cam);eye.end();
    const submitted=eye.read(await p);
    assert.equal(submitted.batch,'submitted');assert.equal(submitted.pixels,'unknown');
    assert.equal(submitted.occlusion,'unknown');assert.equal(submitted.records[0].identity,'frame-local');
    g.setDrawRange(0,0);assert.equal(readBatch(m,'fracture',e,{}).matched,0);
  } finally {g.dispose();mat.dispose();}
});

test('Helium fixture gate rejects missing-hit, unknown-identity, no-eviction, and forged pixel claim variants',()=>{
  const root=fileURLToPath(new URL('..',import.meta.url));
  const d=mkdtempSync(join(tmpdir(),'vw143-negative-'));
  const files=[
    'web/arena/shibuya_ward_battle_lod.js','web/arena/typed_shape_eye.js',
    'web/tw-buildings/city/render.mjs','web/tw-buildings/city/bake.mjs',
    'web/tw-buildings/city/README.md','tools/vw143_city_lod_consistency_check.mjs',
  ];
  try {
    for (const f of files) cpSync(join(root,f),join(d,f));
    const jf='tools/vw143_city_lod_consistency_data.json',original=JSON.parse(readFileSync(join(root,jf),'utf8'));
    const run=(f)=>{writeFileSync(join(d,jf),JSON.stringify(f));return spawnSync(process.execPath,
      [join(d,'tools/vw143_city_lod_consistency_check.mjs')],{cwd:d,encoding:'utf8',env:{PATH:process.env.PATH}});};
    const out=run(original);assert.equal(out.status,0,out.stderr);
    assert.deepEqual(JSON.parse(out.stdout).counts,{PASS:12,WAIT_INPUT:1,UNKNOWN:1});
    for(const mutate of [
      f=>{f.positive_cases[1].events[0].member_id='blkB:lot02:wall_0';},
      f=>{f.positive_cases[2].events.shift();},
      f=>{f.positive_cases[2].events.splice(1,1);},
      f=>{f.positive_cases[0].events[2].source_member_id='blkA:lot01:mullion_0';},
    ]) {
      const clone=structuredClone(original);mutate(clone);
      const r=run(clone);assert.notEqual(r.status,0);
      assert.match(r.stderr,/unknown hit member|must actually hit|reload without prior eviction|debris source not destroyed/);
    }
    const forged=structuredClone(original);
    forged.negative_cases[2].evidence={same_frame_submitted:false,actual_visible_verified:true,claimed_status:'PIXEL_VISIBLE_PASS'};
    const caught=run(forged);assert.equal(caught.status,0,caught.stderr);
    assert.match(caught.stdout,/offline_fixture_has_no_verifiable_pixel_readback/);
  } finally {rmSync(d,{recursive:true,force:true});}
});
