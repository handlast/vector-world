import assert from 'node:assert/strict';
import {test} from 'node:test';
import {registerHooks} from 'node:module';
registerHooks({resolve(name,context,next){
  if(name==='three')return {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true};
  if(name.startsWith('three/addons/'))return {url:new URL('../vendor/three/examples/jsm/'+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,context);
}});
const {Scene,Matrix4,Vector3}=await import('three');
const {ShrineCutMarks}=await import('../shrine_cut_marks.js');
const shrine={id:'malevolent_shrine',owner:'s',center:[113,1.9,-50],opened_at:2,
  age:.55,radius:200,remaining:5,clashing:true};
const voidField={id:'unlimited_void',center:[100,1.9,-20],radius:26,clashing:true,remaining:5};

test('city storm: one depth-tested batch covers near streets, outer city and sky at once',()=>{
  const root=new Scene(), fx=new ShrineCutMarks(root);
  fx.sync([shrine,voidField]);
  const [v]=fx.storms.values(), m=new Matrix4(), p=new Vector3(), axis=new Vector3();
  assert.ok(v.isInstancedMesh&&v.material.depthTest&&!v.material.depthWrite);
  assert.equal(v.count,1280);
  assert.deepEqual(v.material.uniforms.voidCenter.value.toArray(),[-13,0,30]);
  assert.equal(v.material.uniforms.voidRadius.value,26);
  for(let tick=0;tick<64;tick++){
    fx.update(1/60);
    let near=0,high=0,far=0;
    const azimuth=new Set();
    for(let i=0;i<v.count;i++){
      v.getMatrixAt(i,m);p.setFromMatrixPosition(m);axis.setFromMatrixColumn(m,0);
      assert.ok(p.y>0&&p.length()<200&&axis.length()>0);
      const head=v.userData.heads.getX(i);
      if(head<.05||head>.99)continue;
      const h=v.geometry.attributes.bladeReverse.getX(i)?1-head:head;
      p.addScaledVector(axis,h-.5);
      if(p.length()>=200||p.y<0)continue;
      const r=Math.hypot(p.x,p.z);
      if(r<24&&p.y<9)near++;
      if(r>115)far++;
      if(p.y>105)high++;
      azimuth.add(Math.floor((Math.atan2(p.x,p.z)+Math.PI)*4/Math.PI)%8);
    }
    assert.ok(near>15&&far>2&&high>2,`near=${near} far=${far} high=${high}`);
    assert.equal(azimuth.size,8);
  }
  const frozen=Array.from(v.instanceMatrix.array), version=v.instanceMatrix.version;
  fx.update(0);
  assert.equal(v.instanceMatrix.version,version);
  assert.deepEqual(Array.from(v.instanceMatrix.array),frozen);
  fx.clear(); assert.equal(root.children.length,0);
});

test('shrinking a live storm releases the large bank and clears clash clipping',()=>{
  const root=new Scene(),fx=new ShrineCutMarks(root);
  fx.sync([shrine,voidField]);fx.update(.04);
  const [old]=fx.storms.values();
  let disposed=false;old.addEventListener('dispose',()=>{disposed=true;});
  fx.sync([{...shrine,radius:42,clashing:false}]);fx.update(.04);
  const [v]=fx.storms.values();
  assert.equal(v.count,160);assert.equal(v.material.uniforms.voidRadius.value,0);
  assert.ok(disposed&&!old.parent);assert.equal(root.children.length,1);
});

test('shatter bursts deduplicate, compact live instances and clear on reset',()=>{
  const root=new Scene(), fx=new ShrineCutMarks(root);
  const d={...shrine,environment_cut:{pulse:1,at:2.55,shatter_samples:[[2,3,4,0xff0000]]}};
  fx.sync([d],{authoritative:true});
  fx.sync([d],{authoritative:true});
  fx.update(.01);
  const pool=fx.microPool;
  assert.equal(pool.mesh.count,7);
  pool.life[0]=0;
  pool.emitBurst(0,2,3,0x0000ff,null,1);
  fx.update(.01);
  assert.equal(pool.mesh.count,7);
  assert.ok(pool.mesh.instanceColor.array[2]>0);
  fx.clear();
  assert.equal(root.children.length,0);
  assert.equal(pool.mesh.count,0);
  fx.sync([d],{authoritative:true});
  fx.update(.01);
  assert.equal(pool.mesh.count,7);
  for(let i=0;i<30;i++)fx.update(.08);
  assert.equal(pool.mesh.count,0);
  assert.equal(pool.mesh.parent,null);
});
