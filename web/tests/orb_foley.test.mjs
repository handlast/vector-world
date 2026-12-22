import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { AnimeAudioSynth } from "../anime_audio.js";
import { ApexOwFeelRig } from "../fps_feel_rig.js";

globalThis.window = { addEventListener() {} };

function setup() {
  const audio = new AnimeAudioSynth();
  const sounds = [], voices = [];
  audio.ctx = {
    state: "running", currentTime: 1,
    createBufferSource() {
      return {
        playbackRate: {}, connect(node) {return node;},
        start(t) { sounds.push([this.buffer, t]); voices.push(this); }, stop() { this.stopped = true; },
      };
    },
    createGain() { return { gain: {}, connect() {} }; },
  };
  audio.sfxBus = audio.master = {};
  const fx = audio.orbFoley;
  fx.buffers = new Map(["air_inward","air_outward","pressure_thud"].map(k=>[k,Promise.resolve(k)]));
  return {audio, fx, sounds, voices};
}

test("CC0 foley clips are local mono PCM16 with complete RIFF bodies", async () => {
  for (const name of ["air_inward","air_outward","pressure_thud"]) {
    const buf = await readFile(new URL("../assets/audio/orb-foley/"+name+".wav", import.meta.url));
    assert.equal(buf.toString("ascii",0,4),"RIFF");
    assert.equal(buf.readUInt32LE(4)+8,buf.length);
    assert.equal(buf.readUInt16LE(20),1);
    assert.equal(buf.readUInt16LE(22),1);
    assert.equal(buf.readUInt32LE(24),22050);
    assert.equal(buf.readUInt16LE(34),16);
    assert.ok(buf.length>10000 && buf.length<18000);
  }
});

test("Blue and Red have independent receipts, no repeat hits and no explosion on timeout", async () => {
  const {fx,sounds} = setup();
  const payload = {
    director:{blue_resolutions:[{seq:1, kind:"detonated"}]},
    projectile_events:[{seq:1,skill:"reversal_red",kind:"red_impact"}],
  };
  fx.sync(payload);
  fx.sync(payload);
  fx.sync({director:{blue_resolutions:[{seq:2, kind:"expired"}]},projectile_events:[
    {seq:2,skill:"other",kind:"red_impact"}, {seq:3,skill:"reversal_red",kind:"red_expire"}]});
  await Promise.resolve();
  assert.deepEqual(sounds,[["air_inward",1],["pressure_thud",1.093],["pressure_thud",1],["air_outward",1.013],["air_inward",1],["air_outward",1]]);
});

test("director and persistent field share one inhale, FPS ACKs do not add a beep", async () => {
  const {audio,fx,sounds} = setup();
  const rig = new ApexOwFeelRig({audio, reducedMotionQuery:{matches:false}});
  rig.enabled = true;
  for(const skill of ["lapse_blue","reversal_red"]) rig.acknowledge({ok:true,skill,actor:"me"},"me",0);
  audio.consumeCues([{id:1,kind:"chant_beat",skill:"reversal_red"},
    {id:2,kind:"technique_release",vfx:"blue_vortex"},
    {id:3,kind:"technique_release",vfx:"red_blast"}]);
  fx.sync({director:{limitless_orbs:[{id:"B",kind:"blue_persistent"}]}});
  fx.sync({director:{limitless_orbs:[]}});
  await Promise.resolve();
  assert.deepEqual(sounds.map(s=>s[0]),["air_inward","air_inward","air_outward"]);
});

test("mute cancels pending starts, consumes history; reset accepts new round", async () => {
  const {audio,fx,sounds} = setup();
  const payload = seq => ({projectile_events:[{seq,skill:"reversal_red",kind:"red_pierce"}]});
  fx.sync(payload(1));
  audio.toggleMute();
  fx.sync(payload(2));
  audio.toggleMute();
  fx.sync(payload(2));
  await Promise.resolve();
  assert.equal(sounds.length,0);
  fx.reset();
  fx.sync(payload(1));
  await Promise.resolve();
  assert.deepEqual(sounds,[["pressure_thud",1]]);
});

test("reconnect skips historical Red impacts but plays new receipts, even after a stop race", async () => {
  const {fx,sounds} = setup();
  const impact = seq => ({seq,skill:"reversal_red",kind:"red_impact"});
  fx.live.add({stop() { throw new Error("already closed"); }});
  fx.reset([impact(6),impact(4)]);
  fx.sync({projectile_events:[impact(4),impact(6)]});
  await Promise.resolve();
  assert.equal(sounds.length,0);
  fx.sync({projectile_events:[impact(6),impact(7)]});
  await Promise.resolve();
  assert.equal(sounds.length,2);
});

function held(stage, id = 0, overrides = {}) {
  return {
    actors:[{id:"me", player_controlled:true, hp:100, blue_control:stage && {stage,field_id:"B"}, ...overrides}],
    director:{
      limitless_orbs:[{id:"B",owner:"me",kind:"blue_persistent"}],
      hud_chants:id ? [{actor_id:"me",cast_id:"blue-sustain:B:1",id}] : [],
    },
  };
}

test("manual Blue: single steer onset, no overlap; sustain follows server chant, not render rate", async () => {
  const {audio,fx,voices} = setup();
  fx.sync(held("steer"));
  fx.sync(held("steer"));
  await Promise.resolve();
  assert.equal(voices.length,1);
  audio.ctx.currentTime += .43;
  fx.sync(held("steer"));
  await Promise.resolve();
  audio.ctx.currentTime += .33;
  fx.sync(held("sustain",1));
  await Promise.resolve();
  assert.equal(voices.length,3);
  assert.equal(voices[1].stopped,true);
  assert.ok(voices[2].playbackRate.value < voices[1].playbackRate.value);
  audio.ctx.currentTime += 1.8;
  fx.sync(held("sustain",1));
  await Promise.resolve();
  assert.equal(voices.length,3);
  fx.sync(held("sustain",4));
  await Promise.resolve();
  assert.equal(voices.length,4);
  fx.sync(held(null));
  assert.equal(voices[3].stopped,true);
});

test("arming, non-local, invalid field and interrupted controls cannot keep playing", async () => {
  const {audio,fx,voices} = setup();
  fx.fieldId = "B"; // reused field
  fx.sync(held("arming"));
  fx.sync(held("steer",0,{player_controlled:false}));
  fx.sync(held("steer",0,{blue_control:{stage:"steer",field_id:"another"}}));
  fx.sync(held("sustain",1));
  fx.sync(held("sustain",1,{pose:"stun"})); // before decode
  await Promise.resolve();
  assert.equal(voices.length,0);
  for (const cancel of [()=>fx.sync(held("steer",0,{void_controlled:true})),
      ()=>fx.sync({actors:[]}), ()=>fx.reset(), ()=>audio.toggleMute()]) {
    fx.sync(held("steer"));
    await Promise.resolve();
    cancel();
    assert.equal(voices.at(-1).stopped,true);
    assert.equal(fx.charge,null);
  }
  assert.equal(voices.length,4);
});

test("Red pressure increases with chant beat; release is a separate outward sample", async () => {
  const {audio,voices} = setup();
  const cues = [0,1,2,3].map(beat=>({id:beat+1,kind:"chant_beat",skill:"reversal_red",beat}));
  cues.push({id:5,kind:"technique_release",vfx:"red_blast"});
  audio.consumeCues(cues);
  audio.consumeCues(cues);
  await Promise.resolve();
  assert.equal(voices.length,5);
  for(let i=1;i<4;i++) assert.ok(voices[i].playbackRate.value>voices[i-1].playbackRate.value);
  assert.equal(voices[4].buffer,"air_outward");
});


test("hidden output mutes already scheduled sources; departed pages cannot unlock audio", () => {
  const previousWindow = globalThis.window;
  const handlers = {}, docEvents = {};
  try {
    globalThis.window = {
      addEventListener: (type, fn) => { handlers[type] = fn; },
      document: { hidden: false, addEventListener: (type, fn) => { docEvents[type] = fn; } }
    };
    const synth = new AnimeAudioSynth();
    let closes=0, unlocks=0;
    synth.output={gain:{value:.36}};
    synth.ctx={close(){closes++;return Promise.resolve();}};
    synth.unlock=()=>{unlocks++;};
    globalThis.window.document.hidden=true; docEvents.visibilitychange();
    assert.equal(synth.output.gain.value,0); handlers.pointerdown(); assert.equal(unlocks,0);
    globalThis.window.document.hidden=false; docEvents.visibilitychange();
    assert.equal(synth.output.gain.value,.36); handlers.keydown(); assert.equal(unlocks,1);
    handlers.pagehide(); assert.equal(closes,1); assert.equal(synth.output.gain.value,0);
    handlers.keydown(); assert.equal(unlocks,1);
  } finally { globalThis.window=previousWindow; }
});
