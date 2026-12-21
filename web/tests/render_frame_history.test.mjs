import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRenderFrameHistory} from '../arena/render_frame_history.js';
import {TerrainApplyReceipt, TERRAIN_ENVELOPE_MAGIC} from '../arena/terrain_apply_receipt.js';

const stamp = (epoch=1, state_seq=8, terrain_version=2, expects_vector_frame=true) =>
  ({epoch, state_seq, terrain_version, expects_vector_frame,scene_id:"test_scene"});
const camera = () => ({matrixWorld:{elements:new Float32Array(16).fill(1)},
  projectionMatrix:{elements:new Float32Array(16).fill(2)}});
const scene='test_scene';
const links=new WeakMap();
const link = h => {
  if (!links.has(h)) links.set(h,new TerrainApplyReceipt());
  return links.get(h);
};
const draw = (h,id,c=camera()) => h.record(link(h).frame(id,scene),id*2,c,{width:640,height:360},'player');
const get = (h,id,segment=h.read().segment) => h.read({segment,render_frame_id:id});
const packet = (stamp,full=false) => {
  const raw=new ArrayBuffer(16+24+(full?16:0));
  new Uint32Array(raw).set([TERRAIN_ENVELOPE_MAGIC,stamp.epoch,stamp.state_seq,stamp.terrain_version,
    0x31434556,full?1:0,1,full?1:0,0,0]);
  return raw;
};
const state = (h,s) => {link(h).wireState(s,scene); link(h).state(s,scene);};
const apply = (h, raw, ok=true) => link(h).noteApply(link(h).receive(raw),scene,ok);
const pair = (h,s,full=true) => { state(h,s); apply(h,packet(s,full)); };
test('successive real draws from the same game state retain independent camera and draw IDs', () => {
  const h=createRenderFrameHistory(), c=camera(); pair(h,stamp());
  draw(h,10,c); c.matrixWorld.elements[0]=3; draw(h,12,c);
  const a=get(h,10).frames[0], b=get(h,12).frames[0];
  assert.equal(a.state_seq,b.state_seq); assert.equal(a.terrain_alignment,'matched');
  assert.equal(a.pixel_contribution,'not_measured'); assert.deepEqual(a.camera.viewport_px,[640,360]);
  assert.equal(a.camera.world[0],1); assert.equal(b.camera.world[0],3);
  b.camera.world[0]=999; assert.equal(get(h,12).frames[0].camera.world[0],3);
  assert.equal(get(h,11).status,'not_retained'); // missing draw must not use latest
});
test('reset, epoch, early binary and reused state identity stay fail closed', () => {
  const h=createRenderFrameHistory(), s=stamp(); pair(h,s); draw(h,4);
  const old=h.read().segment;
  const otherTab=createRenderFrameHistory(); pair(otherTab,stamp()); draw(otherTab,4);
  assert.equal(get(otherTab,4,old).status,'unknown_segment');
  h.reset(); link(h).boundary("restart_ack");
  apply(h,packet(s,true)); state(h,stamp(2)); draw(h,4);
  assert.equal(get(h,4,old).status,'unknown_segment');
  assert.equal(get(h,4).frames[0].rendered_terrain_version,null);
  const second=h.read().segment;
  apply(h,packet(stamp(2),true)); draw(h,5);
  assert.equal(get(h,5).frames[0].terrain_alignment,'matched');
  assert.equal(get(h,5,second).frames[0].epoch,2);
});
test('late, untagged, rejected, and missing states remain unknown; unchanged terrain can persist', () => {
  const h=createRenderFrameHistory(); pair(h,stamp()); const next=stamp(1,9,2,false);
  state(h,next); draw(h,1); assert.equal(get(h,1).frames[0].terrain_alignment,'matched');
  const v3=stamp(1,10,3); state(h,v3); draw(h,2);
  assert.equal(get(h,2).frames[0].terrain_provenance.reason,'waiting_for_vector');
  state(h,stamp(1,11,3,false)); apply(h,packet(v3)); draw(h,3);
  assert.equal(get(h,3).frames[0].terrain_alignment,'unknown');
  state(h,stamp(1,12,4)); apply(h,packet(stamp(1,12,4),true),false); draw(h,8);
  assert.equal(get(h,8).frames[0].terrain_provenance.reason,'vector_apply_rejected');
  state(h,undefined); draw(h,4,{matrixWorld:{elements:[NaN]}});
  const f=get(h,4).frames[0]; assert.equal(f.epoch,null); assert.equal(f.state_seq,null);
  assert.equal(f.camera.world,null); assert.equal(f.camera.projection,null);
  h.reset(); assert.equal(h.read().retained,0);
});
test('ring is bounded, time ranges have exclusive-segment evidence and explicit loss/limits', () => {
  const h=createRenderFrameHistory(); pair(h,stamp());
  for(let i=1;i<=300;i++) draw(h,i);
  const info=h.read(); assert.equal(info.retained,180); assert.equal(info.evicted,120);
  assert.equal(get(h,120).status,'not_retained'); assert.equal(get(h,121).status,'ok');
  const read=(a,b)=>h.read({segment:info.segment,from_ms:a,to_ms:b});
  const big=read(0,1200); assert.equal(big.frames.length,24); assert.equal(big.truncated,true);
  assert.equal(big.earlier_records_evicted,true); assert.equal(read(600,600).frames[0].render_frame_id,300);
  assert.equal(read(602,1).status,'invalid_query'); assert.equal(get(h,'last').status,'invalid_query');
});
test('only the ordinary successful draw records; disabled path does not evaluate capture args', () => {
  const arena=readFileSync(new URL('../anime_arena.js',import.meta.url),'utf8');
  assert.equal((arena.match(/frameHistory\?\.record\(/g)||[]).length,1);
  assert.match(arena,/route\.get\("frame_history"\) === "1" \? createRenderFrameHistory\(\) : null/);
  const animate=arena.slice(arena.indexOf('function animate()'),arena.indexOf('visualBench.tick(interval);',arena.indexOf('function animate()')));
  assert.match(animate,/if \(evidenceCaptureBusy \|\| evidenceQueue\) return;/);
  assert.match(animate,/renderArenaFrame\(\);\s*frameHistory\?\.record\(/);
  const src=readFileSync(new URL('../arena/render_frame_history.js',import.meta.url),'utf8');
  assert.doesNotMatch(src,/readPixels|toDataURL|requestAnimationFrame|WebSocket|\.render\(/);
});

test('missing delta, late/wrong, exact downstream delta cannot recover; named full snapshot can', () => {
  const h=createRenderFrameHistory(), a=stamp(), b=stamp(1,9,3), c=stamp(1,10,4), d=stamp(1,11,5);
  pair(h,a); state(h,b); state(h,c); apply(h,packet(b)); draw(h,1);
  assert.equal(get(h,1).frames[0].terrain_provenance.reason,'wrong_vector_identity');
  apply(h,packet(c)); draw(h,2);
  assert.equal(get(h,2).frames[0].rendered_terrain_version,null);
  pair(h,d); draw(h,3);
  assert.equal(get(h,3).frames[0].rendered_terrain_version,5);
});
test('a replayed packet, exact deltas only, wrong scene, and unstamped bytes', () => {
  const h=createRenderFrameHistory(), s=stamp(); pair(h,s);
  pair(h,stamp(1,9,3),false); draw(h,1);
  assert.equal(get(h,1).frames[0].rendered_terrain_version,3);
  apply(h,packet(stamp(1,9,3))); draw(h,2);
  assert.equal(get(h,2).frames[0].terrain_provenance.reason,'duplicate_or_unexpected_vector');
  const next=stamp(1,10,4); state(h,next);
  const t=link(h); t.noteApply(t.receive(packet(next,true)), 'wrong_scene',true);
  draw(h,3); assert.equal(get(h,3).frames[0].terrain_provenance.reason,'vector_state_or_scene_mismatch');
  apply(h,packet(stamp(1,99,9),true).slice(16));
  draw(h,4); assert.equal(get(h,4).frames[0].terrain_provenance.reason,'untagged_vector');
});

test('wire state from another scene cannot mint a receipt under current scene', () => {
  const h=createRenderFrameHistory(), s={...stamp(),scene_id:"other_scene"};
  pair(h,s); draw(h,1);
  assert.equal(get(h,1).frames[0].rendered_terrain_version,null);
});

test('envelope borrows identical backing bytes and does not copy the vec1 payload', () => {
  const h=createRenderFrameHistory(), s=stamp();
  state(h,s);
  const bytes=packet(s,true), parsed=link(h).receive(bytes);
  assert.equal(parsed.buffer,bytes);
  assert.equal(parsed.offset,16);
  assert.equal(parsed.header.byteOffset,16);
});
