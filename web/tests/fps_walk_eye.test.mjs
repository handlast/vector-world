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
  const y = camera.position.y;
  eye.present(camera, actor, now);
  assert.equal(camera.position.y, y);
  assert.ok(camera.getWorldDirection(new Vector3()).distanceTo(direction) < 1e-10);
  return camera.position;
}

test("confirmed walk and sprint remain continuous at high display rates, never ahead of the server", () => {
  for (const speed of [.00722, .0112, .0085, .013175]) for (const hz of [60, 144, 240]) {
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
      assert.ok(x >= previousX && x <= server && server-x <= .160001);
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
  const slope = Math.tan(67.5*Math.PI/360);
  assert.ok(z < .2 && .2-z + .1*Math.hypot(1, slope, 3*slope) <= .34);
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

test("parkour interpolates only swept XZ, never sight, jump height or vertical discontinuities", () => {
  for (const mode of ["jump", "wall_run", "wall_jump", "slide"]) {
    const eye = new FpsWalkEye();
    const props = {locomotion_mode:mode, pose:mode==="slide"?"run":"jump", vertical_speed:4};
    const a = packet(0, 0, props);
    const b = packet(17, .30, {...props, pos:[.30,.08,0], eye_height:1.70});
    eye.push(a,"p",0);
    eye.push(b,"p",17);
    const early = frame(eye,b,20).x;
    const late = frame(eye,b,29).x;
    assert.ok(early >= .14-1e-8 && late > early && late <= .30);
    const discontinuity = packet(34, .60, {...props, pos:[.60,2,0]});
    eye.push(discontinuity,"p",34);
    assert.equal(frame(eye,discontinuity,35).x, .60);
  }
});
