import test from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';
import { createHash } from 'node:crypto';
import { planDistrict } from '../tw-buildings/city/district.mjs';
import { generateBuilding } from '../tw-buildings/city/grammar.mjs';
import { terraceBays } from '../tw-buildings/city/art.mjs';
import { parseOff } from '../tw-buildings/city/flags.mjs';
import { buildingKey, urbanAlbedoFor, CITY_ROLE_SEM } from '../tw-buildings/city/palette.mjs';

registerHooks({resolve(s,c,next) {
  return s === 'three' ? {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true} : next(s,c);
}});
const { createCity } = await import('../tw-buildings/city/render.mjs');
const { REVISION } = await import('three');
const sha = data => createHash('sha256').update(data).digest('hex');
// JSON.stringify([plan, plan.lots.map(generate), street]) measured on c24d267.
const stock = {
  11:'2438d003b914afca4630fd6674dc17757d453d385ef053c6cf8052c850abd5b5',
  17:'3f79928591ba72fe33b6f1612ac9ac123a37a75e351f001e9c9575d0c7ed6dbc',
  23:'c79b719ac3f1a389e36546349a321d143cf0c27f5cf7310476889c4e00175908',
};

test('invalid requests fail before generation',()=>{
  for (const style of [null,'','new','__proto__',1,false,{},['terrace']])
    assert.throws(()=>planDistrict(11,30,style),RangeError);
  for(const [seed,n] of [[true,30],[NaN,10],[Infinity,1],['11',30],[11,0],[11,31],[11,2.5],[11,null]])
    assert.throws(()=>planDistrict(seed,n,'terrace'),RangeError);
  assert.throws(()=>generateBuilding({...planDistrict().lots[0],art:'other'},11),RangeError);
  assert.deepEqual(planDistrict(11,10,'terrace').lots,planDistrict(11,30,'terrace').lots.slice(0,10));
});

test('complete bay pitches fit the parcel including a one-bay crown',()=>{
  for(const width of [4,5.3,6.7,8,10.31,16.24,21.77,40]) {
    const r=terraceBays(width,3.2,true);
    assert.ok(r.count>=1 && r.end>=r.pier+.4-1e-9);
    assert.ok(Math.abs(r.step/.4-Math.round(r.step/.4))<1e-8);
    assert.ok(Math.abs(2*r.end+r.count*r.step-width)<1e-8);
  }
  for(const width of [true,NaN,Infinity,-1,3.9,41])
    assert.throws(()=>terraceBays(width,3.2,false),RangeError);
});

function sample(seed,art) {
  const c=createCity({seed,count:30,art,on:parseOff(''),presetKey:'day'});
  try {
    assert.equal(REVISION,'180');
    const {district,buildings,street}=c;
    const source=sha(JSON.stringify([district,buildings,street]));
    const parts=buildings.flatMap(b=>b.parts);
    const ids=new Set(parts.map(p=>p.id));
    assert.equal(ids.size,parts.length);
    const variants={};
    for (const [i,b] of buildings.entries()) {
      const lot=district.lots[i], s=b.spec;
      assert.equal(lot.id,b.id);
      assert.equal(s.archetype,lot.archetype);
      assert.equal(s.totalH,s.groundH+(s.floors-1)*s.floorH);
      assert.ok(b.parts.every(p=>p.id.startsWith(b.id+'/')));
      if (!art || art==='stock') continue;
      const has = suffix=>b.parts.some(p=>p.id.endsWith(suffix));
      variants[s.variant]=(variants[s.variant]??0)+1;
      const glass=b.parts.find(p=>p.id.endsWith('/main/f1/front/win0'));
      assert.equal(glass.role,'glass');
      assert.ok(Math.abs(s.d/2-glass.z[1]-s.recessD)<1e-8);
      assert.ok(has('/core/main') && !b.parts.some(p=>/\/(media|blade)\//.test(p.id)));
      const groups=new Map();
      for (const p of b.parts) {
        const m=p.id.match(/[/]f([0-9]+)[/]([a-z]+)[/]win([0-9]+)$/);
        if (m) {
          const key=s.archetype==='mansion' ? [m[1],m[2],Math.floor(+m[3]/2)].join('/') : m[1];
          if(groups.has(key)) assert.equal(p.emis>0,groups.get(key));
          groups.set(key,p.emis>0);
        }
        if(p.id.endsWith('/signFace') || p.id.endsWith('/signBox')){
          const lintel=b.parts.find(q=>q.id===p.id.replace(/sign(Face|Box)$/,'lintel'));
          assert.ok(p.poly[0][1]>=lintel.poly[0][1] && p.poly[2][1]<=lintel.poly[2][1]+1e-7);
        }
      }
      assert.ok(groups.size);
      assert.equal(s.hasBeacon,s.totalH>=45);
      if(s.setbackFloors) assert.ok(has('/core/setback') && has('/terrace/deck'));
      if(s.variant==='house') {
        assert.ok(s.floors===2 || s.floors===3);
        assert.ok(!has('/roof/penthouse') && has('/roof/gable'));
        assert.equal(b.instances.hvacUnits.length,0);
        const slope=b.parts.find(p=>p.id.endsWith('/roof/eastSlope'));
        assert.ok(slope.poly[0][1]>slope.poly[1][1]);
      }
      if(s.variant==='mansion') assert.ok(has('/front/balSlab0'));
      if(s.variant==='shopfront') assert.ok(has('/front/screen0') && has('/front/eave'));
      if(s.variant==='office') assert.ok(has('/main/front/rib1/1'));
      if(s.variant==='department') assert.ok(has('/main/front/shelf1') && has('/gf/front/signFace'));
      if(s.variant==='curtain_wall') assert.ok(has('/main/f1/front/fin1'));
    }
    const hash=createHash('sha256');
    let covered=0;
    for(const {id,baked} of c.blockBatches) {
      const group=buildings.filter(b=>b.block===id);
      const key=buildingKey(group.flatMap(b=>b.paletteColors));
      const src=group.flatMap(b=>b.parts);
      const g=baked.geometry, at=g.attributes;
      for(const data of [...Object.values(at).map(a=>a.array),g.index.array]) {
        assert.ok(data.every(Number.isFinite));
        hash.update(data);
      }
      hash.update(JSON.stringify(baked.ranges));
      assert.equal(baked.ranges.length,src.length);
      for(const [i,r] of baked.ranges.entries()){
        const p=src[i];
        assert.equal(p.id,r.id);
        const j=r.start+(r.tier==='detail'?baked.lists.macro.length:0);
        const k=g.index.getX(j);
        assert.equal(at.aSem.getX(k),CITY_ROLE_SEM[p.role]);
        const rgb=urbanAlbedoFor(p.role,p.color,key);
        for(let n=0;n<3;n++) assert.equal(at.aCol.array[k*3+n],Math.fround(rgb[n]));
        if (i%43===0) assert.equal(baked.memberAt({faceIndex:j/3}),p.id);
        covered++;
      }
      baked.apply({detail:false});
      assert.equal(g.drawRange.count,baked.lists.macro.length);
      assert.equal(baked.memberAt({faceIndex:0}),baked.ranges.find(r=>r.tier==='macro').id);
      baked.apply();
      assert.equal(g.drawRange.count,g.index.count);
    }
    assert.equal(covered,parts.length);
    const info=c.info(), t=info.tris;
    return {source,buffers:hash.digest('hex'),parts:parts.length,signs:parts.filter(p=>p.role==='sign').length,
      tris:t.buildings_macro+t.buildings_detail,bytes:info.bytes.buildings_vertex+info.bytes.buildings_index,
      variants,buildingIds:buildings.map(b=>b.id),street};
  } finally { c.dispose(); }
}
for(const seed of [11,17,23]) test('stock / terrace / independent stock + terrace replay '+seed,()=>{
  const a=sample(seed), b=sample(seed,'terrace');
  assert.equal(a.source,stock[seed]);
  assert.deepEqual(sample(seed,'stock'),a);
  assert.deepEqual(sample(seed,'terrace'),b);
  assert.deepEqual(b.buildingIds,a.buildingIds);
  assert.notEqual(a.buffers,b.buffers);
  assert.ok(b.signs>0 && b.signs<a.signs);
  assert.equal(Object.keys(b.variants).length,6);
  assert.equal(b.street.parts.length,137);
  assert.equal(b.street.instances.trees.length,16);
  const fixed=s=>s.parts.filter(p=>!p.id.startsWith('street/grate/'));
  assert.deepEqual(fixed(b.street),fixed(a.street));
  let moved=0;
  for(const [i,t] of b.street.instances.trees.entries()){
    const [x,,z]=t.pos, dx=x-a.street.instances.trees[i].pos[0];
    assert.deepEqual(b.street.parts.find(p=>p.id==='street/grate/'+i).origin,[x,z]);
    assert.ok(Math.abs(dx)<=2.600001);
    if(dx) moved++;
    for(let j=i*4;j<i*4+4;j++)
      assert.ok(Math.abs(b.street.instances.treeCanopies[j].pos[0]-a.street.instances.treeCanopies[j].pos[0]-dx)<1e-8);
  }
  assert.ok(moved>0);
  const summary=({street,buildingIds,...s})=>s;
  console.log('ART_RESULT',JSON.stringify({seed,moved,stock:summary(a),terrace:summary(b)}));
});
