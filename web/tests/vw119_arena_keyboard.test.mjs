import assert from "node:assert/strict";
import test from "node:test";
import vm from "node:vm";
import {readFileSync} from "node:fs";
import {arenaKey,isDuelKey} from "../fps_controls.js";
import {createKeybindingResolver,PRESET_APEX,legacyArenaKey} from "../keybinding_layout.js";

const arena = readFileSync(new URL("../anime_arena.js",import.meta.url),"utf8");
function fixture({mode="player",disconnected=false,loadout={},preset="gojo_satoru",apex=true}={}) {
  const calls=[], handlers={}, src=arena.slice(arena.indexOf('  window.addEventListener("keydown", (event) => {\n    const input'), arena.indexOf('  fpsUi.btn.addEventListener("click", togglePlayerFromGesture)'));
  assert.ok(src.includes('const hadShift'));
  const target={closest:()=>null};
  const apexKeys=apex?createKeybindingResolver(PRESET_APEX):null;
  const env={window:{addEventListener:(k,f)=>handlers[k]=f},apexKeys,legacyArenaKey,arenaKey,isDuelKey,freezeDiag:{isEnabled:()=>false},
    keyboardContext:()=>({cameraMode:mode,allowMovementChord:true,disconnectedRound:disconnected,fighterPreset:preset,vectorLoadout:loadout}),
    cameraMode:mode,disconnectedRound:disconnected,playerActorId:"owner",skillAB:{dock:{hidden:true}},ui:{promptDock:{hidden:true}},pressedKeys:new Set(),
    fpsInputEnabled:()=>true,sceneFramePending:()=>false,canControlBlue:()=>preset==="gojo_satoru"&&!loadout[1],canChargeSlash:()=>preset==="ryomen_sukuna",
    fpsYaw:0,fpsPitch:0,fpsSight:()=>({}),clearFpsInput(){apexKeys?.releaseAll();env.pressedKeys.clear();calls.push(["clear"])}
  };
  for(const k of ["traverseFps","beginBlue","endBlue","finishSlashHold","startSlashHold","castFpsSlot","fpsPrimaryAttack","sendPlayerShift","sendPlayerMovement","useRoundShortcut","cycleCameraMode","toggleVectorMode"])
    env[k]=(...a)=>calls.push([k,...a]);
  vm.runInNewContext(src,env);
  const fire=(type,code,extra={})=>handlers[type]({code,key:({Space:" ",ShiftLeft:"Shift",ShiftRight:"Shift",ControlLeft:"Control"}[code] ?? code.replace(/^(Key|Digit)/,"").toLowerCase()),target,preventDefault(){},...extra});
  return {env,calls,down:(...a)=>fire("keydown",...a),up:(...a)=>fire("keyup",...a)};
}
test("arena keyboard: native holds send only one accepted start/release across aliases",()=>{
  for(const [preset,start,finish] of [["gojo_satoru","beginBlue","endBlue"],["ryomen_sukuna","startSlashHold","finishSlashHold"]]){
    const f=fixture({preset});
    f.up("Digit1");f.down("KeyQ");f.down("Digit1");f.up("KeyQ");
    assert.equal(f.calls.filter(c=>c[0]===start).length,1); assert.equal(f.calls.filter(c=>c[0]===finish).length,0);
    f.up("Digit1");f.up("Digit1");
    assert.equal(f.calls.filter(c=>c[0]===finish).length,1);
  }
});
test("arena keyboard: all custom slots and Apex shortcuts hit existing actions; Ctrl+R never slides or resets",()=>{
  const f=fixture({loadout:Object.fromEntries([1,2,3,4,5].map(i=>[i,{id:i}]))});
  for(let i=1;i<=9;i++){f.down("Digit"+i);f.up("Digit"+i);}
  assert.deepEqual(f.calls.filter(c=>c[0]==="castFpsSlot").map(c=>c[1]),Array.from("123456789"));
  for(const code of ["KeyE","KeyC","KeyV","KeyQ","KeyZ"]){f.down(code);f.up(code);}
  assert.deepEqual(f.calls.filter(c=>c[0]==="traverseFps"),[["traverseFps","dash",0],["traverseFps","slide",0]]);
  assert.ok(f.calls.some(c=>c[0]==="fpsPrimaryAttack"));
  assert.deepEqual(f.calls.filter(c=>c[0]==="castFpsSlot").slice(-2),[["castFpsSlot","1"],["castFpsSlot","5"]]);
  f.calls.length=0; f.down("ControlLeft",{ctrlKey:true});f.down("KeyR",{ctrlKey:true});f.up("ControlLeft");assert.deepEqual(f.calls,[]);
  f.down("ControlLeft",{ctrlKey:true});f.up("ControlLeft");
  assert.deepEqual(f.calls,[["traverseFps","slide"]]);
});
test("arena keyboard: Ctrl movement in captured gameplay and alias release, IME/restart barriers",()=>{
  const f=fixture(); f.down("ControlLeft",{ctrlKey:true});f.down("KeyW",{ctrlKey:true});f.up("ControlLeft");
  assert.ok(f.env.pressedKeys.has("w")); assert.equal(f.calls.some(c=>c[0]==="traverseFps"),false);
  f.down("ShiftLeft");f.down("ShiftRight");f.up("ShiftLeft");assert.ok(f.env.pressedKeys.has("shift"));
  f.up("ShiftRight");assert.equal(f.env.pressedKeys.has("shift"),false);
  f.down("Escape");f.up("KeyW");assert.equal(f.env.pressedKeys.size,0);
  const g=fixture({disconnected:true});g.down("KeyQ");g.down("KeyN",{isComposing:true});g.down("KeyN",{shiftKey:true});g.down("KeyN",{repeat:true});assert.deepEqual(g.calls,[]);
  g.down("KeyN");assert.deepEqual(g.calls,[["useRoundShortcut","n"]]);
});
test("without opt-in Q/Z/V remain legacy, selector forwards only supported preset",()=>{
 const f=fixture({apex:false});f.down("KeyQ");f.down("KeyZ");f.down("KeyV");
 assert.deepEqual(f.calls,[["traverseFps","dash",0],["traverseFps","slide",0],["toggleVectorMode"]]);
 const html=readFileSync(new URL("../playtest.html",import.meta.url),"utf8");
 const fn=html.match(/match\.addEventListener\("submit", ([\s\S]+?)\n    \}\);/)[1]+"\n    }";
 for(const [opt,expected] of [["apex","apex"],["custom",null],["legacy",null]]) {
  let result; const c={params:new URLSearchParams({keyLayout:opt}),URL,URLSearchParams,match:{fighter:{value:"yuta"},play:{value:"1"}},location:{search:"",origin:"http://localhost",assign:u=>result=new URL(u)},wardMatchUrl:()=>"/?fighter=yuta&play=1",carryFpsAimOptions(){},diag:false,surfaceNormals:false};
  vm.runInNewContext("("+fn+")({preventDefault(){}})",c);assert.equal(result.searchParams.get("keyLayout"),expected);
 }
});
test("implicit camera takeover retains the first held skill physical owner for its release",()=>{
  const f=fixture({mode:"cinematic"});f.env.setCameraMode=mode=>{f.env.apexKeys.releaseAll();f.env.cameraMode=mode;};
  f.down("KeyQ");f.up("KeyQ");assert.equal(f.calls.filter(c=>c[0]==="beginBlue").length,1);
  assert.equal(f.calls.filter(c=>c[0]==="endBlue").length,1);
});
test("W+Shift -> Ctrl -> D+A; Ctrl-first; blur makes late releases harmless; typing N never restarts",()=>{
  for(const prefix of [["KeyW","ShiftLeft","ControlLeft"],["ControlLeft"]]){
    const f=fixture(); for(const c of prefix) f.down(c,{ctrlKey:c==="ControlLeft"});
    f.down("KeyD",{ctrlKey:true});f.down("KeyA",{ctrlKey:true});
    assert.ok(f.env.pressedKeys.has("d") && f.env.pressedKeys.has("a"));
    f.up("KeyD",{ctrlKey:true});assert.ok(!f.env.pressedKeys.has("d")&&f.env.pressedKeys.has("a"));
    f.env.clearFpsInput(); f.up("ControlLeft");f.up("KeyA");f.up("ShiftLeft");
    f.down("KeyN",{target:{closest:()=>({})}}); f.down("KeyN",{isComposing:true});
    assert.deepEqual([...f.env.pressedKeys],[]);assert.equal(f.calls.some(c=>["traverseFps","useRoundShortcut"].includes(c[0])),false);
  }
});
test("real dash handler carries the exact keyboard-edge sequence before send or buffering",()=>{
 const traverse=arena.slice(arena.indexOf("function traverseFps("),arena.indexOf("function sendPlayerShift("));
 for(const [apex,code] of [[true,"KeyE"],[false,"KeyQ"]]){
   const f=fixture({apex});const pending=[];
   f.env.state={actors:[{id:"owner",pos:[0,0,0]}]};f.env.fpsInput={axes:()=>({forward:0,strafe:0})};
   f.env.freezeDiag={isEnabled:()=>true,onKey:(type,k,ctx)=>{assert.equal(k,"q");assert.equal(ctx.physicalCode,code);return 91;}};
   f.env.sendFpsAction=command=>pending.push(command);
   vm.runInNewContext(traverse,f.env);
   f.down(code);assert.equal(pending[0].type,"player_traverse");assert.equal(pending[0].input_seq,91);
   f.env.traverseFps("dash");assert.equal("input_seq" in pending[1],false);
 }
});
