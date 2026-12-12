import assert from 'node:assert/strict';
import {test} from 'node:test';
import {registerHooks} from 'node:module';
registerHooks({resolve(name,context,next){
  if(name==='three')return {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true};
  if(name.startsWith('three/addons/'))return {url:new URL('../vendor/three/examples/jsm/'+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,context);
}});
const {Scene,PerspectiveCamera,Vector3}=await import('three');
const {DomainClashVfx}=await import('../domain_clash_vfx.js');
const state={id:'unlimited_void',center:[4,2,-7],radius:26,age:1,remaining:5,owner:'g',opened_at:1};
const cast=(camera,actor)=>{
  const fx=new DomainClashVfx(new Scene());
  fx.sync([state],{actors:actor?[actor]:[]});
  fx.update(0,camera);
  const {lens,outerShell}=Array.from(fx.domains.values())[0].userData;
  return {fx,lens,outerShell};
};

test('same cast locks the lens on the caster heading, not each viewer or subsequent yaw',()=>{
  const a=new PerspectiveCamera(),b=new PerspectiveCamera();
  a.position.set(7,3,-4);b.position.set(-25,15,3);
  const actor={id:'g',yaw:Math.PI/3};
  const first=cast(a,actor),second=cast(b,actor);
  const home=first.lens.position.clone();
  assert.deepEqual(home,second.lens.position);
  first.fx.sync([state],{actors:[{...actor,yaw:0}]});first.fx.update(.1,b);
  assert.deepEqual(home,first.lens.position);
  assert.equal(first.outerShell.scale.x,state.radius);
  assert.equal(first.outerShell.geometry.parameters.radius,1);
  assert.equal(first.outerShell.material.uniforms.interior.value,0);
  const core=first.lens.getObjectByName('void-event-horizon');
  const corona=first.lens.getObjectByName('void-photon-corona');
  assert.ok(core.material.depthWrite&&corona.material.depthTest&&!corona.material.depthWrite);
  assert.equal(corona.material.uniforms.age.value,1.1);
  assert.ok(home.length()+corona.geometry.parameters.radius*first.lens.scale.x<state.radius);
  let freed=false;corona.geometry.addEventListener('dispose',()=>freed=true);
  first.fx.clear();second.fx.clear();assert.ok(freed);
});

test('first-person centre without caster data never spawns inside the black core or drags it on orbit',()=>{
  const c=new PerspectiveCamera();c.position.fromArray(state.center);c.lookAt(8,2,-7);
  const {fx,lens,outerShell}=cast(c);
  const home=lens.getWorldPosition(new Vector3());
  assert.ok(home.x-c.position.x>lens.scale.x);
  assert.equal(outerShell.material.uniforms.interior.value,1);
  c.position.set(-18,5,-7);c.lookAt(1,2,1);fx.update(.12,c);
  assert.deepEqual(lens.getWorldPosition(new Vector3()),home);
  fx.sync([{...state,radius:13}]);fx.update(.04,c);
  assert.ok(Math.abs(lens.position.length()*2-home.distanceTo(new Vector3(...state.center)))<1e-6);
  fx.clear();
});
