import assert from "node:assert/strict";
import test from "node:test";
import { Group, PerspectiveCamera, Vector3 } from "../vendor/three/build/three.module.min.js";
import { ApexOwFeelRig, InputBuffer } from "../fps_feel_rig.js";
import { AnimeAudioSynth } from "../anime_audio.js";

globalThis.window = {addEventListener() {}};

test("input buffer replaces stale actions, consumes once and expires", () => {
  const buffer = new InputBuffer();
  buffer.push("attack", 1, 0);
  buffer.push("attack", 2, 20);
  assert.equal(buffer.consume("attack", 140).payload, 2);
  assert.equal(buffer.consume("attack", 140), null);
  buffer.push("dash", 1, 0);
  assert.equal(buffer.consume("dash", 121), null);
  buffer.push("dash");
  buffer.clear();
  assert.equal(buffer.consume("dash"), null);
});

function setup() {
  const sounds = [];
  const audio = new Proxy({}, {get: (_, kind) => (...args) => sounds.push([kind,...args])});
  const rig = new ApexOwFeelRig({audio});
  const camera = new PerspectiveCamera(70, 1, .1, 700);
  camera.position.set(2, 22, -1);
  const root = new Group(), style = new Map();
  style.setProperty = style.set;
  style.removeProperty = style.delete;
  const actor = {id:"me",vertical_speed:0};
  function frame(dt = 1/60) {
    camera.lookAt(4, 21, -4);
    rig.update({dt, camera, baseFov:70, actor, axes:{forward:1,strafe:.5},
      fpsHands:{root}, crosshairEl:{style}});
  }
  return {sounds, rig, camera, root, style, actor, frame};
}

test("landing and strafe preserve the authoritative eye and aim, then reset", () => {
  const {sounds, rig, camera, root, style, actor, frame} = setup();
  const eye = camera.position.clone();
  const aim = new Vector3(4,21,-4).sub(eye).normalize();
  rig.onSprintChange(true);
  actor.vertical_speed = -8;
  for(let i=0;i<25;i++) frame();
  assert.ok(camera.fov > 75);
  assert.equal(sounds.length,0);
  actor.vertical_speed = 0;
  frame();
  frame();
  assert.deepEqual(sounds.map(s=>s[0]),["playFpsLand"]);
  assert.ok(root.position.y < 0);
  assert.deepEqual(camera.position,eye);
  assert.ok(camera.getWorldDirection(new Vector3()).distanceTo(aim)<1e-10);
  assert.ok(Number(style.get("--feel-spread")) > 1);
  rig.setEnabled(false);
  frame();
  assert.equal(camera.fov,70);
  assert.equal(root.position.length(),0);
  assert.equal(style.size,0);
});

test("spring response is independent of display rate", () => {
  const values = [30,60,120,144].map(hz=>{
    const {rig,camera,frame} = setup();
    rig.onDash();
    for(let i=0;i<hz/6;i++) frame(1/hz);
    return camera.fov;
  });
  assert.ok(Math.max(...values)-Math.min(...values) < .04);
});

test("dash and cast feedback requires an accepted local action", () => {
  const {sounds,rig} = setup();
  const ack = fields => rig.acknowledge({actor:"me",ok:true,...fields},"me",0);
  ack({command:"player_dash",blocked:true});
  ack({command:"player_dash",actor:"other"});
  ack({command:"player_traverse",ok:false});
  ack({command:"player_shift",triggered:"release_hold"});
  ack({command:"slash_charge",phase:"start",skill:"cleave"});
  assert.equal(sounds.length,0);
  ack({command:"player_shift",triggered:"air_dash"});
  ack({command:"slash_charge",phase:"release",skill:"cleave"});
  ack({skill:"black_flash"});
  rig.onHitConfirm("kill");
  assert.deepEqual(sounds,[["playFpsDash"],["playFpsCast",false],["playFpsCast",true],["playFpsHit","kill",1]]);
});

test("SFX respect mute, audio unlock, cooldown and reuse noise buffers", () => {
  const audio = new AnimeAudioSynth();
  audio.playFpsHit("heavy");
  let allocated = 0;
  audio.ctx = {state:"suspended", sampleRate:48000, createBuffer(_,n){
    allocated++;
    return {getChannelData:()=>new Float32Array(n)};
  }};
  audio.sfxBus = {};
  assert.equal(audio._sfxReady("dash"),false);
  audio.ctx.state = "running";
  audio.toggleMute();
  assert.equal(audio._sfxReady("dash"),false);
  audio.toggleMute();
  assert.equal(audio._sfxReady("dash"),true);
  assert.equal(audio._sfxReady("dash"),false);
  assert.equal(audio._makeNoiseBuffer(.16),audio._makeNoiseBuffer(.16));
  assert.equal(allocated,1);
});

test("air dash braking and climbing are not landings", () => {
  const {actor, frame, sounds} = setup();
  actor.vertical_speed = -10;
  frame();
  actor.air_dash_available = false;
  actor.vertical_speed = 0;
  frame();
  actor.air_dash_available = true;
  actor.vertical_speed = -10;
  frame();
  actor.locomotion_mode = "climb";
  actor.vertical_speed = 0;
  frame();
  assert.deepEqual(sounds,[]);
});

test("a confirmed partial Shift dash has one cue; a flush wall or cooldown has none", () => {
  const {sounds,rig,camera,frame} = setup();
  const ack = (distance, ok=true) => rig.acknowledge({
    command:"player_shift", actor:"me", triggered:"ground_dash", blocked:true, distance, ok,
  }, "me", 0);
  ack(.04);
  ack(0, false);
  assert.equal(sounds.length, 0);
  ack(6.3);
  assert.deepEqual(sounds, [["playFpsDash"]]);
  for(let i=0; i<5; ++i) frame();
  assert.ok(camera.fov > 75 && camera.fov <= 83);
  assert.deepEqual(camera.position.toArray(), [2,22,-1]);
});
