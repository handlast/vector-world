import test from "node:test";
import assert from "node:assert/strict";
import {createFreezeDiag} from "../freeze_diag.js";

const actor = "gojo", ctx = { actor, fpsEnabled:true, camera:"player", pos:[0,0,0], playerControlled:true };
const walk = {type:"player_control", continuous_walk:true, actor_id:actor, forward:1};
function setup() {
  const d = createFreezeDiag(true);
  const k = d.onKey("keydown","w",ctx);
  const input_seq = d.attachSend(walk,ctx);
  assert.equal(input_seq,k);
  const ack={input_seq,actor,ok:true,tick:40,diag_round:1};
  const state={tick:41,diag_walk:{input_seq,actor,round:1,displacement_m:0.25}};
  const moved={...ctx,pos:[0.25,0,0]};
  const trace=()=>d.dump().input_traces.find(t=>t.input_seq===k);
  return {d,ack,state,moved,trace};
}
test("old movement and rejected inputs never gain first-motion or latency",()=>{
  const {d,ack,state,moved,trace}=setup();
  d.onStateFrame({tick:39},moved);
  d.onStateFrame(state,moved);
  d.onAck({...ack,ok:false,reason:"cast_busy"});
  d.onStateFrame(state,moved);
  assert.equal(trace().t_first_move,null);
  assert.equal(d.dump().summary.input_to_move_ms.n,0);
});
test("only the matching accepted movement/actor/round and later state tick count once",()=>{
  const {d,ack,state,moved,trace}=setup();
  d.onAck(ack);
  d.onStateFrame({tick:41},moved); // e.g. knockback
  for(const fields of [{actor:"other"},{round:2},{input_seq:2},{displacement_m:0}]){
    d.onStateFrame({...state,diag_walk:{...state.diag_walk,...fields}},moved);
  }
  d.onStateFrame({...state,tick:40},moved);
  d.onStateFrame(state,{...moved,actor:"other"});
  assert.equal(trace().t_first_move,null);
  d.onStateFrame(state,moved);
  assert.equal(trace().tick_moved,41);
  assert.equal(d.dump().summary.input_to_move_ms.n,1);
  d.onStateFrame({...state,tick:42},moved);
  assert.equal(trace().tick_moved,41);
});
test("held-key sends cannot grow the index or invent key-down latency; late ACK is ignored",()=>{
  const {d,ack,moved}=setup();
  for(let i=0;i<3000;i++) d.attachSend(walk,ctx);
  const dump=d.dump(), id=dump.input_traces.at(-1).input_seq;
  assert.ok(dump.input_traces.length<=160);
  assert.equal(dump.indexed_traces,dump.input_traces.length);
  d.onAck(ack);
  d.onAck({...ack,input_seq:id});
  d.onStateFrame({tick:43,diag_walk:{input_seq:id,actor,round:1,displacement_m:.25}},moved);
  assert.equal(d.dump().summary.send_to_move_ms.n,1);
  assert.equal(d.dump().summary.input_to_move_ms.n,0);
});
test("round/socket boundary disarms pending traces and an old actor's key cannot be reused",()=>{
  const {d,ack,state,moved,trace}=setup();
  d.onAck(ack);
  d.boundary();
  d.onStateFrame(state,moved);
  assert.equal(trace().t_first_move,null);
  const k=d.onKey("keydown","w",{...ctx,actor:"other"});
  assert.notEqual(d.attachSend(walk,ctx),k);
});
