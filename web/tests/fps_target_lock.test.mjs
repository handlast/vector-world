import test from "node:test";
import assert from "node:assert/strict";
import {selectFpsLockTarget, trackFpsLockTarget} from "../arena/fps_target_lock.js";

const player = {id:"player", faction:"gojo", hp:100, pos:[0,0,0], body_height:1.9, eye_height:1.64};
const enemy = (id, pos, extras={}) => ({id, faction:"sukuna", hp:100, pos, eye_height:1.64, ...extras});

test("acquires the opponent closest to the crosshair, not allies, dead or behind", () => {
  const center = enemy("center", [0,0,-16]);
  const others = [enemy("close", [2,0,-6]), enemy("far", [0,0,-60]), enemy("behind",[0,0,4]),
    enemy("dead",[0,0,-3],{hp:0}), enemy("ally",[0,0,-2],{faction:"gojo"}),player];
  assert.equal(selectFpsLockTarget(player, [...others, center],0,0), center);
  assert.equal(selectFpsLockTarget(player, others.slice(1),0,0), null);
});

test("retains a moving locked enemy beyond acquisition until it leaves the release radius", () => {
  const target = enemy("target", [10,0,-42]);
  assert.equal(selectFpsLockTarget(player,[target],0,0),null);
  const aim=trackFpsLockTarget(player,target,0,0,1/60);
  assert.ok(aim.yaw<0 && aim.yaw>-.24 && aim.pitch<0);
  assert.equal(trackFpsLockTarget(player,enemy("target",[0,0,-55]),0,0,.1),null);
  assert.equal(trackFpsLockTarget(player,{...target,hp:0},0,0,.1),null);
  assert.equal(trackFpsLockTarget(player,null,0,0,.1),null);
});

test("tracking crosses the yaw seam by the shortest arc", () => {
  const aim=trackFpsLockTarget(player,enemy("target",[.1,0,5]),Math.PI-.02,0,.025);
  assert.ok(aim.yaw>Math.PI-.02 && aim.yaw<Math.PI+.02);
});

test("a close crossing cannot snap a locked view, even after a late frame", () => {
  for (const hz of [60,144,240]) {
    let yaw=0, pitch=0;
    for (let i=0; i<hz; ++i) {
      const dt=i===0 ? .12 : 1/hz;
      const next=trackFpsLockTarget(player,enemy("cross",[.001,0,.3]),yaw,pitch,dt);
      assert.ok(Math.abs(next.yaw-yaw) <= 8*Math.min(dt,.05)+1e-10);
      assert.ok(Math.abs(next.pitch-pitch) <= 8*Math.min(dt,.05)+1e-10);
      ({yaw,pitch}=next);
    }
    assert.ok(Math.abs(yaw)>Math.PI-.01 && pitch<-.7);
  }
});
