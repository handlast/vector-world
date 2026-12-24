#!/usr/bin/env node
/**
 * VW-162 Standalone Frontend Handoff & Art Acceptance Validator
 * Zero external dependencies. Read-only validation tool.
 * Enforces: ms-only timing (forbids FPS), separation of engine constraints vs art freedom,
 * reference-vs-runtime honesty, no internal template leaks, and 6-item rubric completeness.
 */
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

export const VALID_STATUSES = Object.freeze([
  "PASS",
  "FAIL",
  "UNTESTED",
  "UNKNOWN",
  "WAIT_INPUT",
]);

export const REQUIRED_RUBRIC_IDS = Object.freeze([
  "near_window_edge",
  "facade_no_fake_grid",
  "distant_silhouette",
  "night_clarity",
  "entrance_readability",
  "resource_delta",
]);

export const REQUIRED_WORKFLOW_STAGES = Object.freeze([
  "independent_ideation",
  "reference_selection",
  "same_component_input_check",
  "live_playtest_comparison",
]);

export const REQUIRED_TRACKS = Object.freeze([
  "geometry",
  "visual",
  "cpu_ms",
  "gpu_ms",
  "playability",
]);

const INTERNAL_TEMPLATE_PATTERNS = [
  /tw_preview_roles/i,
  /tw-form-capture/i,
  /tw_form_egl/i,
  /internal_experiment_template/i,
  /internal_tw_sample/i,
  /previews\/shibuya-scramble/i,
];

export const BASELINE_METADATA = Object.freeze({
  base_commit: "6b2baf162e0a1d8c781e02e47cd035f457ffc820",
  previous_commit: "b5661328dafdc4f80858f48e9b88ac65c2ec20ac",
  vw150_tw_finish_default_ward: true,
  vw150_reversible_flag: "twFinish=0",
  allowed_tw_presets: Object.freeze(["night", "dusk", "day"]),
  timing_unit: "ms",
});

export function createBlankTemplate() {
  return {
    schema: "VW-162-art-acceptance/v1",
    task_id: "VW-162",
    baseline: { ...BASELINE_METADATA, allowed_tw_presets: [...BASELINE_METADATA.allowed_tw_presets] },
    handoff_separation: {
      engine_constraints_verified: false,
      engine_constraints_scope: "STATIC_BASELINE_ONLY",
      style_prelocked: false,
      internal_templates_exposed: false,
      engine_constraints: [
        "后端决定几何、碰撞、命中与破坏；前端仅表现结果",
        "shibuya_ward_2025 默认 twFinish=1，必须保留 twFinish=0 回退路径",
        "twPreset 仅允许 night / dusk / day，不把补光宣称为真实 GI",
        "所有耗时统一以 ms 记录，禁止使用 FPS",
      ],
      art_freedom: [
        "自由决定入口尺度、立面节奏、楼层比例、退台与天际线",
        "自由选择低成本夜景材质与光色策略",
        "按 VW-157 / VW-158 自行取舍现实参考案例",
      ],
    },
    workflow_stages: {
      independent_ideation: { status: "WAIT_INPUT", note: "等待独立构思（不提供内部样板）" },
      reference_selection: {
        status: "WAIT_INPUT",
        sources: [],
        vw157_ref: "tasks/VW-157-urban-independent-architecture-reference.md",
        vw158_ref: "tasks/VW-158-urban-material-light-art-reference.md",
        claimed_as_runtime_evidence: false,
      },
      same_component_input_check: {
        status: "UNTESTED",
        component_id: "",
        preset: "night",
        compare_tw_finish_off_vs_on: true,
      },
      live_playtest_comparison: {
        status: "UNTESTED",
        camera_id: "",
        viewport: "",
        url_baseline: "/?scene=shibuya_ward_2025&fighter=gojo&play=1&twFinish=0&twPreset=night",
        url_candidate: "/?scene=shibuya_ward_2025&fighter=gojo&play=1&twFinish=1&twPreset=night",
        live_browser_verified: false,
      },
    },
    tracks: {
      geometry: { status: "UNTESTED", evidence_type: "none", note: "待同一构件输入校验" },
      visual: { status: "UNTESTED", evidence_type: "none", note: "待 /playtest 同机位实机对照" },
      cpu_ms: { status: "UNTESTED", unit: "ms", p50_ms: null, p95_ms: null, p99_ms: null, max_ms: null },
      gpu_ms: { status: "UNTESTED", unit: "ms", live_browser_verified: false, p50_ms: null, p95_ms: null, p99_ms: null, max_ms: null },
      playability: { status: "UNTESTED", live_input_verified: false, note: "待实际玩家入口测试" },
    },
    rubric: Object.fromEntries(
      REQUIRED_RUBRIC_IDS.map((id) => [
        id,
        {
          status: "UNTESTED",
          objective_metric: null,
          subjective_score: null,
          note: "",
        },
      ]),
    ),
  };
}

function collectForbiddenFpsKeys(obj, prefix = "", hits = []) {
  if (!obj || typeof obj !== "object") return hits;
  if (Array.isArray(obj)) {
    obj.forEach((item, idx) => collectForbiddenFpsKeys(item, `${prefix}[${idx}]`, hits));
    return hits;
  }
  for (const [k, v] of Object.entries(obj)) {
    const p = prefix ? `${prefix}.${k}` : k;
    if (/fps|frames.?per.?second/i.test(k) && !/^fpsAim(?:Diag)?$/i.test(k)) {
      hits.push(p);
    }
    collectForbiddenFpsKeys(v, p, hits);
  }
  return hits;
}

function collectInternalTemplateLeaks(obj, prefix = "", hits = []) {
  if (typeof obj === "string") {
    for (const re of INTERNAL_TEMPLATE_PATTERNS) {
      if (re.test(obj)) {
        hits.push(`${prefix} matched ${re}`);
      }
    }
    return hits;
  }
  if (!obj || typeof obj !== "object") return hits;
  if (Array.isArray(obj)) {
    obj.forEach((item, idx) => collectInternalTemplateLeaks(item, `${prefix}[${idx}]`, hits));
    return hits;
  }
  for (const [k, v] of Object.entries(obj)) {
    const p = prefix ? `${prefix}.${k}` : k;
    collectInternalTemplateLeaks(v, p, hits);
  }
  return hits;
}

export function validateAcceptanceRecord(record) {
  const errors = [];
  const warnings = [];

  if (!record || typeof record !== "object") {
    return { ok: false, errors: ["Record must be a JSON object."], warnings, summary: { status: "FAIL" } };
  }

  if (record.schema !== "VW-162-art-acceptance/v1") {
    errors.push(`Invalid schema: expected "VW-162-art-acceptance/v1", got ${JSON.stringify(record.schema)}`);
  }

  // 1. Forbidden FPS keys (enforce ms-only timing)
  const fpsHits = collectForbiddenFpsKeys(record);
  if (fpsHits.length > 0) {
    errors.push(`Forbidden FPS metric key(s) detected (use ms only): ${fpsHits.join(", ")}`);
  }

  // 2. Internal experimental template leak guard
  if (record.handoff_separation?.internal_templates_exposed === true) {
    errors.push("internal_templates_exposed must be false: do not show internal experimental templates to the frontend model.");
  }
  if (record.handoff_separation?.style_prelocked === true) {
    errors.push("style_prelocked must be false: do not prescribe style before independent ideation.");
  }
  const leakHits = collectInternalTemplateLeaks(record);
  if (leakHits.length > 0) {
    errors.push(`Internal experimental template leak in handoff_separation: ${leakHits.join("; ")}`);
  }

  if (!record.handoff_separation || record.handoff_separation.internal_templates_exposed !== false ||
      record.handoff_separation.style_prelocked !== false) errors.push("handoff separation requires explicitly false flags");
  // 3. Baseline integrity
  if (!record.baseline || record.baseline.timing_unit !== "ms") {
    errors.push("baseline.timing_unit must be 'ms'.");
  }
  if (record.baseline && record.baseline.vw150_reversible_flag !== "twFinish=0") {
    errors.push("baseline.vw150_reversible_flag must be 'twFinish=0'.");
  }

  for (const [k,v] of Object.entries(BASELINE_METADATA)) {
    if (JSON.stringify(record.baseline?.[k])!==JSON.stringify(v)) errors.push("baseline."+k+" mismatch");
  }
  if (record.task_id!=="VW-162") errors.push("task_id must be VW-162");
  const text=v=>typeof v==="string" && v.trim().length>0;
  const positive=v=>Number.isFinite(v)&&v>0;
  const evidence=(obj,label,kindList)=>{
    if (obj?.status!=="PASS") return;
    if (!Array.isArray(obj.artifacts) || !obj.artifacts.length || obj.artifacts.some(a=>
      !a || !text(a.path) || !/^[a-f0-9]{64}$/i.test(a.sha256||"") || !Number.isInteger(a.bytes)||a.bytes<=0||
      !kindList.includes(a.kind))) errors.push(label+" PASS requires artifact references (path, sha256, bytes, kind)");
  };
  // 4. Workflow stages
  const ws = record.workflow_stages || {};
  for (const stage of REQUIRED_WORKFLOW_STAGES) {
    if (!ws[stage] || !VALID_STATUSES.includes(ws[stage].status)) {
      errors.push(`Missing or invalid workflow_stages.${stage}.status`);
    }
  }
  if (ws.reference_selection?.claimed_as_runtime_evidence === true) {
    errors.push("reference_selection cannot be claimed as runtime evidence.");
  }

  const live=ws.live_playtest_comparison;
  // Validate fixed actual live public entry, not a gallery. Candidate and baseline vary only twFinish.
  const checkURL=(raw,flag)=>{
    try {
      if(typeof raw!=="string"||!raw.startsWith("/?"))return null;
      const u=new URL(raw,"http://localhost");
      if(u.origin!=="http://localhost"||u.pathname!=="/"||u.hash||u.searchParams.get("scene")!=="shibuya_ward_2025"||
        u.searchParams.get("play")!=="1"||!["gojo","sukuna","yuta"].includes(u.searchParams.get("fighter"))||
        u.searchParams.get("twFinish")!==flag||
        !BASELINE_METADATA.allowed_tw_presets.includes(u.searchParams.get("twPreset")||"night")) return null;
      const seen=new Set();for(const k of u.searchParams.keys()){if(seen.has(k))return null;seen.add(k);}
      u.searchParams.delete("twFinish");u.searchParams.sort();return u.search;
    }catch{return null;}
  };
  const u0=checkURL(live?.url_baseline,"0"),u1=checkURL(live?.url_candidate,"1");
  if(!u0||!u1||u0!==u1)errors.push("live_playtest_comparison URLs must be same real Ward input except twFinish=0/1");
  if(ws.independent_ideation?.status==="PASS") evidence(ws.independent_ideation,"independent_ideation",["design_note"]);
  if(ws.reference_selection?.status==="PASS"){
    if(!Array.isArray(ws.reference_selection.sources)||!ws.reference_selection.sources.length||
      ws.reference_selection.sources.some(r=>!r||!text(r.url)||!/^https?:\/\//.test(r.url)||!text(r.observation)||
       r.claimed_as_runtime_evidence!==false))errors.push("reference_selection PASS needs source URL, observation and explicit non-runtime label");
  }
  if(ws.same_component_input_check?.status==="PASS"){
    const c=ws.same_component_input_check;
    if(!text(c.component_id)||!BASELINE_METADATA.allowed_tw_presets.includes(c.preset)||c.compare_tw_finish_off_vs_on!==true||
       !/^[a-f0-9]{64}$/i.test(c.geometry_input_sha256||""))errors.push("same_component_input_check PASS needs component identity and input hash");
    evidence(c,"same_component_input_check",["geometry_log"]);
  }
  if(live?.status==="PASS"){
    if(live.live_browser_verified!==true||!text(live.camera_id)||!text(live.viewport)||
       !text(live.capture_id)||!text(live.rollback_capture_id))errors.push("live comparison PASS requires camera, viewport, received capture and rollback IDs");
    evidence(live,"live_playtest_comparison",["browser_capture","browser_trace","pixel_diff"]);
    if(![ws.independent_ideation,ws.reference_selection,ws.same_component_input_check].every(x=>x?.status==="PASS"))errors.push("live comparison PASS requires preceding stages");
  }
  // 5. Tracks separation & honesty
  const tracks = record.tracks || {};
  for (const t of REQUIRED_TRACKS) {
    if (!tracks[t] || !VALID_STATUSES.includes(tracks[t].status)) {
      errors.push(`Missing or invalid tracks.${t}.status`);
    }
  }
  if (tracks.visual?.evidence_type === "reference_image" || tracks.visual?.evidence_type === "design_mockup") {
    if (tracks.visual.status === "PASS") {
      errors.push("tracks.visual cannot PASS with only reference_image or design_mockup evidence.");
    }
  }
  if (tracks.cpu_ms && tracks.cpu_ms.unit !== "ms") {
    errors.push("tracks.cpu_ms.unit must be 'ms'.");
  }
  if (tracks.gpu_ms && tracks.gpu_ms.unit !== "ms") {
    errors.push("tracks.gpu_ms.unit must be 'ms'.");
  }
  if (tracks.gpu_ms?.status === "PASS" && tracks.gpu_ms.live_browser_verified !== true) {
    errors.push("tracks.gpu_ms cannot PASS without live_browser_verified=true.");
  }
  if (tracks.playability?.status === "PASS" && ws.live_playtest_comparison?.status !== "PASS") {
    errors.push("tracks.playability cannot PASS unless workflow_stages.live_playtest_comparison.status is PASS.");
  }
  if (tracks.playability?.status === "PASS" && tracks.playability.live_input_verified !== true) {
    errors.push("tracks.playability cannot PASS without live_input_verified=true.");
  }

  for(const key of ["cpu_ms","gpu_ms"]){
    const t=tracks[key];
    for(const n of ["p50_ms","p95_ms","p99_ms","max_ms"]) if(t?.[n]!=null&&(!Number.isFinite(t[n])||t[n]<0))errors.push(key+"."+n+" must be finite non-negative ms");
    if(t?.status==="PASS"){
      if(![t.p50_ms,t.p95_ms,t.p99_ms,t.max_ms].every(v=>Number.isFinite(v)&&v>=0)||
        !(t.p50_ms<=t.p95_ms&&t.p95_ms<=t.p99_ms&&t.p99_ms<=t.max_ms)||!positive(t.sample_count)||!Number.isInteger(t.sample_count)||
        !text(t.method)||!text(t.device))errors.push(key+" PASS requires ordered timings, method, device, sample count");
      if(key==="gpu_ms"&&(t.timing_source!=="gpu_timer_query"||t.hardware_verified!==true||live?.status!=="PASS"))errors.push("gpu_ms PASS requires hardware GPU timer query with live browser");
      evidence(t,key,[key==="cpu_ms"?"cpu_trace":"gpu_timer_trace"]);
    }
  }
  if(tracks.geometry?.status==="PASS"){
    if(ws.same_component_input_check?.status!=="PASS"||tracks.geometry.evidence_type!=="geometry_collision_log")errors.push("geometry PASS requires component/geometry/collision log");
    evidence(tracks.geometry,"geometry",["geometry_log","collision_log"]);
  }
  if(tracks.visual?.status==="PASS"){
    if(live?.status!=="PASS"||tracks.visual.evidence_type!=="live_browser_capture")errors.push("visual PASS requires live paired browser capture");
    evidence(tracks.visual,"visual",["browser_capture","pixel_diff"]);
  }
  if(tracks.playability?.status==="PASS") evidence(tracks.playability,"playability",["live_input_trace","collision_log"]);
  // 6. Rubric completeness & subjective/objective bounds
  const rubric = record.rubric || {};
  for (const id of REQUIRED_RUBRIC_IDS) {
    const entry = rubric[id];
    if (!entry || !VALID_STATUSES.includes(entry.status)) {
      errors.push(`Missing or invalid rubric.${id}.status`);
      continue;
    }
    if (entry.subjective_score !== null && entry.subjective_score !== undefined) {
      if (!Number.isFinite(entry.subjective_score) || entry.subjective_score < 1 || entry.subjective_score > 5) {
        errors.push(`rubric.${id}.subjective_score must be a number in [1, 5] or null.`);
      }
    }
    if (entry.status === "PASS" && (!entry.objective_metric || typeof entry.objective_metric !== "object" || !text(entry.objective_metric.method) || !text(entry.objective_metric.unit) || !Number.isFinite(entry.objective_metric.value))) {
      errors.push(`rubric.${id} cannot PASS without an objective_metric.`);
    }
    if (entry.status === "PASS" && (entry.subjective_score === null || entry.subjective_score === undefined)) {
      errors.push(`rubric.${id} PASS requires separately recorded reviewer score (1-5).`);
    }
  }

  for(const [id,r] of Object.entries(rubric)) if(r?.status==="PASS"){
    if(tracks.visual?.status!=="PASS"||(id==="resource_delta"&&[tracks.cpu_ms,tracks.gpu_ms].some(t=>t?.status!=="PASS")))errors.push("rubric."+id+" PASS requires its verified evidence tracks");
    evidence(r,"rubric."+id,["browser_capture","pixel_diff","geometry_log","cpu_trace","gpu_timer_trace"]);
  }
  const allStatuses = [
    ...REQUIRED_WORKFLOW_STAGES.map((s) => ws[s]?.status),
    ...REQUIRED_TRACKS.map((t) => tracks[t]?.status),
    ...REQUIRED_RUBRIC_IDS.map((r) => rubric[r]?.status),
  ].filter(Boolean);

  const counts = Object.fromEntries(VALID_STATUSES.map((s) => [s, 0]));
  for (const s of allStatuses) counts[s]++;

  // A manifest validator cannot attest that claimed artifacts really prove the scene.
  let overall = "READY_REVIEW";
  if (errors.length > 0 || counts.FAIL > 0) overall = "FAIL";
  else if (counts.WAIT_INPUT > 0) overall = "WAIT_INPUT";
  else if (counts.UNTESTED > 0 || counts.UNKNOWN > 0) overall = "UNTESTED";

  return {
    ok: errors.length === 0 && counts.FAIL===0,
    errors,
    warnings,
    summary: { status: overall, counts, timing_unit: "ms", evidence_verified: false, note: "Schema/provenance references only. Independent reviewer must inspect actual evidence and decide PASS; self-reports never yield PASS." },
  };
}

function main(argv) {
  const args = argv.slice(2);
  if (args.includes("--template")) {
    console.log(JSON.stringify(createBlankTemplate(), null, 2));
    return 0;
  }
  const inputIdx = args.indexOf("--input");
  if (inputIdx === -1 || !args[inputIdx + 1]) {
    console.error("Usage: node tools/VW-162-art-acceptance.mjs --template | --input <file.json> [--strict]");
    return 2;
  }
  const filePath = path.resolve(args[inputIdx + 1]);
  const raw = fs.readFileSync(filePath, "utf8");
  const record = JSON.parse(raw);
  const result = validateAcceptanceRecord(record);
  console.log(JSON.stringify(result, null, 2));
  if (!result.ok) return 1;
  if (args.includes("--strict") && result.summary.status !== "PASS") return 1;
  return 0;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = main(process.argv);
}
