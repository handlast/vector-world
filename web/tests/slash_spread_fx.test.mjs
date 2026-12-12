import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {test} from 'node:test';
registerHooks({resolve(specifier,context,next){
  if(specifier==='three') return {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true};
  return next(specifier,context);
}});
const {Scene,Vector3}=await import('three');
const {slashSpreadSegments,SlashSpreadFx}=await import('../slash_spread_fx.js');

test('Dismantle net stays on confirmed impact plane and expands within the server bounds',()=>{
  const net={kind:'net_contact',seq:1,skill:'dismantle',point:[2,3,4],direction:[1,0,0],width:9,height:5.4,density:9};
  const segs=slashSpreadSegments(net);
  assert.equal(segs.length,14);
  assert.equal(slashSpreadSegments({...net,density:3}).length,6);
  assert.equal(slashSpreadSegments({...net,kind:'launched'}).length,0);
  for(const p of segs.flat()){
    assert.equal(p[0],2);
    assert.ok(Math.abs(p[1]-3)<=2.7+1e-6);
    assert.ok(Math.abs(p[2]-4)<=4.5+1e-6);
  }
});

test('Spiderweb only paints confirmed supported segments, dedups, expires and resets',()=>{
  const scene=new Scene(),fx=new SlashSpreadFx(scene);
  const spider={kind:'spiderweb',skill:'cleave',seq:1,point:[0,0,0],radius:4,segments:[[[0,0,0],[1,0,0]],[[2,0,0],[3,0,0]]]};
  assert.deepEqual(slashSpreadSegments(spider),spider.segments);
  assert.deepEqual(slashSpreadSegments({...spider,segments:null}),[]);
  fx.sync([spider,spider]);fx.advance(.016);
  assert.equal(fx.diagnostics.length,1);
  assert.equal(fx.diagnostics[0].segments,2);
  assert.equal(scene.children[0].geometry.drawRange.count,120);
  assert.equal(scene.children[0].material.uniforms.cutAge.value,0);
  fx.advance(.03);
  assert.equal(scene.children[0].material.uniforms.cutAge.value,.03);
  assert.ok(scene.children[0].geometry.getAttribute('cutTravel').count>0);
  for(let i=0;i<30;i++) fx.advance(.05);
  assert.equal(scene.children.length,0);
  fx.reset();fx.sync([spider]);
  assert.equal(scene.children.length,2);
});


test('each cast has a stable but different set of chipped corners',()=>{
  const e={kind:'net_contact',seq:15,skill:'dismantle',point:[0,0,0],direction:[1,0,0],width:9,height:5.4,density:9};
  const endpoints = x=>slashSpreadSegments(x).flat().map(p=>p.map(v=>Math.round(v*1e4)));
  assert.deepEqual(endpoints(e),endpoints({...e}));
  for(let seq=16;seq<22;seq++) assert.notDeepEqual(endpoints(e),endpoints({...e,seq}));
  const all=endpoints(e);
  assert.ok(all.every(p=>p[0]===0&&Math.abs(p[1])<=27000&&Math.abs(p[2])<=45000));
  for(const seq of [5,16,38,54]){
    const p=slashSpreadSegments({...e,seq}).flat();
    assert.ok(p.some(v=>Math.abs(v[1])<2.12&&Math.abs(v[2])<3.52));
  }
});


test('net paths carry several diagonal directions, not axis-aligned rails',()=>{
  const e={kind:'net_contact',seq:2,skill:'dismantle',point:[0,0,0],direction:[1,0,0],width:9,height:5.4,density:9};
  const lines=slashSpreadSegments(e);
  const angles=lines.map(([a,b])=>Math.atan2(b[1]-a[1],Math.abs(b[2]-a[2]))*180/Math.PI);
  assert.ok(angles.filter(a=>Math.abs(a)>12 && Math.abs(a)<78).length>=10);
  assert.ok(angles.some(a=>a < -25) && angles.some(a=>a > 25));
});

test('Dismantle uses one zero-thickness asymmetric blade strip per stroke, without a back shell or tubular cross section',()=>{
  const scene=new Scene(),fx=new SlashSpreadFx(scene);
  fx.sync([{kind:'net_contact',seq:2,skill:'dismantle',point:[0,0,0],direction:[1,0,0],width:9,height:5.4,density:9}]);
  fx.advance(.016);
  assert.equal(scene.children.length,1);
  const {geometry,material}=scene.children[0];
  const pos=geometry.getAttribute('position'), across=geometry.getAttribute('bladeAcross');
  assert.equal(pos.count,14*10*6);
  assert.equal(geometry.drawRange.count,pos.count);
  for(let base=0;base<pos.count;base+=60){
    const vertex=i=>new Vector3().fromBufferAttribute(pos,i);
    const start=vertex(base),axis=vertex(base+59).sub(start).normalize();
    const back=vertex(base+1);
    for(let i=base;i<base+60;i++){
      const vertexOnBlade=vertex(i), onEdge=across.getX(i)===0;
      assert.ok(Math.abs(vertexOnBlade.x-.028)<1e-6);
      assert.ok(vertexOnBlade.sub(onEdge?start:back).cross(axis).length()<1e-6);
    }
  }
  assert.equal(material.uniforms.groundCut.value,0);
  assert.equal(material.transparent,true);
  assert.equal(material.depthWrite,false);
});

test('confirmed ground web flashes, leaves an imprint, and bursts once at 300 ms',()=>{
  const scene=new Scene(),fx=new SlashSpreadFx(scene);
  const e={kind:'spiderweb',skill:'cleave',seq:1,point:[0,0,0],radius:12,segments:[[[0,0,0],[3,0,0]],[[0,0,0],[0,0,3]]]};
  fx.sync([e]);fx.advance(0);
  const burst=scene.getObjectByName('server-spiderweb-delayed-burst');
  assert.ok(burst);
  assert.equal(fx.diagnostics[0].phase,'slash');
  for(let i=0;i<5;i++)fx.advance(.05);
  fx.advance(.049);
  assert.equal(fx.diagnostics[0].phase,'imprint');
  assert.equal(burst.visible,false);
  fx.sync([{kind:'spiderweb_burst',skill:'cleave',seq:2,web_seq:1,affected_count:8}]);
  fx.advance(.001);
  assert.equal(fx.diagnostics[0].phase,'burst');
  assert.equal(fx.diagnostics[0].burstAt,.3);
  assert.equal(burst.visible,true);
  fx.sync([e]);
  assert.equal(scene.children.length,2);
  for(let i=0;i<9;i++)fx.advance(.05);
  assert.equal(burst.visible,false);
  fx.reset();assert.equal(scene.children.length,0);
});

test('elapsed time alone cannot ignite a ground web',()=>{
  const scene=new Scene(),fx=new SlashSpreadFx(scene);
  fx.sync([{kind:'spiderweb',skill:'cleave',seq:1,point:[0,0,0],segments:[[[0,0,0],[4,0,0]]]}]);
  for(let i=0;i<11;i++)fx.advance(.05);
  assert.equal(fx.diagnostics[0].phase,'imprint');
  assert.equal(scene.getObjectByName('server-spiderweb-delayed-burst').visible,false);
});

test('a confirmation with no changed terrain does not fake flying fracture chunks',()=>{
  const scene=new Scene(),fx=new SlashSpreadFx(scene);
  fx.sync([{kind:'spiderweb',skill:'cleave',seq:1,point:[0,0,0],segments:[[[0,0,0],[4,0,0]]]},
    {kind:'spiderweb_burst',skill:'cleave',seq:2,web_seq:1,affected_count:0}]);
  for(let i=0;i<10;i++)fx.advance(.05);
  assert.equal(fx.diagnostics[0].phase,'afterglow');
  assert.equal(scene.getObjectByName('server-spiderweb-delayed-burst').visible,false);
});
