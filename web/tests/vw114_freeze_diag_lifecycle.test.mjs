import test from "node:test";
import assert from "node:assert/strict";
import { createFreezeDiag } from "../freeze_diag.js";

test("freeze_diag keeps >=30s (@60Hz) bounded buffers and zero per-frame screenshots", () => {
  const d = createFreezeDiag(true);
  d.setContext({ connId: 3, sceneId: "shibuya_ward_2025", roundId: 1 });
  for (let i = 1; i <= 2000; i += 1) {
    d.onStateFrame(
      { scene_id: "shibuya_ward_2025", tick: i, elapsed: i / 60, vector_stats: { env_destroyed: 4 } },
      { camera: "player", scenePending: false, playerControlled: true, actor: "gojo", pos: [1, 0, -2], hp: 900 },
    );
  }
  const dump = d.dump();
  assert.equal(dump.meta.raf_cap, 1800);
  assert.equal(dump.meta.state_cap, 1800);
  assert.equal(dump.meta.conn_id, 3);
  assert.equal(dump.meta.scene_id, "shibuya_ward_2025");
  assert.equal(dump.meta.round, 1);
  assert.equal(dump.state_frames.length, 1800);
  assert.equal(dump.state_frames[0].tick, 201);
  assert.equal(dump.state_frames.at(-1).tick, 2000);
  assert.equal(dump.state_frames.at(-1).hp, 900);
  assert.equal(dump.state_frames.at(-1).destroyed_ref, 4);
  assert.equal("screenshot" in dump.state_frames.at(-1), false);
});

test("freeze_diag records correlated lifecycle chain and detects tick regression (counterexample)", () => {
  const d = createFreezeDiag(true);
  d.setContext({ connId: 1, sceneId: "shibuya_ward_2025", roundId: 1 });
  d.recordEvent("ws_open", { scene_id: "shibuya_ward_2025" });
  d.onStateFrame(
    { scene_id: "shibuya_ward_2025", tick: 50, elapsed: 0.8, vector_stats: { env_destroyed: 7 } },
    { camera: "player", scenePending: false, playerControlled: true, actor: "gojo", pos: [5, 0, -8], hp: 750 },
  );
  d.recordEvent("resync_sent", { tick: 50 });
  d.recordEvent("visibilitychange", { state: "hidden", hidden: true });
  d.recordEvent("visibilitychange", { state: "visible", hidden: false });
  // Inject a tick regression (counterexample proving state_epoch_change detects resets)
  d.onStateFrame(
    { scene_id: "shibuya_ward_2025", tick: 1, elapsed: 0.016, vector_stats: { env_destroyed: 0 } },
    { camera: "player", scenePending: false, playerControlled: true, actor: "gojo", pos: [0, 0, 0], hp: 1000 },
  );
  const dump = d.dump();
  const epoch = dump.events.find((e) => e.kind === "state_epoch_change");
  assert.ok(epoch, "tick regression must emit state_epoch_change");
  assert.equal(epoch.detail.prev_tick, 50);
  assert.equal(epoch.detail.tick, 1);
  assert.equal(epoch.detail.destroyed_ref, 0);
  assert.equal(epoch.conn_id, 1);
  assert.deepEqual(
    dump.events.map((e) => e.kind),
    ["ws_open", "resync_sent", "visibilitychange", "visibilitychange", "state_epoch_change"],
  );
});

test("freeze_diag event ring is bounded and ignores writes when disabled", () => {
  const d = createFreezeDiag(false);
  d.recordEvent("ws_open", { conn_id: 1 });
  assert.equal(d.dump().events.length, 0);
  d.setEnabled(true);
  for (let i = 0; i < 300; i += 1) d.recordEvent("ws_error", { seq: i });
  const dump = d.dump();
  assert.equal(dump.events.length, 240);
  assert.equal(dump.events[0].detail.seq, 60);
  assert.equal(dump.events.at(-1).detail.seq, 299);
});

import vm from "node:vm";
import {readFileSync} from "node:fs";
const arena = readFileSync(new URL("../anime_arena.js",import.meta.url),"utf8");
const between = (from,to) => {
  const a=arena.indexOf(from), b=arena.indexOf(to,a+1);
  assert.ok(a>=0 && b>a); return arena.slice(a,b);
};

test("production BFCache, discard and reconstructed history hold a lobby only; deliberate N reloads once",()=>{
 for (const mode of ["bfcache","discard","history","normal"]) {
  const handlers={}, urls=[], hold=[],d={hidden:false,wasDiscarded:mode==="discard"};
  let starts=0, reloads=0;
  const cls={add(){},remove(){}};
  const env={window:{addEventListener(n,f){handlers[n]=f;}}, document:d,
   pageDeparted:mode==="bfcache", ui:{socketDot:{classList:cls},socketStatus:{},loading:{classList:cls},promptDock:{hidden:true}},
   skillAB:{active:false},disconnectedRound:false,freezeDiag:{recordEvent(n,v){hold.push(n)}},
   clearTimeout(){}, clearFpsInput(){},reconnectTimer:null,sceneFrameTimer:null,renderer:{domElement:{}},
   location:{protocol:"http:",host:"localhost",reload(){reloads++;}}, disconnectedHub:null,
   WebSocket:class{constructor(url){urls.push(url);this.readyState=1;}},connectWebSocket(){starts++;},
   showToast(){}, performance:{getEntriesByType(){return [{type:mode==="history"?"back_forward":"navigate"}]}}};
  vm.runInNewContext(
   between("function useRoundShortcut(","function fpsPrimaryAttack(")
   +between("function holdRestoredRound(", 'document.addEventListener("visibilitychange"'),env);
  if(mode==="bfcache"){ handlers.pageshow({persisted:false}); assert.deepEqual(urls,[]); handlers.pageshow({persisted:true});}
  else vm.runInNewContext(between("  const restored = document.wasDiscarded","  animate();"),env);
  assert.equal(reloads,0);
  if(mode==="normal"){assert.equal(starts,1);continue}
  assert.equal(starts,0);assert.deepEqual(urls,["ws://localhost/ws/hub"]);
  assert.equal(env.disconnectedRound,true);assert.ok(hold.includes("restoration_held"));
  env.useRoundShortcut("n");env.useRoundShortcut("n");assert.equal(reloads,1);
 }
});

test("saved pre-reload evidence retains the matching PID/connection/round, bounded and opt-in",()=>{
 const key="vw.freeze_diag.v114.tab.v1", store=new Map();
 const pd=Object.getOwnPropertyDescriptor(globalThis,"performance"), sd=Object.getOwnPropertyDescriptor(globalThis,"sessionStorage");
 let epoch=1, at=5, writes=0;
 try{
 Object.defineProperty(globalThis,"performance",{configurable:true,value:{get timeOrigin(){return epoch},now:()=>at}});
 Object.defineProperty(globalThis,"sessionStorage",{configurable:true,value:{getItem:k=>store.get(k),setItem:(k,v)=>{store.set(k,v);writes++},removeItem:k=>store.delete(k)}});
 const off=createFreezeDiag(); off.checkpoint(true);assert.equal(writes,0);
 const d=createFreezeDiag(true);
 d.setContext({connId:42,sceneId:"ward"});
 for(let i=1;i<=100;i++){at+=16; d.onStateFrame({scene_id:"ward",tick:i,world_time:i/60,diag_session:{pid:5,conn:7,round:3}},{})}
 assert.equal(writes,1);d.checkpoint(true);assert.equal(writes,2);assert.ok(store.get(key).length<=24576);
 epoch=2;const after=createFreezeDiag(true),p=after.dump().previous_document;
 assert.equal(p.pid,5);assert.equal(p.conn,7);assert.equal(p.round,3);assert.equal(p.tick,100);
 assert.equal(p.states.at(-1).sim_t,1.6667);assert.equal(p.states.length,6);assert.ok(!("traces" in p));
 after.setEnabled(false);assert.equal(store.size,0);
 }finally{
 if(pd)Object.defineProperty(globalThis,"performance",pd);else delete globalThis.performance;
 if(sd)Object.defineProperty(globalThis,"sessionStorage",sd);else delete globalThis.sessionStorage;
 }
});

import {ArenaSceneFrames} from "../arena/vec1_scene_snapshot_gate.js";
test("transport lost after authoritative JSON but before full binary is not a failed start",()=>{
 for(const gotJson of [false,true]){
  const sockets=[], callbacks=new Map();let id=0;
  class Socket{constructor(url){this.url=url;this.events={};this.readyState=1;sockets.push(this)} addEventListener(n,f){this.events[n]=f}}
  const env={pageDeparted:false,reconnectTimer:null,disconnectedRound:false,socket:null,combatReadout:null,requestedSurveyScene:"",currentScene:"ward",freezeDiag:{boundary(){},isEnabled:()=>false},ui:{socketDot:{classList:{remove(){}}},socketStatus:{},loading:{classList:{add(){}}}},location:{host:"localhost",protocol:"http:"},route:new URLSearchParams(),WebSocket:Socket,DetachedBatch:null,pairMatch:false,courseMatch:false,sceneFrameTimer:null,sceneFrames:new ArenaSceneFrames(),manualSceneFrameRequest:false,explicitRatioBoundary:false,fullFrameTimedOut:false,clearTimeout(i){callbacks.delete(i)},setTimeout(f){callbacks.set(++id,f);return id},state:null,ArrayBuffer,vectorMode:true,vectorRenderer:{},SCENE_FRAME_TIMEOUT:1500,clearFpsInput(){},skillAB:{connect(){}},disconnectedHub:null,document:{pointerLockElement:null},renderer:{domElement:{}},showToast(){}};
  vm.runInNewContext(between("function connectWebSocket(","function send(command)"),env);env.connectWebSocket();
  if(gotJson){sockets[0].events.message({data:JSON.stringify({tick:27,scene_id:"ward",actors:[{id:"real",hp:71}]})});assert.ok(env.sceneFrames.pending); assert.equal(env.state,null);}
  sockets[0].readyState=3;sockets[0].events.close({code:1006});for(const fn of [...callbacks.values()])fn();
  assert.equal(sockets.length,2);assert.equal(sockets[1].url.endsWith("/ws/hub"),gotJson);assert.equal(env.disconnectedRound,gotJson);
 }
});
