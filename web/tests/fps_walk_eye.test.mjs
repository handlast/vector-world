import assert from "node:assert/strict";
import test from "node:test";
import { PerspectiveCamera, Vector3 } from "../vendor/three/build/three.module.min.js";
import { FpsWalkEye } from "../arena/fps_walk_eye.js";

function packet(ms, x, props = {}) {
  const actor = Object.freeze({ id:"p", player_controlled:true, pose:"run", locomotion_mode:"normal",
    pos:Object.freeze([x, 0, 0]), body_radius:.34, eye_height:1.74, ...props });
  return { actors:[actor], tick:ms, scene_id:"street", server_time:1700000000 + ms/1000 };
}

function frame(eye, snap, now, aspect = 16/9) {
  const actor = snap.actors[0];
  const camera = new PerspectiveCamera(67.5, aspect, .1, 420);
  camera.position.set(actor.pos[0], actor.pos[1]+actor.eye_height, actor.pos[2]);
  camera.lookAt(1, 4, -5);
  const direction = camera.getWorldDirection(new Vector3());
  const authority = camera.position.clone();
  const y = camera.position.y;
  eye.present(camera, actor, now);
  assert.equal(camera.position.y, y);
  if (camera.position.distanceToSquared(authority) > 1e-12) {
    const h=camera.near*Math.tan(camera.fov*Math.PI/360);
    for(const sx of [-1,1]) for(const sy of [-1,1]) {
      const corner=new Vector3(sx*h*aspect,sy*h,-camera.near).applyQuaternion(camera.quaternion)
        .add(camera.position).sub(authority);
      assert.ok(Math.hypot(corner.x,corner.z) <= actor.body_radius-.01+1e-9);
    }
  }
  assert.ok(camera.getWorldDirection(new Vector3()).distanceTo(direction) < 1e-10);
  return camera.position;
}

test("confirmed walk and sprint remain continuous at high display rates, never ahead of the server", () => {
  for (const speed of [.00722, .0112, .0085, .013175, .01646875]) for (const hz of [60, 144, 240]) {
    const eye = new FpsWalkEye();
    let next = 0, snap, previousX = 0, held = 0, rawHeld = 0;
    for (let i = 0; i < hz; ++i) {
      const t = i*1000/hz;
      const last = snap;
      while (next <= t) {
        snap = packet(next, next*speed, {locomotion_mode:speed > .01 ? "sprint" : "normal"});
        eye.push(snap, "p", next);
        next += 17;
      }
      if (snap === last) ++rawHeld;
      const x = frame(eye, snap, t).x;
      if (x === previousX) ++held;
      const server = snap.actors[0].pos[0];
      assert.ok(x >= previousX && x <= server && server-x <= .210001);
      previousX = x;
    }
    assert.ok(held <= Math.max(3, rawHeld*.15), {held,rawHeld,hz,speed});
  }
});

test("lateral motion stays inside collision clearance even with a wide lens, then settles on a stall", () => {
  const eye = new FpsWalkEye();
  const a = packet(0,0), b = packet(20,0, {pos:[0,0,.2]});
  eye.push(a,"p",0);
  eye.push(b,"p",20);
  const z = frame(eye,b,22,3).z;
  assert.ok(z < .2);
  assert.equal(frame(eye,b,22,6).z,.2);
  assert.equal(frame(eye,b,40).z,.2);
  assert.equal(frame(eye,b,250).z,.2);
  const c = packet(260,.1);
  eye.push(c,"p",260);
  assert.equal(frame(eye,c,260).x,.1);
});

test("no camera chord on blink, floor change, possession, lockout, scene change, dash or cast", () => {
  for (const next of [
    packet(20,11.5), packet(20,.13,{pos:[.13,.02,0]}), packet(20,.13,{id:"q"}),
    packet(20,.13,{player_controlled:false}), packet(20,.13,{pose:"hit"}),
    packet(20,.13,{locomotion_mode:"climb"}), packet(20,.13,{vertical_speed:-1}),
    packet(20,.13,{eye_height:1.6}), packet(20,.13,{blue_control:{}}),
    {...packet(20,.13),scene_id:"roof"}, {...packet(20,.13),tick:0},
    {...packet(20,.13),director:{actor_actions:{p:{dashing:true}}}},
  ]) {
    const eye = new FpsWalkEye();
    eye.push(packet(0,0),"p",0);
    eye.push(next,next.actors[0].id,20);
    assert.equal(frame(eye,next,23).x,next.actors[0].pos[0]);
  }
});

test("skill input forces an exact eye on the next paint even if packets arrived after the input", () => {
  const eye = new FpsWalkEye();
  const a = packet(0,0), b = packet(20,.14), c = packet(40,.28), d = packet(60,.42);
  eye.push(a,"p",0);
  eye.push(b,"p",20);
  assert.ok(frame(eye,b,28).x < .14);
  eye.interrupt();
  eye.push(c,"p",40);
  eye.push(d,"p",60);
  assert.equal(frame(eye,d,61).x,.42);
  assert.equal(frame(eye,d,64).x,.42);
});

test("AI first-person playback no longer alternates between spring and snaps", () => {
  for (const speed of [.009, .013175]) {
    const eye = new FpsWalkEye();
    let oldX=0, currentX=0, next=0, snap, peak=0, oldPeak=0, held=0, oldHeld=0;
    const frameMs=1000/240;
    for (let i=0; i<240; i++) {
      const now=i*frameMs;
      while (next<=now) {
        snap=packet(next, speed*next, {player_controlled:false});
        eye.push(snap,"p",next,{observing:true});
        next+=17;
      }
      const x=frame(eye,snap,now).x;
      const authority=snap.actors[0].pos[0];
      const old=authority-oldX>.14 ? authority : oldX+(authority-oldX)*(1-Math.exp(-26*frameMs/1000));
      assert.ok(x>=currentX && x<=authority && authority-x<=.210001);
      if (i>4) {
        if (x===currentX) held++;
        if (old===oldX) oldHeld++;
        peak=Math.max(peak,x-currentX);
        oldPeak=Math.max(oldPeak,old-oldX);
      }
      currentX=x;
      oldX=old;
    }
    assert.ok(peak < .7*oldPeak, {peak,oldPeak,speed});
    assert.ok(held < .15*oldHeld, {held,oldHeld,speed});
  }
});

test("watch role changes, stairs, disruption and discontinuities remain authoritative", () => {
  for (const next of [
    packet(20,10,{player_controlled:false}),
    packet(20,.13,{player_controlled:false,pos:[.13,.001,0]}),
    packet(20,.13,{player_controlled:false,id:"q"}),
    packet(20,.13,{player_controlled:false,vertical_speed:-1}),
    packet(20,.13,{player_controlled:false,pose:"stun"}),
    packet(20,.13,{player_controlled:false,void_controlled:true}),
    {...packet(20,.13,{player_controlled:false}),director:{actor_actions:{p:{airborne:true}}}},
  ]) {
    const eye=new FpsWalkEye();
    eye.push(packet(0,0,{player_controlled:false}), "p",0,{observing:true});
    eye.push(next,next.actors[0].id,20,{observing:true});
    assert.deepEqual(frame(eye,next,23).toArray(),[next.actors[0].pos[0],next.actors[0].pos[1]+1.74,0]);
  }
});

for (const speed of [.013175, .01646875]) test(`sprint at ${Number((speed*1000).toFixed(5))} m/s stays paced through uneven packet arrivals without changing the shot ray`, () => {
  const eye=new FpsWalkEye();
  const displayMs=1000/240, delivery=[1,3,-2,0,4,-1];
  const errors=[];
  let next=0,j=0,last,snap;
  for(let i=0;i<480;i++) {
    const now=i*displayMs;
    while(next+delivery[j%delivery.length]<=now) {
      snap=packet(next,speed*next,{locomotion_mode:"sprint"});
      eye.push(snap,"p",next+delivery[j%delivery.length]);
      next+=17;
      j++;
    }
    if (!snap) continue;
    const a=snap.actors[0], cam=new PerspectiveCamera(67.5,16/9,.1,420);
    cam.position.set(a.pos[0],1.74,0);
    cam.lookAt(a.pos[0]+3,1.74,0);
    const q=cam.quaternion.clone();
    eye.present(cam,a,now);
    assert.ok(cam.quaternion.equals(q));
    assert.equal(cam.position.y,1.74);
    assert.ok(cam.position.x <= a.pos[0] && cam.position.x >= a.pos[0]-.210001);
    if (now>150) errors.push(Math.abs(cam.position.x-last-speed*displayMs));
    last=cam.position.x;
  }
  errors.sort((a,b)=>a-b);
  const p95 = errors[Math.floor(.95*errors.length)];
  // Preserve the old 4.5 cm guard; require proportionally less jitter at +25% pace.
  assert.ok(p95 < (speed > .0145 ? .049 : .045), `p95=${p95}`);
});


test("fast grounded sprint retains only bounded confirmed steps at 30 and 60 Hz", () => {
  for (const hz of [30, 60]) {
    const eye = new FpsWalkEye();
    for (let i = 0; i <= hz; ++i) {
      const ms = Math.round(1000*i/hz), x = ms*.01646875;
      const snap = packet(ms,x,{locomotion_mode:"sprint"});
      eye.push(snap,"p",ms);
      const first = frame(eye,snap,ms).x, later = frame(eye,snap,ms+8).x;
      if (i) assert.ok(x-.210001 <= first && first < later && later <= x);
    }
  }
  for (const [observing, mode, step] of [[true,"sprint",.55],[false,"normal",.55],[false,"sprint",.7]]) {
    const eye = new FpsWalkEye(), props = {player_controlled:!observing, locomotion_mode:mode};
    eye.push(packet(0,0,props),"p",0,{observing});
    const snap = packet(33,step,props);
    eye.push(snap,"p",33,{observing});
    assert.equal(frame(eye,snap,34).x,step);
  }
});

// An ordered five-millisecond server step can arrive after a longer sprint
// step. The latest server point never moves backwards, even though the
// short-window presentation clamp previously pulled the next paint back.
test("uneven sprint delivery never rewinds a previously painted step", () => {
  const eye = new FpsWalkEye(), camera = new PerspectiveCamera(59,16/9,.1,420);
  let snap, shown = -Infinity;
  const push = (t,x,arrival=t,props={}) => {
    snap=packet(t,x,{locomotion_mode:"sprint",...props});
    eye.push(snap,"p",arrival);
  };
  const paint = (t, forward=true) => {
    const actor=snap.actors[0];
    camera.position.set(actor.pos[0],1.74,0);
    eye.present(camera,actor,t);
    if (forward) assert.ok(camera.position.x+1e-9>=shown,"display reversed despite forward authority");
    assert.ok(Math.abs(camera.position.x-actor.pos[0])<=.210001);
    return shown=camera.position.x;
  };
  push(625,9.06946); paint(626);
  push(642,9.34928); paint(666.667); paint(670.833);
  push(674,9.876); paint(675); paint(679.167); paint(683.333);
  push(679,9.9583,687); paint(687.5); paint(700); paint(708);
  assert.equal(shown,9.9583,"stall settles at authority");
  push(711,9.75,711); paint(714,false);
  assert.ok(shown<9.9583,"actual reversal is not hidden");
  push(731,9.1,731,{pose:"hit"});
  assert.equal(paint(732,false),9.1,"knockback snaps without smoothing");
});
