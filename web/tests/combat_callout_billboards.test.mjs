import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
registerHooks({resolve: (id, ctx, next) => id === "three"
  ? {shortCircuit:true, url:new URL("../vendor/three/build/three.module.min.js", import.meta.url).href}
  : next(id,ctx)});
const { PerspectiveCamera, Scene, Vector3 } = await import("three");
const { CalloutLifetimes, CombatCalloutBillboards, calloutLayout } = await import("../arena/combat_callout_billboards.js");
const event = (id, target_id="s", damage=34) =>
  ({id, target_id, damage, text:"TEST SKILL -34", pos:[0,12,-5], remaining:.9, duration:.95});

test("actor identity, not rounded world coordinate or string, distinguishes equal damage", () => {
  const t = new CalloutLifetimes();
  const events = [event(1,"g"),event(2,"s"),event(3,"summon"),event(4,"g",0)];
  t.sync(events,100);
  assert.deepEqual(t.candidates(101,"g").map(e=>e.item.id),[3,2]);
  assert.deepEqual(t.candidates(101,"",["s"]).map(e=>e.item.id),[2,3,1,4]);
  assert.equal(t.candidates(101,"",["s"])[0].label,"−34");
  t.sync(events,410);
  assert.equal(t.candidates(770,"").length,0);
  t.sync(events,790);
  assert.equal(t.candidates(810,"").length,0,"stale snapshot never starts another timer");
  t.sync([event(5),{...event(6),remaining:.04}],900);
  assert.deepEqual(t.candidates(910,"").map(e=>e.item.id),[5]);
  t.cut();t.sync([event(5)],940);
  assert.equal(t.candidates(950,"").length,0);
});

test("nudge nearby hits off the aiming reticle, never clamp an offscreen/behind impact", () => {
  for (const [width,height] of [[1280,720],[390,844]]) {
    const common = {x:0,y:0,depth:5,width,height,labelWidth:44,age:150,firstPerson:true,placed:[]};
    const at = calloutLayout(common);
    assert.equal(at.x,width/2);
    assert.ok(height/2-at.y >= 24 && height/2-at.y <= 41);
    const next = calloutLayout({...common,placed:[at]});
    if (next) assert.ok(Math.abs(next.y-at.y) >= 24);
    for (const change of [{x:1.1},{y:-1.1},{x:.99},{depth:-1}]) {
      assert.equal(calloutLayout({...common,...change}),null);
    }
  }
});

test("moves with rendered victim, bounds the pool, clears on direction or POV cuts", () => {
  const orig = globalThis.document;
  globalThis.document = {createElement(){return {getContext(){return {
    scale(){},measureText(){return {width:38}},clearRect(){},fillText(){},strokeText(){},
  }}}}};
  try {
    const camera = new PerspectiveCamera(59,16/9,.1,420);
    const callouts = new CombatCalloutBillboards(new Scene());
    const frame = (now, view="player:g", target = "g", hidden = false) => callouts.update({
      camera,width:1280,height:720,now,view,fpsActor:target,
      actorAt:id=>id==="s" && !hidden ? {position:actor,height:1.8} : null,
    });
    const actor = new Vector3(0,-1.8,-8);
    callouts.sync(Array.from({length:4},(_,i)=>event(i+1)),100);
    const visible = () => callouts.slot.map(s=>s.sprite).filter(s=>s.visible);
    frame(116);
    assert.ok(visible().length>=1 && visible().length<=2);
    const before = visible()[0].position.x;
    actor.x += 2;
    frame(150);
    assert.ok(visible()[0].position.x-before>1.99);
    assert.equal(visible()[0].material.depthTest,true);
    assert.equal(visible()[0].material.depthWrite,false);
    frame(160,"player:g","g",true);
    assert.equal(visible().length,0);
    camera.rotation.y = 1.05;
    frame(180);
    camera.rotation.y = 0;
    frame(210);
    assert.equal(visible().length,0);
    callouts.sync([event(5)],250);
    frame(260);
    assert.ok(visible().length>=1);
    frame(270,"cinematic","");
    assert.equal(visible().length,0);
    callouts.sync([event(5)],275);
    frame(280,"cinematic","");
    assert.equal(visible().length,0);
  } finally { globalThis.document = orig; }
});
