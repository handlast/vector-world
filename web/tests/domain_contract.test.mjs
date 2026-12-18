import assert from 'node:assert/strict';
import {test} from 'node:test';
import {registerHooks} from 'node:module';
registerHooks({resolve(name,ctx,next){
  if(name==='three')return {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true};
  if(name.startsWith("three/addons/"))return {url:new URL("../vendor/three/examples/jsm/"+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {Scene,PerspectiveCamera}=await import('three');
const {DomainClashVfx}=await import('../domain_clash_vfx.js');
const closed={id:'authentic_mutual_love',type:'closed_barrier',display_name:'真贋相愛',tint_rgb:[64,27,51],owner:'y',center:[4,1.5,0],radius:24,age:1,remaining:9,clashing:true,opened_at:1,side:'B',clash_percent:37};
const tailOf=(v,d)=>v.breaks.tails.get(d.owner+":"+d.id+":"+(d.opened_at??0));
const shrine={...closed,id:'malevolent_shrine',type:'open_barrier',owner:'s',center:[9,1.5,0],side:'A',clash_percent:63};
test('an actual closed barrier owns its shell; an open or unknown field never gets one',()=>{
  const v=new DomainClashVfx(new Scene()),camera=new PerspectiveCamera();
  for(const id of [closed.id,'unregistered_test_domain']){
    const d={...closed,id};
    v.sync([shrine,d],{authoritative:true,events:[]});v.update(.04,camera);
    const shell=[...v.domains.values()].find(o=>o.userData.kind===id);
    assert.ok(shell,'closed field missing');
    assert.deepEqual(shell.position.toArray(),d.center);
    assert.equal(shell.userData.body.scale.x,24);
    assert.ok(shell.userData.body.material.depthTest);
    assert.equal(v.clashWallGroup.visible,true);
    assert.equal(v.clashWallGroup.userData.wallMat.uniforms.uBalance.value,.37);
    v.sync([{...d,clashing:false},shrine]);assert.equal(v.clashWallGroup.visible,false);
    v.sync([shrine]);assert.equal(v.size,1);
    assert.ok(![...v.domains.values()][0].userData.outerShell);
    v.clear();
  }
  v.sync([{...closed,id:'mod',type:'ghost_domain'}]);assert.equal(v.size,0);
});
test('repeated packet reuses the same mesh, expiry does not shatter, confirmed fresh break uses the actual shell',()=>{
  const v=new DomainClashVfx(new Scene()),camera=new PerspectiveCamera();
  const sync=(items,events)=>v.sync(items,{authoritative:true,events,domainTime:3});
  const broken={kind:'collapse',seq:1,at:3,reason:'shell_broken',owner:closed.owner,
    shell_id:closed.id,shell_type:closed.type,shell_radius:9,shell_center:[3,1,2],shell_opened_at:1};
  sync([closed],[]);v.update(.1,camera);
  const obj=[...v.domains.values()][0];
  sync([{...closed,radius:12}],[]);v.update(.1,camera);
  assert.equal([...v.domains.values()][0],obj);assert.equal(obj.userData.body.scale.x,12);
  sync([],[broken]);assert.equal(v.size,0);
  const tail=tailOf(v,closed);
  assert.ok(tail.panels);assert.equal(tail.panels.scale.x,9);
  assert.deepEqual(tail.obj.position.toArray(),broken.shell_center);
  v.clear();sync([],[]);sync([],[{...broken,shell_type:'open_barrier'}]);assert.equal(v.breaks.tails.size,0);
  v.clear();sync([closed],[]);v.update(.1,camera);
  sync([],[{...broken,reason:'expired'}]);assert.ok(!tailOf(v,closed).panels);
  v.clear();
});
test('only assigned A/B pair draws the seam; two confirmed endings of the same family remain independent',()=>{
  const v=new DomainClashVfx(new Scene()), camera=new PerspectiveCamera();
  const other={...closed,owner:'other',side:'',center:[14,1.5,0]};
  const sync=(list,events=[])=>v.sync(list,{authoritative:true,events,domainTime:3});
  sync([other,shrine,closed]);v.update(.05,camera);
  assert.ok(v.clashWallGroup.visible);
  assert.equal(v.clashWallGroup.userData.a.userData.owner,closed.owner);
  assert.equal(v.clashWallGroup.userData.wallMat.uniforms.uBalance.value,.37);
  sync([{...other,side:'A'},shrine,closed]);assert.equal(v.clashWallGroup.visible,false);
  const events=[closed,other].map((d,i)=>({kind:'collapse',reason:'shell_broken',at:3,seq:i+1,
    owner:d.owner,shell_id:d.id,shell_type:d.type,shell_center:d.center,shell_radius:24,shell_opened_at:1}));
  sync([],events);
  assert.ok(tailOf(v,closed)?.panels && tailOf(v,other)?.panels);
  for(let i=0;i<24;i++)v.update(.05,camera);
  assert.equal(v.breaks.tails.size,0);
  sync([],events);assert.equal(v.breaks.tails.size,0);
});
