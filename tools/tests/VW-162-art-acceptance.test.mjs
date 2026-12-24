import test from "node:test";
import assert from "node:assert/strict";
import {
  BASELINE_METADATA,
  REQUIRED_RUBRIC_IDS,
  createBlankTemplate,
  validateAcceptanceRecord,
} from "../VW-162-art-acceptance.mjs";

test("blank VW-162 template is schema-valid and honestly marked WAIT_INPUT/UNTESTED", () => {
  const tpl = createBlankTemplate();
  const res = validateAcceptanceRecord(tpl);
  assert.equal(res.ok, true);
  assert.equal(res.summary.status, "WAIT_INPUT");
  assert.equal(res.summary.timing_unit, "ms");
  assert.equal(res.errors.length, 0);
  assert.equal(tpl.baseline.base_commit, BASELINE_METADATA.base_commit);
  assert.equal(tpl.baseline.vw150_reversible_flag, "twFinish=0");
});

test("rejects forbidden FPS metric keys (enforces ms-only)", () => {
  const tpl = createBlankTemplate();
  tpl.tracks.gpu_ms.avg_fps = 120;
  const res = validateAcceptanceRecord(tpl);
  assert.equal(res.ok, false);
  assert.ok(res.errors.some((e) => e.includes("FPS")));
});

test("allows fpsAim flag name without false positive FPS rejection", () => {
  const tpl = createBlankTemplate();
  tpl.handoff_separation.engine_constraints.push("fpsAim=1 可选");
  const res = validateAcceptanceRecord(tpl);
  assert.equal(res.ok, true);
});

test("rejects exposing internal experimental templates or pre-locking style", () => {
  const tpl1 = createBlankTemplate();
  tpl1.handoff_separation.internal_templates_exposed = true;
  assert.equal(validateAcceptanceRecord(tpl1).ok, false);

  const tpl2 = createBlankTemplate();
  tpl2.handoff_separation.style_prelocked = true;
  assert.equal(validateAcceptanceRecord(tpl2).ok, false);

  const tpl3 = createBlankTemplate();
  tpl3.handoff_separation.art_freedom.push("参考 tw_preview_roles 样式");
  assert.equal(validateAcceptanceRecord(tpl3).ok, false);
});

test("rejects claiming reference image or design mockup as runtime visual proof", () => {
  const tpl = createBlankTemplate();
  tpl.tracks.visual.evidence_type = "reference_image";
  tpl.tracks.visual.status = "PASS";
  const res = validateAcceptanceRecord(tpl);
  assert.equal(res.ok, false);
  assert.ok(res.errors.some((e) => e.includes("reference_image")));

  const tpl2 = createBlankTemplate();
  tpl2.workflow_stages.reference_selection.claimed_as_runtime_evidence = true;
  assert.equal(validateAcceptanceRecord(tpl2).ok, false);
});

test("rejects playability PASS or GPU PASS without live verification", () => {
  const tpl = createBlankTemplate();
  tpl.tracks.gpu_ms.status = "PASS";
  tpl.tracks.gpu_ms.live_browser_verified = false;
  assert.equal(validateAcceptanceRecord(tpl).ok, false);

  const tpl2 = createBlankTemplate();
  tpl2.tracks.playability.status = "PASS";
  tpl2.tracks.playability.live_input_verified = true;
  assert.equal(validateAcceptanceRecord(tpl2).ok, false);
});

test("enforces all 6 rubric dimensions and objective metric when PASS", () => {
  const tpl = createBlankTemplate();
  for (const id of REQUIRED_RUBRIC_IDS) {
    assert.ok(tpl.rubric[id]);
  }
  tpl.rubric.near_window_edge.status = "PASS";
  const res = validateAcceptanceRecord(tpl);
  assert.equal(res.ok, false);
  assert.ok(res.errors.some((e) => e.includes("objective_metric")));
});

test("counterfeit all-PASS record rejects missing evidence, wrong baseline, URL, and negative timing",()=>{
 const r=createBlankTemplate();
 for(const x of [...Object.values(r.workflow_stages),...Object.values(r.tracks),...Object.values(r.rubric)])x.status="PASS";
 r.tracks.gpu_ms.live_browser_verified=true;r.tracks.playability.live_input_verified=true;
 for(const x of Object.values(r.rubric))x.objective_metric="";
 r.baseline.base_commit="wrong";r.baseline.vw150_tw_finish_default_ward=false;
 r.tracks.cpu_ms.p95_ms=-99;
 r.workflow_stages.live_playtest_comparison.url_baseline="https://example.com/";
 const out=validateAcceptanceRecord(r);
 assert.equal(out.ok,false);assert.equal(out.summary.status,"FAIL");
 assert.ok(out.errors.some(x=>x.includes("base_commit")));
 assert.ok(out.errors.some(x=>x.includes("URLs")));
 assert.ok(out.errors.some(x=>x.includes("non-negative")));
 assert.ok(out.errors.some(x=>x.includes("artifact references")));
});
test("route must be exact real Ward and only change switch; partial failure is not success",()=>{
 for(const url of [
  "/tw-buildings/city/?twFinish=0",
  "/?scene=shibuya_ward_2025&fighter=gojo&play=1&twFinish=0&twFinish=1",
  "/?scene=shibuya_ward_2025&fighter=yuta&play=1&twFinish=0&twPreset=night",
  "/?scene=shibuya_ward_2025&fighter=gojo&play=1&twFinish=0&twPreset=night&fake=1",
 ]){const r=createBlankTemplate();r.workflow_stages.live_playtest_comparison.url_baseline=url;assert.equal(validateAcceptanceRecord(r).ok,false);}
 const r=createBlankTemplate();r.tracks.visual.status="FAIL";assert.equal(validateAcceptanceRecord(r).ok,false);
});
test("a structurally complete self-report can only be READY_REVIEW, never PASS",()=>{
 const r=createBlankTemplate(), ref=kind=>({kind,path:"not-verified.bin",sha256:"a".repeat(64),bytes:10});
 const [i,s,c,l]=Object.values(r.workflow_stages);
 Object.assign(i,{status:"PASS",artifacts:[ref("design_note")]});
 Object.assign(s,{status:"PASS",sources:[{url:"https://example.com",observation:"example",claimed_as_runtime_evidence:false}]});
 Object.assign(c,{status:"PASS",component_id:"id",geometry_input_sha256:"b".repeat(64),artifacts:[ref("geometry_log")]});
 Object.assign(l,{status:"PASS",live_browser_verified:true,camera_id:"camera",viewport:"1280x720",capture_id:"capture",rollback_capture_id:"rollback",artifacts:[ref("browser_capture")]});
 Object.assign(r.tracks.geometry,{status:"PASS",evidence_type:"geometry_collision_log",artifacts:[ref("geometry_log"),ref("collision_log")]});
 Object.assign(r.tracks.visual,{status:"PASS",evidence_type:"live_browser_capture",artifacts:[ref("browser_capture")]});
 for(const key of ["cpu_ms","gpu_ms"])Object.assign(r.tracks[key],{status:"PASS",sample_count:10,device:"device",method:"test",p50_ms:1,p95_ms:2,p99_ms:3,max_ms:4,artifacts:[ref(key==="cpu_ms"?"cpu_trace":"gpu_timer_trace")]});
 Object.assign(r.tracks.gpu_ms,{live_browser_verified:true,timing_source:"gpu_timer_query",hardware_verified:true});
 Object.assign(r.tracks.playability,{status:"PASS",live_input_verified:true,artifacts:[ref("live_input_trace")]});
 for(const item of Object.values(r.rubric))Object.assign(item,{status:"PASS",objective_metric:{value:1,method:"measure",unit:"count"},subjective_score:3,artifacts:[ref("browser_capture")]});
 const result=validateAcceptanceRecord(r);assert.equal(result.ok,true,JSON.stringify(result.errors));assert.equal(result.summary.status,"READY_REVIEW");assert.equal(result.summary.evidence_verified,false);
});
