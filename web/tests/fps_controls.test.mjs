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
test('acquisition click never punches, locked click fires once, unlock/blur cancels held movement',()=>{
 const win=new Hub(), doc=new Hub(), canvas=new Hub();doc.defaultView=win;canvas.ownerDocument=doc;
 canvas.setPointerCapture=()=>{};canvas.requestPointerLock=()=>{doc.pointerLockElement=canvas;doc.emit('pointerlockchange');};
 let taps=0, releases=0, right=0, gate=true;const ctl=new FpsControls();
 bindFpsPointers(canvas,ctl,{enabled:()=>gate,look(){},attack(){taps++;},secondary(){right++;},releaseKeys(){releases++;}});
 const click=(button,x=0,dx=0)=>{const a={pointerId:7,pointerType:'mouse',button,clientX:x,clientY:0};canvas.emit('pointerdown',a);canvas.emit('pointermove',{...a,clientX:x+dx});canvas.emit('pointerup',{...a,clientX:x+dx});};
 click(0);assert.equal(taps,0);click(0);assert.equal(taps,1);click(2);assert.equal(right,1);
 doc.pointerLockElement=null;doc.emit('pointerlockchange');click(2,0,60);assert.equal(right,1);
 click(2);assert.equal(right,2);win.emit('blur');assert.equal(releases,2);
 gate=false;click(0);assert.equal(taps,1);
});

test('FPS aim sends angles only, with signed Y pitch and matching visual limits',async()=>{
 const {fpsSight}=await import('../fps_controls.js');
 assert.deepEqual(fpsSight(-Math.PI/2,.4),{view:"first_person",yaw:-Math.PI/2,pitch:.4});
 assert.equal(fpsSight(0,2).pitch,1.25);assert.equal(fpsSight(0,-2).pitch,-1.25);
});
