import assert from "node:assert/strict";
import test from "node:test";
import { ArenaSceneFrames, isCompleteVectorSnapshot } from "../arena/vec1_scene_snapshot_gate.js";

const state = (scene_id, tick) => ({ scene_id, tick });
function vector({ flags = 1, coords = 2, entries = coords, actors = 0, total = 24 + (coords + actors) * 16 } = {}) {
  const packet = new ArrayBuffer(total);
  const header = new DataView(packet);
  for (const [index, value] of [0x31434556, flags, coords, entries, actors].entries()) header.setUint32(index * 4, value, true);
  return packet;
}

test("retains a new landscape until its full VEC1 arrives; regular snapshots do not wait", () => {
  const gate = new ArenaSceneFrames();
  const a = state("shibuya_crossing", 15);
  const b = state("shinjuku_ruins", 1);
  assert.equal(gate.stage(a, null, true), null);
  assert.equal(gate.take().snapshot, a);
  assert.deepEqual(gate.stage(state(a.scene_id, 16), a, true), { snapshot: state(a.scene_id, 16), reset: false });
  assert.equal(gate.stage(b, a, true), null);
  assert.equal(gate.pending.snapshot, b);
  const latest = state(b.scene_id, 2);
  assert.equal(gate.stage(latest, a, true), null);
  assert.deepEqual(gate.take(), { snapshot: latest, reset: true });
  assert.equal(gate.pending, null);
});

test("same-tick reset acknowledgement and same-scene reconnect both await a new board", () => {
  const gate = new ArenaSceneFrames();
  const a = state("shibuya_crossing", 1);
  assert.equal(gate.stage(a, null, true), null);
  gate.take();
  gate.expectRestart();
  assert.equal(gate.stage(a, a, true), null);
  assert.equal(gate.take().reset, true);
  gate.reconnect();
  assert.equal(gate.stage(state(a.scene_id, 3), a, true), null);
  assert.equal(gate.take().reset, true);
});

test("simple mode and fallback can commit JSON without lying about a full frame", () => {
  const gate = new ArenaSceneFrames();
  const a = state("shibuya_crossing", 1);
  assert.deepEqual(gate.stage(a, null, false), { snapshot: a, reset: true });
  gate.expectRestart();
  assert.equal(gate.stage(a, a, true), null);
  assert.deepEqual(gate.take(), { snapshot: a, reset: true });
  assert.deepEqual(gate.stage(state(a.scene_id, 2), a, true), { snapshot: state(a.scene_id, 2), reset: false });
});

test("full snapshots require intact magic/header/environment and actor bytes if declared", () => {
  assert.equal(isCompleteVectorSnapshot(vector()), true);
  assert.equal(isCompleteVectorSnapshot(vector({ flags: 3, actors: 7 })), true);
  assert.equal(isCompleteVectorSnapshot(vector({ flags: 0 })), false);
  assert.equal(isCompleteVectorSnapshot(vector({ coords: 0 })), false);
  assert.equal(isCompleteVectorSnapshot(vector({ coords: 2, entries: 0 })), false);
  assert.equal(isCompleteVectorSnapshot(vector({ total: 55 })), false);
  assert.equal(isCompleteVectorSnapshot(vector({ flags: 3, actors: 1, total: 56 })), false);
  const malformed = vector();
  new DataView(malformed).setUint32(0, 20, true);
  assert.equal(isCompleteVectorSnapshot(malformed), false);
});

test("a declared material tail must be complete before committing a new scene", () => {
  assert.ok(isCompleteVectorSnapshot(vector({ flags: 5, total: 58 })));
  assert.ok(isCompleteVectorSnapshot(vector({ flags: 7, actors: 1, total: 74 })));
  assert.equal(isCompleteVectorSnapshot(vector({ flags: 5, total: 57 })), false);
  assert.equal(isCompleteVectorSnapshot(vector({ flags: 7, actors: 1, total: 73 })), false);
  assert.equal(isCompleteVectorSnapshot(vector({ flags: 9, total: 58 })), false);
  assert.equal(isCompleteVectorSnapshot(vector({ flags: 13, total: 58 })), false);
});

test("Ward remount holds old ownership and orientation until full VEC1, without restarting", () => {
  const gate = new ArenaSceneFrames(), state = {scene_id:"shibuya_ward_2025", tick:17};
  gate.stage(state,null,true);
  gate.take();
  const layout = {scene_id:state.scene_id,tick:18,building_frames:{layout:"ward-rectangle-v1",generation:2}};
  assert.equal(gate.stage(layout,state,true),null);
  assert.equal(gate.stage({...state,tick:19},state,true),null);
  assert.equal(gate.pending.snapshot,layout);
  const commit = gate.take();
  assert.equal(commit.reset,false);
  assert.equal(commit.snapshot.building_frames.generation,2);
});
