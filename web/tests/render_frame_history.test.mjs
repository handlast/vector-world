import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRenderFrameHistory} from '../arena/render_frame_history.js';

const stamp = (epoch=1, state_seq=8, terrain_version=2, expects_vector_frame=true) =>
  ({epoch, state_seq, terrain_version, expects_vector_frame});
const camera = () => ({matrixWorld:{elements:new Float32Array(16).fill(1)},
  projectionMatrix:{elements:new Float32Array(16).fill(2)}});
const draw = (h,id,c=camera()) => h.record(id,id*2,c,{width:640,height:360},'player');
const get = (h,id,segment=h.read().segment) => h.read({segment,render_frame_id:id});
const pair = (h,s,buf={}) => {h.wireState(s); h.state(s); h.wireVector(buf); h.vectorApplied(buf);};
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
test('reset and a changed epoch both isolate reused frame IDs; early binary cannot certify terrain', () => {
  const h=createRenderFrameHistory(), s=stamp(); pair(h,s); draw(h,4);
  const old=h.read().segment;
  const otherTab=createRenderFrameHistory(); pair(otherTab,stamp()); draw(otherTab,4);
  assert.equal(get(otherTab,4,old).status,'unknown_segment');
  h.reset(); const early={}; h.wireVector(early);
  h.state(stamp()); h.vectorApplied(early); draw(h,4);
  assert.equal(get(h,4,old).status,'unknown_segment'); assert.equal(get(h,4).frames[0].rendered_terrain_version,null);
  const second=h.read().segment; pair(h,stamp(2)); draw(h,4);
  assert.equal(get(h,4,second).status,'unknown_segment'); assert.equal(get(h,4).frames[0].epoch,2);
});
test('late, unstamped, missing and changed terrain remain unknown; unchanged terrain can persist', () => {
  const h=createRenderFrameHistory(); pair(h,stamp()); const next=stamp(1,9,2,false);
  h.wireState(next); h.state(next); draw(h,1); assert.equal(get(h,1).frames[0].terrain_alignment,'matched');
  const unsynced=stamp(1,10,3), buffer={}; h.wireState(unsynced); h.wireVector(buffer); h.state(unsynced); draw(h,2);
  assert.equal(get(h,2).frames[0].rendered_terrain_version,null);
  h.state(stamp(1,11,4)); h.vectorApplied(buffer); draw(h,3);
  assert.equal(get(h,3).frames[0].terrain_alignment,'unknown');
  h.state(undefined); draw(h,4,{matrixWorld:{elements:[NaN]}});
  const f=get(h,4).frames[0]; assert.equal(f.epoch,null); assert.equal(f.state_seq,null);
  assert.equal(f.camera.world,null); assert.equal(f.camera.projection,null);
  h.disconnect(); assert.equal(h.read().retained,0);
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

test('a missing binary between two expecting states cannot be silently attributed to the next state', () => {
  const h=createRenderFrameHistory(), a=stamp(), b=stamp(1,9,3);
  h.wireState(a); h.state(a); h.wireState(b); h.state(b); const late={};
  h.wireVector(late); h.vectorApplied(late); draw(h,1);
  assert.equal(get(h,1).frames[0].terrain_alignment,'unknown');
  h.disconnect(); pair(h,stamp(2)); draw(h,2); assert.equal(get(h,2).frames[0].terrain_alignment,'matched');
});
