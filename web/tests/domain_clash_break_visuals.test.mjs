import assert from "node:assert/strict";
import {test} from "node:test";
import {registerHooks} from "node:module";
registerHooks({resolve(name,ctx,next){
  if(name==="three")return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  if(name.startsWith("three/addons/"))return {url:new URL("../vendor/three/examples/jsm/"+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {Scene,PerspectiveCamera,Vector3}=await import("three");
const {DomainClashVfx}=await import("../domain_clash_vfx.js");
const shrine={id:"malevolent_shrine",owner:"s",center:[18,1.5,0],radius:200,opened_at:2,
  remaining:10,age:1,clashing:true,maintain_hp:120,max_maintain_hp:400,barrier_hp:0,max_barrier_hp:1};
const closed={id:"unlimited_void",owner:"v",center:[0,1.5,0],radius:26,opened_at:2,
  remaining:9,age:1,clashing:true,barrier_hp:80,max_barrier_hp:400,clash_percent:35};
const start={seq:1,at:2,kind:"clash_start",owner:"s",target:"v",point:[9,1.5,0]};
const end={seq:2,at:3.1,kind:"collapse",owner:"s",reason:"caster_broken",point:[18,1.5,0]};
function fixture(){
  const v=new DomainClashVfx(new Scene()),c=new PerspectiveCamera();
  const sync=(items,events,time=3.1)=>v.sync(items,{authoritative:true,events,domainTime:time,actors:[{id:"s",yaw:Math.PI/2}]});
  const step=(n=1)=>{for(let i=0;i<n;i++)v.update(.05,c,null,null,null,()=>({x:1,z:-6,y:4}));};
  c.position.set(0,1.8,0);
  return {v,c,sync,step};
}
test("late join: present seam, no historical flashes; front-facing for both FPS axes and director side",()=>{
  const {v,c,sync,step}=fixture();
  assert.equal(sync([shrine,closed],[start]),false);
  assert.deepEqual(v.liveEvents,[]);
  for(const eye of [[0,1.8,0],[18,1.8,0],[9,6,26]]){
    c.position.fromArray(eye); step();
    const wall=v.clashWallGroup;
    assert.ok(wall.visible);assert.deepEqual(wall.position.toArray(),start.point);
    const sight=c.position.clone().sub(wall.position);sight.y=0;
    assert.ok(wall.getWorldDirection(new Vector3()).dot(sight.normalize())>.999);
    assert.equal(wall.userData.wallMat.uniforms.uBalance.value,.35);
  }
  const [s,b]=v.domains.values();
  assert.equal(s.userData.body.userData.fracture.value,.7);
  assert.equal(b.userData.body.material.uniforms.pressure.value,.8);
  assert.equal(b.userData.outerShell.material.uniforms.pressure.value,.8);
  assert.equal(s.userData.outerShell,undefined);
  sync([shrine,{...closed,clashing:false}],[start]);step();
  assert.equal(v.clashWallGroup.visible,false);
});
test("a fresh caster break sheds bounded, moving chips at the last visible model footing exactly once",()=>{
  const {v,sync,step}=fixture();
  sync([],[],1);sync([shrine,closed],[start]);step();
  const [s]=v.domains.values(),anchor=s.userData.body.getWorldPosition(new Vector3());
  const survivor=[{...closed,clashing:false}];
  sync(survivor,[start,end]);
  const tail=v.breaks.tails.get(shrine.id);
  assert.equal(v.size,1);assert.equal(v.wasClashing,false);
  assert.ok(tail.broken&&tail.chips.isInstancedMesh&&tail.chips.count<=96);
  assert.deepEqual(tail.chips.getWorldPosition(new Vector3()),anchor);
  const first=tail.chips.instanceMatrix.array.slice();step(4);
  assert.notDeepEqual(tail.chips.instanceMatrix.array,first);
  assert.ok(tail.obj.userData.body.userData.condense.value<1);
  sync(survivor,[start,end]); assert.equal(v.breaks.tails.get(shrine.id),tail);
  let disposed=false; tail.chips.addEventListener("dispose",()=>{disposed=true;});
  step(22);sync(survivor,[start,end]);
  assert.equal(v.breaks.tails.size,0);assert.ok(disposed&&!tail.obj.parent);
});
test("mutual loss honours each original cause: shrine fades quietly while broken shell sheds glass",()=>{
  const {v,sync,step}=fixture();
  sync([shrine,closed],[start]);step();
  sync([],[start,{...end,reason:"mutual",cause:"expired"},{...end,seq:3,owner:"v",reason:"mutual",cause:"shell_broken"}]);
  step(3);
  const s=v.breaks.tails.get(shrine.id), b=v.breaks.tails.get(closed.id);
  assert.ok(!s.broken&&!s.chips&&s.obj.userData.body.userData.condense.value<1);
  assert.ok(b.broken&&b.chips.count===72);
  assert.equal(v.wasClashing,false); assert.equal(v.size,0);
  v.clear();assert.equal(v.breaks.tails.size,0);assert.ok(!b.obj.parent&&!s.obj.parent);
});
test("no shatter from stale or unrelated collapse, snapshot removal, or restaging; no stale seam point",()=>{
  const {v,sync,step}=fixture();
  for(const event of [null,{...end,owner:"other"},{...end,at:.9}]){
    v.clear();sync([shrine,closed],[{...start,at:1,point:[1,2,3]}]);step();
    assert.deepEqual(v.clashWallGroup.position.toArray(),start.point);
    sync([],event?[event]:[]); assert.equal(v.breaks.tails.size,0);
  }
  v.clear();sync([shrine],[start]);step();
  sync([{...shrine,opened_at:3.1,age:0}],[end]);assert.equal(v.breaks.tails.size,0);
});
