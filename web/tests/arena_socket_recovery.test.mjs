import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { registerHooks } from "node:module";
import { ArenaSceneFrames, isCompleteVectorSnapshot } from "../arena/vec1_scene_snapshot_gate.js";
import { roundKeyCommand } from "../fps_controls.js";
import { createFreezeDiag } from "../freeze_diag.js";
import { FpsAimDiagnostics } from "../arena/fps_aim_response.js";
registerHooks({
  resolve(name, context, next) {
    return name === "three"
      ? {url:new URL("../vendor/three/build/three.module.min.js", import.meta.url).href,shortCircuit:true}
      : next(name,context);
  },
});
const T = await import("three");
const { TerrainSubstrate } = await import("../arena/terrain_substrate.js");

// Run the actual arena handlers in a controlled transport/clock harness. No
// duplicate retry logic in test fixtures; Three.js/DOM/server IO are the seams.
const source = readFileSync(new URL("../anime_arena.js", import.meta.url), "utf8");
function slice(from, to) {
  const start = source.indexOf("function " + from + "(");
  const end = source.indexOf(to, start + 1);
  assert.ok(start >= 0 && end > start);
  return source.slice(start, end);
}
const handlers = [
  slice("useRoundShortcut", "function fpsPrimaryAttack"),
  slice("sceneFramePending", "window.addEventListener(\"pagehide\""),
  slice("connectWebSocket", "function setPromptDock"),
  // Run the real applyState terrain prefix, with the rest of rendering stubbed.
  slice("applyState", '  if (reset || sceneChanged || (payload') + "}",
].join("\n");

const snapshot = (tick, more = {}) => ({
  scene_id: "shibuya_ward_2025", tick, world_time: tick/60,
  actors: [{id: "a", hp: 681, player_controlled: true}], ...more,
});
function full() {
  const bytes = new ArrayBuffer(56); // complete full VEC1 with two environment slots
  const header = new Uint32Array(bytes);
  header.set([0x31434556, 1, 2, 2, 0, 0]);
  return bytes;
}
function harness(DetachedBatch = null, query = "") {
  let now = 0, seq = 0;
  const aimDiag = new URLSearchParams(query).get("fpsAimDiag") === "1";
  const timers = new Map(), sockets = [], commits = [], toasts = [], canvas = {};
  class FakeSocket {
    static OPEN = 1;
    constructor(url) {
      this.url = url; this.sent = []; this.readyState = 0; this.listeners = new Map();
      sockets.push(this);
    }
    addEventListener(name, fn) {
      const fns = this.listeners.get(name) ?? [];
      this.listeners.set(name, [...fns, fn]);
    }
    emit(name, event = {}) {
      for (const fn of this.listeners.get(name) ?? []) fn(event);
    }
    open() { this.readyState = 1; this.emit("open"); }
    message(payload) {
      this.emit("message", {data: payload instanceof ArrayBuffer ? payload : JSON.stringify(payload)});
    }
    send(message) {
      assert.equal(this.readyState, 1);
      this.sent.push(JSON.parse(message));
    }
    close() {
      if (this.readyState >= 2) return;
      this.readyState = 3; this.emit("close");
    }
  }
  const cls = {add(){}, remove(){}};
  const env = {
    route:new URLSearchParams(query), DetachedBatch, ArrayBuffer, WebSocket: FakeSocket, socket: null, disconnectedHub: null,
    disconnectedRound: false, pageDeparted: false, state: null, reconnectTimer: null,
    sceneFrameTimer: null, fullFrameTimedOut: false, manualSceneFrameRequest: false,
    explicitRatioBoundary: false, SCENE_FRAME_TIMEOUT: 1500,
    currentScene: "shibuya_ward_2025", requestedSurveyScene: "",
    pairMatch: false, courseMatch: false, opensAsPlayer: true, vectorMode: true,
    SCRAMBLE: "shibuya_scramble", SHIBUYA_WARD: "shibuya_ward_2025",
    sceneFrames: new ArenaSceneFrames(), isCompleteVectorSnapshot, roundKeyCommand,
    freezeDiag: createFreezeDiag(aimDiag),
    combatReadout: null,
    fpsAimDiag: new FpsAimDiagnostics({enabled:aimDiag}),
    beamHint:{}, performance: {now:()=>now}, fpsInputEnabled: () => false,
    ui: {socketDot:{classList:cls}, socketStatus:{textContent:""},
      toast:{classList:cls}, promptDock:{hidden:true}, loading:{querySelector:()=>({})}},
    skillAB: {active:false, request:null, dock:{hidden:true}, connect(){}, acknowledge(){return false;}},
    vectorRenderer: {hasReceivedFrame: false}, location: {protocol:"http:", host:"localhost"},
    document: {hidden:false, pointerLockElement:canvas, exitPointerLock(){this.pointerLockElement = null;}},
    renderer: {domElement:canvas}, cameraMode:"spectate", playerActorId:"a",
    groundLandscape: {substrate:new TerrainSubstrate(new T.Scene())},
    setTimeout(fn, delay) {timers.set(++seq, {fn, due:now+delay}); return seq;},
    clearTimeout(id) {timers.delete(id);}, clearFpsInput(){}, showToast:text=>toasts.push(text),
    commitSceneFrame(next, bytes) {
      env.state = next.snapshot; env.vectorRenderer.hasReceivedFrame ||= !!bytes;
      commits.push({next,bytes});
      env.applyState(next.snapshot,next.reset);
    },
    applyArenaVectors(){return true;}, syncRenderModeVisibility(){},
  };
  vm.runInNewContext(handlers, env);
  function advance(ms) {
    const target = now + ms;
    while (true) {
      const due = [...timers].sort((a,b)=>a[1].due-b[1].due)
        .find(([,item])=>item.due <= target);
      if (!due) break;
      const [id,item] = due; timers.delete(id); now=item.due; item.fn();
    }
    now=target;
  }
  env.connectWebSocket();
  return {env,sockets,commits,toasts,advance};
}

test("real full-frame timeout handler requests a snapshot, not a scene change; state commits on retransmit", () => {
  const h = harness(), ws = h.sockets[0];
  ws.open(); ws.message(snapshot(1)); h.advance(1500);
  assert.deepEqual(ws.sent.map(c=>c.type), ["resync_vectors"]);
  assert.equal(h.commits.length,0);
  ws.message({type:"ack",ok:true,command:"resync_vectors"});
  ws.message(snapshot(8)); ws.message(full()); h.advance(4000);
  assert.equal(h.env.state.tick,8);
  assert.equal(h.env.state.actors[0].hp,681);
  assert.equal(h.env.state.actors[0].id,"a");
  assert.equal(h.env.ui.socketStatus.textContent,"规则引擎在线");
  assert.equal(h.env.sceneFramePending(),false);
  assert.deepEqual(ws.sent.map(c=>c.type),["resync_vectors"]);
  assert.equal(h.sockets.length,1);
  assert.equal(h.toasts.length,0); // recovery isn't a cast or hit
  ws.message(snapshot(9)); h.advance(2000);
  assert.equal(h.env.state.tick,9);
  assert.deepEqual(ws.sent.map(c=>c.type),["resync_vectors"]);
});

test("comparison mode missing full frame still only retransmits, no new skill A/B trial", () => {
  const h = harness(), ws=h.sockets[0];
  ws.open(); ws.message(snapshot(1,{skill_ab:{variant:"basic"}})); h.advance(1500);
  assert.deepEqual(ws.sent.map(c=>c.type),["resync_vectors"]);
  ws.message(snapshot(2,{skill_ab:{variant:"basic"}})); ws.message(full());
  assert.equal(h.env.state.skill_ab.variant,"basic");
});

test("second missing full frame doesn't endlessly retry; only explicit N resets", () => {
  const h=harness(), ws=h.sockets[0];
  ws.open(); ws.message(snapshot(1)); h.advance(1500);
  ws.message(snapshot(2)); h.advance(1500); h.advance(5000);
  assert.deepEqual(ws.sent.map(c=>c.type),["resync_vectors"]);
  assert.equal(h.env.fullFrameTimedOut,true);
  h.env.useRoundShortcut("n");
  assert.deepEqual(ws.sent.map(c=>c.type),["resync_vectors","reset"]);
  assert.equal(h.env.manualSceneFrameRequest,true);
});

test("live duel disconnect holds lobby without restarting; N alone starts new arena", () => {
  const h=harness(), ws=h.sockets[0];
  ws.open(); ws.message(snapshot(1)); ws.message(full());
  ws.message(snapshot(89)); const last=h.env.state;
  ws.close();
  assert.equal(h.env.state,last); assert.equal(h.env.disconnectedRound,true);
  assert.equal(h.env.sceneFramePending(),true);
  assert.equal(h.env.document.pointerLockElement,null);
  const lobby=h.sockets[1];
  assert.ok(lobby.url.endsWith("/ws/hub"));
  lobby.open();
  h.advance(16000);
  assert.equal(h.sockets.length,2); // never opens another arena automatically
  assert.deepEqual(lobby.sent,[]);
  h.env.useRoundShortcut("n");
  assert.equal(h.sockets.length,3);
  assert.ok(h.sockets[2].url.includes("/ws?vector="));
  h.sockets[2].open(); assert.equal(lobby.readyState,3);
  h.sockets[2].message(snapshot(1,{actors:[{id:"fresh",hp:1800}]}));
  h.sockets[2].message(full());
  assert.equal(h.env.state.actors[0].id,"fresh");
  assert.equal(h.env.sceneFramePending(),false);
  assert.equal(h.env.disconnectedRound,false);
});

test("pre-commit transport failure may reconnect; page departure closes lobby without reviving", () => {
  const h=harness();
  h.sockets[0].close(); h.advance(1600);
  assert.equal(h.sockets.length,2);
  assert.ok(h.sockets[1].url.includes("/ws?vector="));
  h.sockets[1].open();h.sockets[1].message(snapshot(1));h.sockets[1].message(full());
  h.sockets[1].close();h.sockets[2].open();
  h.env.closeArenaSocketOnExit();
  assert.equal(h.sockets[2].readyState,3);
  h.advance(16000);assert.equal(h.sockets.length,3);
});

test("same-round handler delivers explicit terrain full replacement after missed removal", () => {
  const h=harness(), ws=h.sockets[0];
  const substrate=h.env.groundLandscape.substrate;
  const face = (id,x,y)=>[id,x,0,1,1,[y,y,y,y]];
  ws.open();
  ws.message(snapshot(1,{terrain_substrate:{full:true,add:[face(5,0,0),face(6,26,0)],remove:[]}}));
  ws.message(full());
  assert.equal(substrate.count,2);
  // Simulate losing the delta that removed ID 5. Next normal snapshot still
  // applies without wiping unrelated caps.
  ws.message(snapshot(2,{terrain_substrate:{add:[face(6,26,-2)],remove:[]}}));
  assert.equal(substrate.count,2);
  assert.equal(h.commits.at(-1).next.reset,false);
  ws.message(snapshot(3,{terrain_substrate:{full:true,add:[face(6,26,-2)],remove:[]}}));
  assert.equal(h.commits.at(-1).next.reset,false); // receiver must replace on explicit flag
  assert.equal(substrate.count,1);
  assert.equal(substrate.root.children.length,1);
  assert.equal(substrate.root.children[0].geometry.attributes.position.getY(0),-2);
  ws.message(snapshot(4,{terrain_substrate:{full:true,add:[],remove:[]}}));
  assert.equal(h.commits.at(-1).next.reset,false);
  assert.equal(substrate.count,0);
  assert.equal(substrate.root.children.length,0);
});

test("the arena requests detached ownership only with the visual module enabled", () => {
  assert.doesNotMatch(harness().sockets[0].url, /fractures=/);
  assert.match(harness(class {}).sockets[0].url, /[?&]fractures=1(&|$)/);
});

test("real socket defaults to Ward edges, honors explicit rollback and commits remount atomically, without reset", () => {
  assert.equal(new URL(harness().sockets[0].url).searchParams.get("wardEdges"), "1");
  assert.equal(new URL(harness(null,"wardEdges=0").sockets[0].url).searchParams.get("wardEdges"), "0");
  const h=harness(null,"wardEdges=1"), ws=h.sockets[0];
  assert.equal(new URL(ws.url).searchParams.get("wardEdges"), "1");
  ws.open(); ws.message(snapshot(1)); ws.message(full());
  ws.message(snapshot(20,{building_frames:{layout:"ward-rectangle-v1", generation:2}}));
  assert.equal(h.env.state.tick, 1);
  ws.message(new ArrayBuffer(4)); // not a complete replacement
  assert.equal(h.env.state.tick, 1);
  ws.message(full());
  assert.equal(h.env.state.tick, 20);
  assert.equal(h.commits.at(-1).next.reset, false);
});


test("opt-in aim RTT follows real send and ACK handlers, rejects an unrelated ACK", () => {
  const h = harness(null, "fpsAimDiag=1"), ws = h.sockets[0];
  ws.open(); ws.message(snapshot(1)); ws.message(full());
  assert.equal(h.env.send({type:"player_control", actor_id:"a"}), true);
  const sequence = ws.sent.at(-1).input_seq;
  assert.ok(Number.isInteger(sequence) && sequence > 0);
  h.advance(11);
  ws.message({type:"ack",ok:true,command:"player_control", input_seq:sequence+1});
  assert.equal(h.env.fpsAimDiag.summary().ackRttMs.count,0);
  h.advance(12);
  ws.message({type:"ack",ok:true,command:"player_control", input_seq:sequence});
  assert.deepEqual(h.env.fpsAimDiag.summary().ackRttMs, {count:1,p50:23,p95:23,max:23});
});
