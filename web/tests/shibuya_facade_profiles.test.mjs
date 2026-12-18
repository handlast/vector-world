import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";
import {FACADE_PILOT,FACADE_PROFILES,facadeProfileFor} from "../previews/shibuya-scramble/facades/facade_profiles.js";

const layout=JSON.parse(readFileSync(new URL("../previews/shibuya-scramble/scramble_source_layout.json",import.meta.url),"utf8"));

test("each source corner key selects one distinct facade profile; other proxies stay gray",()=>{
  const keys=new Set(layout.buildings.map(b=>b.source_key));
  assert.equal(Object.keys(FACADE_PILOT).length,4);
  assert.equal(new Set(Object.values(FACADE_PILOT)).size,4);
  for(const key of Object.keys(FACADE_PILOT)){
    assert.ok(keys.has(key),key);
    assert.ok(facadeProfileFor(key));
    const parts=layout.buildings.filter(b=>b.source_key===key);
    assert.equal(new Set(parts.map(b=>b.height)).size,1);
  }
  assert.equal(facadeProfileFor("not-picked"),null);
});

test("facades reuse registry slots and the five surveyed path outlines are unmodified",()=>{
  for(const style of Object.values(FACADE_PROFILES)){
    assert.ok(style.pitch>0 && style.bay>0 && style.base>0);
    for(const field of ["wall","trim","glass","roof"]) assert.ok(Number.isInteger(style[field]) && style[field] <128 && style[field]>=0);
  }
  assert.equal(layout.marks.length,5);
  assert.ok(layout.marks.every(m=>m.road_overlap>=.99));
  assert.equal(layout.marks.find(m=>m.name==="斜穿主线").length,29.8);
});
