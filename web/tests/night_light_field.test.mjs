import assert from "node:assert/strict";
import { test } from "node:test";
import { performance } from "node:perf_hooks";
import {
  NightLightField,
  NIGHT_LIGHT_FIELD_GLSL,
  NIGHT_LIGHT_MAX_TILES,
  generateInferredTileEmitters, crossingSpillSources,
} from "../night_light_field.js";

test("default OFF allocates zero tiles, zero window buffers, and zero work", () => {
  const field = new NightLightField();
  assert.equal(field.enabled, false);
  assert.equal(field.tiles, null);
  assert.equal(field.windowData, null);
  assert.equal(field.updateFocus(0, 0), false);
  assert.deepEqual(field.sampleWorld(10, 0, 10), [0, 0, 0]);
  assert.equal(field.stats.memoryBytes, 0);
  assert.equal(field.stats.drawCallsAdded, 0);
  assert.equal(field.stats.pointLightsAdded, 0);
  assert.equal(field.getUniforms().uNightLightOriginSize[3], 0.0);
});

test("OFF -> ON -> OFF restores exact idle zero-buffer state and GLSL contract exists", () => {
  const field = new NightLightField({ enabled: false });
  field.setEnabled(true);
  assert.equal(field.updateFocus(0, 0), true);
  assert.ok(field.stats.memoryBytes > 0);
  assert.equal(field.getUniforms().uNightLightOriginSize[3], 1.0);
  field.setEnabled(false);
  assert.equal(field.tiles, null);
  assert.equal(field.windowData, null);
  assert.equal(field.stats.memoryBytes, 0);
  assert.equal(field.getUniforms().uNightLightOriginSize[3], 0.0);
  assert.match(NIGHT_LIGHT_FIELD_GLSL, /sampleNightLightField/);
});

test("chunk revisit is byte-identical and inferred emitters are explicitly labeled non-survey", () => {
  const emitters = generateInferredTileEmitters(0, 0);
  assert.ok(emitters.length > 0);
  assert.ok(emitters.every((e) => e.provenance === "inferred_non_survey"));

  const field = new NightLightField({ enabled: true });
  field.updateFocus(0, 0);
  const s1 = field.sampleWorld(16, 1.5, 16, 1.0, 0.0);
  // Swap far away and revisit
  field.updateFocus(900, 900);
  field.updateFocus(0, 0);
  const s2 = field.sampleWorld(16, 1.5, 16, 1.0, 0.0);
  assert.deepEqual(s1, s2);
});

test("height attenuation, interior suppression, and bounded LRU tile cache", () => {
  const field = new NightLightField({
    enabled: true,
    emitters: [
      { x: 10, y: 4, z: 10, r: 1, g: 0.7, b: 0.3, radius: 24, intensity: 1.0, kind: "streetlight", provenance: "authoritative" },
    ],
  });
  field.updateFocus(0, 0);
  const ground = field.sampleWorld(10, 0, 10, 1.0, 0.0);
  const highRoof = field.sampleWorld(10, 45, 10, 1.0, 0.0);
  const interior = field.sampleWorld(10, 0, 10, 1.0, 1.0);
  assert.ok(ground[0] > highRoof[0]);
  assert.ok(ground[0] > interior[0] * 3.0);

  // Stress LRU eviction across many tiles
  for (let i = 0; i < 40; i++) {
    field.updateFocus(i * 150, i * 150);
  }
  assert.ok(field.tiles.size <= NIGHT_LIGHT_MAX_TILES);
  assert.ok(field.stats.tileEvictions > 0);
  // Bounded memory: <= (16 tiles * 4 KiB) + (1 window 64*64*4 = 16 KiB) = 80 KiB
  assert.ok(field.stats.memoryBytes <= 16 * 4096 + 64 * 64 * 4);
});

test("texel centers and independent RGBA interpolation (not premultiplied filtering)", () => {
  const f=new NightLightField({enabled:true, strength:1, maxIntensity:1});
  f.updateFocus(0,0); f.windowData.fill(0);
  const n=f.windowGridSize, ix=n/2, iz=n/2, i=4*(n*iz+ix);
  f.windowData.set([255,0,0,0,0,0,255,255],i);
  const mx=f.windowOriginX+(ix+1)*f.cellSize, mz=f.windowOriginZ+(iz+.5)*f.cellSize;
  const soft=v=>v/(1+.35*v), expected=soft(.5*.5*.8);
  const c=f.sampleWorld(mx,0,mz);
  assert.ok(Math.abs(c[0]-expected)<1e-8 && c[1]===0 && Math.abs(c[2]-expected)<1e-8);
  assert.deepEqual(f.sampleWorld(mx-.5*f.cellSize,0,mz),[0,0,0]);
  assert.ok(Math.abs(f.sampleWorld(mx+.5*f.cellSize,0,mz)[2]-soft(.8))<1e-8);
});
test("nearby receiver continuous through a window recenter; far and teleported receivers dark", () => {
  const f=new NightLightField({enabled:true,emitters:[{x:65,z:0,r:1,g:0,b:0,radius:18}]});
  f.updateFocus(63.999,0);const a=f.sampleWorld(65,0,0);
  assert.ok(a[0]>.1); assert.equal(f.updateFocus(64.001,0),true);
  assert.deepEqual(f.sampleWorld(65,0,0),a);
  assert.deepEqual(f.sampleWorld(64.001+f.reach,0,0),[0,0,0]);
  f.updateFocus(300,0);assert.deepEqual(f.sampleWorld(65,0,0),[0,0,0]);
});
test("inferred lights anchored at crossing ends, indoor suppression preserves a courtyard", () => {
  const rect=(a,b)=>[[a,a],[a,b],[b,b],[b,a]];
  const base={bounds:[-128,-128,128,128],marks:[{points:[[0,4],[4,0],[14,10],[10,14]]}]};
  const emitters=crossingSpillSources(base);
  assert.deepEqual(emitters.map(e=>[e.x,e.z,e.provenance]),[[2,2,"inferred_non_survey"],[12,12,"inferred_non_survey"]]);
  const sample=buildings=>{const f=new NightLightField({enabled:true,emitters,layout:{...base,buildings}});
    f.updateFocus(0,0);return f.sampleWorld(2,0,2)[0];};
  const exterior=sample([]), interior=sample([{rings:[rect(-16,16)]}]);
  assert.ok(exterior>.1 && interior<exterior*.3);
  assert.equal(sample([{rings:[rect(-16,16),rect(-4,8)]}]),exterior);
});
test("timing samples exercise nonzero in-window receivers, separately from cheap misses", () => {
  const field = new NightLightField({enabled:true,emitters:[{x:0,z:0,radius:24}]});
  const b=[], internal=[],miss=[], sample=(arr,fn)=>{const start=performance.now(),res=fn();arr.push(performance.now()-start);return res;};
  for(let i=0;i<110;i++) sample(b,()=>field.updateFocus(i*128,0));
  field.updateFocus(0,0);
  for(let i=0;i<500;i++){
    assert.ok(sample(internal,()=>field.sampleWorld((i%13)-6,1,(i%9)-4))[0]>0);
    assert.deepEqual(sample(miss,()=>field.sampleWorld(300+i,1,0)),[0,0,0]);
  }
  const describe=arr=>{const s=arr.toSorted((a,b)=>a-b);return [50,95,99,100].map(p=>s[Math.ceil(s.length*p/100)-1].toFixed(5));};
  console.log("field only: cold updated windows n=100 / true lookups n=500 / distant misses n=500; p50/p95/p99/max ms:",
              describe(b.slice(10)),describe(internal),describe(miss));
});
