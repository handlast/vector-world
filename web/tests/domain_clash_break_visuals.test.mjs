import assert from "node:assert/strict";
import {test} from "node:test";
import {registerHooks} from "node:module";
registerHooks({resolve(name,ctx,next){
  if(name==="three")return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  if(name.startsWith("three/addons/"))return {url:new URL("../vendor/three/examples/jsm/"+name.slice(13),import.meta.url).href,shortCircuit:true};
  return next(name,ctx);
}});
const {Scene,PerspectiveCamera,Vector3,DoubleSide}=await import("three");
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

const strike={seq:7,at:3.1,kind:"collapse",owner:"v",reason:"shell_broken",
  shell_id:closed.id,shell_center:closed.center,shell_radius:14.3,shell_opened_at:2,point:[0,1.5,-14.3]};
test("a real terminal shell strike between renders cracks from the final surface, not the actor",()=>{
  const {v,sync,step}=fixture();
  let prepared=null;
  v.breaks.prepare({compile(mesh){prepared=mesh;}},null,v.root.parent);
  assert.ok(prepared && !prepared.parent);
  sync([],[],1);sync([closed],[start]); // intentionally no draw between WebSocket packets
  sync([],[start,strike]);
  const tail=v.breaks.tails.get(closed.id);
  assert.deepEqual(tail.obj.position.toArray(),closed.center);
  const p=tail.panels, mat=p.material;
  assert.equal(p,prepared);assert.equal(v.breaks.firstPanels,null);
  assert.ok(mat.uniforms.origin.value.distanceTo(new Vector3(0,0,-1))<1e-6);
  assert.equal(p.scale.x,14.3); // authoritative compact radius, not the old 26m sphere
  assert.equal(p.geometry.attributes.position.count,3*320);
  assert.ok(mat.depthTest&&!mat.depthWrite&&mat.forceSinglePass);
  assert.equal(mat.side,DoubleSide);
  let disposed=false;
  p.geometry.addEventListener("dispose",()=>{disposed=true;});
  step(4);assert.ok(mat.uniforms.progress.value>.2);
  sync([],[strike]);assert.equal(v.breaks.tails.get(closed.id),tail);
  step(18);assert.ok(disposed&&!tail.obj.parent);
});
test("dropped live snapshot recovers only an authenticated fresh closed shell, never a replay or expiry",()=>{
  const {v,sync,step}=fixture();
  sync([],[strike]);assert.equal(v.breaks.tails.size,0);
  v.clear();sync([],[],1);
  sync([],[strike]);assert.ok(v.breaks.tails.get(closed.id).panels);
  step(21);sync([],[strike]);assert.equal(v.breaks.tails.size,0);
  for(const e of [{...strike,at:1},{...strike,reason:"expired"},{...strike,shell_center:null},
                  {...strike,shell_id:shrine.id},{...strike,shell_radius:-1}]){
    v.clear();sync([],[],1);sync([],[e]);assert.equal(v.breaks.tails.size,0);
  }
  v.clear();sync([closed],[start]);step();
  sync([], [{...strike,reason:"expired"}]);
  assert.ok(!v.breaks.tails.get(closed.id).panels);
});

test("fractional opening timestamps and elevated ground-level strikes preserve contact and reject stale casts",()=>{
  const {v,sync}=fixture();
  const opened_at=2.19250000000000012;
  const item={...closed,opened_at,center:[-7,4.899,-4]};
  const hit={...strike,shell_opened_at:opened_at,shell_center:[-7,4.8991,-4],shell_radius:26,
    point:[-7,.5567,-4+Math.sqrt(26**2-(4.8991-.5567)**2)]};
  sync([item],[start]);sync([],[hit]);
  const tail=v.breaks.tails.get(closed.id);
  assert.ok(Math.abs(tail.panels.material.uniforms.origin.value.y-(.5567-4.8991)/26)<1e-6);
  assert.equal(v.root.children.filter(c=>c.userData.kind===closed.id).length,1);
  v.clear();sync([item],[start]);sync([],[{...hit,shell_opened_at:2}]);
  assert.equal(v.breaks.tails.size,0);
});
