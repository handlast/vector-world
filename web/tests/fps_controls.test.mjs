import test from 'node:test';
import assert from 'node:assert/strict';
import { FpsControls,lookAfterDelta,bindFpsPointers } from '../fps_controls.js';

test('W+D not faster than forward; touch and keys share a bounded direction',()=>{
 const ctl=new FpsControls(), keys=new Set(['w','d']);const d=ctl.axes(keys);
 assert.ok(Math.abs(1-Math.hypot(d.forward,d.strafe))<1e-9);
 ctl.start(1,'walk',0,0);ctl.motion(1,-60,0);assert.deepEqual(ctl.axes(keys),{forward:1,strafe:0});
 ctl.clear();assert.deepEqual(ctl.axes(new Set()),{forward:0,strafe:0});
});
test('multi-touch tracking: move and aim independently, no attack after out-and-back drag',()=>{
 const c=new FpsControls();c.start(1,'walk',20,80);c.start(2,'look',180,50);
 assert.equal(c.start(3,'look',200,60),false);c.motion(1,20,20);assert.equal(c.forward,1);
 assert.deepEqual(c.motion(2,195,60),[15,10]);c.motion(2,180,50);assert.equal(c.end(2),null);
 assert.equal(c.forward,1);c.end(1);assert.equal(c.forward,0);
 const [yaw,pitch]=lookAfterDelta(0,0,10,-999);assert.ok(Math.abs(yaw+.024)<1e-9);assert.equal(pitch,1.25);
});
class Hub {
 constructor(){this.events={};}
 addEventListener(n,f){(this.events[n]??=[]).push(f);}
 emit(n,e={}){for(const f of this.events[n]??[])f({preventDefault(){},...e});}
}
test('first canvas tap punches and captures, locked click fires once, unlock/blur cancels held movement',()=>{
 const win=new Hub(), doc=new Hub(), canvas=new Hub();doc.defaultView=win;canvas.ownerDocument=doc;
 canvas.setPointerCapture=()=>{};canvas.requestPointerLock=()=>{doc.pointerLockElement=canvas;doc.emit('pointerlockchange');};
 let taps=0, releases=0, right=0, gate=true;const ctl=new FpsControls();
 bindFpsPointers(canvas,ctl,{enabled:()=>gate,look(){},attack(){taps++;},secondary(){right++;},releaseKeys(){releases++;}});
 const click=(button,x=0,dx=0)=>{const a={pointerId:7,pointerType:'mouse',button,clientX:x,clientY:0};canvas.emit('pointerdown',a);canvas.emit('pointermove',{...a,clientX:x+dx});canvas.emit('pointerup',{...a,clientX:x+dx});};
 click(0);assert.equal(taps,1);click(0);assert.equal(taps,2);click(2);assert.equal(right,1);
 doc.pointerLockElement=null;doc.emit('pointerlockchange');click(2,0,60);assert.equal(right,1);
 click(2);assert.equal(right,2);win.emit('blur');assert.equal(releases,2);
 gate=false;click(0);assert.equal(taps,2);
});

test('FPS aim sends angles only, with signed Y pitch and matching visual limits',async()=>{
 const {fpsSight}=await import('../fps_controls.js');
 assert.deepEqual(fpsSight(-Math.PI/2,.4),{view:"first_person",yaw:-Math.PI/2,pitch:.4});
 assert.equal(fpsSight(0,2).pitch,1.25);assert.equal(fpsSight(0,-2).pitch,-1.25);
});

test("movement cadence stays consistent across frame rates and drops stale steps",()=>{
  for(const hz of [30,60,90,120,144]){
    const ctl=new FpsControls();
    let steps=0;
    for(let i=0;i<hz*9;i++) if(ctl.stepDue(i*1000/hz)) steps++;
    assert.equal(steps,200);
    assert.ok(ctl.stepDue(30000));
    assert.ok(!ctl.stepDue(30001));
  }
});

test("touch look retains slow initial drag and last displacement without firing",()=>{
  const win=new Hub(), doc=new Hub(), canvas=new Hub();
  doc.defaultView=win;canvas.ownerDocument=doc;
  canvas.setPointerCapture=()=>{};
  canvas.getBoundingClientRect=()=>({left:0,width:300});
  const deltas=[];
  bindFpsPointers(canvas,new FpsControls(),{
    enabled:()=>true, look:(x,y)=>deltas.push([x,y]),attack:()=>assert.fail(),releaseKeys(){}
  });
  const point=x=>({pointerId:5,pointerType:"touch",clientX:x,clientY:50});
  canvas.emit("pointerdown",point(200));
  for(let x=201;x<=207;x++) canvas.emit("pointermove",point(x));
  canvas.emit("pointerup",point(210));
  assert.deepEqual(deltas,[[7,0],[3,0]]);
});

test("explicit play capture is gated; denied pointer lock still allows left drag without a punch",()=>{
  const win=new Hub(), doc=new Hub(), canvas=new Hub();
  doc.defaultView=win; canvas.ownerDocument=doc;
  canvas.focus=()=>{}; canvas.setPointerCapture=()=>{};
  let active=false, requests=0, attacks=0;
  const deltas=[];
  canvas.requestPointerLock=()=>{requests++; throw new Error("unsupported");};
  const pointers=bindFpsPointers(canvas,new FpsControls(),{
    enabled:()=>active,look:(x,y)=>deltas.push([x,y]),attack:()=>attacks++,releaseKeys(){}
  });
  pointers.capture(); assert.equal(requests,0);
  active=true;
  pointers.capture(); assert.equal(requests,1);
  const point=x=>({pointerId:1,pointerType:"mouse",button:0,clientX:x,clientY:40});
  canvas.emit("pointerdown",point(50));
  canvas.emit("pointermove",point(75));
  canvas.emit("pointerup",point(80));
  assert.deepEqual(deltas,[[25,0],[5,0]]);
  assert.equal(attacks,0);
  canvas.emit("pointerdown",point(50));
  canvas.emit("pointerup",point(50));
  assert.equal(attacks,1);
});

test("keyboard steering before pointer capture is scoped and does not double count drags",()=>{
  const win=new Hub(), doc=new Hub(), canvas=new Hub();
  doc.defaultView=win; canvas.ownerDocument=doc;
  let hold=false;
  const deltas=[];
  bindFpsPointers(canvas,new FpsControls(),{
    enabled:()=>true, hoverAim:()=>hold,look:(x,y)=>deltas.push([x,y]),releaseKeys(){}
  });
  const move=(buttons,target=canvas)=>win.emit("mousemove",{target,buttons,movementX:32,movementY:5});
  move(0); hold=true;move(0);move(1);move(2);move(0,doc); hold=false; move(0,doc);
  assert.deepEqual(deltas,[[32,5],[32,5]]);
  doc.pointerLockElement=canvas;
  move(0);
  assert.equal(deltas.length,3);
});

test('page departure releases its own pointer lock but never a different canvas', () => {
 const win=new Hub(), doc=new Hub(), canvas=new Hub(), ctl=new FpsControls();
 doc.defaultView=win; canvas.ownerDocument=doc;
 let exits=0, clears=0;
 doc.exitPointerLock=()=>{exits++; doc.pointerLockElement=null;};
 bindFpsPointers(canvas,ctl,{enabled:()=>true,look(){},attack(){},releaseKeys(){clears++;}});
 doc.pointerLockElement=canvas; win.emit('pagehide');
 assert.equal(exits,1); assert.equal(clears,1);
 doc.pointerLockElement={}; doc.hidden=true; doc.emit('visibilitychange');
 assert.equal(exits,1); assert.equal(clears,2);
});
