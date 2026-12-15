import test from "node:test";
import assert from "node:assert/strict";
import {ownedBlue, availableFocus} from "../blue_focus_controls.js";
const field={owner:"gojo-1",kind:"blue_persistent",id:"blue-3",level:1,remaining:6};
const packet={director:{limitless_orbs:[{...field,kind:"red_homing"},field]}};
test("spectators, wrong actor and expired anchor cannot control another Blue",()=>{
  assert.equal(ownedBlue(packet,null),null); assert.equal(ownedBlue(packet,"gojo-2"),null);
  assert.equal(ownedBlue(packet,"gojo-1"),field);
  assert.equal(ownedBlue({director:{limitless_orbs:[{...field,remaining:0}]}},"gojo-1"),null);
});
test("only authoritative level, focus and cooldown enable live contextual controls",()=>{
  assert.equal(availableFocus(field,"softer"),false); assert.equal(availableFocus(field,"stronger"),true);
  assert.equal(availableFocus({...field,output_mode:"standby"},"stronger"),false);
  assert.equal(availableFocus({...field,level:3},"stronger"),false);
  assert.equal(availableFocus({...field,focus_mode:"ride"},"ride"),false);
  assert.equal(availableFocus({...field,cooldown:.2},"ride"),false);
  assert.equal(availableFocus({...field,remaining:.15},"ride"),false);
});

test("the locator measures the actual field, not setpoint, and does not mirror behind-camera anchors", async()=>{
  const {blueBearing}=await import("../blue_focus_controls.js");
  const p=[1,0,0,0,0,1];
  const hint=(x,y,z)=>blueBearing({x,y,z},p);
  assert.deepEqual(hint(0,0,-3.65),{left:50,top:50,arrow:"◇",distance:3.7});
  assert.equal(hint(5,0,1).arrow,"→");
  assert.equal(hint(-5,0,1).left,10);
  assert.equal(hint(0,0,1).arrow,"↓");
  assert.equal(hint(0,10,-1).arrow,"↑");
  assert.equal(hint(0,0,0).distance,0);
});
