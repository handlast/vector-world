import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {registerHooks} from "node:module";
registerHooks({resolve(name, context, next){
  if (name === "three") return {url:new URL("../vendor/three/build/three.module.min.js",import.meta.url).href,shortCircuit:true};
  return next(name,context);
}});
const {indexScrambleOwners, ScrambleBattleLod} = await import("../arena/shibuya_scramble_battle_lod.js");
const {computePartFingerprint} = await import("../previews/shibuya-scramble/facades/part_fingerprint_browser.js");
const layout = JSON.parse(readFileSync(new URL("../previews/shibuya-scramble/scramble_source_layout.json",import.meta.url)));
const floor = 78*74;
const manifest = {tile:2, floor_y:-.28, floor_count:floor, parts:[...layout.buildings].reverse().map((b,i)=>({
  part_id:computePartFingerprint(b), source_key:b.source_key, start:floor+i*2, stop:floor+i*2+2,
}))};
const count = floor + 2*manifest.parts.length + 1;

test("server spans match stable identities, reject stale geometry, overlaps and source mismatch", () => {
  const index = indexScrambleOwners(layout,manifest,count);
  assert.equal(index.owner[floor],22);
  assert.equal(index.owner[count-1],-1);
  for(const edit of [{start:0},{source_key:"other"},{part_id:"unknown"}, {stop:count+1}]){
    const stale = structuredClone(manifest);
    Object.assign(stale.parts[1],edit);
    assert.throws(()=>indexScrambleOwners(layout,stale,count),/Invalid survey ownership/);
  }
});

test("only the affected owner and floor tile reveal VEC1 until restoration; source slots stay unchanged", () => {
  const layer = {posArray:new Float32Array(count*3), materialArray:new Uint16Array(count),
    colorArray:new Uint8Array(count*4).fill(51)};
  const lod = new ScrambleBattleLod(layer);
  lod.reset(manifest);
  for(let i=0; i<floor;i++)layer.posArray[3*i+1]=-.28;
  layer.surveyCovered = new Uint8Array(count);
  lod.original = {pos:layer.posArray.slice(),mat:layer.materialArray.slice(),color:new Uint32Array(layer.colorArray.buffer).slice()};
  lod.buildings = layout.buildings.map(()=>({visible:true}));
  lod.index = indexScrambleOwners(layout,manifest,count);
  lod.texture = {image:{data:new Uint8Array(floor)}};
  lod.refresh(null);
  assert.deepEqual(lod.diagnostics.exposed,[]);
  assert.equal(layer.surveyCovered[count-1],0);
  layer.materialArray[floor+1]=1024;
  layer.posArray[7]=-1;
  lod.refresh([floor+1,2]);
  assert.deepEqual(lod.diagnostics.exposed,[manifest.parts[0].part_id]);
  assert.equal(lod.buildings[22].visible,false);
  assert.equal(lod.buildings[21].visible,true);
  assert.equal(lod.texture.image.data[2],255);
  assert.equal(lod.texture.image.data[1],0);
  assert.deepEqual([...layer.surveyCovered.slice(floor,floor+4)],[0,0,1,1]);
  assert.deepEqual(new Uint32Array(layer.colorArray.buffer),lod.original.color);
  layer.posArray[7]=-.28;
  layer.materialArray[floor+1]=0;
  lod.refresh([2,floor+1]);
  assert.deepEqual(lod.diagnostics.exposed,[]);
  assert.equal(lod.texture.image.data[2],0);
});

test("cold furnace soot darkens intact street paint without pretending terrain shifted", () => {
  const layer = {posArray:new Float32Array(count*3), materialArray:new Uint16Array(count),
    colorArray:new Uint8Array(count*4).fill(51)};
  for(let i=0; i<floor;i++)layer.posArray[3*i+1]=-.28;
  const lod = new ScrambleBattleLod(layer);
  lod.reset(manifest);
  lod.original = {pos:layer.posArray.slice(),mat:layer.materialArray.slice(),color:new Uint32Array(layer.colorArray.buffer).slice()};
  lod.buildings = layout.buildings.map(()=>({visible:true}));
  lod.index = indexScrambleOwners(layout,manifest,count);
  layer.surveyCovered = new Uint8Array(count);
  lod.texture = {image:{data:new Uint8Array(floor)}};
  lod.sootTexture = {image:{data:new Uint8Array(floor)}};
  layer.materialArray[3] = (1 << 12) | (4 << 7) | 115;
  layer.colorArray[12] = 11;
  lod.refresh(null);
  assert.equal(lod.sootTexture.image.data[3],255);
  assert.equal(lod.texture.image.data[3],0);
  assert.equal(layer.surveyCovered[3],1);
  layer.posArray[3*3+1] -= .4;
  lod.refresh([3]);
  assert.equal(lod.sootTexture.image.data[3],0);
  assert.equal(lod.texture.image.data[3],255);
  assert.equal(layer.surveyCovered[3],0);
});
