import { makeShapeEye } from "./arena/typed_shape_eye.js";
import { clashPair, domainName } from "./domain_presentation.js";
import { CombatCalloutBillboards } from "./arena/combat_callout_billboards.js";
import { createFreezeDiag } from "./freeze_diag.js";
import { TriplePillarVfx } from "./arena/triple_pillar_vfx.js";
import { FpsViewmodelPass } from "./arena/fps_viewmodel_pass.js";
import { createFpsRenderBudget, createSceneDrawingRatio, fpsRenderRatio } from "./arena/fps_render_budget.js";
import { ShibuyaWardBattleLod, SHIBUYA_WARD } from "./arena/shibuya_ward_battle_lod.js";
import { ScrambleBattleLod, SCRAMBLE } from "./arena/shibuya_scramble_battle_lod.js";
import { PurpleContactAccent, purpleLightRange } from "./purple_energy_fx.js";
import { RedResolutionFx } from "./red_resolution_fx.js";
import { BreachDestructionFx } from "./breach_destruction_fx.js";
import { firstPersonFov, orbitInputEnabled } from "/camera_mode_policy.js";
import { bodyShards, releaseBodyLinks, syncLinkedHands, updateBodyLinks } from "./body_links.js";
import { bindGojoVoxelActor } from "./gojo_voxel_adapter.js";
import { bindVoxelRosterActor } from "./voxel_roster_adapter.js";
import { BASIC_ATTACK_CYCLES } from "/basic_attack_motion.js";
import { BondEffects } from "/arena/bond_effects.js";
import { skillPixelMarkup } from "/skill_pixel_icons.js";
import { syncDomainHud } from "/domain_hud.js";
import { mountBlueFocus, mountBlueLocator, ownedBlue } from "/blue_focus_controls.js";
import { makeDebrisHurl, updateDebrisHurl } from "/debris_hurl_fx.js";
import { createChantHud } from "/chant_hud.js";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { createScreenCavityAoPass, mountVoxelVisualBench } from "/voxel_visual_bench.js";
import { WorldSlashOutputPass, preserveCutMask } from "/world_slash_negative.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { flightKind, makeLimitlessFlow, advanceLimitless, makePurpleWake, updatePurpleWake } from "/limitless_flow_fx.js";
import { createAnimeSkyDome, AnimeCinemaShader } from "/anime_shaders.js";
import { ImpactPulseTracker } from "/arena/hit_pulse_deduplication.js";
import { makeFurnacePlume, updateFurnacePlume } from "/furnace_flame_fx.js";
import { isTravelingSlash, makeDismantleBlade, makeProjectileElementArt, projectileArtTraits, SlashContactFx } from "/slash_contact_fx.js";
import { DismantleContactFx } from "/dismantle_contact_fx.js";
import { SlashSpreadFx } from "/slash_spread_fx.js";
import { SurfaceCutFx } from "/surface_cut_fx.js";
import { VectorSurfaceRelief } from "/vector_surface_relief.js";
import { VectorArenaRenderer } from "/vector_renderer.js";
import { MacroCityRenderer } from "/macro_city_renderer.js";
import { ShibuyaWardRenderer } from "/shibuya_ward_renderer.js";
import { AnimeFxDirector } from "/anime_fx_director.js";
import { WorldSlashFx } from "/world_slash_fx.js";
import { AnimeAudioSynth } from "/anime_audio.js";
import { AnimeCombatRig } from "/anime_combat_rig.js";
import { DualScaleArenaRig } from "/prototypes/dual_scale_arena_rig.js";
import { DomainClashVfx } from "/domain_clash_vfx.js";
import { ScrambleDirectorSight } from "/arena/scramble_director_sight.js";
import { CinematicCameraRig } from "/cinematic_camera_rig.js";
import { autonomousDuel, cinematicSubjects } from "/arena/duel_motion_and_camera_framing.js";
import { tenShadowsLabels } from "/ten_shadows_status.js";
import { createKeybindingResolver, PRESET_APEX, legacyArenaKey } from "/keybinding_layout.js";
import { arenaKey, isDuelKey, roundKeyCommand, bindFpsPointers, FpsControls, fpsSight, lookAfterDelta } from "/fps_controls.js";
import { selectFpsLockTarget, trackFpsLockTarget } from "/arena/fps_target_lock.js";
import { readFpsAimConfig, applyLookDeltaSafe, resolveOptInFov, shortestAngleDelta, reconcileReleasedKeys, FpsAimDiagnostics } from "/arena/fps_aim_response.js";
import { TerrainSubstrate } from "/arena/terrain_substrate.js";
import { FpsWalkEye } from "/arena/fps_walk_eye.js";
import { ApexOwFeelRig } from "/fps_feel_rig.js";
import { FpsHandRig } from "/fps_hand_rig.js";
import { FpsWatchGestures, isFpsDuelist, isWatchableDuelist, playerFpsGesture, preferredDuelist } from "/fps_gestures.js";
import { ArenaSceneFrames, isCompleteVectorSnapshot } from "/arena/vec1_scene_snapshot_gate.js";
import { comparisonView } from "/skill_ab_view.js";
import { SkillComparisonControls } from "/skill_ab_controls.js";
import { SkillComparisonFx } from "/skill_ab_fx.js";
import { AdaptationWheelMotion, MAHORAGA_STAGE_MAX, readMahoragaAdaptation } from "/mahoraga_adaptation.js";

const $ = (selector) => document.querySelector(selector);
const ui = {
  loading: $("#loading"),
  fatal: $("#fatal"),
  socketDot: $("#socket-dot"),
  socketStatus: $("#socket-status"),
  fps: $("#fps-label"),
  time: $("#time-label"),
  phaseValue: $("#phase-value"),
  phaseLabel: $("#phase-label"),
  phaseRail: [...document.querySelectorAll(".phase-rail i")],
  domainMeter: $("#domain-meter"),
  domainA: $("#domain-a"),
  domainB: $("#domain-b"),
  domainStrength: $("#domain-strength"),
  domainDemo: $("#domain-demo"),
  domainBars: ["void","shrine"].map(side=>({label:$("#"+side+"-form"),
    barrier:$("#"+side+"-barrier"), maintain:$("#"+side+"-maintain")})),
  gojoHealth: $("#gojo-health"),
  gojoDelay: $("#gojo-delay"),
  gojoHp: $("#gojo-hp"),
  gojoTags: $("#gojo-tags"),
  gojoBuffs: $("#gojo-buffs"),
  sukunaHealth: $("#sukuna-health"),
  sukunaDelay: $("#sukuna-delay"),
  sukunaHp: $("#sukuna-hp"),
  sukunaTags: $("#sukuna-tags"),
  sukunaBuffs: $("#sukuna-buffs"),
  tenShadows: $("#ten-shadows-status"),
  summonLabels: [$("#ten-shadows-mahoraga"), $("#ten-shadows-agito")],
  slowmo: $("#slowmo-btn"),
  camera: $("#camera-btn"),
  cameraModeLabel: $("#camera-mode-label"),
  vector: $("#vector-btn"),
  vectorModeLabel: $("#vector-mode-label"),
  fixedCam: $("#fixed-cam-btn"),
  reset: $("#reset-btn"),
  scene: $("#scene-select"),
  prompt: $("#prompt-form"),
  promptDock: $("#prompt-dock"),
  promptToggle: $("#prompt-toggle-btn"),
  promptInput: $("#prompt-input"),
  message: $("#message-pill"),
  winner: $("#winner-banner"),
  speedLines: $("#speed-lines"),
  toast: $("#toast"),
  ruleLog: $("#rule-log"),
  ruleProvider: $("#rule-provider"),
  ruleJson: $("#rule-json"),
  dropVeil: $("#drop-veil"),
};

const chantHud = createChantHud();

const COLORS = {
  cyan: 0x5cf4ff,
  cyanHot: 0xd9feff,
  red: 0xff315f,
  gold: 0xffd45c,
  violet: 0xb78cff,
  ink: 0x050711,
  white: 0xffffff,
};

import { mountCombatReadout } from "./arena/combat_readout.mjs";
import { carryWardHubOptions, carryTwFinishOptions, isTwFinishEnabled } from "./playtest_modes.js";
const route = new URLSearchParams(location.search);
const combatReadout = route.get("combatReadout") === "1" ? mountCombatReadout(document) : null;
let currentScene = [SCRAMBLE, SHIBUYA_WARD, "shinjuku_ruins", "rift_7000"].includes(route.get("scene")) ? route.get("scene") : "tokyo_10km";
const courseMatch = currentScene==="rift_7000";
let obliqueLane=courseMatch && route.get("lane")==="oblique";
const laneYaw=()=>obliqueLane ? Math.atan2(-.6,.8) : -Math.PI/2;
const initialPlayerPreset = route.get("fighter")==="sukuna" ? "ryomen_sukuna" : route.get("fighter")==="yuta" ? "yuta_okkotsu" : null;
const pairMatch = !courseMatch && route.get("fighter")==="yuta";
const beamHint = {
  need_rika: "先按 1，连接里香",
  rika_out_of_link: "靠近里香 7 米内才能合击",
  rika_link_blocked: "里香与乙骨被掩体隔开",
  rika_interrupted: "合击中断 · 双方需能自由行动",
  rika_busy: "等里香完成当前攻击再合击",
};
const bladeName = {cursed_speech:"咒言",thin_ice:"薄冰破",copied_cut:"解"};
const pairReadout = $("#pair-readout"), pairToggle = $("#pair-toggle");
pairToggle.textContent = pairMatch ? "返回五宿" : "乙骨 × 里香";
pairToggle.addEventListener("click",()=>{
  const query = new URLSearchParams({scene:courseMatch?SCRAMBLE:currentScene,play:"1"});
  if(!pairMatch) query.set("fighter","yuta");
  carryWardHubOptions(route, query);
  location.search=query;
});
if(courseMatch){
  $(".fighter.gojo .fighter-name b").textContent="远行者";
  $(".fighter.gojo .fighter-name span").textContent="RELAY / 7 KM";
  $(".fighter.gojo .health-shell").setAttribute("aria-label","试装角色生命值");
  $(".fighter.gojo .energy-gauge").setAttribute("aria-label","试装角色咒力");
  $("#gojo-buffs").setAttribute("aria-label","试装角色状态");
  $("#gojo-tags").textContent="长距试场";
  $("#gojo-hp").textContent="1650 / 1650";
}
if(pairMatch){
  $(".fighter.gojo .fighter-name b").textContent="乙骨忧太";
  $(".fighter.gojo .fighter-name span").textContent="YUTA OKKOTSU";
  $(".fighter.gojo .health-shell").setAttribute("aria-label","乙骨忧太生命值");
  $(".fighter.gojo .energy-gauge").setAttribute("aria-label","乙骨忧太咒力");
  $("#gojo-buffs").setAttribute("aria-label","乙骨忧太的领域状态");
  $("#gojo-tags").textContent="模仿";
  $("#gojo-hp").textContent="1650 / 1650";
  document.body.classList.add("pair-duel");

}
if (currentScene === SHIBUYA_WARD) {
  ui.scene.hidden = true;
  pairToggle.hidden = true;
  $("#ab-toggle").hidden = true;
  const hub = new URL("/playtest", location.origin);
  carryWardHubOptions(route, hub.searchParams);
  $("#playtest-hub-link").href = hub.pathname + hub.search;
}
const captureMode = route.has("capture");
const opensAsPlayer = courseMatch ? route.get("play")!=="0" : route.get("play") === "1";
const renderer = new THREE.WebGLRenderer({
  canvas: $("#stage"),
  antialias: true,
  powerPreference: "high-performance",
  stencil: false,
  preserveDrawingBuffer: captureMode,
});
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.96;
const nativeArenaRatio = Math.min(window.devicePixelRatio || 1, 1.25);
const fpsRenderMode = captureMode ? "fixed" : route.get("fpsRender") ?? "auto";
const initialArenaRatio = fpsRenderMode === "fast" ? fpsRenderRatio(nativeArenaRatio, 2) : nativeArenaRatio;
renderer.setPixelRatio(initialArenaRatio);
renderer.setSize(window.innerWidth, window.innerHeight, false);

const scene = new THREE.Scene();
const bondEffects = new BondEffects(scene);
const purpleContact = new PurpleContactAccent(scene);
const redResolution = new RedResolutionFx(scene);
const purpleLight = new THREE.PointLight(0xef71ff,0,0,2);
scene.add(purpleLight);
scene.background = new THREE.Color(0x03050c);
scene.fog = new THREE.FogExp2(0x34304b, 0.0072);
// Ward-only opt-in. The default entry loads no additional module or textures.
// Start loading alongside the arena. A delayed or failed asset never holds
// up the first world packet, controls, or the original surface materials.
const surfaceNormals = currentScene === SHIBUYA_WARD && route.get("surfaceNormals") === "1"
  ? import("./surface_normals.js").then(m => m.loadSurfaceNormals()).catch(error => {
      console.warn("Surface normals unavailable, using base materials",error);
      return null;
    })
  : null;
const useTwFinish = isTwFinishEnabled(route, currentScene);
const twFinish = useTwFinish
  ? import("./tw_live_material_bridge.js").then(m => m.createTwLiveMaterialBridge({
      preset: route.get("twPreset") || "night",
      enabled: true,
    })).catch(error => {
      console.warn("TW live material bridge unavailable, using base materials", error);
      return null;
    })
  : null;
const vectorRenderer = new VectorArenaRenderer(scene, surfaceNormals,
  currentScene === SHIBUYA_WARD && route.get("timberFinish") !== "0", twFinish);
const typedShapeEye = makeShapeEye(vectorRenderer);
const macroCityRenderer = new MacroCityRenderer(scene);
const DetachedBatch = route.get("fractures") === "1"
  ? (await import("./arena/detached_batch.js")).DetachedBatch : null;
let pendingDetached;
function commitDetached(groups) {
  const layer = vectorRenderer.envLayer;
  if (groups?.length && !layer.detached) layer.detached = new DetachedBatch(layer);
  layer.detached?.set(groups, shibuyaWardLod);
}
const shibuyaWardRenderer = new ShibuyaWardRenderer(scene, surfaceNormals);
const useWardNightLight = currentScene === SHIBUYA_WARD && route.get("nightLight") !== "0";
let nightLighting=null, nightDisposed=false;
if (useWardNightLight) {
  import("./ward_night_light.js").then(m=>m.loadWardNightLight()).then(light=>{
    if(nightDisposed) {light.dispose();return;}
    nightLighting=light;
    light.bindPrimitive(vectorRenderer.envLayer.fillMaterial);
    light.bindPrimitive(shibuyaWardRenderer.material);
    shibuyaWardRenderer.nightLighting=light;
    Object.values(shibuyaWardRenderer.groundMats).forEach(m=>light.bindStandard(m));
    light.bindGroup(shibuyaWardRenderer.scrambleGroup);
    light.bindGroup(shibuyaWardRenderer.skylineGroup);
    if(groundLandscape)light.bindStandard(groundLandscape.substrate.material);
  }).catch(err=>console.warn("Night lighting unavailable; retaining base scene:",err));
  window.addEventListener("pagehide",ev=>{if(!ev.persisted){nightDisposed=true;nightLighting?.dispose();}},{once:false});
}
const shibuyaWardLod = new ShibuyaWardBattleLod(vectorRenderer.envLayer, shibuyaWardRenderer);
const survey = new ScrambleBattleLod(vectorRenderer.envLayer);
let directorSight = null;
function directorManifest() {
  if (currentScene === SHIBUYA_WARD) return shibuyaWardLod.ownership;
  if (currentScene === SCRAMBLE) return survey.manifest;
  return null;
}
function applyArenaVectors(buffer) {
  if (!vectorRenderer.applyBinaryFrame(buffer, currentScene)) return false;
  if (currentScene === SHIBUYA_WARD) shibuyaWardLod.sync(buffer);
  if (DetachedBatch) {
    commitDetached(currentScene === SHIBUYA_WARD ? pendingDetached : null);
    pendingDetached = null;
  }
  if (currentScene === SCRAMBLE) survey.sync(buffer);
  if (directorSight) {
    const manifest = directorManifest();
    if (manifest?.parts?.length) directorSight.sync(vectorRenderer.envLayer, manifest, buffer);
    else directorSight = null;
  }
  return true;
}
const shrineSupport = (x,z,ceiling) => usesVectorCity() ? vectorRenderer.supportBelow(x,z,ceiling) : .02;
const shrineFooting = (origin,yaw,reach) => usesVectorCity()
  ? vectorRenderer.shrineFooting(origin,yaw,reach) : null;
const fxDirector = new AnimeFxDirector(scene);
const triplePillarVfx = new TriplePillarVfx(scene);
window.addEventListener("pagehide", () => triplePillarVfx.dispose(), { once: true });
const breachDestructionFx = new BreachDestructionFx(scene, {
  resolveFloorY: (x, z, y) => shrineSupport(x, z, y + 0.6) ?? (currentScene === SHIBUYA_WARD || currentScene === SCRAMBLE ? -0.28 : 0.02),
});
window.addEventListener("pagehide", () => breachDestructionFx.dispose(), { once: true });
const worldSlashFx = new WorldSlashFx(scene);
const domainClashVfx = new DomainClashVfx(scene);
const animeAudio = new AnimeAudioSynth();
const combatRigs = new Map(); // Actor IDs remain unique when multiple bosses share a preset.
const fragments = bodyShards(scene);
function rigForPreset(preset) {
  for (const rig of combatRigs.values()) if (rig.preset === preset) return rig;
}
function retireRig(rig) {
  releaseBodyLinks(rig);
  rig.gojoVoxel?.dispose();
  rig.rosterVoxel?.dispose();
  rig.dispose();
}
let vectorMode = true;
const skillAB = new SkillComparisonControls($, send, () => setPromptDock(false));
const skillABFx = new SkillComparisonFx(scene);
const slashContactFx = new SlashContactFx(scene);
const dismantleContactFx = new DismantleContactFx(scene);
const slashSpreadFx = new SlashSpreadFx(scene);
const surfaceCutFx = new SurfaceCutFx(scene, vectorRenderer.envLayer, survey);
const surfaceRelief = new VectorSurfaceRelief(vectorRenderer.envLayer);

const camera = new THREE.PerspectiveCamera(46, window.innerWidth / window.innerHeight, 0.1, 420);
const COMPARISON_FOV = 46;
camera.position.set(0.5, 7.0, 15);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 3.4, -4);
scene.add(camera);
const cinematicRig = new CinematicCameraRig(camera, controls);
const fpsHands = new FpsHandRig(camera);
const fpsViewmodelPass = new FpsViewmodelPass(camera, fpsHands.root);
let fpsYaw = 0;
let fpsPitch = -0.05;
let fpsLockTargetId = null;
const fpsInput = new FpsControls();
const fpsMotionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
const fpsFeel = new ApexOwFeelRig({ audio: animeAudio, reducedMotionQuery: fpsMotionQuery });
const fpsWalkEye = new FpsWalkEye();
// Only the opt-in preset remaps keyboard input. Existing keyboard commands,
// mouse gestures, skill buttons and the bridge remain the sole action owners.
const apexKeys = route.get("keyLayout") === "apex" ? createKeybindingResolver(PRESET_APEX) : null;
function keyboardContext() {
  const a = preferredDuelist(state?.actors ?? [], playerActorId);
  return { cameraMode, fighterPreset:a?.preset, vectorLoadout:state?.vector_loadouts?.[a?.id],
    allowMovementChord:cameraMode === "player" && (document.pointerLockElement === renderer.domElement || document.activeElement === renderer.domElement),
    hidden:document.hidden, promptDockOpen:!ui.promptDock.hidden, skillAbDockOpen:!skillAB.dock.hidden,
    skillAbActive:skillAB.active, skillAbRequest:skillAB.request, disconnectedRound, sceneFramePending:sceneFramePending() };
}
const fpsAimConfig = readFpsAimConfig(typeof location !== "undefined" ? location.search : "");
const fpsAimDiag = new FpsAimDiagnostics({ enabled: fpsAimConfig.diag });
const fpsWatchEye = new FpsWalkEye();
const fpsViewRay = new THREE.Vector3();
let nonFpsFov = 46;
let fpsStrideAt = -Infinity;
let fpsLastAnchor = null;

// Player reticle and a small read-only watch label for the two first-person modes.
const fpsUi = (() => {
  const cross = document.createElement("div");
  cross.id = "fps-crosshair";
  cross.innerHTML =
    '<i class="ret-tick ret-t"></i><i class="ret-tick ret-b"></i>' +
    '<i class="ret-tick ret-l"></i><i class="ret-tick ret-r"></i>' +
    '<span class="ret-dot"></span><span class="ret-charge" aria-hidden="true"><b></b></span>';
  document.body.appendChild(cross);

  const bar = document.createElement("div");
  bar.id = "fps-skillbar";
  document.body.appendChild(bar);

  const btn = document.createElement("button");
  btn.id = "fps-toggle-btn";
  btn.className = "utility-button";
  btn.type = "button";
  btn.title = "P：操控主角并进入第一人称，再按一次回到观战";
  btn.setAttribute("aria-pressed", "false");
  btn.innerHTML = "<kbd>P</kbd><span>操控主角</span>";
  const utilPanel = document.querySelector(".utility-panel");
  const watchBtn = document.createElement("button");
  watchBtn.id = "fps-watch-btn";
  watchBtn.className = "utility-button";
  watchBtn.type = "button";
  watchBtn.title = "O：AI 第一视角观战，不接管角色；G 切换观战角色";
  watchBtn.setAttribute("aria-pressed", "false");
  watchBtn.innerHTML = "<kbd>O</kbd><span>AI 第一视角</span>";
  utilPanel.prepend(btn, watchBtn);

  return { cross, bar, btn, watchBtn };
})();

const locateBlue = mountBlueLocator(new THREE.Vector3());
let blueHold = null;
let blueHoldToken = 0;
const canControlBlue = () => fpsInputEnabled()
  && !state?.vector_loadouts?.[playerActorId]?.["1"]
  && state?.actors?.some(a => a.id === playerActorId && a.preset === "gojo_satoru" && a.hp > 0);
function sendBlue(phase, hold) {
  return send({type:"blue_control", phase, actor_id:hold.actor, token:hold.token,
    distance:hold.distance, ...fpsSight(fpsYaw, fpsPitch)});
}
function beginBlue(source) {
  if (blueHold || !canControlBlue()) return false;
  const field = ownedBlue(state,playerActorId);
  const distance = field?.pos ? THREE.MathUtils.clamp(Math.hypot(
    field.pos[0]-camera.position.x, field.pos[1]-camera.position.y, field.pos[2]-camera.position.z
  ),3,34) : 9;
  const hold = {actor:playerActorId, token:++blueHoldToken, source, distance, timer:null};
  if (!sendBlue("start", hold)) return false;
  blueHold = hold;
  // A heavy WebGL frame must not own the server control lease.
  hold.timer = setInterval(() => {
    if (!canControlBlue()) { endBlue("cancel"); return; }
    if (socket?.bufferedAmount <= 4096) sendBlue("aim", hold);
  }, 40);
  return true;
}
function endBlue(phase, source = null) {
  if (!blueHold || (source !== null && blueHold.source !== source)) return;
  const hold = blueHold;
  blueHold = null;
  clearInterval(hold.timer);
  sendBlue(phase, hold);
  fpsUi.cross.removeAttribute("data-blue-control");
}
function updateBlueInput() {
  const field = fpsInputEnabled() ? ownedBlue(state,playerActorId) : null;
  locateBlue(field,camera);
  if (!blueHold) return;
  if (!canControlBlue()) { endBlue("cancel"); return; }
  const mode = state?.actors?.find(a => a.id === blueHold.actor)?.blue_control?.stage;
  const stage = mode === "sustain" ? "续咏" : mode === "steer" ? "操控" : "凝聚";
  const label = `${stage} · 滚轮调距 ${blueHold.distance.toFixed(1)}m`;
  if (fpsUi.cross.dataset.blueControl !== label) fpsUi.cross.dataset.blueControl = label;
}

let slashHold = null;
const canChargeSlash = () => cameraMode === "player" &&
  state?.actors?.some((a) => a.id === playerActorId && a.preset === "ryomen_sukuna" && a.hp > 0);
function startSlashHold(skill, token) {
  if (slashHold || !canChargeSlash()) return false;
  if (!send({ type: "slash_charge", phase: "start", actor_id: playerActorId, skill,
    yaw: fpsYaw, pitch: fpsPitch, view: "first_person" })) return false;
  slashHold = { actor_id: playerActorId, skill, token };
  return true;
}
function finishSlashHold(phase, token = null) {
  if (!slashHold || (token !== null && token !== slashHold.token)) return false;
  const { actor_id, skill } = slashHold;
  slashHold = null;
  fpsUi.cross.classList.remove("charging-slash");
  if (socket?.readyState === WebSocket.OPEN) {
    send({ type: "slash_charge", phase, actor_id, skill, yaw: fpsYaw, pitch: fpsPitch, view: "first_person" });
  }
  return true;
}

let crosshairPulseTimer = null;
function pulseCrosshair() {
  if (!fpsUi.cross) return;
  fpsUi.cross.classList.add("pulse");
  clearTimeout(crosshairPulseTimer);
  crosshairPulseTimer = setTimeout(() => fpsUi.cross.classList.remove("pulse"), 110);
}

let fpsBarKey = "";
function renderFpsSkillbar(preset, watching = false) {
  const key = `${preset}:${watching}:${watching && spectatorAutoFollow}`;
  if (key === fpsBarKey) return;
  fpsBarKey = key;
  const isSukuna = preset === "ryomen_sukuna";
  document.body.classList.toggle("fps-sukuna", isSukuna);
  const pair=preset==="yuta_okkotsu", runner=preset==="rift_runner";
  const name = isSukuna ? "两面宿傩" : pair ? "乙骨忧太" : runner ? "远行者" : "五条悟";
  if (watching) {
    fpsUi.bar.innerHTML = `<span class="fps-who">${name} · AI 第一视角</span>` +
      `<span class="fps-slot">${spectatorAutoFollow ? "自动跟随施术" : "锁定观战角色"}</span>` +
      `<span class="fps-slot"><kbd>G</kbd>${skillPixelMarkup("swap_actor")}换人</span><span class="fps-slot"><kbd>O</kbd>退出</span>`;
    return;
  }
  const slots = runner ? [["1","解 · 7 km","dismantle"],["2","校准轴线／斜线","swap_actor"],["9","借楼","terrain_vault"]] : pair
    ? [["1","里香","rika_link"],["2","咒言","cursed_speech"],["3","共鸣咒力炮","pair_beam"],["4","取刀／用刀","draw_copy"],["5","真贋相愛","authentic_mutual_love"],["6","薄冰破","thin_ice"],["9","借楼","terrain_vault"],["R","反转","rct"],["G","换宿傩","swap_actor"]]
    : isSukuna
    ? [["1","解·按住","dismantle"],["2","捌·按住","cleave"],["3","灶／灶·开","fuga_flame"],["9","借楼突击","terrain_vault"],["5","伏魔御厨子","malevolent_shrine"],["6","世界斩","world_cutting_slash"],["R","反转","rct"],["G",pairMatch?"换乙骨":"换五条","swap_actor"]]
    : [["1","苍 · 点按引爆／按住操控","lapse_blue"],["2","赫","reversal_red"],["3","虚式茈","hollow_purple"],["9","苍移/借楼","terrain_vault"],["5","无量空处","unlimited_void"],["6","无限制茈","unlimited_purple"],["7","落花","falling_blossom_emotion"],["8","缩域","shrink_domain"],["R","反转","rct"],["G","换宿傩","swap_actor"]];
  const label = (k) => apexKeys ? ({Q:"E", Z:"C / Ctrl", "1":"1 / Q","5":"5 / Z"}[k] ?? k) : k;
  const action = ([k, lbl, icon]) => `<button type="button" class="fps-slot" data-fps-key="${k}"${k === "5" ? " data-domain-slot" : ""} aria-label="${lbl}"><kbd>${label(k)}</kbd>${skillPixelMarkup(icon)}${lbl}${!runner && !pair && !isSukuna && (k==="1" || k==="2") ? "<small data-technique-state></small>" : ""}${k==="Q" ? "<small data-dash-cooldown></small>" : ""}</button>`;
  fpsUi.bar.innerHTML = `<span class="fps-who">${name} · 玩家第一视角</span>` +
    [...slots, ["LMB","平A","basic_attack"], ["Tab","锁定目标","swap_actor"], ["Shift","疾跑","dash"],["Q","冲刺","dash"],["Z","滑铲","dash"],["Space","跳跃／蹬墙","dash"]].map(action).join("");
}
renderFpsSkillbar("gojo_satoru");
for (const button of document.querySelectorAll("[data-skill-icon]")) {
  button.insertAdjacentHTML("afterbegin", skillPixelMarkup(button.dataset.skillIcon));
}
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.enablePan = true;
controls.screenSpacePanning = true;
controls.panSpeed = 1.15;
controls.minDistance = 2.0;
controls.maxDistance = 220;
controls.minPolarAngle = 0.03;
controls.maxPolarAngle = Math.PI * 0.85;
controls.rotateSpeed = 0.85;
controls.zoomSpeed = 1.15;

const composer = new EffectComposer(
  renderer,
  new THREE.WebGLRenderTarget(window.innerWidth, window.innerHeight, {
    type: THREE.HalfFloatType,
    samples: 2,
  }),
);
composer.setPixelRatio(renderer.getPixelRatio());
composer.setSize(window.innerWidth, window.innerHeight);
composer.addPass(new RenderPass(scene, camera));
const cavityAoPass = createScreenCavityAoPass();
composer.addPass(cavityAoPass);
const bloom = new UnrealBloomPass(
  new THREE.Vector2(window.innerWidth, window.innerHeight),
  0.15,
  0.16,
  0.94,
);
composer.addPass(preserveCutMask(bloom));
const visualBench = mountVoxelVisualBench({ bloom, cavityAoPass, vectorRenderer });
const drawingRatio = createSceneDrawingRatio(initialArenaRatio, ratio => renderer.setPixelRatio(ratio));
let explicitRatioBoundary = false;
const fpsRenderBudget = createFpsRenderBudget({
  baseRatio: nativeArenaRatio,
  mode: fpsRenderMode,
  onRatio: value => {
    // Explicit fixed/fast picks at boot are stable, including during N.
    if (fpsRenderMode === "auto") drawingRatio.request(value);
  },
});

const cinemaPass = new ShaderPass(AnimeCinemaShader);
composer.addPass(cinemaPass);
composer.addPass(new WorldSlashOutputPass());

const animeSky = createAnimeSkyDome();
scene.add(animeSky.mesh);

const gradient = makeToonGradient();
const clock = new THREE.Clock();
const actors = new Map();
const buildings = new Map();
const projectiles = new Map();
const wristReleases = new Map(); // cosmetic phase keyed by an authoritative projectile spawn
const blackHoles = new Map();
const domains = new Map();
const slashEffects = new Map();
const ghosts = [];
const lightning = [];
const boundaryHint = document.createElement("div");
boundaryHint.id = "battlefield-boundary";
boundaryHint.hidden = true;
boundaryHint.style.cssText = "position:fixed;bottom:18%;left:50%;transform:translateX(-50%);pointer-events:none;z-index:12;background:#131820dc;color:#ffce80;border-left:3px solid #ffba44;padding:6px 12px;font-size:13px;white-space:nowrap";
document.body.append(boundaryHint);

function updateBattlefieldBoundary(payload) {
  const player = cameraMode === "player" && payload.actors.find(a => a.id === playerActorId);
  let message = "";
  if (player && currentScene === SCRAMBLE && survey.manifest) {
    const [x, , z] = player.pos;
    const bounds = survey.manifest.playable_bounds;
    const left = Array.isArray(bounds) && bounds.length === 4
      ? Math.min(x - bounds[0], z - bounds[1], bounds[2] - x, bounds[3] - z)
      : survey.manifest.playable_radius - Math.hypot(x, z);
    if (left < 10) message = "站前样板边界 · 继续探索请选择「涩谷全区」";
  } else if (player && currentScene === SHIBUYA_WARD) {
    const [x, , z] = player.pos;
    if (shibuyaWardLod.nearBoundary(x, z)) message = "涩谷区界 · 请返回区内";
  }
  boundaryHint.hidden = !message;
  if (message && message !== boundaryHint.textContent) boundaryHint.textContent = message;
}

const combatCallouts = new CombatCalloutBillboards(scene);

let socket = null;
let pageDeparted = false;
let disconnectedRound = false;
let disconnectedHub = null;
let state = null;
let mahoragaAdaptation = null;
let reconnectTimer = null;
let messageTimer = null;
let toastTimer = null;
let requestedSurveyScene = "";
let currentPhase = 1;
let lastMessage = "";
const impactPulses = new ImpactPulseTracker();
const sceneFrames = new ArenaSceneFrames();
let sceneFrameTimer = null;
let manualSceneFrameRequest = false;
let fullFrameTimedOut = false;
const SCENE_FRAME_TIMEOUT = 1500;
let lastImpactKind = "";
let hitstopUntil = 0;
let cameraShake = 0;
let hurtVignetteAlpha = 0;
let hitmarkerAlpha = 0;
let hitmarkerColor = "#ffffff";
const prevActorHpMap = new Map();
const lastHitSeq = new Map();

const hurtVignette = $("#fps-hurt-vignette");
const hitmarker = $("#fps-hitmarker");
const speedLinesEl = $("#fps-speed-lines");
const pilotHudEl = $("#fps-pilot-hud");

function flashHurtVignette(intensity = 0.85) {
  hurtVignetteAlpha = Math.max(hurtVignetteAlpha, Math.min(1, intensity));
  cameraShake = Math.max(cameraShake, 0.24 * Math.min(1.5, intensity + 0.35));
}

const HITMARKER_TIERS = {
  light: { color: "#ffffff", label: "" },
  heavy: { color: "#ffd15c", label: "" },
  crit: { color: "#ffbd3b", label: "暴击" },
  guarded: { color: "#9ee8ff", label: "防护" },
  guard_break: { color: "#5cf4ff", label: "破防" },
  kill: { color: "#ff4d6a", label: "击倒" },
};
let lastCollapseEventSeq = 0;
let lastHitSparkSeq = 0;

function flashHitmarker(heavy = false, tier = null) {
  const resolved = tier ?? (heavy ? "heavy" : "light");
  const meta = HITMARKER_TIERS[resolved] ?? HITMARKER_TIERS.light;
  hitmarkerAlpha = 1.0;
  hitmarkerColor = meta.color;
  if (hitmarker) {
    hitmarker.dataset.tier = resolved;
    const tag = hitmarker.querySelector(".hit-tag");
    if (tag) tag.textContent = meta.label;
  }
  cameraShake = Math.max(cameraShake, resolved === "guarded" ? 0.04 : (heavy ? 0.14 : 0.06));
  fpsFeel.onHitConfirm(resolved);
}
let manualCameraUntil = 0;
let cinematicImpactUntil = 0;
let cinematicDomainUntil = 0;
let smoothedFps = 60;
let dragDepth = 0;
let externalModel = null;
let externalVRM = null;
let firstStateReceived = false;
let cameraMode = "cinematic";
document.body.classList.add("camera-cinematic");
let playerActorId = "";
const syncBlueFocus = mountBlueFocus(fpsUi.bar, () => fpsInputEnabled() ? playerActorId : null, send);
let spectatorActorId = "";
let lastWatchActorId = "";
let spectatorAutoFollow = true;
const watchedHands = new FpsWatchGestures();
const fpsWatchAim = new THREE.Vector3();
const fpsWatchDirection = new THREE.Vector3();
const pressedKeys = new Set();
let lastPlayerCommand = 0;

const performanceProbe = {
  frameCount: 0,
  windowStarted: performance.now(),
  fps: 0,
  renderedFrames: 0,
  lastFrameMs: 0,
};

function makeToonGradient() {
  const data = new Uint8Array([
    30, 30, 34, 255,
    118, 118, 124, 255,
    255, 255, 255, 255,
  ]);
  const texture = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat);
  texture.minFilter = THREE.NearestFilter;
  texture.magFilter = THREE.NearestFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  return texture;
}

function toon(color, options = {}) {
  return new THREE.MeshToonMaterial({
    color,
    gradientMap: gradient,
    side: options.side ?? THREE.FrontSide,
    transparent: options.transparent ?? false,
    opacity: options.opacity ?? 1,
    emissive: options.emissive ?? 0x000000,
    emissiveIntensity: options.emissiveIntensity ?? 1,
  });
}

function outlinedMesh(geometry, material, { outline = true, scale = 1.035 } = {}) {
  const mesh = new THREE.Mesh(geometry, material);
  mesh.castShadow = false;
  mesh.receiveShadow = false;
  if (outline) {
    const shell = new THREE.Mesh(
      geometry,
      new THREE.MeshBasicMaterial({
        color: 0x000000,
        side: THREE.BackSide,
        transparent: material.transparent,
        opacity: material.transparent ? 0.38 : 1,
        depthWrite: false,
      }),
    );
    shell.scale.multiplyScalar(scale);
    mesh.add(shell);
  }
  return mesh;
}

function taper(parent, color, top, bottom, height, y, sides = 7, outline = true) {
  const mesh = outlinedMesh(
    new THREE.CylinderGeometry(top, bottom, height, sides, 1),
    toon(color),
    { outline },
  );
  mesh.position.y = y;
  parent.add(mesh);
  return mesh;
}

function limb(parent, color, length, radius, x, y) {
  const pivot = new THREE.Group();
  pivot.position.set(x, y, 0);
  parent.add(pivot);
  const mesh = outlinedMesh(
    new THREE.CapsuleGeometry(radius, Math.max(0.08, length - radius * 2), 4, 8),
    toon(color),
  );
  mesh.position.y = -length * 0.5;
  pivot.add(mesh);
  return pivot;
}

function addHairSpikes(head, color, count, length, spread) {
  const material = toon(color, { emissive: color, emissiveIntensity: 0.07 });
  for (let index = 0; index < count; index += 1) {
    const angle = (index / count) * Math.PI * 2 + (index % 2) * 0.17;
    const spike = outlinedMesh(
      new THREE.ConeGeometry(0.12 + (index % 3) * 0.018, length * (0.72 + (index % 4) * 0.1), 5),
      material,
      { outline: true, scale: 1.08 },
    );
    spike.position.set(Math.cos(angle) * spread, 0.38 + (index % 3) * 0.08, Math.sin(angle) * spread);
    spike.rotation.z = -Math.cos(angle) * 0.44;
    spike.rotation.x = Math.sin(angle) * 0.44;
    head.add(spike);
  }
  const crown = outlinedMesh(
    new THREE.ConeGeometry(0.25, 0.76, 6),
    material,
    { scale: 1.08 },
  );
  crown.position.set(0.04, 0.63, 0);
  crown.rotation.z = -0.16;
  head.add(crown);
}

function addFace(head, eyeColor, tattoo = false) {
  const eyeMaterial = new THREE.MeshBasicMaterial({
    color: new THREE.Color(eyeColor).multiplyScalar(2.7),
  });
  for (const side of [-1, 1]) {
    const eye = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.045, 0.018), eyeMaterial);
    eye.position.set(side * 0.17, 0.05, -0.34);
    head.add(eye);
  }
  if (tattoo) {
    const points = [];
    for (const side of [-1, 1]) {
      points.push(
        new THREE.Vector3(side * 0.08, 0.18, -0.345),
        new THREE.Vector3(side * 0.30, 0.00, -0.335),
        new THREE.Vector3(side * 0.13, -0.14, -0.34),
      );
    }
    const line = new THREE.LineSegments(
      new THREE.BufferGeometry().setFromPoints(points),
      new THREE.LineBasicMaterial({ color: 0x260009 }),
    );
    head.add(line);
  }
}

function baseRig(preset, palette) {
  const root = new THREE.Group();
  root.name = preset;
  const visual = new THREE.Group();
  root.add(visual);
  const hips = new THREE.Group();
  hips.position.y = 2.58;
  visual.add(hips);
  const torso = new THREE.Group();
  hips.add(torso);
  taper(torso, palette.body, 0.52, 0.38, 1.55, 0.77, 7);
  const neck = new THREE.Mesh(
    new THREE.CylinderGeometry(0.14, 0.17, 0.32, 7),
    toon(palette.skin),
  );
  neck.position.y = 1.64;
  torso.add(neck);
  const head = new THREE.Group();
  head.position.y = 2.08;
  torso.add(head);
  const headMesh = outlinedMesh(
    new THREE.SphereGeometry(0.36, 12, 8),
    toon(palette.skin),
  );
  headMesh.scale.set(0.92, 1.06, 0.9);
  head.add(headMesh);

  const leftLeg = limb(hips, palette.legs, 1.28, 0.17, -0.29, -0.02);
  const rightLeg = limb(hips, palette.legs, 1.28, 0.17, 0.29, -0.02);
  const leftKnee = limb(leftLeg, palette.legs, 1.22, 0.145, 0, -1.28);
  const rightKnee = limb(rightLeg, palette.legs, 1.22, 0.145, 0, -1.28);
  for (const [leg, x] of [[leftKnee, -0.02], [rightKnee, 0.02]]) {
    const foot = outlinedMesh(
      new THREE.BoxGeometry(0.38, 0.20, 0.72),
      toon(palette.boots),
    );
    foot.position.set(x, -1.18, -0.19);
    leg.add(foot);
  }

  const leftArm = limb(torso, palette.sleeves, 1.25, 0.14, -0.62, 1.24);
  const rightArm = limb(torso, palette.sleeves, 1.25, 0.14, 0.62, 1.24);
  leftArm.rotation.z = -0.11;
  rightArm.rotation.z = 0.11;
  const leftElbow = limb(leftArm, palette.sleeves, 1.12, 0.115, 0, -1.25);
  const rightElbow = limb(rightArm, palette.sleeves, 1.12, 0.115, 0, -1.25);
  const hands = [];
  for (const arm of [leftElbow, rightElbow]) {
    const hand = outlinedMesh(
      new THREE.SphereGeometry(0.17, 8, 6),
      toon(palette.skin),
    );
    hand.position.y = -1.08;
    arm.add(hand);
    hands.push(hand);
  }

  const belt = outlinedMesh(
    new THREE.CylinderGeometry(0.55, 0.55, 0.16, 8),
    toon(palette.accent, { emissive: palette.accent, emissiveIntensity: 0.12 }),
  );
  belt.position.y = -0.09;
  hips.add(belt);

  return {
    root,
    visual,
    hips,
    torso,
    head,
    headMesh,
    limbs: { leftArm, rightArm, leftElbow, rightElbow, leftLeg, rightLeg, leftKnee, rightKnee },
    hands,
    baseHeight: 5.4,
    pose: "idle",
    time: 0,
  };
}

function coatTails(parent, color, sideCount = 4) {
  const material = toon(color, { side: THREE.DoubleSide });
  for (let index = 0; index < sideCount; index += 1) {
    const angle = (index / sideCount) * Math.PI * 2;
    const panel = outlinedMesh(
      new THREE.ConeGeometry(0.25, 1.6, 4, 1, true, angle, 0.7),
      material,
      { scale: 1.025 },
    );
    panel.position.set(Math.cos(angle) * 0.25, -0.75, Math.sin(angle) * 0.2);
    panel.rotation.y = angle;
    parent.add(panel);
  }
}

function makeGojo() {
  const rig = baseRig("gojo_satoru", {
    body: 0x1d2231,
    legs: 0x11141c,
    boots: 0x07090e,
    sleeves: 0x252b3b,
    skin: 0xf1d4c2,
    accent: 0x7deeff,
  });
  addHairSpikes(rig.head, 0xf5f5f2, 11, 0.75, 0.31);
  const blindfold = outlinedMesh(
    new THREE.BoxGeometry(0.74, 0.16, 0.10),
    toon(0x05060a),
  );
  blindfold.position.set(0, 0.06, -0.38);
  rig.head.add(blindfold);
  coatTails(rig.hips, 0x10131c, 5);
  const collar = outlinedMesh(
    new THREE.TorusGeometry(0.3, 0.055, 5, 12, Math.PI),
    toon(0x263042),
  );
  collar.rotation.x = Math.PI * 0.5;
  collar.position.y = 1.54;
  rig.torso.add(collar);
  return rig;
}

function makeSukuna() {
  const rig = baseRig("ryomen_sukuna", {
    body: 0x251020,
    legs: 0x110a13,
    boots: 0x09070c,
    sleeves: 0xc21640,
    skin: 0xe9c9b6,
    accent: 0xff315f,
  });
  addHairSpikes(rig.head, 0xee8fa1, 12, 0.78, 0.33);
  addFace(rig.head, 0xff315f, true);
  taper(rig.torso, 0x8f0a2a, 0.45, 0.66, 1.05, 0.25, 5);
  coatTails(rig.hips, 0x7f0a25, 6);
  const obi = outlinedMesh(
    new THREE.TorusGeometry(0.49, 0.08, 4, 12),
    toon(0x12090f),
  );
  obi.rotation.x = Math.PI * 0.5;
  obi.position.y = -0.08;
  rig.hips.add(obi);
  return rig;
}

function makeMahoraga() {
  const root = new THREE.Group();
  const visual = new THREE.Group();
  root.add(visual);
  const hips = new THREE.Group();
  hips.position.y = 2.65;
  visual.add(hips);
  const torso = new THREE.Group();
  hips.add(torso);
  taper(torso, 0xe5e1d8, 0.58, 0.38, 1.55, 0.78, 5);
  const head = new THREE.Group();
  head.position.y = 2.02;
  torso.add(head);
  const skull = outlinedMesh(new THREE.OctahedronGeometry(0.5, 0), toon(0xeeeae0));
  skull.scale.set(0.88, 1.15, 0.82);
  head.add(skull);
  addFace(head, 0xffd45c);
  const wheel = new THREE.Group();
  wheel.position.set(0, 0.62, 0.34);
  head.add(wheel);
  const rim = new THREE.Mesh(
    new THREE.TorusGeometry(0.88, 0.055, 6, 32),
    new THREE.MeshBasicMaterial({ color: 0xd5aa64 }),
  );
  wheel.add(rim);
  for (let index = 0; index < 8; index += 1) {
    const spoke = new THREE.Mesh(
      new THREE.CylinderGeometry(0.025, 0.035, 0.76, 5),
      new THREE.MeshBasicMaterial({ color: COLORS.gold }),
    );
    spoke.rotation.z = (index / 8) * Math.PI * 2;
    spoke.position.set(Math.cos((index / 8) * Math.PI) * 0.4, Math.sin((index / 8) * Math.PI) * 0.4, 0);
    wheel.add(spoke);
  }
  const wheelMarker = new THREE.Mesh(new THREE.SphereGeometry(0.091, 8, 6),
    new THREE.MeshBasicMaterial({ color: 0xffe0a3, toneMapped: false }));
  wheelMarker.name = "mahoraga-wheel-turn-mark";
  wheelMarker.position.set(0, 0.88, 0.066);
  wheel.add(wheelMarker);

  const leftArm = limb(torso, 0xd8d3ca, 1.48, 0.18, -0.72, 1.25);
  const rightArm = limb(torso, 0xd8d3ca, 1.48, 0.18, 0.72, 1.25);
  const leftElbow = limb(leftArm, 0xc9c4bc, 1.30, 0.15, 0, -1.48);
  const rightElbow = limb(rightArm, 0xc9c4bc, 1.30, 0.15, 0, -1.48);
  const leftLeg = limb(hips, 0xcec9c1, 1.34, 0.20, -0.35, -0.05);
  const rightLeg = limb(hips, 0xcec9c1, 1.34, 0.20, 0.35, -0.05);
  const leftKnee = limb(leftLeg, 0xbab5ad, 1.18, 0.16, 0, -1.34);
  const rightKnee = limb(rightLeg, 0xbab5ad, 1.18, 0.16, 0, -1.34);
  const sword = outlinedMesh(
    new THREE.BoxGeometry(0.18, 4.4, 0.08),
    toon(0x9ea6ae, { emissive: 0xcceeff, emissiveIntensity: 0.13 }),
  );
  sword.position.set(0.05, -1.65, 0.15);
  sword.rotation.z = 0.10;
  rightElbow.add(sword);
  return {
    root, visual, hips, torso, head, headMesh: skull, wheel,
    wheelMarker, wheelRim: rim,
    wheelCue: new AdaptationWheelMotion(globalThis.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches),
    limbs: { leftArm, rightArm, leftElbow, rightElbow, leftLeg, rightLeg, leftKnee, rightKnee },
    hands: [],
    baseHeight: 5.6,
    metricVisualScale: true,
    pose: "idle",
    time: 0,
  };
}

function triangleGeometry(a, b, c) {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute([
    ...a, ...b, ...c,
  ], 3));
  geometry.computeVertexNormals();
  return geometry;
}

function makeAgito() {
  const rig = baseRig("merged_beast_agito", {
    body: 0x071a25,
    legs: 0x0a1b25,
    boots: 0x061119,
    sleeves: 0x0c3444,
    skin: 0x9ad7e1,
    accent: 0x5cf4ff,
  });
  addFace(rig.head, 0xcaffff);
  const wingMaterial = toon(0x2c9db5, {
    side: THREE.DoubleSide,
    emissive: 0x0b6178,
    emissiveIntensity: 0.55,
  });
  for (const side of [-1, 1]) {
    const wing = outlinedMesh(
      triangleGeometry(
        [0, 0, 0],
        [side * 3.15, 1.25, 0.4],
        [side * 1.65, -1.75, -0.15],
      ),
      wingMaterial,
      { scale: 1.018 },
    );
    wing.position.set(side * 0.28, 1.12, 0.16);
    rig.torso.add(wing);
  }
  const tailCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, -0.2, 0.3),
    new THREE.Vector3(0.55, -0.25, 1.3),
    new THREE.Vector3(-0.8, -0.15, 2.4),
    new THREE.Vector3(1.3, -0.08, 3.4),
  ]);
  const tail = outlinedMesh(
    new THREE.TubeGeometry(tailCurve, 20, 0.14, 6, false),
    toon(0x2f7886),
  );
  rig.hips.add(tail);
  const antlers = new THREE.Group();
  for (const side of [-1, 1]) {
    const antler = outlinedMesh(
      new THREE.ConeGeometry(0.06, 1.25, 4),
      toon(0xffd45c, { emissive: 0xffb52e, emissiveIntensity: 0.3 }),
    );
    antler.position.set(side * 0.27, 0.70, 0.05);
    antler.rotation.z = side * 0.26;
    antlers.add(antler);
  }
  rig.head.add(antlers);
  return rig;
}

function makeUnknown(preset) {
  const rig = baseRig(preset, {
    body: 0x273348,
    legs: 0x151c2a,
    boots: 0x0c1019,
    sleeves: 0x36465f,
    skin: 0xd9c3b2,
    accent: 0xb78cff,
  });
  addHairSpikes(rig.head, 0x7d87a4, 8, 0.48, 0.3);
  addFace(rig.head, 0xb78cff);
  return rig;
}

function normalizeExternalModel(source, vrm = null) {
  const model = vrm ? source : source.clone(true);
  const bounds = new THREE.Box3().setFromObject(model);
  const size = bounds.getSize(new THREE.Vector3());
  const scale = 5.5 / Math.max(0.001, size.y);
  model.scale.multiplyScalar(scale);
  const scaledBounds = new THREE.Box3().setFromObject(model);
  model.position.y -= scaledBounds.min.y;
  const meshes = [];
  model.traverse((child) => {
    if (child.isMesh) meshes.push(child);
  });
  for (const child of meshes) {
    const sourceMaterial = Array.isArray(child.material) ? child.material : [child.material];
    const converted = sourceMaterial.map((old) => {
      if (!old) return old;
      const color = old.color?.clone?.() ?? new THREE.Color(0x8290aa);
      const peak = Math.max(color.r, color.g, color.b);
      if (peak > 0.62) color.multiplyScalar(0.62 / peak);
      const material = toon(color.getHex(), {
        side: old.side,
        transparent: old.transparent,
        opacity: old.opacity,
      });
      for (const property of [
        "map",
        "alphaMap",
        "normalMap",
        "aoMap",
        "vertexColors",
        "alphaTest",
        "depthWrite",
      ]) {
        if (old[property] !== undefined) material[property] = old[property];
      }
      material.name = old.name || "ExternalToon";
      return material;
    });
    child.material = Array.isArray(child.material) ? converted : converted[0];
    if (!child.material?.transparent) {
      const outlineMaterial = new THREE.MeshBasicMaterial({
        color: 0x000000,
        side: THREE.BackSide,
        depthWrite: false,
      });
      const shell = child.isSkinnedMesh
        ? new THREE.SkinnedMesh(child.geometry, outlineMaterial)
        : new THREE.Mesh(child.geometry, outlineMaterial);
      if (child.isSkinnedMesh) {
        shell.bind(child.skeleton, child.bindMatrix);
        shell.bindMode = child.bindMode;
      }
      shell.scale.multiplyScalar(1.018);
      child.add(shell);
    }
  }
  const wrapper = new THREE.Group();
  wrapper.add(model);
  const humanoidBones = {};
  if (vrm?.humanoid?.getNormalizedBoneNode) {
    for (const name of [
      "hips",
      "spine",
      "chest",
      "neck",
      "head",
      "leftUpperArm",
      "rightUpperArm",
      "leftLowerArm",
      "rightLowerArm",
      "leftUpperLeg",
      "rightUpperLeg",
      "leftLowerLeg",
      "rightLowerLeg",
    ]) {
      const node = vrm.humanoid.getNormalizedBoneNode(name);
      if (node) {
        humanoidBones[name] = {
          node,
          rest: node.quaternion.clone(),
        };
      }
    }
  }
  return { wrapper, model, vrm, humanoidBones };
}

function createActorModel(preset) {
  if (preset === "gojo_satoru" && externalModel && !skillAB.active) {
    const normalized = normalizeExternalModel(externalModel, externalVRM);
    const root = normalized.wrapper;
    const rig = {
      root,
      visual: root,
      hips: root,
      torso: root,
      head: root,
      limbs: {},
      hands: [],
      baseHeight: 5.4,
      pose: "idle",
      time: 0,
      external: true,
      vrm: normalized.vrm,
      humanoidBones: normalized.humanoidBones,
      model: normalized.model,
    };
    return rig;
  }
  if (preset === "gojo_satoru") return makeGojo();
  if (preset === "ryomen_sukuna") return makeSukuna();
  if (preset === "mahoraga") return makeMahoraga();
  if (preset === "merged_beast_agito") return makeAgito();
  return makeUnknown(preset);
}

function syncActors(nextState) {
  const visible = new Set(nextState.actors.map((actor) => actor.preset));
  for (const [preset, model] of actors) {
    if (!visible.has(preset)) {
      scene.remove(model.root);
      actors.delete(preset);
    }
  }
  for (const actorState of nextState.actors) {
    let model = actors.get(actorState.preset);
    if (!model) {
      model = createActorModel(actorState.preset);
      model.root.position.set(...actorState.pos);
      model.root.rotation.y = actorState.yaw;
      scene.add(model.root);
      actors.set(actorState.preset, model);
    }
  }
}

function dampAngle(current, target, lambda, dt) {
  let delta = ((target - current + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (delta < -Math.PI) delta += Math.PI * 2;
  return current + delta * (1 - Math.exp(-lambda * dt));
}

function resetPoseTargets(rig) {
  if (!rig.limbs || !rig.torso) return;
  rig.torso.rotation.set(0, 0, 0);
  rig.hips.rotation.set(0, 0, 0);
  rig.limbs.leftArm.rotation.set(0, 0, -0.11);
  rig.limbs.rightArm.rotation.set(0, 0, 0.11);
  rig.limbs.leftElbow.rotation.set(0, 0, 0);
  rig.limbs.rightElbow.rotation.set(0, 0, 0);
  rig.limbs.leftLeg.rotation.set(0, 0, 0);
  rig.limbs.rightLeg.rotation.set(0, 0, 0);
  rig.limbs.leftKnee.rotation.set(0, 0, 0);
  rig.limbs.rightKnee.rotation.set(0, 0, 0);
}

function applyExternalPose(model, actorState, dt) {
  const bones = model.humanoidBones;
  if (!bones || !Object.keys(bones).length) return;
  for (const { node, rest } of Object.values(bones)) {
    node.quaternion.copy(rest);
  }
  const pose = actorState.pose || "idle";
  const breathing = Math.sin(model.time * 2.1) * 0.025;
  const setBone = (name, x = 0, y = 0, z = 0) => {
    const bone = bones[name];
    if (!bone) return;
    const offset = new THREE.Quaternion().setFromEuler(
      new THREE.Euler(x, y, z, "XYZ"),
    );
    bone.node.quaternion.multiply(offset);
  };

  setBone("spine", breathing * 0.25, 0, 0);
  setBone("chest", -0.035 + breathing, 0, 0);
  setBone("leftUpperArm", 0.04, 0, -1.16);
  setBone("rightUpperArm", 0.04, 0, 1.16);
  setBone("leftLowerArm", -0.12, 0, -0.10);
  setBone("rightLowerArm", -0.12, 0, 0.10);

  if (pose === "run") {
    const stride = Math.sin(model.time * 10.5) * 0.72;
    setBone("leftUpperLeg", stride);
    setBone("rightUpperLeg", -stride);
    setBone("leftLowerLeg", Math.max(0, -stride) * 0.55);
    setBone("rightLowerLeg", Math.max(0, stride) * 0.55);
    setBone("leftUpperArm", -stride * 0.58, 0, -1.12);
    setBone("rightUpperArm", stride * 0.58, 0, 1.12);
  } else if (pose === "windup") {
    setBone("spine", -0.50);
    setBone("chest", -0.12, 0, 0);
    setBone("leftUpperArm", 0.58, 0, -0.70);
    setBone("rightUpperArm", 0.58, 0, 0.70);
    setBone("leftLowerArm", -0.46, 0, -0.18);
    setBone("rightLowerArm", -0.46, 0, 0.18);
  } else if (pose === "dash") {
    setBone("spine", -0.43);
    setBone("leftUpperLeg", 0.68);
    setBone("rightUpperLeg", -0.58);
    setBone("leftLowerLeg", 0.26);
    setBone("rightLowerLeg", 0.48);
    setBone("leftUpperArm", -0.82, 0, -0.85);
    setBone("rightUpperArm", -0.52, 0, 0.88);
  } else if (pose.startsWith("combo")) {
    const combo = Number(pose.slice(-1));
    const swing = combo === 1 ? -1 : combo === 2 ? 1 : 0.7;
    setBone("chest", -0.12, -swing * 0.34, 0);
    setBone("rightUpperArm", swing * 1.08, 0, 0.44);
    setBone("rightLowerArm", -0.62, 0, 0.12);
    setBone("leftUpperArm", -swing * 0.34, 0, -1.02);
  } else if (pose === "jump") {
    setBone("spine", -0.20);
    setBone("leftUpperLeg", -0.44);
    setBone("rightUpperLeg", -0.26);
    setBone("leftLowerLeg", 0.84);
    setBone("rightLowerLeg", 0.70);
    setBone("leftUpperArm", -0.34, 0, -0.66);
    setBone("rightUpperArm", -0.34, 0, 0.66);
  } else if (pose === "hit") {
    setBone("spine", 0.30, 0, Math.sin(model.time * 38) * 0.055);
    setBone("leftUpperArm", 0, 0, -1.36);
    setBone("rightUpperArm", 0, 0, 1.36);
  } else if (pose === "stun") {
    setBone("chest", 0, 0, Math.sin(model.time * 12) * 0.04);
    setBone("head", 0, 0, Math.sin(model.time * 8.5) * 0.08);
    setBone("leftUpperArm", 0, 0, -1.32);
    setBone("rightUpperArm", 0, 0, 1.32);
  } else {
    setBone("leftUpperArm", Math.sin(model.time * 1.8) * 0.035, 0, -1.16);
    setBone("rightUpperArm", -Math.sin(model.time * 1.8) * 0.035, 0, 1.16);
  }
  model.model.rotation.x *= Math.exp(-8 * dt);
}

function updateActor(model, actorState, rawDt, adaptation = null) {
  const dt = cameraMode !== "player" && performance.now() < hitstopUntil ? 0 : Math.min(rawDt, 0.05);
  model.time += dt;
  const actorScale = Number.isFinite(actorState.body_height)&&actorState.body_height>0 ?
    actorState.body_height/Math.max(.01,model.baseHeight) :
    THREE.MathUtils.clamp(Number(actorState.scale) || 1, 0.35, 3);
  const metricVisual = model.metricVisualScale && Number.isFinite(actorState.body_height) && actorState.body_height > 0;
  const scaleNode = metricVisual ? model.visual : model.root;
  if (model.metricVisualScale) (metricVisual ? model.root : model.visual).scale.setScalar(1);
  scaleNode.scale.lerp(new THREE.Vector3(actorScale, actorScale, actorScale), 1 - Math.exp(-9 * dt));
  const target = new THREE.Vector3(...actorState.pos);
  model.root.position.lerp(target, 1 - Math.exp(-14 * dt));
  model.root.rotation.y = dampAngle(model.root.rotation.y, actorState.yaw, 16, dt);

  const pose = actorState.pose || "idle";
  if (model.pose !== pose) {
    if (pose === "dash" || (pose.startsWith("combo") && !model.pose.startsWith("combo"))) {
      spawnAfterimages(model, actorState);
    }
    model.pose = pose;
  }
  if (model.external) {
    applyExternalPose(model, actorState, dt);
    if (model.vrm?.update) model.vrm.update(dt);
    return;
  }
  if (!model.limbs?.leftArm || !model.torso) return;
  resetPoseTargets(model);
  const breathe = Math.sin(model.time * 2.1) * 0.025;
  model.torso.position.y = breathe;
  model.head.rotation.z = Math.sin(model.time * 1.4) * 0.018;

  if (pose === "run") {
    const stride = Math.sin(model.time * 10.5) * 0.72;
    model.limbs.leftLeg.rotation.x = stride;
    model.limbs.rightLeg.rotation.x = -stride;
    model.limbs.leftKnee.rotation.x = Math.max(0, -stride) * 0.55;
    model.limbs.rightKnee.rotation.x = Math.max(0, stride) * 0.55;
    model.limbs.leftArm.rotation.x = -stride * 0.64;
    model.limbs.rightArm.rotation.x = stride * 0.64;
  } else if (pose === "windup") {
    model.torso.rotation.x = -0.61;
    model.hips.rotation.x = 0.12;
    model.limbs.leftArm.rotation.x = 0.64;
    model.limbs.rightArm.rotation.x = 0.64;
    model.limbs.leftElbow.rotation.x = -0.54;
    model.limbs.rightElbow.rotation.x = -0.54;
  } else if (pose === "dash") {
    model.visual.rotation.x = -0.52;
    model.limbs.leftLeg.rotation.x = 0.72;
    model.limbs.rightLeg.rotation.x = -0.55;
    model.limbs.leftArm.rotation.x = -0.85;
    model.limbs.rightArm.rotation.x = -0.55;
  } else if (pose.startsWith("combo")) {
    const combo = Number(pose.slice(-1));
    const swing = combo === 1 ? -1 : combo === 2 ? 1 : 0.7;
    model.hips.rotation.y = -swing * 0.28;
    model.torso.rotation.y = -swing * 0.38;
    model.limbs.rightArm.rotation.x = swing * 1.15;
    model.limbs.rightElbow.rotation.x = -0.68;
    model.limbs.leftArm.rotation.x = -swing * 0.46;
  } else if (pose === "jump") {
    model.hips.position.y = 2.58 + Math.sin(model.time * 10) * 0.05;
    model.limbs.leftLeg.rotation.x = -0.42;
    model.limbs.rightLeg.rotation.x = -0.25;
    model.limbs.leftKnee.rotation.x = 0.85;
    model.limbs.rightKnee.rotation.x = 0.72;
    model.limbs.leftArm.rotation.z -= 0.42;
    model.limbs.rightArm.rotation.z += 0.42;
  } else if (pose === "hit" || pose === "hit_heavy") {
    const heavy = pose === "hit_heavy";
    model.torso.rotation.x = heavy ? 0.56 : 0.36;
    model.hips.rotation.x = heavy ? 0.16 : 0.08;
    model.torso.rotation.z = Math.sin(model.time * 44) * (heavy ? 0.14 : 0.08);
    model.head.rotation.x = heavy ? 0.35 : 0.18;
    model.limbs.leftArm.rotation.z -= heavy ? 0.58 : 0.38;
    model.limbs.rightArm.rotation.z += heavy ? 0.58 : 0.38;
    model.limbs.leftArm.rotation.x = heavy ? -0.45 : -0.22;
    model.limbs.rightArm.rotation.x = heavy ? -0.45 : -0.22;
  } else if (pose === "stun") {
    model.torso.rotation.z = Math.sin(model.time * 12) * 0.04;
    model.head.rotation.z += Math.sin(model.time * 8.5) * 0.08;
    model.limbs.leftArm.rotation.z -= 0.25;
    model.limbs.rightArm.rotation.z += 0.25;
  } else {
    model.limbs.leftArm.rotation.x = Math.sin(model.time * 1.8) * 0.035;
    model.limbs.rightArm.rotation.x = -Math.sin(model.time * 1.8) * 0.035;
  }
  if (model.wheel) {
    model.wheelCue.sync(adaptation);
    model.wheelCue.step(dt);
    model.wheel.rotation.z = model.wheelCue.rotation;
    model.wheelRim.material.color.setHex(0xd5aa64).multiplyScalar(1 + 0.38 * model.wheelCue.pulse);
    model.wheelMarker.scale.setScalar(1 + 0.17 * model.wheelCue.pulse);
  }
  model.visual.rotation.x *= Math.exp(-8 * dt);
  model.hips.rotation.y *= Math.exp(-7 * dt);
  model.torso.rotation.y *= Math.exp(-6 * dt);

  const flash = Math.max(0, Math.min(1, Number(actorState.hit_flash) || 0));
  if (flash > 0.02 || model._wasHitFlashing) {
    model.visual.traverse((child) => {
      if (!child.isMesh || !child.material || !child.material.emissive) return;
      const mat = child.material;
      if (mat.userData.__origEmissiveHex === undefined) {
        mat.userData.__origEmissiveHex = mat.emissive.getHex();
        mat.userData.__origEmissiveInt = mat.emissiveIntensity ?? 1.0;
      }
      if (flash > 0.02) {
        mat.emissive.setHex(0xff5245);
        mat.emissiveIntensity = Math.max(mat.userData.__origEmissiveInt, 0.45 + flash * 1.65);
      } else {
        mat.emissive.setHex(mat.userData.__origEmissiveHex);
        mat.emissiveIntensity = mat.userData.__origEmissiveInt;
      }
    });
    model._wasHitFlashing = flash > 0.02;
  }
}

function spawnAfterimages(model, actorState) {
  if (ghosts.length >= 2) return;
  for (let index = 0; index < 1; index += 1) {
    const clone = model.visual.clone(true);
    clone.position.copy(model.root.position);
    clone.rotation.copy(model.root.rotation);
    clone.position.x -= Math.sin(actorState.yaw) * 0.75;
    clone.position.z -= Math.cos(actorState.yaw) * 0.75;
    clone.traverse((child) => {
      if (!child.isMesh) return;
      child.material = new THREE.MeshBasicMaterial({
        color: actorState.preset === "ryomen_sukuna" ? COLORS.red : COLORS.cyan,
        transparent: true,
        opacity: 0.12,
        depthWrite: false,
        side: THREE.DoubleSide,
      });
    });
    scene.add(clone);
    ghosts.push({ object: clone, life: 0.34 + index * 0.03, maxLife: 0.34 + index * 0.03 });
  }
}

function updateGhosts(dt) {
  for (let index = ghosts.length - 1; index >= 0; index -= 1) {
    const ghost = ghosts[index];
    ghost.life -= dt;
    ghost.object.traverse((child) => {
      if (child.isMesh) child.material.opacity = Math.max(0, ghost.life / ghost.maxLife) * 0.20;
    });
    if (ghost.life <= 0) {
      scene.remove(ghost.object);
      ghosts.splice(index, 1);
    }
  }
}

function setupLighting() {
  scene.add(new THREE.HemisphereLight(0xc2d4f5, 0x624357, 0.86));
  const moon = new THREE.DirectionalLight(0xe2e8ff, 2.05);
  moon.position.set(-32, 54, -22);
  scene.add(moon);
  const cyan = new THREE.PointLight(0x7cbcff, 54, 62, 1.7);
  cyan.position.set(-18, 8, -6);
  scene.add(cyan);
  const red = new THREE.PointLight(0xff7857, 65, 72, 1.8);
  red.position.set(18, 7, 6);
  scene.add(red);
  const gold = new THREE.PointLight(COLORS.gold, 35, 44, 2);
  gold.position.set(0, 4, -24);
  scene.add(gold);
}

function makeNeonTexture(seed, baseColor, glassColor) {
  const canvas = document.createElement("canvas");
  canvas.width = 384;
  canvas.height = 1024;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = baseColor;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const random = mulberry32(seed);
  const palettes = ["#67eaff", "#ff5c77", "#ffd876", "#be98ff"];
  for (let row = 0; row < 44; row += 1) {
    for (let col = 0; col < 12; col += 1) {
      const lit = random() > 0.38;
      ctx.fillStyle = lit ? palettes[Math.floor(random() * palettes.length)] : glassColor;
      ctx.globalAlpha = lit ? 0.72 + random() * 0.28 : 0.18;
      ctx.fillRect(12 + col * 30, 10 + row * 21, 17, 9);
    }
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "rgba(255,255,255,.15)";
  ctx.fillRect(0, 8, 2, 1008);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  return texture;
}

function mulberry32(seed) {
  let value = seed >>> 0;
  return () => {
    value += 0x6D2B79F5;
    let t = value;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function clearBuildingProxies() {
  for (const root of buildings.values()) {
    scene.remove(root);
    const geometries = new Set();
    const materials = new Set();
    root.traverse((node) => {
      if (node.geometry) geometries.add(node.geometry);
      if (node.material) materials.add(node.material);
    });
    for (const geometry of geometries) geometry.dispose();
    for (const material of materials) material.dispose();
    root.userData.material.map?.dispose();
  }
  buildings.clear();
  for (const shell of glbArenaShells.values()) scene.remove(shell);
  glbArenaShells.clear();
}

function buildCity(description) {
  for (const item of description) {
    const [width, height, depth] = item.size;
    const facade = makeNeonTexture(item.seed, item.base_color, item.glass_color);
    const material = new THREE.MeshToonMaterial({
      color: 0x354159,
      gradientMap: gradient,
      map: facade,
      emissive: 0xffffff,
      emissiveMap: facade,
      emissiveIntensity: 0.72,
    });
    const geometry = new THREE.BoxGeometry(width, height, depth);
    const mesh = outlinedMesh(geometry, material, { scale: 1.006 });
    mesh.position.set(0, height * 0.5, 0);
    const root = new THREE.Group();
    root.name = `comparison-building:${item.id}`;
    root.position.set(item.pos[0], 0, item.pos[2]);
    root.add(mesh);
    const roof = outlinedMesh(
      new THREE.BoxGeometry(width * 0.23, 3.4, depth * 0.23),
      toon(0x172134),
    );
    roof.position.set(0, height + 1.7, 0);
    root.add(roof);
    const antenna = new THREE.Mesh(
      new THREE.CylinderGeometry(0.05, 0.08, 10, 6),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(COLORS.red).multiplyScalar(1.5) }),
    );
    antenna.position.set(0, height + 8.2, 0);
    root.add(antenna);
    root.userData = { ...item, mesh, roof, antenna, material, baseHeight: height };
    scene.add(root);
    buildings.set(item.id, root);
  }
}

let shibuyaTowerGlbTemplate = null;
let shibuyaTowerGlbRequested = false;
const glbArenaShells = new Map();

async function initShibuyaTowerGlb() {
  if (shibuyaTowerGlbRequested) return;
  shibuyaTowerGlbRequested = true;
  try {
    // This proxy is only used in the explicitly selected comparison view.
    const { GLTFLoader } = await import("three/addons/loaders/GLTFLoader.js");
    const glbLoader = new GLTFLoader();
    glbLoader.load(
      "/assets/models/shibuya_tower.glb",
      (gltf) => {
        shibuyaTowerGlbTemplate = gltf.scene;
        shibuyaTowerGlbTemplate.traverse((child) => {
          if (child.isMesh) {
            child.castShadow = false;
            child.receiveShadow = true;
          }
        });
        // GLB proxy shells are only for the explicitly selected comparison view.
        if (!vectorMode && Array.isArray(state?.buildings)) {
          syncGlbArenaShells(state.buildings);
          syncRenderModeVisibility();
        }
      },
      undefined,
      () => {},
    );
  } catch {
    // Silent fallback if GLB unavailable
  }
}

function syncGlbArenaShells(description) {
  if (vectorMode || !shibuyaTowerGlbTemplate || !Array.isArray(description)) return;
  const activeIds = new Set();
  for (const item of description) {
    if (item.kind !== "skyscraper" && item.kind !== "midrise") continue;
    activeIds.add(item.id);
    let shell = glbArenaShells.get(item.id);
    if (!shell) {
      shell = shibuyaTowerGlbTemplate.clone(true);
      shell.name = `comparison-shell:${item.id}`;
      shell.position.set(item.pos[0], 0.0, item.pos[2]);
      shell.scale.set(item.size[0] * 1.02, item.size[1] * 1.01, item.size[2] * 1.02);
      scene.add(shell);
      glbArenaShells.set(item.id, shell);
    }
    const integrity = Number(item.integrity ?? 1.0);
    shell.userData.intact = integrity >= 0.86;
    shell.visible = shell.userData.intact;
  }
  for (const [id, shell] of glbArenaShells) {
    if (!activeIds.has(id)) {
      scene.remove(shell);
      glbArenaShells.delete(id);
    }
  }
}
function updateBuildings(description) {
  if (usesVectorCity()) return;
  initShibuyaTowerGlb();
  syncGlbArenaShells(description);
  if (buildings.size === 0) buildCity(description);
  for (const item of description) {
    const root = buildings.get(item.id);
    if (!root) continue;
    root.visible = !glbArenaShells.get(item.id)?.visible;
    const integrity = Math.max(0.08, item.integrity);
    const targetScale = 0.10 + integrity * 0.90;
    const mesh = root.userData.mesh;
    mesh.scale.y = THREE.MathUtils.lerp(mesh.scale.y, targetScale, 0.12);
    mesh.position.y = (root.userData.baseHeight * mesh.scale.y) * 0.5;
    root.userData.mesh.material.emissiveIntensity = integrity < 0.65 ? 0.22 : 0.72;
  }
}

let groundLandscape;
function buildGround() {
  const groundMaterial = toon(0x111725);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(330, 330, 1, 1), groundMaterial);
  ground.rotation.x = -Math.PI * 0.5;
  ground.position.y = -0.58;
  ground.name = "arena-ground-backing";

  // One four-sided mesh only outside the ±160m detailed city. It supports the
  // far horizon without painting a flat plane over the destructible play area.
  const farGround = new THREE.BufferGeometry();
  const corners = [[-1, -1], [-1, 1], [1, 1], [1, -1]];
  const positions = [161.80, 900.0].flatMap((extent) =>
    corners.flatMap(([x, z]) => [x * extent, -0.58, z * extent]));
  const indices = [];
  for (let i = 0; i < 4; i += 1) {
    const next = (i + 1) % 4;
    indices.push(i, i + 4, next + 4, i, next + 4, next);
  }
  farGround.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  farGround.setIndex(indices);
  farGround.computeVertexNormals();
  const horizonApron = new THREE.Mesh(farGround, groundMaterial);
  horizonApron.name = "far-city-ground-apron";
  const decor = new THREE.Group();
  decor.name = "simple-mode-road-markings";
  const macroBacking = new THREE.Mesh(new THREE.PlaneGeometry(10000, 10000), groundMaterial);
  macroBacking.rotation.x = -Math.PI * .5;
  macroBacking.position.y = -4.8;
  macroBacking.visible = false;
  groundLandscape = { backing: ground, horizonApron, macroBacking, decor, substrate: new TerrainSubstrate(scene) };
  scene.add(ground, horizonApron, macroBacking, decor);

  const roadMaterial = toon(0x090d16);
  for (const [x, z, w, d] of [[0, 0, 24, 330], [0, 0, 330, 24]]) {
    const road = new THREE.Mesh(new THREE.PlaneGeometry(w, d), roadMaterial);
    road.rotation.x = -Math.PI * 0.5;
    road.position.set(x, 0.012, z);
    decor.add(road);
  }
  const stripeMaterial = new THREE.MeshBasicMaterial({ color: 0xddeaff });
  for (let index = -7; index <= 7; index += 1) {
    for (const axis of ["x", "z"]) {
      const stripe = new THREE.Mesh(
        new THREE.PlaneGeometry(axis === "x" ? 5.2 : 0.65, axis === "x" ? 0.65 : 5.2),
        stripeMaterial,
      );
      stripe.rotation.x = -Math.PI * 0.5;
      if (axis === "x") stripe.position.set(index * 1.45, 0.025, 18);
      else stripe.position.set(-18, 0.025, index * 1.45);
      decor.add(stripe);
    }
  }

  const grid = new THREE.GridHelper(300, 60, 0x17253c, 0x0d1422);
  grid.position.y = 0.015;
  grid.material.transparent = true;
  grid.material.opacity = 0.15;
  decor.add(grid);

  const shrine = new THREE.Group();
  const toriiMaterial = toon(0x3b0916);
  for (const x of [-4.2, 4.2]) {
    const pillar = outlinedMesh(new THREE.BoxGeometry(0.72, 7.2, 0.72), toriiMaterial);
    pillar.position.set(x, 3.6, 0);
    shrine.add(pillar);
  }
  const top = outlinedMesh(new THREE.BoxGeometry(11.2, 0.66, 0.82), toriiMaterial);
  top.position.y = 7.05;
  shrine.add(top);
  const beam = outlinedMesh(new THREE.BoxGeometry(8.2, 0.49, 0.64), toriiMaterial);
  beam.position.y = 5.72;
  shrine.add(beam);
  shrine.position.set(0, 0, -27);
  groundLandscape.shrine = shrine;
  scene.add(shrine);
}

function syncRigidBlocks(blocks) {
  if (usesVectorCity()) {
    if (projectiles.rigidBlocks) {
      for (const object of projectiles.rigidBlocks.values()) {
        scene.remove(object);
      }
      projectiles.rigidBlocks.clear();
    }
    return;
  }
  const wanted = new Set(blocks.map((block) => block.id));
  for (const [id, object] of projectiles.rigidBlocks ?? []) {
    if (!wanted.has(id)) {
      scene.remove(object);
      projectiles.rigidBlocks.delete(id);
    }
  }
  if (!projectiles.rigidBlocks) projectiles.rigidBlocks = new Map();
  for (const block of blocks) {
    let mesh = projectiles.rigidBlocks.get(block.id);
    if (!mesh) {
      mesh = outlinedMesh(
        new THREE.BoxGeometry(block.size[0], block.size[1], block.size[2]),
        toon(new THREE.Color(block.color).getHex()),
        { scale: 1.025 },
      );
      scene.add(mesh);
      projectiles.rigidBlocks.set(block.id, mesh);
    }
    mesh.position.set(...block.pos);
    if (!block.settled) {
      mesh.rotation.x += block.spin[0] * 0.016;
      mesh.rotation.y += block.spin[1] * 0.016;
      mesh.rotation.z += block.spin[2] * 0.016;
    }
    mesh.scale.set(1, 1, 1);
  }
}

const projectileAxis = new THREE.Vector3(0, 0, 1);
const projectileDirection = new THREE.Vector3();
const TRAIL_SAMPLES = 24;

function removeProjectile(projectile) {
  scene.remove(projectile.group);
  if (projectile.trail) scene.remove(projectile.trail);
  projectile.group.traverse((child) => {
    child.geometry?.dispose();
    child.material?.dispose();
  });
  projectile.trail?.geometry.dispose();
  projectile.trail?.material.dispose();
}

function syncProjectiles(items) {
  const wanted = new Set(items.map((item) => item.id));
  for (const [id, object] of projectiles) {
    if (!wanted.has(id)) {
      removeProjectile(object);
      projectiles.delete(id);
    }
  }
  for (const item of items) {
    const cuttingEdge = isTravelingSlash(item);
    let object = projectiles.get(item.id);
    if (object && (object.cuttingEdge !== cuttingEdge || object.skill !== item.skill)) {
      removeProjectile(object);
      projectiles.delete(item.id);
      object = null;
    }
    if (!object) {
      object = makeProjectile(item, cuttingEdge);
      projectiles.set(item.id, object);
      object.skill=item.skill;
      if (cuttingEdge && typeof item.owner_id==="string") wristReleases.set(item.owner_id,performance.now());
      scene.add(object.group);
      if (object.trail) scene.add(object.trail);
    }
    object.group.position.set(...item.pos);
    projectileDirection.set(...item.velocity);
    if (projectileDirection.lengthSq() > 0.01) {
      object.group.quaternion.setFromUnitVectors(projectileAxis, projectileDirection.normalize());
    }
    if (object.flow?.kind==="purple" || object.flow?.kind==="red") { updatePurpleWake(object.trail,item); continue; }
    if (!object.trail) continue;
    const samples = item.trail.slice(-(TRAIL_SAMPLES - 1));
    samples.push(item.pos);
    for (let i = 0; i < samples.length; i += 1) object.trailPoints.setXYZ(i, ...samples[i]);
    object.trailPoints.needsUpdate = true;
    object.trail.geometry.setDrawRange(0, samples.length);
  }
}

function makeProjectile(item, cuttingEdge = false) {
  if (item.skill === "debris_hurl") return makeDebrisHurl(item);
  if (item.skill === "fuga_flame") {
    const group=makeFurnacePlume(item.radius);
    const art=makeProjectileElementArt(item.radius,{...projectileArtTraits(item),fire:false},false);
    if (art) group.add(art);
    return { group, cuttingEdge:false, furnace:true };
  }
  const traits = projectileArtTraits(item);
  const { fire: thermal, electric } = traits;
  let edgeColor = item.color;
  if (thermal || electric) edgeColor = new THREE.Color(item.color).lerp(new THREE.Color(thermal ? "#ffad50" : "#76dbff"), 0.72);
  const group = cuttingEdge ? makeDismantleBlade(item.radius, edgeColor) : new THREE.Group();
  const pale = new THREE.Color(item.color).lerp(new THREE.Color("#fff0fc"), 0.44);
  const kind=flightKind(item.skill);
  if(kind && !cuttingEdge){
    const flow=makeLimitlessFlow(kind);group.add(flow.root);flow.root.scale.setScalar(item.radius);
    const art=makeProjectileElementArt(item.radius,traits,false);if(art)group.add(art);
    return {group,flow,cuttingEdge:false,trail:kind==="purple"||kind==="red"?makePurpleWake(kind):null};
  }
  if (!cuttingEdge) {
    const core=new THREE.Mesh(new THREE.IcosahedronGeometry(item.radius*.60,1),new THREE.MeshBasicMaterial({color:pale}));
    core.scale.set(.62,.62,1.38);group.add(core);
    const contour=new THREE.Mesh(new THREE.TorusGeometry(item.radius*.47,item.radius*.042,5,32),
      new THREE.MeshBasicMaterial({color:edgeColor}));
    contour.position.z=-item.radius*.28;
    group.add(contour);
  }
  const elementArt = makeProjectileElementArt(item.radius, traits, cuttingEdge);
  if (elementArt) group.add(elementArt);
  // Even the faint centerline made the cut read as a laser. The blade
  // carries a transverse aftercut instead, with no line along its flight.
  if (cuttingEdge) return { group, cuttingEdge };
  const trailPoints = new THREE.BufferAttribute(new Float32Array(TRAIL_SAMPLES * 3), 3);
  trailPoints.setUsage(THREE.DynamicDrawUsage);
  const trailGeometry = new THREE.BufferGeometry();
  trailGeometry.setAttribute("position", trailPoints);
  const trail = new THREE.Line(trailGeometry, new THREE.LineBasicMaterial({
    color: item.color, transparent: true, opacity: 0.68, depthWrite: false,
  }));
  trail.frustumCulled = false;
  return { group, trail, trailPoints, cuttingEdge };
}

function slashSignature(arc) {
  return `${arc.origin.map((v) => v.toFixed(1)).join(",")}|${arc.target.map((v) => v.toFixed(1)).join(",")}|${arc.combo}`;
}

function syncSlashArcs(items) {
  const now = performance.now();
  for (const item of items) {
    const key = slashSignature(item);
    if (slashEffects.has(key)) continue;
    if (slashEffects.size >= 3) {
      const oldestKey = slashEffects.keys().next().value;
      const oldest = slashEffects.get(oldestKey);
      if (oldest) scene.remove(oldest.group);
      slashEffects.delete(oldestKey);
    }
    const effect = makeSlashEffect(item);
    slashEffects.set(key, effect);
    scene.add(effect.group);
    setTimeout(() => {
      const current = slashEffects.get(key);
      if (!current) return;
      scene.remove(current.group);
      slashEffects.delete(key);
    }, Math.min(190, Math.max(110, item.duration * 1000)));
  }
  for (const [key, effect] of slashEffects) {
    effect.group.children.forEach((child) => {
      if (child.material) child.material.opacity *= 0.92;
    });
    if (now - effect.created > 420) {
      scene.remove(effect.group);
      slashEffects.delete(key);
    }
  }
}

function makeSlashEffect(item) {
  const group = new THREE.Group();
  const start = new THREE.Vector3(...item.origin);
  const end = new THREE.Vector3(...item.target);
  start.y += 2.6;
  end.y += 2.6;
  const color = new THREE.Color(item.color || "#ff2e55");
  const isGojoLimitless = color.b > color.r * 1.15;

  if (isGojoLimitless) {
    // Clean single Limitless spatial distortion ring (no bloated 5-mesh neon cloud)
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.95, 0.032, 6, 28),
      new THREE.MeshBasicMaterial({
        color: 0x52e8ff,
        transparent: true,
        opacity: 0.56,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    ring.position.copy(end);
    ring.lookAt(start);
    group.add(ring);
    return { group, created: performance.now(), kind: "limitless" };
  }

  // Legacy style for other, unclassified slash arcs; not 解 or 捌.
  const distSq = start.distanceToSquared(end);
  const isDismantle = distSq > 64.0;
  const bladeMat = new THREE.MeshBasicMaterial({
    color: isDismantle ? 0xff3b5c : 0xff143c,
    transparent: true,
    opacity: 0.72,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const blackEdgeMat = new THREE.MeshBasicMaterial({
    color: 0x09030a,
    transparent: true,
    opacity: 0.85,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  if (isDismantle) {
    for (let i = -1; i <= 1; i += 1) {
      const slash = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 0.07), bladeMat);
      slash.position.copy(end);
      slash.position.y += i * 0.45;
      slash.rotation.set(0.06, 0.18, 0.34);
      group.add(slash);
    }
  } else {
    for (const [angZ, angY, len] of [[0.58, 0.12, 3.8], [-0.58, -0.12, 3.8], [0.02, 0.25, 3.2]]) {
      const slash = new THREE.Mesh(new THREE.PlaneGeometry(len, 0.065), bladeMat);
      slash.position.copy(end);
      slash.rotation.set(0.05, angY, angZ);
      group.add(slash);
      const slit = new THREE.Mesh(new THREE.PlaneGeometry(len * 0.85, 0.022), blackEdgeMat);
      slit.position.copy(end);
      slit.rotation.set(0.05, angY, angZ);
      group.add(slit);
    }
  }
  return { group, created: performance.now(), kind: "sukuna_slash" };
}

function syncBlackHoles(items) {
  const wanted = new Set(items.map((item) => `${item.center.join(",")}|${item.radius}`));
  for (const [key, item] of blackHoles) {
    if (!wanted.has(key)) {
      scene.remove(item.group);
      blackHoles.delete(key);
    }
  }
  for (const field of items) {
    const key = `${field.center.join(",")}|${field.radius}`;
    if (blackHoles.has(key)) continue;
    const group = new THREE.Group();
    group.position.set(field.center[0], field.center[1] + 5.6, field.center[2]);
    const horizon = new THREE.Mesh(
      new THREE.SphereGeometry(Math.min(4.8, field.radius * 0.34), 32, 22),
      new THREE.MeshBasicMaterial({ color: 0x000000 }),
    );
    group.add(horizon);
    const disk = new THREE.Mesh(
      new THREE.TorusGeometry(field.radius * 0.43, 0.16, 8, 80),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(COLORS.violet).multiplyScalar(3),
        transparent: true,
        opacity: 0.78,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    disk.rotation.x = Math.PI * 0.5;
    group.add(disk);
    for (let index = 0; index < 4; index += 1) {
      const orbit = new THREE.Mesh(
        new THREE.TorusGeometry(field.radius * (0.48 + index * 0.055), 0.035, 4, 72),
        new THREE.MeshBasicMaterial({
          color: new THREE.Color(index % 2 ? COLORS.cyan : COLORS.violet).multiplyScalar(2.2),
          transparent: true,
          opacity: 0.52 - index * 0.08,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      orbit.rotation.set(Math.PI * 0.5 + index * 0.3, index * 0.54, 0);
      group.add(orbit);
    }
    scene.add(group);
    blackHoles.set(key, { group, disk });
    triggerSpeedLines(0.31);
  }
}

function makeDomain(item) {
  const group = new THREE.Group();
  group.position.set(...item.center);
  const kind = item.id;
  if (kind === "unlimited_void") {
    const horizon = new THREE.Mesh(
      new THREE.SphereGeometry(6.8, 40, 28),
      new THREE.MeshBasicMaterial({ color: 0x000000 }),
    );
    group.add(horizon);
    for (let index = 0; index < 7; index += 1) {
      const ring = new THREE.Mesh(
        new THREE.TorusGeometry(7.2 + index * 0.42, 0.045 + index * 0.006, 5, 80),
        new THREE.MeshBasicMaterial({
          color: new THREE.Color(index % 2 ? COLORS.cyan : COLORS.cyanHot).multiplyScalar(2.8),
          transparent: true,
          opacity: 0.75 - index * 0.065,
          blending: THREE.AdditiveBlending,
          depthWrite: false,
        }),
      );
      ring.rotation.set(Math.PI * 0.5 + index * 0.11, index * 0.37, index * 0.21);
      group.add(ring);
    }
    const veil = new THREE.Mesh(
      new THREE.SphereGeometry(18, 32, 18),
      new THREE.MeshBasicMaterial({
        color: 0x0c2262,
        wireframe: true,
        transparent: true,
        opacity: 0.08,
        blending: THREE.AdditiveBlending,
      }),
    );
    group.add(veil);
  } else {
    const bloodMoon = new THREE.Mesh(
      new THREE.CircleGeometry(9.5, 64),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0xa9082b).multiplyScalar(1.55),
        transparent: true,
        opacity: 0.72,
        side: THREE.DoubleSide,
      }),
    );
    bloodMoon.position.set(0, 18, -22);
    group.add(bloodMoon);
    const shrineMaterial = new THREE.MeshBasicMaterial({ color: 0x070104 });
    for (const x of [-5, 5]) {
      const pillar = new THREE.Mesh(new THREE.BoxGeometry(0.9, 10, 0.9), shrineMaterial);
      pillar.position.set(x, 5, 1);
      group.add(pillar);
    }
    for (const [y, width] of [[9.8, 13], [7.8, 9.5], [2.3, 11]]) {
      const beam = new THREE.Mesh(new THREE.BoxGeometry(width, 0.62, 0.8), shrineMaterial);
      beam.position.set(0, y, 1);
      group.add(beam);
    }
    const floor = new THREE.Mesh(
      new THREE.RingGeometry(5, 20, 80),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(COLORS.red).multiplyScalar(1.3),
        transparent: true,
        opacity: 0.18,
        side: THREE.DoubleSide,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    );
    floor.rotation.x = -Math.PI * 0.5;
    floor.position.y = 0.12;
    group.add(floor);
    const whiteCut = new THREE.Mesh(
      new THREE.BoxGeometry(58, 0.07, 0.07),
      new THREE.MeshBasicMaterial({
        color: new THREE.Color(0xffffff).multiplyScalar(4),
        transparent: true,
        opacity: 0.42,
        blending: THREE.AdditiveBlending,
      }),
    );
    whiteCut.position.set(0, 4.2, -2);
    whiteCut.rotation.z = -0.18;
    group.add(whiteCut);
    triggerSpeedLines(0.42);
  }
  group.userData.kind = kind;
  group.userData.rings = [...group.children].filter((child) => child.geometry?.type === "TorusGeometry");
  return group;
}

function syncDomains(items, events, actors, domainTime) {
  const authoritative = Array.isArray(events);
  const wasClashing = domainClashVfx.wasClashing;
  const freshDomain = domainClashVfx.sync(items, { authoritative, events, actors, domainTime });
  if (authoritative) {
    // The dedicated model outro handles collapse at the real footing.
    // Do not replay queued history or explode the caster on natural expiry.
    fxDirector.syncDomainEvents(domainClashVfx.liveEvents.filter(e => e.kind !== "collapse"), items, actors);
  } else if (domainClashVfx.wasClashing && !wasClashing) {
    const seam = domainClashVfx.clashWallGroup.position;
    const voidDomain = items.find(({ id }) => id === "unlimited_void");
    const shrineDomain = items.find(({ id }) => id === "malevolent_shrine");
    const axis = new THREE.Vector3(...shrineDomain.center).sub(new THREE.Vector3(...voidDomain.center));
    fxDirector.impacts.play([seam.x, seam.y + 3, seam.z], {
      axis, radius: 8, color: "#61e7ff", opposite: "#ff718f", kind: "domain-clash",
    });
  }
  if (freshDomain) {
    if (cameraMode === "cinematic") {
      cinematicDomainUntil = performance.now() + 3400;
    }
    triggerImpact("domain");
  }
}

let lastSpeedLinesAt = 0;

function triggerImpact(kind) {
  const now = performance.now();
  lastImpactKind = kind;
  const blackFlash = kind === "black_flash";
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;
  hitstopUntil = now + (blackFlash ? 72 : 42);
  if (!reducedMotion) cameraShake = Math.max(cameraShake, blackFlash ? 0.23 : 0.10);
  cinematicImpactUntil = now + 150;
  // Keep the impact on the fighters, not in a full-screen exposure pass.
  if (blackFlash) spawnBlackFlashLightning();
}

function spawnBlackFlashLightning() {
  const duelists = state?.actors?.slice(0, 2) ?? [];
  if (duelists.length < 2) return;
  const start = new THREE.Vector3(...duelists[0].pos);
  const end = new THREE.Vector3(...duelists[1].pos);
  start.y += 3.2;
  end.y += 3.2;
  const points = [];
  for (let index = 0; index <= 11; index += 1) {
    const t = index / 11;
    const point = start.clone().lerp(end, t);
    if (index > 0 && index < 11) {
      point.x += (Math.random() - 0.5) * 1.9;
      point.y += (Math.random() - 0.5) * 1.6;
      point.z += (Math.random() - 0.5) * 1.4;
    }
    points.push(point);
  }
  // Authentic JJK Black Flash: jagged pitch-black void core wrapped in razor-thin crimson electricity!
  const curve = new THREE.CatmullRomCurve3(points);
  const blackCore = new THREE.Mesh(
    new THREE.TubeGeometry(curve, 28, 0.095, 5, false),
    new THREE.MeshBasicMaterial({
      color: 0x050208,
      transparent: true,
      opacity: 0.98,
      depthWrite: false,
    }),
  );
  scene.add(blackCore);
  lightning.push({ mesh: blackCore, life: 0.22 });

  const redOutline = new THREE.Mesh(
    new THREE.TubeGeometry(curve, 28, 0.145, 5, false),
    new THREE.MeshBasicMaterial({
      color: 0xff1638,
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    }),
  );
  redOutline.material.side = THREE.BackSide;
  redOutline.renderOrder = 1;
  blackCore.renderOrder = 2;
  scene.add(redOutline);
  lightning.push({ mesh: redOutline, life: 0.22 });
}

function triggerSpeedLines(strength = 0.24) {
  const now = performance.now();
  if (now - lastSpeedLinesAt < 4000) return;
  lastSpeedLinesAt = now;
  ui.speedLines.style.setProperty("--strength", Math.min(0.24, strength));
  ui.speedLines.classList.remove("fire");
  void ui.speedLines.offsetWidth;
  ui.speedLines.classList.add("fire");
}

function updateLightning(dt) {
  for (let index = lightning.length - 1; index >= 0; index -= 1) {
    const item = lightning[index];
    item.life -= dt;
    item.mesh.material.opacity = Math.max(0, item.life / 0.18);
    if (item.life <= 0) {
      item.mesh.geometry.dispose();
      item.mesh.material.dispose();
      scene.remove(item.mesh);
      lightning.splice(index, 1);
    }
  }
}

const cameraModes = [
  ["cinematic", "电影运镜"],
  ["fixed", "固定视角"],
  ["orbit", "自由环绕"],
  ["spectate", "AI 第一视角"],
  ["player", "玩家控制"],
];

function setFpsLockTarget(id) {
  fpsLockTargetId = id;
  fpsUi.cross.classList.toggle("target-locked", id !== null);
}

function toggleFpsLockTarget() {
  if (!fpsInputEnabled() || !playerActorId) return;
  if (fpsLockTargetId !== null) {
    setFpsLockTarget(null);
    showToast("目标已解锁");
    return;
  }
  const actors = state?.actors ?? [];
  const player = actors.find(({ id }) => id === playerActorId);
  const target = selectFpsLockTarget(player, actors, fpsYaw, fpsPitch);
  if (!target) {
    showToast("准星附近没有可锁定的对手");
    return;
  }
  setFpsLockTarget(target.id);
}

let walkOwner = "";
let shiftPointer = null;
let lastClimb = false;
function stopLiveWalk() {
  fpsInput.stopWalkClock();
  if (walkOwner && socket?.readyState === WebSocket.OPEN)
    send({type:"walk_stop", actor_id:walkOwner});
  walkOwner = "";
}
function clearFpsInput() {
  apexKeys?.releaseAll("arena_clear");
  fpsWalkEye.clear();
  fpsWatchEye.clear();
  stopLiveWalk();
  lastClimb = false;
  shiftPointer = null;
  setFpsLockTarget(null);
  endBlue("cancel");
  fpsFeel.reset();
  if (cameraMode === "player" && playerActorId && pressedKeys.has("shift")
      && socket?.readyState === WebSocket.OPEN && !sceneFramePending()) {
    send({type:"player_shift", actor_id:playerActorId, phase:"cancel"});
  }
  finishSlashHold("cancel");
  fpsInput.clear();
  fpsAimDiag.recordInputClear(reconcileReleasedKeys(pressedKeys));
  fpsLastAnchor = null;
  fpsStrideAt = -Infinity;
}
function fpsInputEnabled() {
  return cameraMode === "player" && !skillAB.active && !skillAB.request && !sceneFramePending()
    && ui.promptDock.hidden && skillAB.dock.hidden && !document.hidden;
}

function setPlayerFpsActor(actor) {
  finishSlashHold("cancel");
  clearFpsInput();
  if (playerActorId !== actor.id) freezeDiag.boundary();
  playerActorId = actor.id;
  fpsHands.clearGesture();
  fpsHands.setPreset(actor.preset);
  renderFpsSkillbar(actor.preset);
  // Bridge yaw points down model +Z, while the manual camera looks along -Z.
  fpsYaw = actor.preset==="rift_runner" ? laneYaw() : (actor.yaw ?? 0) + Math.PI;
  fpsPitch = actor.preset==="rift_runner" ? 0 : -0.04;
  if (send({ type: "player_control", actor_id: actor.id, active: true })) lastPlayerCommand = performance.now();
}

// F pins an observer's current shot. Unpinning a manually composed shot
// must not hand control to the director or move the camera to the duel.
let unpinMode = "cinematic";
function toggleFixedObserver() {
  setCameraMode(cameraMode === "fixed" ? unpinMode : "fixed");
  showToast(cameraMode === "fixed" ? "已固定机位 · 再按 F 解锁"
    : cameraMode === "orbit" ? "自由环绕 · WASD 移动，PageUp/PageDown 升降" : "已切回电影运镜");
}

function setCameraMode(mode) {
  if (skillAB.active || skillAB.request) return;
  const next = cameraModes.find(([key]) => key === mode);
  if (!next || mode === cameraMode) return;
  if (mode === "fixed") unpinMode = cameraMode === "orbit" ? "orbit" : "cinematic";
  finishSlashHold("cancel");
  const previousFps = cameraMode === "player" || cameraMode === "spectate";
  const nextFps = mode === "player" || mode === "spectate";
  if (!previousFps && nextFps) nonFpsFov = camera.fov;
  if (previousFps && !nextFps) {
    if (mode !== "fixed") {
      camera.fov = nonFpsFov;
      camera.updateProjectionMatrix();
    }
    // Start orbit from the view just left, not an old camera's target.
    const look = camera.getWorldDirection(new THREE.Vector3());
    controls.target.copy(camera.position).addScaledVector(look, 12);
  }
  cameraShake = 0;
  if (cameraMode === "player") {
    hurtVignetteAlpha = 0;
    hitmarkerAlpha = 0;
    hurtVignette.style.opacity = hitmarker.style.opacity = "0";
  }
  if (cameraMode === "player" && playerActorId) {
    send({ type: "player_control", actor_id: playerActorId, active: false });
  }
  if (cameraMode === "player" || cameraMode === "spectate" || mode === "player" || mode === "spectate") {
    clearFpsInput();
  }
  fpsHands.clearGesture();
  cameraMode = next[0];
  directorSight = null;
  document.body.classList.toggle("camera-cinematic", cameraMode === "cinematic");
  if (cameraMode === "cinematic") cinematicRig.resetPresentation(state);
  ui.cameraModeLabel.textContent = next[1];
  const isPlayer = cameraMode === "player";
  ui.slowmo.title = isPlayer ? "点击开启训练慢放，再次点击或按 T 恢复" : "T：0.25x 子弹时间";
  ui.slowmo.querySelector("kbd").hidden = isPlayer;
  const isSpectator = cameraMode === "spectate";
  const isFps = isPlayer || isSpectator;
  controls.enabled = orbitInputEnabled(cameraMode);
  document.body.classList.toggle("fps-mode", isFps);
  document.body.classList.toggle("fps-spectate", isSpectator);
  fpsHands.setVisible(false); // Don't render stale props before the first poses update.
  fpsUi.btn.classList.toggle("active", isPlayer);
  fpsUi.btn.setAttribute("aria-pressed", String(isPlayer));
  fpsUi.watchBtn.classList.toggle("active", isSpectator);
  fpsUi.watchBtn.setAttribute("aria-pressed", String(isSpectator));
  if (!isPlayer && document.pointerLockElement === renderer.domElement) {
    document.exitPointerLock?.();
  }
  if (isPlayer) {
    const controlled = preferredDuelist(state?.actors ?? [], playerActorId);
    if (controlled) setPlayerFpsActor(controlled);
    showToast(window.matchMedia("(pointer: coarse)").matches
      ? "左侧滑动移动 · 右侧拖动转向、轻点平A · 点技能栏施术或瞬步"
      : apexKeys ? "Shift 疾跑 · Space 跳跃／蹬墙 · C 滑铲 · E 冲刺 · Q 术式 · Z 终极 · N 重开"
      : "Shift 疾跑 · Space 跳跃／蹬墙 · Z 滑铲 · Q 冲刺 · 左键平A · Tab 锁定 · 9 借楼 · R 反转 · N 重开");
  } else if (isSpectator) {
    spectatorAutoFollow = true;
    spectatorActorId = "";
    lastWatchActorId = "";
    showToast("AI 第一视角：自动跟随施术角色，不影响战斗。G 锁定并切换角色，O 退出。");
  }
  if (ui.fixedCam) ui.fixedCam.classList.toggle("active", cameraMode === "fixed");
  ui.camera.classList.toggle("active", cameraMode !== "cinematic");
}

function cycleCameraMode() {
  const index = cameraModes.findIndex(([key]) => key === cameraMode);
  setCameraMode(cameraModes[(index + 1) % cameraModes.length][0]);
}

function castFpsSlot(key) {
  if (!fpsInputEnabled() || !playerActorId) return;
  if(courseMatch && key==="2"){
    obliqueLane=!obliqueLane;
    setFpsLockTarget(null);
    if (fpsAimDiag.enabled) fpsAimDiag.forgetAim();
    fpsYaw=laneYaw();
    fpsPitch=0; // Both test ribbons are level; mouse look remains unrestricted.
    showToast((obliqueLane?"斜线":"轴线")+" · 已校准朝向，回起点请按 N");
    return;
  }
  const queued = send({
    type: "player_control",
    actor_id: playerActorId,
    skill_key: key,
    ...fpsSight(fpsYaw,fpsPitch),
    active: true,
  });
  if (!queued) return;
  lastPlayerCommand = performance.now();
  const fighter = state?.actors?.find(({ id }) => id === playerActorId);
  const nativeSlash = fighter?.preset === "ryomen_sukuna" && (key === "1" || key === "2");
  if (!nativeSlash) pulseCrosshair();
  // 解 waits for a cast ACK; 捌 reads its authoritative cast snapshots.
  // A miss may have a hand release, but never a contact mark.
}

function traverseFps(action, inputSequence = 0) {
  if (!fpsInputEnabled() || !playerActorId) return;
  const axes = fpsInput.axes(pressedKeys);
  sendFpsAction({type:"player_traverse", actor_id:playerActorId, action, ...(inputSequence ? {input_seq:inputSequence} : {}), ...axes, ...fpsSight(fpsYaw, fpsPitch)});
}
function sendPlayerShift(phase, sight = {yaw:fpsYaw}) {
  if (!fpsInputEnabled() || !playerActorId) return;
  send({type:"player_shift", actor_id:playerActorId, phase, ...fpsInput.axes(pressedKeys), ...sight});
}
const imbuedPunchBursts = [];
function spawnImbuedPunchBurst(contact, skill) {
  if (!Array.isArray(contact) || contact.length !== 3) return;
  const isRed = skill === "reversal_red";
  const color = isRed ? 0xff3b4e : 0x32c8ff;
  const group = new THREE.Group();
  group.position.set(contact[0], contact[1], contact[2]);
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(0.18, 0.42, 28),
    new THREE.MeshBasicMaterial({color, transparent:true, opacity:0.92, side:THREE.DoubleSide, depthWrite:false, blending:THREE.AdditiveBlending, toneMapped:false}),
  );
  ring.rotation.x = -Math.PI / 2;
  const core = new THREE.Mesh(
    new THREE.SphereGeometry(isRed ? 0.50 : 0.42, 16, 12),
    new THREE.MeshBasicMaterial({color, transparent:true, opacity:0.65, wireframe:!isRed, depthWrite:false, blending:THREE.AdditiveBlending, toneMapped:false}),
  );
  group.add(ring, core);
  scene.add(group);
  imbuedPunchBursts.push({group, ring, core, isRed, age:0, duration:isRed ? 0.36 : 0.44});
}
function updateImbuedPunchBursts(dt) {
  for (let i = imbuedPunchBursts.length - 1; i >= 0; i--) {
    const b = imbuedPunchBursts[i];
    b.age += dt;
    const p = Math.min(1, b.age / b.duration);
    if (p >= 1) {
      b.group.removeFromParent();
      b.ring.geometry.dispose(); b.ring.material.dispose();
      b.core.geometry.dispose(); b.core.material.dispose();
      imbuedPunchBursts.splice(i, 1);
      continue;
    }
    const s = b.isRed ? (0.4 + p * 2.2) : (2.6 - p * 2.1);
    b.ring.scale.setScalar(Math.max(0.15, s));
    b.core.scale.setScalar(b.isRed ? (0.5 + p * 1.4) : (1.5 - p * 1.1));
    b.ring.material.opacity = (1 - p) * 0.9;
    b.core.material.opacity = (1 - p) * 0.65;
  }
}
function thirdPersonPrimaryAttack() {
  if (cameraMode === "player" || cameraMode === "spectate" || skillAB.active || skillAB.request
      || sceneFramePending() || !ui.promptDock.hidden || !skillAB.dock.hidden || document.hidden) return;
  const actor = preferredDuelist(state?.actors ?? [], playerActorId);
  if (actor) send({type:"player_attack", actor_id:actor.id});
}

function useRoundShortcut(key) {
  if (key === "n" && disconnectedRound && ui.promptDock.hidden && !document.hidden) {
    // Disconnect destroyed the old server simulation. Only explicit input
    // may open another; a new socket is not a resume.
    if (connectWebSocket.reloadPending) return;
    freezeDiag.recordEvent?.("manual_restart_after_disconnect", { reload: Boolean(skillAB.active || connectWebSocket.restoreHeld) });
    if (skillAB.active || connectWebSocket.restoreHeld) {
      connectWebSocket.reloadPending = true;
      location.reload();
    } else {
      connectWebSocket();
    }
    return;
  }
  if (!ui.promptDock.hidden || !skillAB.dock.hidden || document.hidden
      || skillAB.active || skillAB.request) return;
  // A missing full snapshot leaves the old scene gated. Once automatic
  // retry is exhausted, allow exactly the advertised manual restart.
  const retry = key === "n" && fullFrameTimedOut && !manualSceneFrameRequest;
  if (sceneFramePending() && !retry) return;
  const command = roundKeyCommand(key, cameraMode, state, playerActorId);
  if (command) {
    if (send(command) && command.type === "reset") showToast("正在重开战局…");
  } else if (state?.winner) showToast("对局结束 · 按 N 重开");
  else if (cameraMode !== "player") showToast("R 为玩家反转术式 · 按 N 重开");
}

function fpsPrimaryAttack() {
  if (!fpsInputEnabled() || !playerActorId) return;
  sendFpsAction({type:"player_attack",actor_id:playerActorId,...fpsSight(fpsYaw,fpsPitch)});
}

// Keep at most one pending input per action while the socket is congested.
// Never replay an already transmitted command or a server rejection.
function sendFpsAction(command) {
  if (fpsFeel.enabled && socket?.readyState === WebSocket.OPEN && socket.bufferedAmount > 4096) {
    fpsFeel.buffer.push(command.type, command);
    return;
  }
  fpsFeel.buffer.consume(command.type);
  if (send(command) && command.type === "player_attack") {
    const actor = state?.actors?.find(a => a.id === playerActorId);
    const useLeft = actor?.body_breaks?.includes("arm_right");
    const kicking = useLeft && actor.body_breaks.includes("arm_left");
    if (kicking || !state?.vector_loadouts?.[playerActorId]?.LMB) {
      if (actor?.void_controlled) return;
      fpsFeel.onPrimaryAttack();
      // Immediate recoil, but don't guess a right jab before the bridge
      // identifies the actual combo limb (including a whiff or RCT).
      if (actor?.preset === "gojo_satoru" || actor?.preset === "yuta_okkotsu") return;
      const motion = kicking ? (actor.preset === "ryomen_sukuna" ? "shrine_slash_kick" : "aerial_downward_kick")
        : BASIC_ATTACK_CYCLES[actor?.preset]?.[useLeft ? 1 : 0];
      fpsHands.triggerGesture(motion ? `basic:${motion}` : "punch", .30);
    }
  }
}

let lastSentFpsYaw = null;
let lastSentFpsPitch = null;
const wakeWalk = () => sendPlayerMovement(true);
function sendPlayerMovement(walkOnly = false, immediate = false) {
  if (!fpsInputEnabled() || !playerActorId) return;
  const { forward, strafe } = fpsInput.axes(pressedKeys);
  const shiftHeld = pressedKeys.has("shift");
  const live = Boolean(forward || strafe || shiftHeld);
  const now = performance.now();
  if (live) {
    if (!fpsInput.walkDue(now, wakeWalk) && !immediate) return;
    // Timer and frames sample the same axes. No buffering or distance replay.
    if (socket?.readyState !== WebSocket.OPEN || socket.bufferedAmount > 4096) return;
  } else {
    stopLiveWalk();
    const yawDiff = lastSentFpsYaw === null ? 0
      : (fpsAimConfig.enabled ? Math.abs(shortestAngleDelta(lastSentFpsYaw, fpsYaw)) : Math.abs(fpsYaw - lastSentFpsYaw));
    const aimChanged = lastSentFpsYaw === null
      || yawDiff > .004 || Math.abs(fpsPitch - lastSentFpsPitch) > .004;
    if (walkOnly || now - lastPlayerCommand < (aimChanged ? 45 : 950)) return;
  }
  lastPlayerCommand = now;
  lastSentFpsYaw = fpsYaw;
  lastSentFpsPitch = fpsPitch;
  if (send({type:"player_control", actor_id:playerActorId, active:true,
      ...fpsSight(fpsYaw, fpsPitch),
      ...(live ? {continuous_walk:true, forward, strafe, shift_held:shiftHeld} : {})}) && live)
    walkOwner = playerActorId;
}

function firstPersonEyeY(actor) {
  if (Number.isFinite(actor.eye_height)) return actor.pos[1]+actor.eye_height;
  const rest=combatRigs.get(actor.id)?.standingEyeHeight;
  return Number.isFinite(rest) ? actor.pos[1]+rest*(actor.scale??1) : Math.max(2.6,actor.pos[1]+.85);
}

function syncFirstPersonLens() {
  const base = firstPersonFov(camera.aspect);
  const fov = fpsAimConfig.enabled ? resolveOptInFov(base, fpsAimConfig.fovDeg) : base;
  if (camera.fov !== fov) {
    camera.fov = fov;
    camera.updateProjectionMatrix();
  }
}

function updateCamera(dt) {
  if (skillAB.active) {
    directorSight = null;
    fpsHands.setVisible(false);
    if (camera.fov !== COMPARISON_FOV) {
      camera.fov = COMPARISON_FOV;
      camera.updateProjectionMatrix();
    }
    const locked = comparisonView(skillAB.demo.view, camera.aspect);
    if (locked) {
      camera.position.set(...locked.eye);
      camera.lookAt(...locked.target);
    }
    return;
  }
  if (cameraMode === "fixed") {
    fpsHands.setVisible(false);
    cameraShake = 0;
    return;
  }
  if (!state?.actors?.length) {
    if (state && cameraMode === "player" && playerActorId && !sceneFramePending()) {
      setCameraMode("cinematic");
      playerActorId = "";
      showToast("角色已退场 · 按 N 重开");
    }
    fpsHands.setVisible(false);
    if (controls.enabled) controls.update();
    return;
  }
  if (cameraMode === "spectate") {
    syncFirstPersonLens();
    cameraShake = 0;
    const actor = watchedHands.choose(state.actors, spectatorActorId, spectatorAutoFollow);
    if (!actor) {
      fpsHands.setVisible(false);
      return;
    }
    const switched = lastWatchActorId !== actor.id;
    spectatorActorId = actor.id;
    lastWatchActorId = actor.id;
    fpsHands.setPreset(actor.preset);
    renderFpsSkillbar(actor.preset, true);
    fpsHands.setVisible(true);
    fpsHands.update(dt, ["run", "dash"].includes(actor.pose), watchedHands.forActor(actor.id));
    syncLinkedHands(fpsHands, actor);
    camera.position.set(actor.pos[0], firstPersonEyeY(actor), actor.pos[2]);
    const opponent = state.actors.find((target) => target.id === actor.target);
    if (opponent && Math.hypot(opponent.pos[0] - actor.pos[0], opponent.pos[2] - actor.pos[2]) > 0.05) {
      fpsWatchAim.set(opponent.pos[0], opponent.pos[1]+.78*(firstPersonEyeY(opponent)-opponent.pos[1]), opponent.pos[2]);
    } else {
      const yaw = actor.yaw ?? 0;
      fpsWatchAim.copy(camera.position).add(fpsWatchDirection.set(Math.sin(yaw), -0.04, Math.cos(yaw)));
    }
    camera.lookAt(fpsWatchAim);
    // Translate only along the verified path; no spring/threshold alternation
    // or direction change as a side effect of the interpolated eye.
    if (!switched && dt < .05) fpsWatchEye.present(camera, actor, performance.now());
    else fpsWatchEye.clear();
  } else if (cameraMode === "player") {
    hurtVignetteAlpha *= Math.exp(-dt * 6.5);
    hitmarkerAlpha = Math.max(0, hitmarkerAlpha - dt * 5.6);
    hurtVignette.style.opacity = hurtVignetteAlpha > .01 ? hurtVignetteAlpha.toFixed(3) : "0";
    hitmarker.style.opacity = hitmarkerAlpha.toFixed(3);
    hitmarker.style.color = hitmarkerColor;
    const scale = fpsMotionQuery.matches ? 1 : .77 + hitmarkerAlpha * .52;
    hitmarker.style.setProperty("--hit-scale", scale.toFixed(3));
    const actor = preferredDuelist(state.actors, playerActorId);
    if (!actor) {
      if (playerActorId && !sceneFramePending()) {
        setCameraMode("cinematic");
        playerActorId = "";
        showToast("角色已退场 · 按 N 重开");
      }
      fpsHands.setVisible(false);
      return;
    }
    if (playerActorId !== actor.id) setPlayerFpsActor(actor);
    if (fpsLockTargetId !== null && !blueHold && fpsInputEnabled()) {
      if (fpsAimDiag.enabled) fpsAimDiag.forgetAim();
      const target = state.actors.find(({ id }) => id === fpsLockTargetId);
      const aim = trackFpsLockTarget(actor, target, fpsYaw, fpsPitch, dt);
      if (aim) {
        fpsYaw = aim.yaw;
        fpsPitch = aim.pitch;
      } else setFpsLockTarget(null);
    } else if (fpsAimDiag.enabled) {
      fpsAimDiag.checkAimIntegrity(fpsYaw, fpsPitch);
    }
    fpsHands.setVisible(true);
    const axes = fpsInput.axes(pressedKeys);
    const now = performance.now();
    if (fpsLastAnchor && Math.hypot(actor.pos[0]-fpsLastAnchor[0],actor.pos[2]-fpsLastAnchor[1])>.015) fpsStrideAt = now;
    fpsLastAnchor = [actor.pos[0],actor.pos[2]];
    const isMoving = (axes.forward !== 0 || axes.strafe !== 0) && now-fpsStrideAt < 100;
    const gesture = playerFpsGesture(state, actor.id);
    const climbing = actor.locomotion_mode === "climb";
    if (climbing && !lastClimb) showToast("墙面疾走 · 保持方向和 Shift 登顶");
    lastClimb = climbing;
    fpsFeel.onSprintChange(isMoving && actor.locomotion_mode === "sprint");
    fpsFeel.onChargeChange(Boolean(actor.slash_charge || gesture?.stage === "windup"));
    fpsHands.update(dt, isMoving, gesture ?? undefined);
    syncLinkedHands(fpsHands, actor);
    const lookDir = fpsViewRay.set(
      -Math.sin(fpsYaw) * Math.cos(fpsPitch),
      Math.sin(fpsPitch),
      -Math.cos(fpsYaw) * Math.cos(fpsPitch),
    ).normalize();
    // Compute aim and the full lens at the server eye before walk presentation.
    // Keep recoil/bob on the hands and impact HUD, not the camera transform.
    camera.position.set(actor.pos[0], firstPersonEyeY(actor), actor.pos[2]);
    cameraShake = 0;
    camera.lookAt(lookDir.add(camera.position));
    fpsFeel.update({
      dt,
      camera,
      baseFov: fpsAimConfig.enabled ? resolveOptInFov(firstPersonFov(camera.aspect), fpsAimConfig.fovDeg) : firstPersonFov(camera.aspect),
      actor,
      axes: isMoving ? axes : null,
      fpsHands,
      crosshairEl: fpsUi.cross,
      yaw: fpsYaw,
      speedLinesEl,
      pilotHudEl,
    });
    // Tab changes orientation only; keep presenting the same swept walk path
    // between network ticks. Casts and traversal still interrupt this at once.
    if (isMoving && !gesture && !slashHold && !blueHold
        && fpsInputEnabled() && dt < .05) fpsWalkEye.present(camera, actor, now);
    else fpsWalkEye.clear();
    if (fpsAimDiag.enabled) fpsAimDiag.recordPresentationOffset(actor.pos, camera.position.x, camera.position.z);
  } else {
    fpsHands.setVisible(false);
    const now = performance.now();
    const domainWide = cameraMode === "cinematic" && now < cinematicDomainUntil;
    const impactClose = cameraMode === "cinematic" && now < cinematicImpactUntil;
    if (cameraMode === "cinematic" && cameraShake > 0.05) {
      cinematicRig.addTrauma(Math.min(0.45, cameraShake * 0.32));
    }
    cameraShake = 0;
    // WASD + PageUp/PageDown + Shift Free-Camera Flight Control whenever not in Player Control mode!
    const moveFwd = (pressedKeys.has("w") || pressedKeys.has("arrowup") ? 1 : 0)
      - (pressedKeys.has("s") || pressedKeys.has("arrowdown") ? 1 : 0);
    const moveRight = (pressedKeys.has("d") || pressedKeys.has("arrowright") ? 1 : 0)
      - (pressedKeys.has("a") || pressedKeys.has("arrowleft") ? 1 : 0);
    const moveUp = (pressedKeys.has("pageup") ? 1 : 0) - (pressedKeys.has("pagedown") ? 1 : 0);
    if (moveFwd !== 0 || moveRight !== 0 || moveUp !== 0) {
      if (cameraMode === "cinematic") setCameraMode("orbit");
      manualCameraUntil = performance.now() + 8000;
      const flySpeed = (pressedKeys.has("shift") ? 95.0 : 44.0) * dt;
      const forward = new THREE.Vector3();
      camera.getWorldDirection(forward);
      forward.y = 0;
      if (forward.lengthSq() > 1e-5) forward.normalize();
      const right = new THREE.Vector3().crossVectors(forward, new THREE.Vector3(0, 1, 0)).normalize();
      const delta = new THREE.Vector3()
        .addScaledVector(forward, moveFwd * flySpeed)
        .addScaledVector(right, moveRight * flySpeed)
        .add(new THREE.Vector3(0, moveUp * flySpeed * 0.85, 0));
      camera.position.add(delta);
      controls.target.add(delta);
      // This is an inspection camera, not a player collider. Legacy
      // building boxes have neither real openings nor current damage.
      // Move eye and target together; director occlusion remains separate.
      controls.update();
      return;
    }
    const activeChant = state?.director?.chant;
    const subjects = cameraMode === "cinematic" ? cinematicSubjects(state) : null;
    if (!subjects) directorSight = null;
    if (cameraMode === "cinematic" && !subjects && activeChant && !activeChant.released && !state?.world_slash_windup) {
      const casterPos = new THREE.Vector3(...activeChant.origin);
      const targetPos = new THREE.Vector3(...activeChant.target);
      const lookDir = targetPos.clone().sub(casterPos);
      lookDir.y = 0;
      if (lookDir.lengthSq() < 0.01) lookDir.set(0, 0, -1);
      lookDir.normalize();
      const side = new THREE.Vector3(-lookDir.z, 0, lookDir.x);
      const orbitAngle = (activeChant.progress ?? 0) * 0.85;
      const heroCam = casterPos.clone()
        .addScaledVector(lookDir, 15.5 * Math.cos(orbitAngle))
        .addScaledVector(side, 11.5 * Math.sin(orbitAngle + 0.55))
        .add(new THREE.Vector3(0, -1.8, 0));
      heroCam.y = Math.max(4.5, heroCam.y);
      camera.position.lerp(heroCam, 1 - Math.exp(-6.5 * dt));
      controls.target.lerp(casterPos, 1 - Math.exp(-8.5 * dt));
      camera.lookAt(controls.target);
      controls.update();
      return;
    }
    if (cameraMode !== "cinematic") {
      controls.update();
      return;
    }
    // Build on entry only; player, AI first-person, free and fixed views
    // never maintain a visibility index. Reentry sees the latest live slots.
    const manifest = directorManifest();
    if (manifest?.parts?.length && vectorRenderer.hasReceivedFrame && subjects) {
      if (!directorSight) {
        directorSight = new ScrambleDirectorSight();
        directorSight.sync(vectorRenderer.envLayer, manifest);
      }
    } else directorSight = null;
    const handled = cinematicRig.update(dt, state, {
      streetSight: directorSight,
      cameraMode,
      now,
      domainWide,
      impactClose,
    });
    if (!handled) {
      controls.update();
    }
  }
}

const adaptationReadout = (() => {
  const root = $("#mahoraga-adaptation");
  const label = $("#mahoraga-adapt-status");
  const segments = [...$("#mahoraga-adapt-track").children];
  const previous = $("#mahoraga-adapt-previous");
  let signature = "";
  return (summary) => {
    root.hidden = !summary;
    if (!summary) {
      signature = "";
      return;
    }
    const focus = summary.focus;
    const others = summary.families.filter((family) => family.id !== focus?.id);
    const name = focus?.label;
    const current = summary.repairing ? "适应完成 · 肢体修复中" : focus
      ? `${name} · ${focus.immune ? "已免疫" : `适应 ${focus.stacks}/${MAHORAGA_STAGE_MAX}`}`
      : "等待受击";
    const inactive = others.length ? others.map(({ label, immune, stacks }) => (
      `${label} ${immune ? "免疫" : `${stacks}/${MAHORAGA_STAGE_MAX}`}`
    )).join(" · ") : "";
    const text = `${current}|${inactive}|${focus?.stacks ?? 0}|${focus?.id ?? ""}`;
    if (text === signature) return;
    signature = text;
    root.dataset.family = focus?.id ?? "";
    root.dataset.immune = String(Boolean(focus?.immune));
    root.style.setProperty("--adapt-accent", focus?.color ?? "#ffd395");
    label.textContent = current;
    previous.textContent = inactive;
    previous.hidden = !inactive;
    segments.forEach((segment, index) => segment.classList.toggle("active", index < (focus?.stacks ?? 0)));
  };
})();

function setHudText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

function updateHud(nextState) {
  const gojo = nextState.actors.find((actor) => actor.preset === "gojo_satoru" || actor.preset === "yuta_okkotsu" || actor.preset==="rift_runner");
  const pair=gojo?.pair;
  const range=nextState.course;
  pairReadout.hidden=!(pair || range) || skillAB.active;
  if(range){
    const hint=range.pending ? "蓄力中" : range.done ? "完成" : range.seq ? "处理中" : "按 1 沿准星方向释放";
    const progress=range.seq ? " · 已检 "+Math.round(range.bands_completed)+" m · "+range.columns+" 列 / "+range.removed+" 块 · 伤害 "+range.damage : "";
    const cd=range.ready_in>0 ? " · "+range.ready_in.toFixed(1)+" s" : "";
    setHudText(pairReadout,hint+progress+cd+"  /  N 重置");
  }
  if(pair){
    const rika=nextState.actors.find(a=>a.preset==="rika");
    const held=bladeName[pair.held];
    const inField=nextState.domains.some(d=>d.id==="authentic_mutual_love");
    const bond=rika ? "里香 · "+Math.ceil(rika.hp)+" HP · "+Math.ceil(pair.bond)+"s" :
      pair.spent ? "里香 · 已退场" : "1 连接里香 · 解锁 2 / 3 / 6";
    const prompt=inField ? (held ? "4 释放「"+held+"」" : pair.near!=null ? "4 拔取金色刀" : "靠近领域中的刀") : "";
    const cooldowns=Object.entries(pair.cooldowns).filter(([id])=>id!=="rika_link").map(([id,t])=>
      (bladeName[id] || (id==="pair_beam"?"共鸣咒力炮":""))+" "+Math.ceil(t)+"s").filter(x=>!x.startsWith(" "));
    setHudText(pairReadout,[bond,prompt,beamHint[pair.beam_cancel],...cooldowns].filter(Boolean).join("   /   "));
  }
  const sukuna = nextState.actors.find((actor) => actor.preset === "ryomen_sukuna");
  updateFighterUi(gojo, ui.gojoHealth, ui.gojoDelay, ui.gojoHp, ui.gojoTags);
  updateFighterUi(sukuna, ui.sukunaHealth, ui.sukunaDelay, ui.sukunaHp, ui.sukunaTags, true);
  syncDomainHud(ui.gojoBuffs, gojo?.domain_status);
  syncDomainHud(ui.sukunaBuffs, sukuna?.domain_status);
  const domainSlot = fpsUi.bar.querySelector("[data-domain-slot]");
  if (domainSlot) {
    const owner = [gojo, sukuna].find(a => a?.id === playerActorId);
    const unavailable = owner?.domain_status?.can_expand === false;
    domainSlot.classList.toggle("skill-unavailable", unavailable);
    domainSlot.setAttribute("aria-disabled", String(unavailable));
    domainSlot.title = unavailable ? "暂不能展开，见领域状态栏" : "领域就绪";
  }
  if (sukuna?.id === playerActorId && sukuna.world_slash) {
    const slot = fpsUi.bar.querySelector('[data-fps-key="6"]');
    const p = sukuna.world_slash;
    if (slot) {
      const hint = p.ready ? "世界斩就绪" : p.mode === "duel"
        ? `世界斩 · 解 ${p.dismantle}/${p.dismantle_required} · 捌 ${p.cleave}/${p.cleave_required}`
        : "世界斩 · 尚未解锁";
      slot.classList.toggle("skill-unavailable", !p.ready);
      if (slot.title !== hint) slot.title = hint;
    }
  }
  ui.tenShadows.hidden = !nextState.ten_shadows;
  if (nextState.ten_shadows) {
    const summons = tenShadowsLabels(nextState.ten_shadows);
    ui.summonLabels.forEach((label, index) => {
      if (label.textContent !== summons[index]) label.textContent = summons[index];
    });
  }
  currentPhase = nextState.battle_phase;
  setHudText(ui.phaseValue, String(currentPhase));
  let phaseLabel = nextState.battle_phase_label.replace(/^PHASE \d+:?\s*/i, "");
  ui.phaseRail.forEach((item, index) => item.classList.toggle("active", index < currentPhase));
  const domains = nextState.domains;
  const [first,second]=clashPair(domains);
  if (first && second) {
    ui.domainMeter.hidden = false;
    ui.domainMeter.style.setProperty("--clash", `${first.clash_percent}%`);
    setHudText(ui.domainA,domainName(first));
    setHudText(ui.domainB,domainName(second));
    phaseLabel = "领域对拼 · 重叠区必中抵消";
  } else {
    ui.domainMeter.hidden = true;
  }
  setHudText(ui.phaseLabel, phaseLabel);
  ui.domainDemo.hidden = !Array.isArray(nextState.domain_events);
  updateDomainStrength(domains,[gojo?.id,sukuna?.id]);
  ui.slowmo.classList.toggle("active", nextState.time_scale < 0.99);
  setHudText(ui.time, `${Number(nextState.time_scale).toFixed(2)}×`);
  document.body.classList.toggle("slowmo", nextState.time_scale < 0.99);
  if (nextState.message !== lastMessage) {
    lastMessage = nextState.message;
    if (!Array.isArray(nextState.world_slash_events) && /WORLD CUTTING|空间斩|世界斩/i.test(lastMessage)) {
      triggerImpact("world");
    } else if (/BREAK|击碎|破防/i.test(lastMessage) || (!Array.isArray(nextState.domain_events) && /DOMAIN CLASH/i.test(lastMessage))) {
      triggerImpact("domain");
    }
    const confirmedClash = lastMessage.includes("矢量对波抵消演示")
      ? [...(nextState.vector_rules?.recent ?? [])].reverse().find(({ outcome }) => (
        ["cancelled", "fused_singularity", "deflected", "a_wins", "b_wins"].includes(outcome)
      ))
      : null;
    ui.message.textContent = confirmedClash?.text ?? lastMessage;
    ui.message.classList.add("visible");
    clearTimeout(messageTimer);
    messageTimer = setTimeout(() => ui.message.classList.remove("visible"), 3200);
  }
  if (nextState.winner) {
    setHudText(ui.winner.querySelector("strong"), nextState.winner);
    ui.winner.classList.add("show");
  } else {
    ui.winner.classList.remove("show");
  }
  if (Array.isArray(nextState.actors)) {
    const controlledId = playerActorId || nextState.actors.find((a) => a.player_controlled)?.id || "";
    for (const actor of nextState.actors) {
      const prevHp = prevActorHpMap.get(actor.id);
      if (prevHp !== undefined && actor.hp < prevHp - 0.5) {
        const drop = prevHp - actor.hp;
        if (actor.id === controlledId && cameraMode === "player") {
          flashHurtVignette(Math.min(1.0, 0.38 + drop / 95));
        }
      }
      const hit = actor.fps_hit;
      if (actor.id === controlledId && cameraMode === "player" && actor.player_controlled &&
          hit && hit.seq > (lastHitSeq.get(actor.id) ?? hit.seq)) {
        flashHitmarker(hit.tier !== "light", hit.tier);
      }
      lastHitSeq.set(actor.id, hit?.seq ?? 0);
      prevActorHpMap.set(actor.id, actor.hp);
    }
  }
  const pulse = impactPulses.consume(nextState.impact_flash);
  if (pulse) triggerImpact(pulse);
}

const DOMAIN_FORM_LABELS = { standard: "标准", compact: "紧凑", inverted: "反转" };

function updateDomainStrength(domains,owners) {
  let hasStrength = false;
  for (const [i, { label, barrier, maintain }] of ui.domainBars.entries()) {
    const domain = domains.find((item) => item.owner === owners[i]);
    const name = domainName(domain);
    const form = DOMAIN_FORM_LABELS[domain?.form];
    setHudText(label, form ? `${name}·${form}` : name);
    for (const [meter, value, max] of [
      [barrier, domain?.barrier_hp, domain?.max_barrier_hp],
      [maintain, domain?.maintain_hp, domain?.max_maintain_hp],
    ]) {
      const available = Number.isFinite(value) && Number.isFinite(max) && max > 0;
      meter.hidden = !available;
      if (!available) continue;
      hasStrength = true;
      meter.max = max;
      meter.value = THREE.MathUtils.clamp(value, 0, max);
      meter.title = `${Math.ceil(meter.value)} / ${Math.ceil(max)}`;
      meter.setAttribute("aria-valuetext", meter.title);
    }
  }
  ui.domainStrength.hidden = !hasStrength;
  document.body.classList.toggle("domain-hud-active", hasStrength);
}

function updateFighterUi(actor, bar, delay, text, tags, reverse = false) {
  const meter = tags.closest(".fighter").querySelector(".energy-gauge");
  const energy = actor?.domain_status?.energy;
  meter.hidden = !(Number.isFinite(energy?.current) && Number.isFinite(energy?.maximum) && energy.maximum > 0);
  if (!meter.hidden) meter.value = THREE.MathUtils.clamp(energy.current / energy.maximum, 0, 1);
  tags.classList.toggle("black-flash-zone", Boolean(actor?.tags?.includes("黑闪ZONE")));
  if (!actor) {
    setHudText(tags, "");
    bar.style.transform = "scaleX(0)";
    delay.style.transform = "scaleX(0)";
    setHudText(text, "DEFEATED");
    return;
  }
  const ratio = Math.max(0, Math.min(1, actor.hp / Math.max(1, actor.max_hp)));
  bar.style.transform = `scaleX(${ratio})`;
  delay.style.transform = `scaleX(${ratio})`;
  setHudText(text, `${Math.ceil(actor.hp)} / ${Math.ceil(actor.max_hp)}`);
  setHudText(tags, actor.tags.join(" · ") || (reverse ? "CURSED KING" : actor.pair?"模仿":actor.preset==="rift_runner"?"长距试场":"INFINITY"));
}

function usesVectorCity() {
  return vectorMode || skillAB.active;
}

function syncRenderModeVisibility() {
  const inVectorMode = usesVectorCity();
  const vectorCityActive = inVectorMode && vectorRenderer.hasReceivedFrame;
  if (groundLandscape) {
    // VEC1 already contains real roads and crosswalks. The simple-mode roads
    // and shallow base otherwise cover the bottom of an authentic crater.
    const useContinuousBacking = courseMatch || currentScene === "tokyo_10km" || currentScene === SCRAMBLE || currentScene === SHIBUYA_WARD;
    groundLandscape.macroBacking.visible = useContinuousBacking;
    groundLandscape.substrate.root.visible = useContinuousBacking && vectorCityActive;
    groundLandscape.backing.visible = !useContinuousBacking;
    groundLandscape.horizonApron.visible = !useContinuousBacking;
    groundLandscape.decor.visible = !useContinuousBacking && !vectorCityActive;
    groundLandscape.backing.position.y = vectorCityActive ? -4.8 : -0.58;
    groundLandscape.shrine.visible = !courseMatch && currentScene !== SCRAMBLE && currentScene !== SHIBUYA_WARD && !skillAB.active && !state?.domains?.some(d => d.id === "malevolent_shrine" || d.id === "unlimited_void");
  }
  const useVrmForActors = Boolean(externalModel) && !skillAB.active;
  // Real 24,711-voxel destructible city ALWAYS active in vectorMode;
  // 18-joint articulated AnimeCombatRig drives martial-arts 平A, dashes & skill casting poses!
  vectorRenderer.setMode({
    envEnabled: vectorCityActive,
    actorsEnabled: false,
  });
  for (const shell of glbArenaShells.values()) {
    shell.visible = !inVectorMode && shell.userData.intact;
  }
  for (const [id, root] of buildings) {
    root.visible = !inVectorMode && !glbArenaShells.get(id)?.visible;
  }
  if (projectiles.rigidBlocks) {
    for (const mesh of projectiles.rigidBlocks.values()) {
      mesh.visible = !inVectorMode;
    }
  }
  for (const rig of combatRigs.values()) {
    rig.root.visible = !(useVrmForActors && rig.preset === "gojo_satoru");
  }
  for (const [preset, model] of actors) {
    model.root.visible = useVrmForActors && preset === "gojo_satoru";
  }
}

function toggleVectorMode() {
  if (skillAB.active || skillAB.request) return;
  if (courseMatch || currentScene === SCRAMBLE || currentScene === SHIBUYA_WARD) return showToast("调查街区使用实时向量，不显示简模代理");
  vectorMode = !vectorMode;
  if (ui.vector) ui.vector.classList.toggle("active", vectorMode);
  if (ui.vectorModeLabel) {
    ui.vectorModeLabel.textContent = vectorMode ? "向量引擎" : "简模对照";
  }
  if (!vectorMode) flushSceneFrame();
  if (state?.buildings) updateBuildings(state.buildings);
  syncRenderModeVisibility();
  showToast(vectorMode ? "向量战场：楼体直接使用引擎向量" : "简模对照：代理楼体不显示真实破口");
}

function commitSceneFrame({ snapshot, reset }, fullVectorFrame = null) {
  if (freezeDiag.isEnabled?.() && (reset || fullVectorFrame)) {
    const _pa = snapshot?.actors?.find((a) => a.id === playerActorId || a.player_controlled);
    freezeDiag.recordEvent?.("scene_commit", {
      reset: Boolean(reset),
      prev_scene: state?.scene_id ?? currentScene ?? null,
      scene_id: snapshot?.scene_id ?? null,
      prev_tick: state?.tick ?? null,
      tick: snapshot?.tick ?? null,
      full_frame: Boolean(fullVectorFrame),
      hp: Number.isFinite(_pa?.hp) ? _pa.hp : null,
      destroyed_ref: Number.isFinite(snapshot?.vector_stats?.env_destroyed) ? snapshot.vector_stats.env_destroyed : null,
    });
  }
  if (reset && explicitRatioBoundary) {
    explicitRatioBoundary = false;
    // An explicit N/map load already needs a full scene snapshot. Allocate
    // during that transition, never while A/D or the camera are active.
    if (!snapshot.skill_ab) drawingRatio.commit();
  }
  const oldPlayerPreset = state?.actors?.find((actor) => actor.id === playerActorId)?.preset;
  const oldWatchPreset = state?.actors?.find((actor) => actor.id === spectatorActorId)?.preset;
  state = snapshot;
  const wasComparison = skillAB.active;
  const oldView = wasComparison ? skillAB.savedView : null;
  skillAB.sync(snapshot, reset);
  // Keep OutputPass for the vector shader's linear color, but drop the
  // whole-screen effects in this controlled comparison only.
  bloom.enabled = !skillAB.active && visualBench.getActivePreset().bloomEnabled;
  cinemaPass.enabled = !skillAB.active;
  if (!wasComparison && skillAB.active) {
    skillAB.savedView = {
      position: camera.position.clone(), target: controls.target.clone(),
      rotation: camera.quaternion.clone(), fov: camera.fov,
    };
    controls.enabled = false;
    if (document.pointerLockElement === renderer.domElement) document.exitPointerLock?.();
  } else if (wasComparison && !skillAB.active) {
    if (oldView) {
      camera.position.copy(oldView.position);
      controls.target.copy(oldView.target);
      camera.quaternion.copy(oldView.rotation);
      camera.fov = oldView.fov;
      camera.updateProjectionMatrix();
    }
    skillAB.savedView = null;
    controls.enabled = orbitInputEnabled(cameraMode);
  }
  if (reset) {
    fpsHands.clearGesture();
    fpsHands.setVisible(false);
    clearFpsInput();
    lastPlayerCommand = 0;
    lastWatchActorId = "";
    spectatorActorId = snapshot.actors.find((actor) => actor.preset === oldWatchPreset && isWatchableDuelist(actor))?.id ?? "";
    const selected = snapshot.actors.find((actor) => actor.preset === (oldPlayerPreset ?? initialPlayerPreset))
      ?? preferredDuelist(snapshot.actors, playerActorId);
    playerActorId = selected?.id ?? "";
    watchedHands.reset();
    if (!skillAB.active && cameraMode === "player" && selected) setPlayerFpsActor(selected);
  } else if (!playerActorId && cameraMode !== "player") {
    playerActorId = preferredDuelist(snapshot.actors, "")?.id ?? "";
  }
  if (cameraMode === "player" && !skillAB.active) fpsWalkEye.push(snapshot, playerActorId, performance.now());
  else fpsWalkEye.clear();
  const status = cameraMode === "player" && snapshot.actors.find(a=>a.id===playerActorId)?.gojo_technique;
  if (status) {
    for (const [key, skill] of [["1","lapse_blue"],["2","reversal_red"]]) {
      const label = fpsUi.bar.querySelector(`[data-fps-key="${key}"] [data-technique-state]`);
      const live = key === "1" && status.field_mode;
      const cd = Math.ceil(status.cooldowns[skill] ?? 0);
      const content = live ? ` · ${live === "standby" ? "留场" : "吸引"} ${Math.ceil(status.output_reserve)}%`
        : (cd > 0 ? ` · ${cd}s` : "") + (key === "1" && status.output_reserve < 100
          ? ` · 回充 ${Math.floor(status.output_reserve)}%` : "");
      if (label && label.textContent !== content) label.textContent = content;
    }
  }
  if (cameraMode === "player") {
    const label = fpsUi.bar.querySelector("[data-dash-cooldown]");
    const seconds = snapshot.actors.find(a=>a.id===playerActorId)?.dash_cooldown ?? 0;
    const content = seconds > 0 ? ` · ${(Math.ceil(seconds*10)/10).toFixed(1)}s` : "";
    if (label && label.textContent !== content) label.textContent = content;
  }
  watchedHands.sync(snapshot);
  if (cameraMode === "spectate" && !skillAB.active) {
    const actor = watchedHands.choose(snapshot.actors, spectatorActorId, spectatorAutoFollow);
    fpsWatchEye.push(snapshot, actor?.id, performance.now(), { observing: true });
  } else fpsWatchEye.clear();
  applyState(snapshot, reset, fullVectorFrame);
}

function sceneFramePending() {
  return manualSceneFrameRequest || sceneFrames.newArena || sceneFrames.pending !== null;
}

function flushSceneFrame(fullVectorFrame = null) {
  clearTimeout(sceneFrameTimer);
  sceneFrameTimer = null;
  const pending = sceneFrames.take();
  if (pending) {
    commitSceneFrame(pending, fullVectorFrame);
    ui.socketStatus.textContent = "规则引擎在线";
  }
  return Boolean(pending);
}

function closeArenaSocketOnExit() {
  pageDeparted = true;
  clearTimeout(reconnectTimer);
  if (socket && socket.readyState < 2) {
    socket.close(1000, "page_closed");
  }
  if (disconnectedHub?.readyState < 2) disconnectedHub.close(1000, "page_closed");
}
// A restored document cannot recover a disposed ArenaBridge. Keep a lost
// round visibly ended until an explicit N/button; a fresh socket is a new game.
function holdRestoredRound(source) {
  connectWebSocket.restoreHeld = true;
  disconnectedRound = true;
  clearTimeout(reconnectTimer);
  clearTimeout(sceneFrameTimer);
  clearFpsInput();
  ui.socketDot.classList.remove("online");
  ui.socketStatus.textContent = "旧对局已结束 · 按 N 或重开按钮另开新局";
  ui.loading.classList.add("done");
  if (document.pointerLockElement === renderer.domElement) document.exitPointerLock?.();
  if (!disconnectedHub || disconnectedHub.readyState >= 2) {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    disconnectedHub = new WebSocket(proto + "://" + location.host + "/ws/hub");
  }
  freezeDiag.recordEvent?.("restoration_held", { source });
  freezeDiag.checkpoint?.(true);
  showToast("页面恢复了，但旧对局连接已结束。没有开启新局；按 N 或点重开。");
}
window.addEventListener("pagehide", (event) => {
  freezeDiag.recordEvent?.("pagehide", { persisted: Boolean(event?.persisted) });
  freezeDiag.checkpoint?.(true);
  closeArenaSocketOnExit();
});
// A cancelled beforeunload is not a departure. BFCache restores need a fresh renderer.
window.addEventListener("pageshow", event => {
  freezeDiag.recordEvent?.("pageshow", { persisted: Boolean(event?.persisted), page_departed: Boolean(pageDeparted) });
  if (event.persisted && pageDeparted) holdRestoredRound("bfcache");
});
document.addEventListener("visibilitychange", () => {
  freezeDiag.recordEvent?.("visibilitychange", { state: document.visibilityState, hidden: Boolean(document.hidden) });
});
window.addEventListener("error", (event) => {
  freezeDiag.recordEvent?.("js_error", {
    error_type: ["TypeError","ReferenceError","RangeError","SyntaxError"].includes(event?.error?.name) ? event.error.name : "other",
    line: event?.lineno ?? null,
  });
});
window.addEventListener("unhandledrejection", (event) => {
  freezeDiag.recordEvent?.("unhandledrejection", { reason_type: typeof event?.reason });
});
renderer?.domElement?.addEventListener?.("webglcontextlost", () => {
  freezeDiag.recordEvent?.("webglcontextlost", { tick: state?.tick ?? null });
});
renderer?.domElement?.addEventListener?.("webglcontextrestored", () => {
  freezeDiag.recordEvent?.("webglcontextrestored", { tick: state?.tick ?? null });
});

const freezeDiag = createFreezeDiag(
  fpsAimConfig.diag || route.get("diag") === "1"
    || (() => { try { return localStorage.getItem("vw_diag") === "1"; } catch { return false; } })()
);
window.__vwDiag = {
  isEnabled: () => freezeDiag.isEnabled(),
  setEnabled(on) {
    freezeDiag.setEnabled(on);
    try { localStorage.setItem("vw_diag", on ? "1" : "0"); } catch {}
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "diag_toggle", enabled: Boolean(on) }));
  },
  clear: () => freezeDiag.clear(),
  // Query this tab's live game socket; never guess which server-side arena to inspect.
  backend: () => new Promise((resolve, reject) => {
    const ws = socket;
    if (ws?.readyState !== WebSocket.OPEN) return reject(new Error("Arena socket is not connected"));
    function done(e) {
      if (typeof e.data !== "string") return;
      const message = JSON.parse(e.data);
      if (message.type !== "ack" || message.command !== "diag_dump") return;
      clearTimeout(timeout);
      ws.removeEventListener("message", done);
      resolve(message);
    }
    const timeout = setTimeout(() => {
      ws.removeEventListener("message", done);
      reject(new Error("Timed out waiting for arena diagnostics"));
    }, 5000);
    ws.addEventListener("message", done);
    ws.send(JSON.stringify({type:"diag_dump"}));
  }),
  dump: () => freezeDiag.dump(),
  export: () => freezeDiag.dump(),
};

// Optional local export, even after a lost socket. No remote logging or browser automation.
if (freezeDiag.isEnabled()) {
  const diagButton = document.createElement("button");
  diagButton.type = "button";
  diagButton.textContent = "保存故障记录";
  ui.reset.insertAdjacentElement("afterend", diagButton);
  diagButton.addEventListener("click", async () => {
    diagButton.disabled = true;
    try {
      const front = freezeDiag.dump();  // Capture before waiting for a peer.
      let backend = null;
      try { backend = (await window.__vwDiag.backend())?.diag ?? null; } catch {}
      const json = JSON.stringify({version:1, front, backend, backend_available: Boolean(backend)});
      const link = document.createElement("a"), url = URL.createObjectURL(new Blob([json],{type:"application/json"}));
      link.href = url; link.download = "vw-freeze-diagnostics.json"; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } finally { diagButton.disabled = false; }
  });
}

function connectWebSocket() {
  if (pageDeparted || connectWebSocket.restoreHeld) return;
  clearTimeout(reconnectTimer);
  disconnectedRound = false;
  const previous = socket;
  combatReadout?.reset();
  const connId = (connectWebSocket._seq = (connectWebSocket._seq || 0) + 1);
  freezeDiag.setContext?.({ connId, sceneId: requestedSurveyScene || currentScene });
  ui.socketDot.classList.remove("online");
  ui.socketStatus.textContent = "连接领域规则引擎";
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  let lastCuts = [], lastRelief = [];
  // Explicit negotiation keeps older clients on the axis-aligned protocol.
  // Retain the Ward preference for this socket if a lab scene switches to Ward.
  const wardEdges = route.get("wardEdges") === "0" ? "0" : "1";
  const connection = new WebSocket(`${protocol}://${location.host}/ws?vector=1&materials=1024&surfaceDelta=1${combatReadout?"&combatReadout=1":""}&wardEdges=${wardEdges}${["0","1"].includes(route.get("shellIndex"))?"&shellIndex="+route.get("shellIndex"):""}${DetachedBatch?"&fractures=1":""}${freezeDiag.isEnabled()?"&diag=1":""}&scene=${encodeURIComponent(requestedSurveyScene || currentScene)}${pairMatch?"&fighter=yuta"+(opensAsPlayer?"&pilot=1":""):courseMatch&&opensAsPlayer?"&pilot=1":""}`);
  socket = connection;
  freezeDiag.boundary();
  if (previous && previous.readyState < 2) previous.close();
  clearTimeout(sceneFrameTimer);
  sceneFrameTimer = null;
  sceneFrames.reconnect();
  manualSceneFrameRequest = false;
  explicitRatioBoundary = false;
  let earlyFullFrame = null;
  let sawRoundState = false;
  let retriedFullFrame = false;
  fullFrameTimedOut = false;
  connection.binaryType = "arraybuffer";
  connection.addEventListener("open", () => {
    if (socket !== connection) return;
    freezeDiag.recordEvent?.("ws_open", { conn_id: connId, scene_id: requestedSurveyScene || currentScene });
    if (disconnectedHub?.readyState < 2) disconnectedHub.close(1000, "new_round");
    disconnectedHub = null;
    ui.socketDot.classList.add("online");
    ui.socketStatus.textContent = "规则引擎在线";
    skillAB.connect(true);
  });
  connection.addEventListener("message", (event) => {
    if (socket !== connection) return;
    if (event.data instanceof ArrayBuffer) {
      freezeDiag.onVecFrame(event.data.byteLength);
      if (sceneFrames.newArena || sceneFrames.pending || !vectorRenderer.hasReceivedFrame) {
        // A zero/delta or malformed packet cannot stand in for the new board.
        if (!isCompleteVectorSnapshot(event.data)) return;
        if (sceneFrames.pending) {
          flushSceneFrame(event.data);
          retriedFullFrame = false;
          fullFrameTimedOut = false;
          return;
        }
        if (sceneFrames.newArena) {
          earlyFullFrame = event.data; // Also accept older replay tools' binary-first order.
          return;
        }
      }
      if (applyArenaVectors(event.data)) syncRenderModeVisibility();
      return;
    }
    let payload;
    try {
      payload = JSON.parse(event.data);
    } catch {
      return;
    }
    if (payload.type === "ack") {
      freezeDiag.onAck(payload);
      if (fpsAimDiag.enabled && typeof payload.input_seq === "number") fpsAimDiag.recordAck(payload.input_seq, performance.now());
      if (payload.command === "resync_vectors") {
        freezeDiag.recordEvent?.("resync_ack", { ok: Boolean(payload.ok), tick: payload.tick ?? null, round: payload.diag_round ?? null });
        return;
      }
      // Reset and switch acknowledge the new round even when its tick happens
      // to equal the previous tick (e.g. an immediate restart on page load).
      if (payload.ok && typeof payload.scene_id === "string") {
        freezeDiag.boundary();
        sceneFrames.expectRestart();
        if (manualSceneFrameRequest) {
          manualSceneFrameRequest = false;
          retriedFullFrame = false;
          fullFrameTimedOut = false;
        }
        if (!fullFrameTimedOut) ui.socketStatus.textContent = "等待完整向量场景";
      }
      if (skillAB.acknowledge(payload)) return;
      if (payload.ok && typeof payload.scene_id === "string") {
        ui.toast.classList.remove("show");
        return;
      }
      if (cameraMode === "player" && !skillAB.active && !sceneFramePending()) {
        fpsFeel.acknowledge(payload, playerActorId, fpsInput.axes(pressedKeys).strafe);
      }
      if (payload.command === "slash_charge" ||
          (["start", "release", "cancel"].includes(payload.phase) && ["dismantle", "cleave"].includes(payload.skill))) {
        if (!payload.ok && payload.phase === "start") {
          slashHold = null;
          fpsUi.cross.classList.remove("charging-slash");
        }
        if (payload.ok && payload.phase === "release" && payload.actor === playerActorId && cameraMode === "player") {
          fpsHands.triggerGesture(payload.skill === "cleave" ? "sign_cleave" : "sign_dismantle", 0.24);
          pulseCrosshair();
        }
        return;
      }
      if (payload.command === "player_traverse" && cameraMode === "player") {
        if (payload.ok) showToast(({wall_run:"走壁",wall_jump:"蹬墙",slide:"滑铲",ground_dash:"冲刺",air_dash:"空中冲刺"})[payload.mode || payload.triggered] || "跳跃");
        else showToast("当前无法踏空或走壁");
        return;
      }
      if (payload.ok && (payload.skill === "dismantle" || payload.skill === "cleave")
          && payload.actor === playerActorId && cameraMode === "player") {
        // A windup ACK admits the cast; it does not mean hand or hit
        // release yet. The following snapshots animate the open palm.
        if (payload.skill !== "cleave" || payload.phase !== "windup") {
          const touch=payload.variant==="point_blank" && payload.skill==="dismantle";
          fpsHands.triggerGesture(touch ? "sign_zero_dismantle" : payload.skill === "cleave" ? "sign_cleave" : "sign_dismantle", touch ? .16 : .24);
          pulseCrosshair();
        }
        return;
      }
      if (payload.command === "rct_arm_recovery" && cameraMode === "player") {
        if (payload.actor === playerActorId) showToast(payload.ok ? "反转术式 · 加速修复手臂" : "手臂无需加速修复");
        return;
      }
      if (payload.ok && payload.burnout_cleared && payload.actor === playerActorId && cameraMode === "player") {
        fpsHands.triggerGesture("sign_rct", .8);
        showToast(`术式恢复 · −${Math.ceil(payload.hp_cost)} HP`);
        return;
      }
      if (payload.command === "player_shift" && cameraMode === "player") {
        if (payload.ok && payload.mode === "climb") showToast("墙面疾走 (Shift)");
        else if (payload.ok && payload.triggered === "air_dash") showToast("空中瞬步");
        else if (payload.reason === "dash_cooldown") showToast(`冲刺冷却 · ${(Math.ceil(payload.dash_cooldown*10)/10).toFixed(1)}s`);
        else if (payload.reason === "dash_blocked") showToast("冲刺被障碍截停");
        else if (payload.reason === "air_dash_spent") showToast("落地后恢复空中冲刺");
        return;
      }
      if (payload.command === "player_attack" && payload.reason === "no_striking_limb") {
        showToast("四肢修复中 · 暂时无法攻击");
        return;
      }
      if (payload.command === "player_attack" && cameraMode !== "player") {
        if (payload.reason === "target_out_of_reach") showToast("平A · 距离不够");
        else if (payload.reason === "path_blocked") showToast("平A · 被掩体挡住");
        return;
      }
      if (payload.command === "player_attack" && cameraMode === "player") {
        if (payload.actor !== playerActorId) return;
        if (payload.ok && payload.target) pulseCrosshair();
        if (fpsHands.preset === "gojo_satoru" && BASIC_ATTACK_CYCLES.gojo_satoru.includes(payload.motion)) {
          // Fallback for sparse snapshots; the director gesture supersedes it.
          fpsHands.triggerGesture(`basic:${payload.motion}`, .30);
        }
        const imbuedSkill = payload.imbued?.skill || payload.imbued_consumed;
        if (imbuedSkill === "lapse_blue" || imbuedSkill === "reversal_red") {
          const isRed = imbuedSkill === "reversal_red";
          if (payload.ok) triggerImpact(isRed ? "red_punch" : "blue_punch");
          fpsHands.triggerGesture(isRed ? "sign_red" : "sign_blue", isRed ? 0.30 : 0.28);
          if (payload.ok && Array.isArray(payload.contact)) spawnImbuedPunchBurst(payload.contact, imbuedSkill);
          showToast(isRed
            ? (payload.ok ? "赫拳命中 · 赤色冲击波" : "赫拳挥空 · 附魔已消耗")
            : (payload.ok ? "苍拳命中 · 术式牵引" : "苍拳挥空 · 附魔已消耗"));
        }
        return;
      }
      if (payload.command === "blue_control") {
        if (!payload.ok && blueHold && payload.token === blueHold.token) {
          endBlue("cancel");
          showToast(payload.reason === "technique_cooldown" ? `苍冷却 · ${payload.cooldown_remaining.toFixed(1)}s`
            : payload.reason === "blue_output_depleted" ? "苍 · 咒力输出尚未恢复" : "苍的操控已结束");
        } else if (payload.outcome === "detonated") {
          fpsHands.triggerGesture("sign_blue", .30);
        }
        return;
      }
      if (payload.ok && payload.command === "player_dash" && cameraMode === "player") {
        if (payload.blocked) showToast("瞬步被障碍截停");
        return;
      }
      // A keyup must not replace recovery feedback with "术式注入成功".
      if (payload.ok && payload.command === "walk_stop") return;
      // Movement/lease acknowledgements aren't ability confirmations.
      if (payload.ok && typeof payload.actor === "string" && Array.isArray(payload.pos)
        && typeof payload.blocked === "boolean" && !payload.message && !payload.summary) return;
      if (payload.reason === "technique_cooldown") {
        fpsHands.clearGesture();
        showToast(`${payload.skill === "reversal_red" ? "赫" : "苍"}冷却 · ${payload.cooldown_remaining.toFixed(1)}s`);
        return;
      }
      if(payload.ok && payload.skill==="ribbon_7000")return;
      if(payload.ok && payload.actor?.startsWith("yuta_okkotsu-") && payload.skill){
        if(payload.reveal)showToast("取刀 · "+bladeName[payload.reveal]);
        return;
      }
      const denial = {
        ...beamHint, bond_spent:"本局已完全显现过里香",
        need_domain:"先按 5 展开领域", approach_blade:"靠近金色刀柄再按 4",
        cooldown:"术式冷却中", low_energy:"咒力不足",
        ct_burnout: "术式熔断中，暂时不能施术",
        world_slash_locked: "世界斩未就绪 · 五宿对决需先完成 3 次解、2 次捌",
        no_burnout: "当前没有需要修复的术式熔断",
        active: "领域正在展开，不能重复施放",
        insufficient_energy: "领域咒力不足",
        insufficient_hp: "血量不足以强行恢复",
        recovery_strain_limit: "损伤达到上限，只能等待熔断结束",
        domain_unavailable: "领域没有成功展开",
        blue_already_in_field: "苍已留场 · 按住恢复吸力，点按引爆",
        cleave_out_of_range: "捌：目标不在接触范围",
        actor_defeated: "角色已退场，无法操作",
      }[payload.reason];
      if (!payload.ok && denial && cameraMode === "player") fpsHands.clearGesture();
      showToast(payload.message || payload.summary || (payload.ok ? "术式注入成功" : denial || (payload.reason === "cast_busy" ? "上一招尚未收势" : "这次操作未生效")));
      const rule = payload.rule ?? payload.program;
      if (rule) {
        ui.ruleProvider.textContent = String(payload.provider ?? "LOCAL").toUpperCase();
        ui.ruleJson.textContent = JSON.stringify(rule, null, 2);
        ui.ruleLog.classList.add("live");
        clearTimeout(ui.ruleLog._hideTimer);
        ui.ruleLog._hideTimer = setTimeout(
          () => ui.ruleLog.classList.remove("live"),
          8000,
        );
      }
      return;
    }
    if (payload.type === "error") {
      manualSceneFrameRequest = false;
      explicitRatioBoundary = false;
      if (skillAB.acknowledge({ ...payload, ok: false })) return;
      showToast(`规则拒绝：${payload.message}`);
      return;
    }
    // Frame staging may replace pending JSON while waiting for binary VEC1.
    // Rehydrate the negotiated per-connection snapshots before staging.
    sawRoundState ||= Number.isInteger(payload.tick) && typeof payload.scene_id === "string" && Array.isArray(payload.actors);
    lastCuts = payload.surface_cuts ?? lastCuts;
    lastRelief = payload.surface_relief ?? lastRelief;
    payload.surface_cuts = lastCuts;
    payload.surface_relief = lastRelief;
    if (freezeDiag.isEnabled()) {
      const _pa = payload.actors?.find((a) => a.id === playerActorId && a.player_controlled);
      freezeDiag.onStateFrame(payload, {
        camera: cameraMode,
        scenePending: sceneFramePending(),
        playerControlled: _pa?.player_controlled ?? null,
        actor: _pa?.id ?? null,
        pos: _pa?.pos ?? null,
        hp: _pa?.hp ?? null,
      });
    }
    const next = sceneFrames.stage(payload, state, vectorMode || payload.scene_id === SCRAMBLE || payload.scene_id === SHIBUYA_WARD || Boolean(payload.skill_ab));
    if (next) {
      clearTimeout(sceneFrameTimer);
      sceneFrameTimer = null;
      commitSceneFrame(next, earlyFullFrame);
      earlyFullFrame = null;
      retriedFullFrame = false;
      fullFrameTimedOut = false;
      if (next.reset) ui.socketStatus.textContent = "规则引擎在线";
    } else if (earlyFullFrame) {
      flushSceneFrame(earlyFullFrame);
      earlyFullFrame = null;
      retriedFullFrame = false;
      fullFrameTimedOut = false;
    } else if (sceneFrameTimer === null && !fullFrameTimedOut) {
      sceneFrameTimer = setTimeout(() => {
        sceneFrameTimer = null;
        const waiting = sceneFrames.pending?.snapshot;
        if (socket !== connection || !waiting || connection.readyState !== WebSocket.OPEN) return;
        if (!retriedFullFrame) {
          retriedFullFrame = true;
          freezeDiag.recordEvent?.("resync_sent", { conn_id: connId, tick: waiting.tick ?? null, scene_id: waiting.scene_id ?? null });
          ui.socketStatus.textContent = "完整向量未到，正在重试";
          connection.send(JSON.stringify({ type: "resync_vectors" }));
        } else {
          fullFrameTimedOut = true;
          freezeDiag.recordEvent?.("full_frame_timeout", { conn_id: connId, tick: waiting.tick ?? null, scene_id: waiting.scene_id ?? null, had_state: Boolean(state) });
          ui.socketStatus.textContent = "完整向量未到，请重置重试";
          if (!state) ui.loading.querySelector(".loading-copy").textContent = "等待完整向量帧，请刷新重连";
          showToast("未收到完整向量帧，已保留原场景");
        }
      }, SCENE_FRAME_TIMEOUT);
    }
  });
  connection.addEventListener("close", (event) => {
    if (socket !== connection) return;
    combatReadout?.reset();
    freezeDiag.recordEvent?.("ws_close", {
      conn_id: connId,
      code: event?.code ?? null,
      // The close reason is arbitrary peer text. Only export the standardized code.
      was_clean: Boolean(event?.wasClean),
      had_state: Boolean(state),
      saw_round_state: sawRoundState,
      page_departed: Boolean(pageDeparted),
      tick: state?.tick ?? null,
    });
    clearTimeout(sceneFrameTimer);
    sceneFrameTimer = null;
    sceneFrames.reconnect();
    clearFpsInput();
    skillAB.connect(false);
    ui.socketDot.classList.remove("online");
    if (pageDeparted) return;
    if (state || sawRoundState) {
      // A staged snapshot is already a running server round, even before first draw.
      disconnectedRound = true;
      ui.loading?.classList?.add("done");
      // The existing lobby channel keeps a still-running local server alive
      // while this tab waits for N. It never constructs an arena.
      if (!disconnectedHub || disconnectedHub.readyState >= 2) {
        disconnectedHub = new WebSocket(`${protocol}://${location.host}/ws/hub`);
      }
      ui.socketStatus.textContent = "旧对局已断开 · N 开启新局";
      if (document.pointerLockElement === renderer.domElement) document.exitPointerLock?.();
      showToast("连接已断开，旧对局无法恢复。按 N 主动开启新局；若服务已退出则需重新启动。");
    } else {
      ui.socketStatus.textContent = "重连领域规则引擎";
      reconnectTimer = setTimeout(connectWebSocket, 1600);
    }
  });
  connection.addEventListener("error", () => {
    freezeDiag.recordEvent?.("ws_error", { conn_id: connId, ready_state: connection.readyState });
    connection.close();
  });
}

function send(command) {
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    showToast("规则引擎尚未连接");
    return false;
  }
  const comparisonCommand = ["skill_ab_setup", "skill_ab_cast", "skill_ab_exit"].includes(command.type);
  if (!comparisonCommand && (skillAB.active || skillAB.request)) return false;
  if (comparisonCommand && sceneFramePending()) return false;
  if (sceneFramePending() && [
    "player_control", "player_attack", "player_dash", "player_traverse", "cast_skill", "rct_ct_recovery", "rct_arm_recovery", "domain_clash", "prompt_rule",
    "set_loadout", "cast_loadout", "blue_focus", "blue_control", "slash_charge",
  ].includes(command.type)) return false;
  if (command.type === "reset" || command.type === "switch_scene") {
    manualSceneFrameRequest = true;
    explicitRatioBoundary = true;
  }
  if (command.skill_key != null || ["player_attack", "cast_skill", "cast_loadout",
      "blue_control", "slash_charge", "player_dash", "player_traverse"].includes(command.type))
    fpsWalkEye.interrupt();
  let outbound = command;
  if (freezeDiag.isEnabled()) {
    const _pa = state?.actors?.find((a) => a.id === playerActorId || a.player_controlled);
    const _seq = freezeDiag.attachSend(command, {
      camera: cameraMode,
      fpsEnabled: fpsInputEnabled(),
      scenePending: sceneFramePending(),
      wsBuffered: socket.bufferedAmount,
      pos: _pa?.pos ?? null,
    });
    if (_seq) {
      outbound = { ...command, input_seq: _seq };
      if (fpsAimDiag.enabled) fpsAimDiag.recordSend(_seq, performance.now());
    }
  }
  socket.send(JSON.stringify(outbound));
  return true;
}


function setPromptDock(open) {
  if (open && (skillAB.active || skillAB.request)) return;
  if (open) {
    clearFpsInput();
    if (document.pointerLockElement === renderer.domElement) document.exitPointerLock?.();
    skillAB.setOpen(false);
  }
  ui.promptDock.hidden = !open;
  ui.promptToggle.setAttribute("aria-expanded", String(open));
  if (open) ui.promptInput.focus();
}

const vectorRuleHud = (() => {
  const box = $("#vector-rule-hud");
  let lastSig = "";
  return {
    update(vr) {
      if (!vr) return;
      const recent = Array.isArray(vr.recent) ? vr.recent.slice(-3).reverse() : [];
      const sig = `${vr.active_rules || 0}|${vr.total_triggers || 0}|${recent.map((r) => `${r.t}:${r.rule}`).join(",")}`;
      if (sig === lastSig) return;
      lastSig = sig;
      const headCount = box.querySelector(".vr-count");
      if (headCount) {
        const simdTxt = vr.last_simd_ms > 0 ? ` · SIMD ${vr.last_simd_ms.toFixed(2)}ms` : ''; headCount.textContent = `激活 ${vr.active_rules || 0}/${vr.total_rules || 100} · ${vr.total_triggers || 0}次${simdTxt}`;
      }
      const list = box.querySelector(".vr-list");
      const entries = recent.map((event) => {
        const row = document.createElement("div");
        const badge = document.createElement("b");
        badge.textContent = `[${event.rule}]`;
        badge.dataset.outcome = event.outcome;
        row.append(badge, ` ${event.text}`);
        return row;
      });
      list.replaceChildren(...(entries.length ? entries : ["等待矢量交锋触发"]));
    },
  };
})();

function applyState(payload, reset, fullVectorFrame) {
  const sceneChanged = Boolean(payload?.scene_id && payload.scene_id !== currentScene);
  if (reset || sceneChanged) groundLandscape?.substrate.clear();
  groundLandscape?.substrate.apply(payload?.terrain_substrate);
  if (reset || sceneChanged || (payload && Object.prototype.hasOwnProperty.call(payload, "macro_city") && payload.macro_city === null)) {
    macroCityRenderer.clear();
  }
  if (payload?.macro_city) macroCityRenderer.loadManifest(payload.macro_city);
  if (payload?.macro_chunks) macroCityRenderer.applyChunkDelta(payload.macro_chunks);
  if (Array.isArray(payload?.macro_promoted)) macroCityRenderer.setPromotedIds(payload.macro_promoted);
  if (payload?.macro_damaged && typeof payload.macro_damaged === "object") macroCityRenderer.setDamagedShells(payload.macro_damaged);
  if (reset) {
    chantHud.reset();
    animeAudio.orbFoley.reset(payload.projectile_events);
    currentScene = payload.scene_id;
    if (currentScene === requestedSurveyScene) requestedSurveyScene = "";
    camera.far = (currentScene === "tokyo_10km" || currentScene === SHIBUYA_WARD) ? 7500 : 420;
    controls.maxDistance = (currentScene === "tokyo_10km" || currentScene === SHIBUYA_WARD) ? 4200 : 220;
    camera.updateProjectionMatrix();
    if (!skillAB.active) ui.scene.value = currentScene;
    clearBuildingProxies();
    for (const [preset, model] of actors) {
      scene.remove(model.root);
      actors.delete(preset);
    }
    clearFpsInput();
    fpsHands.clearGesture();
    fragments.clear();
    for (const rig of combatRigs.values()) retireRig(rig);
    combatRigs.clear();
    domainClashVfx.clear();
    purpleContact.reset(payload.projectile_events);
    redResolution.reset(payload.projectile_events);
    breachDestructionFx.reset(payload.projectile_events);
    for (const object of projectiles.values()) removeProjectile(object);
    for (const mesh of projectiles.rigidBlocks?.values() ?? []) scene.remove(mesh);
    projectiles.rigidBlocks?.clear();
    projectiles.clear();
    wristReleases.clear();
    for (const object of blackHoles.values()) scene.remove(object.group);
    blackHoles.clear();
    fxDirector.clear();
    triplePillarVfx.clear();
    lastCollapseEventSeq = 0;
    lastHitSparkSeq = 0;
    worldSlashFx.reset();
    domainClashVfx.clear();
    for (const effect of slashEffects.values()) scene.remove(effect.group);
    slashEffects.clear();
    combatCallouts.reset();
    for (const ghost of ghosts.splice(0)) scene.remove(ghost.object);
    updateLightning(Infinity);
    prevActorHpMap.clear();
    lastHitSeq.clear();
    impactPulses.reset();
    slashContactFx.reset();
    dismantleContactFx.reset();
    slashSpreadFx.reset();
    surfaceCutFx.clear();
    surfaceRelief.clear();
    hitstopUntil = 0;
    cameraShake = 0;
    lastImpactKind = "";
    ui.speedLines.classList.remove("fire");
    cinematicImpactUntil = 0;
    cinematicDomainUntil = 0;
    cinematicRig.resetPresentation(payload);
    manualCameraUntil = 0;
    currentPhase = 0;
    vectorRenderer.clear();
    directorSight = null;
    survey.reset(currentScene === SCRAMBLE ? payload.survey_battle : null);
    if (currentScene !== SHIBUYA_WARD) shibuyaWardLod.reset(null);
    if ((currentScene === SCRAMBLE || currentScene === SHIBUYA_WARD) && !vectorMode) {
      vectorMode = true;
      ui.vector?.classList.add("active");
      if (ui.vectorModeLabel) ui.vectorModeLabel.textContent = "向量引擎";
    }
  }
  if (payload.building_frames) vectorRenderer.setBuildingFrames(payload.building_frames);
  if (payload.shibuya_ward) shibuyaWardLod.reset(payload.shibuya_ward);
  if (payload.shibuya_ward_delta) shibuyaWardLod.applyDelta(payload.shibuya_ward_delta);
  // Consume ownership with its ordered VEC1 packet, including full resets.
  // Quiet ticks send JSON only, so retirements must also work without bytes.
  if (DetachedBatch) {
    const snapshot = currentScene === SHIBUYA_WARD ? payload.detached : null;
    pendingDetached = snapshot?.paired ? snapshot.groups : null;
    if (!snapshot?.paired) commitDetached(snapshot?.groups);
  }
  if (fullVectorFrame) applyArenaVectors(fullVectorFrame);
  updateBattlefieldBoundary(payload);
  chantHud.update(payload.director?.hud_chants, payload.actors);
  syncBlueFocus(payload);
  mahoragaAdaptation = skillAB.active ? null
    : readMahoragaAdaptation(payload.actors.find(({ preset }) => preset === "mahoraga"));
  adaptationReadout(mahoragaAdaptation);
  updateBuildings(payload.buildings);
  syncActors(payload);
  const arrived = performance.now();
  for (const actor of payload.actors) {
    combatRigs.get(actor.id)?.stride?.path.push(actor, payload, arrived);
  }
  skillABFx.sync(payload.skill_ab, payload.actors, reset);
  if (payload.vector_rules) vectorRuleHud.update(payload.vector_rules);
  syncRigidBlocks(payload.rigid_blocks);
  if (Array.isArray(payload.collapse_events)) {
    for (const ev of payload.collapse_events) {
      if (!ev || !Number.isFinite(ev.seq) || ev.seq <= lastCollapseEventSeq) continue;
      lastCollapseEventSeq = ev.seq;
      animeAudio.playCollapseEvent(ev.kind, ev.mass, ev.seed);
      triplePillarVfx.spawnCollapseEvent(ev);
    }
  }
  if (Array.isArray(payload.hit_sparks)) {
    for (const ev of payload.hit_sparks) {
      if (!ev || !Number.isFinite(ev.seq) || ev.seq <= lastHitSparkSeq) continue;
      lastHitSparkSeq = ev.seq;
      triplePillarVfx.spawnHitSpark(ev);
    }
  }
  if (!skillAB.active) {
    syncProjectiles(payload.projectiles.filter((shot) => !shot.world_slash_lock && shot.skill !== "dismantle"));
    purpleContact.sync(payload.projectile_events, payload.world_time);
    redResolution.sync(payload.projectile_events);
    breachDestructionFx.sync(payload.projectile_events);
    slashContactFx.sync(payload.skill_contacts);
    dismantleContactFx.sync(payload.skill_contacts);
    slashSpreadFx.sync(payload.skill_contacts);
    surfaceCutFx.sync(vectorMode ? payload.surface_cuts : []);
    surfaceRelief.sync(vectorMode ? payload.surface_relief : []);
    worldSlashFx.sync(payload);
    syncBlackHoles(payload.black_holes);
    syncSlashArcs(payload.slash_arcs);
    fxDirector.sync(payload, cameraMode === "player" ? playerActorId : null);
    animeAudio.consumeCues(payload.director?.audio_cues ?? []);
    animeAudio.orbFoley.sync(payload);
    syncDomains(payload.domains, payload.domain_events, payload.actors, payload.domain_time);
  }
  syncRenderModeVisibility();
  combatReadout?.frame(payload, cameraMode === "player" && !skillAB.active ? playerActorId : "");
  const floatingTexts = Array.isArray(payload.world_slash_events)
    ? (payload.floating_texts ?? []).filter(({ text }) => !/WORLD[_ ]CUTTING[_ ]SLASH/.test(text))
    : payload.floating_texts;
  if (!skillAB.active) {
    combatCallouts.sync(floatingTexts, performance.now());
    updateHud(payload);
  }
  if (!firstStateReceived) {
    firstStateReceived = true;
    ui.loading.classList.add("done");
  }
}

function showToast(message) {
  ui.toast.textContent = message;
  ui.toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ui.toast.classList.remove("show"), 2400);
}

const slashMarkPoint = new THREE.Vector3();
const slashMarkFacing = new THREE.Vector3();
const chantPoint = new THREE.Vector3();
function projectChantSpeaker(preset,id) {
  const rig=combatRigs.get(id) ?? rigForPreset(preset);
  if (!rig?.root.visible) return null;
  rig.chest.getWorldPosition(chantPoint).project(camera);
  const {x,y,z}=chantPoint;
  return {x:(x+1)/2,y:(1-y)/2,visible:z>=-1 && z<=1 && Math.abs(x)<=1 && Math.abs(y)<=1};
}

function slashDisplayAnchor(id) {
  const victim = state?.actors.find((actor) => actor.id === id);
  const rig = victim && combatRigs.get(victim.id);
  if ((cameraMode === "player" && id === playerActorId)
      || (cameraMode === "spectate" && id === spectatorActorId)) return false;
  if (!rig?.root.visible) return null;
  rig.chest.getWorldPosition(slashMarkPoint);
  slashMarkPoint.y += .15 * rig.root.scale.y;
  slashMarkFacing.copy(camera.position).sub(slashMarkPoint).normalize();
  const depth = Math.max(.49, .43 * rig.root.scale.z);
  return slashMarkPoint.addScaledVector(slashMarkFacing, depth).toArray();
}

const purpleSource=new THREE.Vector3();
const limitlessTint={
  purple:[new THREE.Vector3(.61,.10,.91),0xef71ff],
  red:[new THREE.Vector3(1.,.025,.06),0xff142f],
  blue:[new THREE.Vector3(.025,.19,.99),0x4388ff],
};
function updatePurpleSceneLight(dt) {
  let point=null,range=0,gain=0,tint=limitlessTint.purple;
  const accent=purpleContact.update(dt);
  const redPulse=redResolution.update(dt);
  const bluePulse=fxDirector.blueResolution.lightPulse;
  if(!skillAB.active){
    let shot=null, fusion=null, red=null, blue=null;
    for(const v of projectiles.values()){
      if(v.flow?.kind==="purple"){shot=v;break;}
      if(v.flow?.kind==="red")red??=v;
      if(v.flow?.kind==="blue")blue??=v;
    }
    if(!shot)for(const v of fxDirector.orbMeshes.values()){
      if(v.flow?.kind==="fusion"){fusion=v;break;}
      if(v.flow?.kind==="red")red??=v;
      if(v.flow?.kind==="blue")blue=v; // prefer persistent field over placement carrier
    }
    const rig=rigForPreset("gojo_satoru");
    if(accent>.12){
      point=purpleContact.mesh.position;
      range=purpleLightRange(purpleContact.burst ? purpleContact.burst.radius*.145 : 3);
      gain=accent*(purpleContact.burst ? 1.06 : 1.4);
    }else if(shot||fusion){
      const entry=shot??fusion;
      point=entry.group.position;
      range=purpleLightRange(entry.flow.root.scale.x);
      gain=.73+.15*Math.sin(entry.flow.elapsed*9);
    }else if(rig?.fusedHandOrb?.visible && rig.root.visible){
      point=rig.fusedHandOrb.getWorldPosition(purpleSource);range=purpleLightRange(1);gain=.59;
    }else if(redPulse){
      point=redPulse.mesh.position;
      tint=limitlessTint.red;
      range=redPulse.mode.radius*2.5;
      gain=1.25*(1-redPulse.uniforms.age.value)**2;
    }else if(bluePulse){
      point=bluePulse.group.position;
      tint=limitlessTint.blue;
      range=bluePulse.radius*2.1;
      gain=1.38*(1-bluePulse.front.material.uniforms.phase.value)**2;
    }else if(red||blue){
      const entry=red??blue;
      point=entry.group.position;
      if(red){
        tint=limitlessTint.red;
        range=THREE.MathUtils.clamp(entry.flow.root.scale.x*8,7,23);
        gain=.7+.09*Math.sin(entry.flow.elapsed*18.);
      }else{
        tint=limitlessTint.blue;
        range=THREE.MathUtils.clamp(entry.flow.root.scale.x*entry.flow.reach*6,7,23);
        gain=.47+.08*Math.sin(entry.flow.elapsed*8.);
      }
    }
  }
  if(point){purpleLight.position.copy(point);purpleLight.color.setHex(tint[1]);}
  purpleLight.distance=range;
  purpleLight.intensity=range*gain*3;
  vectorRenderer.setPurpleLight(point,range,gain,tint[0]);
}
let lastVisualBenchFrameAt = performance.now();
let lastComposerRatio = initialArenaRatio;
const lastSceneRenderInfo = { calls: 0, triangles: 0 };
function renderArenaFrame() {
  nightLighting?.update(camera.position.x,camera.position.z,currentScene===SHIBUYA_WARD);
  fpsViewmodelPass.select(cameraMode === "player" && !skillAB.active);
  vectorRenderer.prepareView(camera);
  // Keep the signed-alpha output pass for the entire visible negative slit,
  // including its tail after the projectile leaves the simulation snapshot.
  const defaultComposer = (!courseMatch && currentScene !== "tokyo_10km" && currentScene !== SCRAMBLE && currentScene !== SHIBUYA_WARD) || route.has("bloom") || worldSlashFx.negative.mesh.visible;
  const useComposer = worldSlashFx.negative.mesh.visible || visualBench.shouldUseComposer(defaultComposer);
  bloom.enabled = !skillAB.active && visualBench.getActivePreset().bloomEnabled;
  typedShapeEye.begin(currentScene,camera);
  let worldRenderOK=false;
  try {
    if (useComposer) {
      const ratio = renderer.getPixelRatio();
      if (ratio !== lastComposerRatio) {
        composer.setPixelRatio(ratio);
        lastComposerRatio = ratio;
      }
      composer.render();
    } else {
      renderer.render(scene, camera);
    }
    worldRenderOK=true;
  } finally { typedShapeEye.end(worldRenderOK); }
  lastSceneRenderInfo.calls = renderer.info.render.calls;
  lastSceneRenderInfo.triangles = renderer.info.render.triangles;
  fpsViewmodelPass.render(renderer);
}

function animate() {
  requestAnimationFrame(animate);
  const frameStart = performance.now();
  const dt = Math.min(0.05, clock.getDelta());
  updateCamera(dt); // Select the POV before deciding which world model to hide.
  const fpsActorId = skillAB.active ? "" : cameraMode === "player" ? playerActorId : cameraMode === "spectate" ? spectatorActorId : "";
  chantHud.setView(cameraMode, fpsActorId);
  bondEffects.update(state,fpsActorId);
  skillABFx.update(frameStart);
  for (const [id,start] of wristReleases) if (frameStart-start>=190) wristReleases.delete(id);
  for (const shot of projectiles.values()) {
    if (shot.flow) advanceLimitless(shot.flow,dt);
    if(shot.flow?.kind==="purple" || shot.flow?.kind==="red")shot.trail.material.uniforms.t.value=frameStart%100000;
    if (shot.furnace) updateFurnacePlume(shot.group,frameStart*.001);
    else if (shot.rubble) updateDebrisHurl(shot,frameStart*.001);
  }
  const charge = slashHold && state?.actors?.find((a) => a.id === slashHold.actor_id)?.slash_charge;
  const progress = charge?.skill === slashHold?.skill ? (charge?.progress ?? 0) : 0;
  fpsUi.cross.classList.toggle("charging-slash", Boolean(charge));
  if (charge) fpsUi.cross.style.setProperty("--slash-charge", String(progress));
  for (const rig of combatRigs.values()) {
    if(rig.gojoVoxel)rig.gojoVoxel.clearCleave();
    else rig.clearCleaveMarks?.();
  }
  slashContactFx.advance(dt, camera, !skillAB.active, slashDisplayAnchor, (e, r, age, ink, flash) => {
    const victim = state?.actors.find((a) => a.id === e.targetId);
    const rig=victim && combatRigs.get(victim.id);
    return rig?.gojoVoxel ? rig.gojoVoxel.paintCleave(e,r,age,ink,flash,camera) : rig?.paintCleave(e,r,age,ink,flash,camera);
  });
  dismantleContactFx.advance(dt);
  slashSpreadFx.advance(dt);
  surfaceCutFx.update(frameStart);
  if (state?.actors) {
    const useVrmForActors = Boolean(externalModel) && !skillAB.active;
    fragments.update(dt);
    const live = new Map(state.actors.map(a => [a.id, a]));
    for (const [id, rig] of combatRigs) {
      if (live.get(id)?.preset === rig.preset) continue;
      const remnant = state.body_remnants?.find(a => a.id === id);
      if (remnant && rig.lastActor && !live.has(id)) {
        rig.remnantTime = (rig.remnantTime || 0) + dt;
        if (rig.remnantTime < 1.35) {
          updateBodyLinks(rig, {...rig.lastActor,...remnant}, dt, fragments);
          continue;
        }
      }
      retireRig(rig);
      combatRigs.delete(id);
    }
    const actionsMap = state.director?.actor_actions || {};
    const duelPose = !skillAB.active && autonomousDuel(state) !== null;
    for (const actorState of state.actors) {
      const model = actors.get(actorState.preset);
      const adaptation = mahoragaAdaptation?.actorId === actorState.id ? mahoragaAdaptation
        : actorState.preset === "mahoraga" ? readMahoragaAdaptation(actorState) : null;
      if (model && model.root.visible) updateActor(model, actorState, dt, adaptation);
      let rig = combatRigs.get(actorState.id);
      if (!rig) {
        rig =
          actorState.preset === "dual_scale_pivot"
            ? new DualScaleArenaRig(scene)
            : new AnimeCombatRig(actorState.preset, scene);
        if(actorState.preset==="gojo_satoru")rig.gojoVoxel=bindGojoVoxelActor(rig,scene);
        else rig.rosterVoxel=bindVoxelRosterActor(actorState.preset,rig,scene);
        // Summons can appear far from the origin mid-fight. Start at the
        // actual contact point instead of flying there from (0,0,0).
        if (["mahoraga","merged_beast_agito","yuta","rika","runner"].includes(rig.rosterVoxel?.kind)) {
          rig.root.position.fromArray(actorState.pos);
          rig.root.rotation.y = actorState.yaw;
        }
        combatRigs.set(actorState.id, rig);
      }
      const hideOwnFpsBody = actorState.id === fpsActorId;
      const useExternal = useVrmForActors && actorState.preset === "gojo_satoru" && !actorState.body_breaks?.length;
      rig.lastActor = actorState;
      rig.remnantTime = 0;
      rig.root.visible = !useExternal && !hideOwnFpsBody;
      const motion = skillAB.active ? skillABFx.actionFor(actorState.id) : actionsMap[actorState.id];
      const target=live.get(actorState.target);
      rig.update(actorState, motion, dt, adaptation, duelPose, {
        frameStart, skillAB:skillAB.active,
        targetRange:target && Math.hypot(actorState.pos[0]-target.pos[0], actorState.pos[2]-target.pos[2]),
        handChant: !skillAB.active ? state.director?.chant : null,
        hit: slashContactFx.impactFor(actorState.id),
        followThrough: slashContactFx.followThroughFor(actorState.id)
          ?? (wristReleases.has(actorState.id) ? {skill:"dismantle",progress:(frameStart-wristReleases.get(actorState.id))/190} : null),
      });
      rig.gojoVoxel?.update(actorState,useExternal || hideOwnFpsBody);
      rig.rosterVoxel?.update(actorState,useExternal || hideOwnFpsBody,frameStart*0.001,dt);
      updateBodyLinks(rig, actorState, dt, hideOwnFpsBody ? null : fragments);
      const extActor = actors.get(actorState.preset);
      if (extActor?.root) {
        extActor.root.visible = useExternal && !hideOwnFpsBody;
      }
    }
  }
  if (fpsFeel.buffer.queue.size && fpsInputEnabled() && socket?.readyState === WebSocket.OPEN
      && socket.bufferedAmount <= 4096) {
    for (const key of [...fpsFeel.buffer.queue.keys()]) {
      const command = fpsFeel.buffer.consume(key)?.payload;
      if (command?.actor_id === playerActorId) sendFpsAction(command);
    }
  }
  updateBlueInput();
  sendPlayerMovement();
  updateGhosts(dt);
  updateLightning(dt);
  fxDirector.update(dt);
  triplePillarVfx.update(dt, camera);
  breachDestructionFx.update(dt, camera);
  updatePurpleSceneLight(dt);
  worldSlashFx.update(dt);
  updateImbuedPunchBursts(dt);

  for (const [key, effect] of slashEffects) {
    effect.group.children.forEach((child) => {
      if (child.material?.transparent) child.material.opacity *= 0.92;
    });
    if (frameStart - effect.created > 450) {
      scene.remove(effect.group);
      slashEffects.delete(key);
    }
  }
  domainClashVfx.update(dt, camera, animeSky?.material, vectorRenderer?.envLayer?.fillMaterial, shrineSupport, shrineFooting);
  for (const field of blackHoles.values()) {
    field.disk.rotation.z += 0.018;
    field.group.rotation.y += 0.003;
  }

  combatCallouts.update({
    camera, width:innerWidth, height:innerHeight, now:frameStart,
    view:cameraMode, fpsActor:fpsActorId,
    leadIds:cameraMode === "cinematic" ? cinematicRig.duelShot.lastFrame?.subjectIds : undefined,
    disabled:skillAB.active || sceneFramePending(),
    actorAt(id) {
      const rig = combatRigs.get(id);
      if (!rig || rig.remnantTime > 0) return null;
      const actor = rig.lastActor;
      if (!actor) return null;
      const height = actor.body_height ?? actor.eye_height * 1.08;
      const model = actors.get(actor.preset);
      return {position:model?.root.visible ? model.root.position : rig.root.position, height};
    },
  });
  chantHud.place(projectChantSpeaker,innerWidth,innerHeight);
  macroCityRenderer.update(clock.elapsedTime);
  shibuyaWardRenderer.update(clock.elapsedTime);
  const interval = frameStart - lastVisualBenchFrameAt;
  // Do not replace a measured recommendation with "native" while the
  // snapshot for its approved application boundary is still in flight.
  if (!sceneFramePending()) fpsRenderBudget.sample(frameStart, interval, !document.hidden &&
    firstStateReceived && !skillAB.active && !visualBench.isBenchmarkRunning() &&
    (cameraMode === "player" || cameraMode === "spectate"));
  renderArenaFrame();
  visualBench.tick(interval);
  lastVisualBenchFrameAt = frameStart;
  performanceProbe.renderedFrames += 1;
  performanceProbe.frameCount += 1;
  performanceProbe.lastFrameMs = performance.now() - frameStart;
  if (freezeDiag.isEnabled()) {
    freezeDiag.onRaf(frameStart, performanceProbe.lastFrameMs, {
      camera: cameraMode,
      scenePending: sceneFramePending(),
      fullFrameTimedOut,
      stateTick: state?.tick ?? null,
      wsBuffered: socket?.bufferedAmount ?? 0,
    });
  }
  const elapsed = performance.now() - performanceProbe.windowStarted;
  if (elapsed >= 1000) {
    performanceProbe.fps = (performanceProbe.frameCount * 1000) / elapsed;
    performanceProbe.frameCount = 0;
    performanceProbe.windowStarted = performance.now();
    smoothedFps = smoothedFps * 0.68 + performanceProbe.fps * 0.32;
    ui.fps.textContent = `${Math.round(smoothedFps)} FPS`;
  }
}

function bindUi() {
  skillAB.bind();
  // A slow renderer must not hand an otherwise idle, focused player back to AI.
  // This renews possession only: no movement is simulated or queued here.
  window.setInterval(() => {
    if (!fpsInputEnabled() || socket?.readyState !== WebSocket.OPEN || socket.bufferedAmount > 4096) return;
    const actor = state?.actors?.find(a => a.id === playerActorId && isFpsDuelist(a));
    const now = performance.now();
    if (!actor || now - lastPlayerCommand < (actor.player_controlled ? 800 : 300)) return;
    if (send({ type:"player_control", actor_id:actor.id, active:true })) lastPlayerCommand = now;
  }, 250);
  const focusArena = () => renderer.domElement.focus({ preventScroll: true });
  const togglePlayerFromGesture = () => {
    const wasPlayer = cameraMode === "player";
    setCameraMode(wasPlayer ? "cinematic" : "player");
    if (!wasPlayer && cameraMode === "player") {
      focusArena();
      if (!matchMedia("(pointer: coarse)").matches) fpsPointers.capture();
    }
  };
  window.addEventListener("resize", () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight, false);
    composer.setSize(innerWidth, innerHeight);
  });
  ui.promptToggle.addEventListener("click", () => setPromptDock(ui.promptDock.hidden));
  window.addEventListener("keydown", (event) => {
    if (skillAB.active || skillAB.request) return;
    if (event.key === "Escape" && !ui.promptDock.hidden) {
      setPromptDock(false);
      ui.promptToggle.focus();
      return;
    }
    if (event.repeat || event.isComposing || event.ctrlKey || event.metaKey || event.altKey
      || event.target.closest("input, textarea, select, [contenteditable]")) return;
    if (event.key.toLowerCase() === "h") {
      const clean = document.body.classList.toggle("cinema-clean");
      if (clean) setPromptDock(false);
    } else if (event.key.toLowerCase() === "x") {
      window.__vectorXRay = !window.__vectorXRay;
      scene.fog.density = window.__vectorXRay ? 0.0005 : 0.0045;
      scene.background.setHex(window.__vectorXRay ? 0x02050d : 0x03050c);
      showToast(window.__vectorXRay ? "向量透视模式" : "日漫三渲二渲染");
    }
  });
  window.addEventListener("keydown", (event) => {
    const input = apexKeys?.resolveKeyDown(event, keyboardContext());
    if (input?.type === "system_escape") { clearFpsInput(); return; }
    const key = apexKeys ? legacyArenaKey(input) : arenaKey(event);
    if (!key) return;
    let keyboardSeq = 0;
    if (freezeDiag.isEnabled() && !event.repeat && !event.isComposing && !event.target.closest("input, textarea, select, [contenteditable]")) {
      const _pa = state?.actors?.find((a) => a.id === playerActorId || a.player_controlled);
      keyboardSeq = freezeDiag.onKey("keydown", key, { physicalCode:event.code, camera: cameraMode, fpsEnabled: fpsInputEnabled(), scenePending: sceneFramePending(), pos: _pa?.pos ?? null, actor: playerActorId });
    }
    if (event.target.closest("input, textarea, select, [contenteditable]")
      || (key === " " && event.target.closest("button, summary"))) return;
    if (event.isComposing || (event.ctrlKey && !input?.movementChord) || event.metaKey || event.altKey) return;
    if (key === "n" && disconnectedRound) {
      event.preventDefault();
      if (!event.repeat) useRoundShortcut(key);
      return;
    }
    if (skillAB.active || skillAB.request) return;
    if (key === "tab" && !event.shiftKey
        && fpsInputEnabled() && playerActorId) {
      event.preventDefault();
      if (!event.repeat) toggleFpsLockTarget();
      return;
    }
    if (cameraMode === "player" && (!ui.promptDock.hidden || !skillAB.dock.hidden)) return;
    if ((cameraMode === "spectate" || sceneFramePending()) && isDuelKey(key)) {
      event.preventDefault();
      return;
    }
    if (event.repeat && ["c", "v", "m"].includes(key)) {
      event.preventDefault();
      return;
    }
    if (key === "pageup" || key === "pagedown") {
      if (cameraMode === "orbit" || cameraMode === "cinematic") {
        pressedKeys.add(key);
        event.preventDefault();
      }
    } else if (cameraMode === "player" && ["q","z"," "].includes(key)) {
      event.preventDefault();
      if (!event.repeat) traverseFps({"q":"dash","z":"slide"," ":"jump"}[key], keyboardSeq);
    } else if (["w","a","s","d","arrowup","arrowdown","arrowleft","arrowright"].includes(key)) {
      pressedKeys.add(key);
      // A direction edge cannot wait for the next 45 ms walk refresh:
      // keyup may cancel that timer before a short tap has been sent.
      if (!event.repeat && fpsInputEnabled() && ["w","a","s","d"].includes(key)) sendPlayerMovement(true, true);
      event.preventDefault();
    } else if (key === "j") {
      event.preventDefault();
      if (event.repeat) return;
      if (cameraMode === "player") fpsPrimaryAttack();
      else thirdPersonPrimaryAttack();
    } else if (key === "shift") {
      event.preventDefault();
      if (event.repeat) return;
      pressedKeys.add("shift");
      if (cameraMode === "player") {
        sendPlayerShift("down");
        sendPlayerMovement(true, true);
      }
    } else if (key === " " && cameraMode === "player") {
      // Free for a future jump binding; never dispatch a second dash path.
      event.preventDefault();
    } else if (key === "f") {
      event.preventDefault();
      if (event.repeat) return;
      toggleFixedObserver();
    } else if (key === "9" && cameraMode === "player") {
      event.preventDefault();
      if (!event.repeat) castFpsSlot("9");
    } else if (key === "t") {
      event.preventDefault();
      // Keep the explicit training button. A stray T next to R during play
      // may restore normal speed, never leave a fight stuck at 0.25x.
      if (event.repeat || (cameraMode === "player" && !(state?.time_scale < .99))) return;
      send({ type: "toggle_slowmo", restore_only: cameraMode === "player" });
    } else if (key === "r" || key === "n") {
      event.preventDefault();
      if (event.repeat) return;
      useRoundShortcut(key);
    } else if (key === "c") {
      event.preventDefault();
      cycleCameraMode();
    } else if (key === "v") {
      event.preventDefault();
      toggleVectorMode();
    } else if (key === "m") {
      event.preventDefault();
      const muted = animeAudio.toggleMute();
      showToast(muted ? "音效已静音 (M)" : "日漫吟唱音效已开启 (M)");
    } else if (key === "p") {
      event.preventDefault();
      if (!event.repeat) togglePlayerFromGesture();
    } else if (key === "o") {
      event.preventDefault();
      if (!event.repeat) setCameraMode(cameraMode === "spectate" ? "cinematic" : "spectate");
    } else if (key === "g" && (cameraMode === "player" || cameraMode === "spectate")) {
      event.preventDefault();
      if (event.repeat) return;
      if (courseMatch && cameraMode==="player")return showToast("试场靶人不可操控");
      const currentId = cameraMode === "spectate" ? spectatorActorId : playerActorId;
      const accepts = cameraMode === "spectate" ? isWatchableDuelist : isFpsDuelist;
      const nextActor = state?.actors?.find((actor) => actor.id !== currentId && accepts(actor));
      if (nextActor) {
        if (cameraMode === "spectate") {
          spectatorAutoFollow = false;
          spectatorActorId = nextActor.id;
          renderFpsSkillbar(nextActor.preset, true);
        } else {
          setPlayerFpsActor(nextActor);
        }
      }
    } else if (key === "b" || ["1", "2", "3", "4", "5", "6", "7", "8"].includes(key)) {
      event.preventDefault();
      if (event.repeat) return;
      if (cameraMode !== "player") {
        setCameraMode("player");
        // Taking control clears old actor keys. Register this same physical
        // down in the new actor context before starting a held skill.
        if (apexKeys && legacyArenaKey(apexKeys.resolveKeyDown(event, keyboardContext())) !== key) return;
      }
      if (!playerActorId) return;
      if (key === "1" && canControlBlue()) { beginBlue("key:1"); return; }
      if (canChargeSlash() && (key === "1" || key === "2")) {
        startSlashHold(key === "1" ? "dismantle" : "cleave", "key:" + key);
        return;
      }
      castFpsSlot(key === "b" ? "7" : key);
    }
  });
  window.addEventListener("keyup", (event) => {
    const input = apexKeys?.resolveKeyUp(event, keyboardContext());
    if (input?.type === "action" && input.actionId === "move_slide") {
      event.preventDefault(); traverseFps("slide"); return;
    }
    const k = apexKeys ? (input?.type === "release" && !input.stillHeld ? legacyArenaKey(input) : null) : arenaKey(event);
    if (!k) return;
    if (freezeDiag.isEnabled() && !event.isComposing && !event.target.closest("input, textarea, select, [contenteditable]")) {
      const _pa = state?.actors?.find((a) => a.id === playerActorId || a.player_controlled);
      freezeDiag.onKey("keyup", k, { camera: cameraMode, fpsEnabled: fpsInputEnabled(), scenePending: sceneFramePending(), pos: _pa?.pos ?? null, actor: playerActorId });
    }
    if (k === "1") endBlue("release", "key:1");
    if (k === "1" || k === "2") finishSlashHold("release", "key:" + k);
    const hadShift = k === "shift" && pressedKeys.has("shift");
    pressedKeys.delete(k);
    // Airborne taps use reticle direction; grounded taps use movement axes.
    if (hadShift && cameraMode === "player") sendPlayerShift("up", fpsSight(fpsYaw, fpsPitch));
    if (hadShift || ["w","a","s","d"].includes(k)) sendPlayerMovement(true, true);
  });
  fpsUi.btn.addEventListener("click", togglePlayerFromGesture);
  fpsUi.watchBtn.addEventListener("click", (event) => {
    if (event.detail > 0) fpsUi.watchBtn.blur();
    setCameraMode(cameraMode === "spectate" ? "cinematic" : "spectate");
  });
  window.addEventListener("wheel",event=>{
    if (!blueHold || !canControlBlue() || event.ctrlKey || event.metaKey || !event.deltaY) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    blueHold.distance = Math.max(3, Math.min(34, blueHold.distance + Math.sign(event.deltaY)*2));
  },{capture:true,passive:false});
  const endShiftPointer = e => {
    if (e.pointerId !== shiftPointer) return;
    shiftPointer = null;
    pressedKeys.delete("shift");
    sendPlayerShift(e.type === "pointerup" ? "up" : "cancel", fpsSight(fpsYaw, fpsPitch));
    sendPlayerMovement(true, true);
  };
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
    fpsUi.bar.addEventListener(type, endShiftPointer);
  fpsUi.bar.addEventListener("pointerdown",e=>{
    if (e.button === 0 && e.target.closest("[data-fps-key]")?.dataset.fpsKey === "Shift"
        && fpsInputEnabled() && !pressedKeys.has("shift")) {
      shiftPointer = e.pointerId;
      e.target.closest("button")?.setPointerCapture(e.pointerId);
      pressedKeys.add("shift");
      sendPlayerShift("down");
      sendPlayerMovement(true, true);
      return;
    }
    if (e.button !== 0 || e.target.closest("[data-fps-key]")?.dataset.fpsKey !== "1" || !canControlBlue()) return;
    if (beginBlue(e.pointerId)) e.target.closest("button")?.setPointerCapture(e.pointerId);
  });
  fpsUi.bar.addEventListener("pointerup",e=>endBlue("release",e.pointerId));
  fpsUi.bar.addEventListener("pointercancel",e=>endBlue("cancel",e.pointerId));
  fpsUi.bar.addEventListener("lostpointercapture",e=>endBlue("cancel",e.pointerId));
  fpsUi.bar.addEventListener("click",e=>{
    const key = e.target.closest("[data-fps-key]")?.dataset.fpsKey;
    if (!key || !fpsInputEnabled()) return;
    if (key==="1" && canControlBlue()) {
      // Pointer clicks completed the gesture already; keyboard activation taps.
      if (!e.detail && beginBlue("button:1")) endBlue("release","button:1");
    }
    else if (["Q","Z","Space"].includes(key)) traverseFps({Q:"dash",Z:"slide",Space:"jump"}[key]);
    else if (key==="Tab") toggleFpsLockTarget();
    else if(key==="LMB") fpsPrimaryAttack();
    else if(key==="R") useRoundShortcut("r");
    else if(key==="G") {
      const next=state?.actors?.find(a=>a.id!==playerActorId && isFpsDuelist(a));
      if(next) setPlayerFpsActor(next);
    } else castFpsSlot(key);
    if (e.detail) e.target.closest("button")?.blur();
  });
  if (apexKeys) window.addEventListener("compositionstart", clearFpsInput);
  const fpsPointers = bindFpsPointers(renderer.domElement, fpsInput, {
    enabled: fpsInputEnabled,
    hoverAim: () => blueHold?.source === "key:1",
    releaseKeys: clearFpsInput,
    releaseWalk: () => sendPlayerMovement(true, true),
    look(dx,dy,touch) {
      if (fpsLockTargetId !== null && !blueHold) return;
      const evMs = fpsAimDiag.enabled ? performance.now() : null;
      if (!Number.isFinite(dx) || !Number.isFinite(dy)) {
        fpsAimDiag.recordLocalLook({rejected:true});
        return;
      }
      if (fpsAimConfig.enabled) {
        const next = applyLookDeltaSafe(fpsYaw, fpsPitch, dx, dy, {
          touch,
          sensitivity: fpsAimConfig.sensitivity,
          invertY: fpsAimConfig.invertY,
          fovScale: fpsAimConfig.fovScale,
          currentFov: camera.fov,
          baseFov: resolveOptInFov(firstPersonFov(camera.aspect), fpsAimConfig.fovDeg),
        });
        fpsYaw = next.yaw;
        fpsPitch = next.pitch;
        if (fpsAimDiag.enabled) fpsAimDiag.recordLocalLook({ eventMs: evMs, appliedMs: performance.now(), ...next });
        if (next.rejected) return;
      } else {
        [fpsYaw,fpsPitch] = lookAfterDelta(fpsYaw,fpsPitch,dx,dy,touch);
        if (fpsAimDiag.enabled) fpsAimDiag.recordLocalLook({ eventMs: evMs, appliedMs: performance.now(), yaw: fpsYaw, pitch: fpsPitch });
      }
      fpsFeel.onLookDelta(dx, dy);
    },
    attack: fpsPrimaryAttack,
    secondary() {
      if (playerActorId && state?.vector_loadouts?.[playerActorId]?.RMB)
        send({type:"cast_loadout",actor_id:playerActorId,slot:"RMB",...fpsSight(fpsYaw,fpsPitch)});
    },
  });
  // A/B may open its drawer without taking over the arena yet.
  new MutationObserver(()=>{
    if (!skillAB.dock.hidden) {
      clearFpsInput();
      if (document.pointerLockElement===renderer.domElement) document.exitPointerLock?.();
    }
  }).observe(skillAB.dock,{attributes:true,attributeFilter:["hidden"]});
  ui.camera.addEventListener("click", cycleCameraMode);
  if (ui.vector) ui.vector.addEventListener("click", toggleVectorMode);
  if (ui.fixedCam) ui.fixedCam.addEventListener("click", toggleFixedObserver);
  document.getElementById("third-person-attack-btn").addEventListener("click", thirdPersonPrimaryAttack);
  let pointerDownPos = null;
  renderer.domElement.addEventListener("pointerdown", (e) => {
    if (e.button===0 && cameraMode!=="player" && cameraMode!=="spectate") pointerDownPos=[e.clientX,e.clientY,e.pointerId];
    else pointerDownPos=null;
  });
  renderer.domElement.addEventListener("pointermove", (e) => {
    if (pointerDownPos?.[2] === e.pointerId &&
        Math.hypot(e.clientX-pointerDownPos[0], e.clientY-pointerDownPos[1]) >= 6) pointerDownPos=null;
  });
  renderer.domElement.addEventListener("pointercancel", () => { pointerDownPos=null; });
  renderer.domElement.addEventListener("pointerup", (e) => {
    if(e.button!==0 || pointerDownPos?.[2] !== e.pointerId) return;
    const dist=Math.hypot(e.clientX-pointerDownPos[0],e.clientY-pointerDownPos[1]);
    pointerDownPos=null;
    if (dist < 6) thirdPersonPrimaryAttack();
  });
  ui.slowmo.addEventListener("click", () => send({ type: "toggle_slowmo" }));
  ui.reset.addEventListener("click", () => useRoundShortcut("n"));
  ui.scene.addEventListener("change", () => {
    requestedSurveyScene = "";
    if(courseMatch || ui.scene.value==="rift_7000"){
      location.search=carryTwFinishOptions(route,new URLSearchParams({scene:ui.scene.value,play:"1"}));return;
    }
    if (!skillAB.active && [SCRAMBLE, SHIBUYA_WARD].includes(ui.scene.value)) {
      // Keep the requested scene across a reconnect while the map is
      // loading. Never silently return to the last confirmed scene.
      requestedSurveyScene = ui.scene.value;
      if (!socket || socket.readyState !== WebSocket.OPEN) {
        connectWebSocket();
        return;
      }
    }
    if (send({ type: "switch_scene", scene_id: ui.scene.value })) focusArena();
  });
  ui.prompt.addEventListener("submit", (event) => {
    event.preventDefault();
    const prompt = ui.promptInput.value.trim();
    if (!prompt) return;
    if (send({ type: "prompt_rule", prompt })) {
      ui.promptInput.value = "";
      setPromptDock(false);
      ui.promptToggle.focus();
    }
  });
  document.querySelectorAll("[data-prompt]").forEach((button) => {
    button.addEventListener("click", () => {
      const command = { type: "prompt_rule", prompt: button.dataset.prompt };
      if (button.dataset.restage === "true") command.restage = true;
      if (send(command)) {
        setPromptDock(false);
        ui.promptToggle.focus();
      }
    });
  });
  ui.domainDemo.addEventListener("click", (event) => {
    const form = event.target.closest("[data-domain-form]")?.dataset.domainForm;
    if (form && send({ type: "domain_clash", form, restage: true })) {
      setPromptDock(false);
      ui.promptToggle.focus();
    }
  });
  controls.addEventListener("start", () => {
    if (cameraMode === "cinematic") setCameraMode("orbit");
    manualCameraUntil = performance.now() + 6500;
    ui.message.classList.remove("visible");
  });

  window.addEventListener("dragenter", (event) => {
    event.preventDefault();
    if (skillAB.active || skillAB.request) return;
    dragDepth += 1;
    ui.dropVeil.classList.add("active");
  });
  window.addEventListener("dragover", (event) => event.preventDefault());
  window.addEventListener("dragleave", (event) => {
    event.preventDefault();
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) ui.dropVeil.classList.remove("active");
  });
  window.addEventListener("drop", async (event) => {
    event.preventDefault();
    dragDepth = 0;
    ui.dropVeil.classList.remove("active");
    if (skillAB.active || skillAB.request) return;
    const file = event.dataTransfer?.files?.[0];
    if (file) await loadExternalModel(file);
  });
}

async function loadExternalModel(file) {
  const extension = file.name.split(".").pop()?.toLowerCase();
  if (!["glb", "vrm"].includes(extension)) {
    showToast("仅支持拖入 .glb / .vrm 模型");
    return;
  }
  const url = URL.createObjectURL(file);
  try {
    // Native arena entry doesn't require optional external model parsers.
    const [{ GLTFLoader }, { VRMLoaderPlugin, VRMUtils }] = await Promise.all([
      import("three/addons/loaders/GLTFLoader.js"),
      import("/vendor/three-vrm/three-vrm.module.min.js"),
    ]);
    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));
    const gltf = await loader.loadAsync(url);
    const vrm = gltf.userData.vrm ?? null;
    if (vrm) VRMUtils.rotateVRM0(vrm);
    externalModel = gltf.scene;
    externalVRM = vrm;
    const gojo = actors.get("gojo_satoru");
    if (gojo) {
      scene.remove(gojo.root);
      actors.delete("gojo_satoru");
    }
    showToast(
      `${file.name} 已载入 · ${externalVRM ? "VRM 骨骼运行时" : "GLB 模型"}已替换五条悟外观`,
    );
  } catch (error) {
    console.error(error);
    showToast("模型解析失败，请检查 GLB/VRM 文件");
  } finally {
    URL.revokeObjectURL(url);
  }
}

function showFatal(error) {
  console.error(error);
  ui.fatal.hidden = false;
  ui.fatal.textContent = `无法启动 WebGL 战场\n${error?.message ?? error}`;
  ui.loading.classList.add("done");
}

window.__ANIME_ARENA__ = {
  captureShapeFrame: opts => typedShapeEye.capture(opts),
  readShapeFrame: (id, opts) => typedShapeEye.read(id, opts),
  get ready() {
    return firstStateReceived && !!state;
  },
  get state() {
    return state;
  },
  get diagnostics() {
    const defaultBoss = rigForPreset("mahoraga");
    const fallbackBoss = actors.get("mahoraga");
    const mahoraga = defaultBoss?.root.visible ? defaultBoss
      : fallbackBoss?.root.visible ? fallbackBoss : null;
    const wheel = mahoraga?.wheelCue ? {
      ...mahoraga.wheelCue.diagnostics, rotation: mahoraga.wheel.rotation.z,
    } : null;
    return {
      ready: firstStateReceived,
      scene: currentScene,
      phase: currentPhase,
      fps: smoothedFps,
      qualityDowngrades: fpsRenderBudget.state.tier,
      fpsRenderBudget: { ...fpsRenderBudget.state, drawing: drawingRatio.state },
      renderedFrames: performanceProbe.renderedFrames,
      lastFrameMs: performanceProbe.lastFrameMs,
      actors: [...actors.keys()],
      gojoVoxel: rigForPreset("gojo_satoru")?.gojoVoxel ? {
        visible: rigForPreset("gojo_satoru").gojoVoxel.root.visible,
        heads: rigForPreset("gojo_satoru").gojoVoxel.model.userData.characterProfile.heads,
        bones: rigForPreset("gojo_satoru").gojoVoxel.bones.size,
      } : null,
      buildings: state?.buildings?.length ?? 0,
      visibleBuildingProxies: [...buildings.values(), ...glbArenaShells.values()].filter((obj) => obj.visible).length,
      projectiles: projectiles.size,
      blackHoles: blackHoles.size,
      domains: domainClashVfx.size,
      purpleBurst: purpleContact.burst && purpleContact.mesh.visible ? {
        seq:purpleContact.last, age:purpleContact.age, radius:purpleContact.burst.radius,
        terrainFront:Math.min(purpleContact.burst.radius, purpleContact.age*purpleContact.burst.speed),
      } : null,
      domainVisuals: {
        clashing:domainClashVfx.wasClashing,
        endings:[...domainClashVfx.breaks.tails.values()].map(({seq,cause,age,broken,chips,obj})=>({
          seq,cause,age,broken,kind:obj.userData.kind,chips:chips?.count??0,
        })),
        furnace: [...domainClashVfx.furnace.views.values()].map(({seq,stage,age,u})=>({
          seq,stage,age,fireFront:u.front.value,ringFront:u.shockFront.value,ringAlpha:u.shockAlpha.value,
        })),
        shrine: [...domainClashVfx.domains.values()].filter(o=>o.userData.kind==="malevolent_shrine")
          .map(o=>({age:o.userData.age, anchor:o.position.toArray(), fog:o.userData.fog.visible,
            reveal:o.userData.body.userData.condense.value})),
        void: [...domainClashVfx.domains.values()].filter(o=>o.userData.kind==="unlimited_void")
          .map(o=>({lens:o.userData.lens.visible, shell:o.userData.outerShell.material.uniforms.opened.value})),
        surfaceCutBatches: domainClashVfx.cuts.owners.size,
        realDustBatches: domainClashVfx.cuts.dusts.size,
        lockedActors: (state?.actors??[]).filter(a=>a.void_control?.active??a.void_controlled)
          .map(a=>a.preset),
      },
      mahoragaAdaptation: mahoragaAdaptation ? { ...mahoragaAdaptation, wheel } : null,
      cameraMode: skillAB.active ? "fixed" : cameraMode,
      viewCamera: { position: camera.position.toArray(), rotation: camera.quaternion.toArray(), fov: camera.fov },
      duelReadability: !skillAB.active && cameraMode === "cinematic" && cinematicSubjects(state) && cinematicRig.duelShot.lastFrame ? {
        shot: cinematicRig.duelShot.lastFrame.subjectIds.length > 1 ? "shared_two_shot" : "lead_follow",
        subjectIds: [...cinematicRig.duelShot.lastFrame.subjectIds],
        routeBeat: cinematicRig.duelShot.lastFrame.routeBeat,
        cameraEye: camera.position.toArray(),
        target: controls.target.toArray(),
        fov: camera.fov,
        obstructionSamples: cinematicRig.duelShot.lastFrame.blocked,
        rigs: [...combatRigs.values()].filter(({ root, duelDisplay }) => root.visible && duelDisplay).map((rig) => {
          const screen = (obj) => {
            const out = obj.getWorldPosition(new THREE.Vector3()).project(camera);
            return out.toArray();
          };
          return {
            preset: rig.preset, ...rig.duelDisplay, head: screen(rig.neck), base: screen(rig.root),
            chest: rig.spine.rotation.toArray().slice(0, 3),
            shoulders: [rig.leftShoulder.rotation.x, rig.rightShoulder.rotation.x],
          };
        }),
      } : null,
      skillAB: {
        active: skillAB.active,
        variant: skillAB.demo?.variant ?? null,
        phase: skillAB.demo?.phase ?? null,
        laneCount: skillAB.demo?.lanes?.length ?? 0,
        visibleLaneCount: skillABFx.visibleLaneCount,
        bladeAgeMs: skillABFx.bladeAgeMs,
        bladeFronts: skillABFx.bladeFronts,
        cameraMode: skillAB.active ? "fixed" : cameraMode,
        cameraEye: skillAB.active ? camera.position.toArray() : null,
        cameraFov: skillAB.active ? camera.fov : null,
        result: skillAB.demo?.result ?? null,
      },
      playerActorId,
      firstPerson: {
        watching: !skillAB.active && cameraMode === "spectate",
        actorId: skillAB.active ? "" : cameraMode === "spectate" ? spectatorActorId : cameraMode === "player" ? playerActorId : "",
        preset: fpsHands.preset,
        handsVisible: fpsHands.root.visible,
        handGesture: fpsHands.renderedGesture,
        handPose: fpsHands.renderedPose,
        handMeshes: fpsHands.handMeshes,
        kickVisible: fpsHands.root.visible && fpsHands.boot.visible,
        cameraEye: camera.position.toArray(),
        viewAngles: [fpsYaw,fpsPitch],
        fpsAimEnabled: fpsAimConfig.enabled,
        fpsAimDiag: fpsAimDiag.summary(),
        handProps: ["blueOrb", "redOrb", "purpleOrb", "fugaFlame", "sealRing", "bfSpark"]
          .filter((prop) => fpsHands.root.visible && fpsHands[prop].visible),
      },
      lastImpactKind,
      basicMotions: Object.fromEntries([...combatRigs].map(([id, rig]) => [rig.preset, rig.basicMotion ?? null])),
      furnaceFlights: Array.from(projectiles.entries()).filter(([,p])=>p.furnace)
        .map(([id,p])=>({id,pos:p.group.position.toArray(),name:p.group.name,trail:Boolean(p.trail)})),
      nativeSlash: {
        ...slashContactFx.diagnostics,
        travelingBlades: Array.from(projectiles.entries())
          .filter(([, visual]) => visual.group.visible && visual.cuttingEdge)
          .map(([id, visual]) => ({
            id, pos: visual.group.position.toArray(), wakePoints: visual.trail?.geometry.drawRange.count ?? 0,
            aftercut: visual.group.getObjectByName("dismantle-aftercut") !== undefined,
            elements: visual.group.getObjectByName("projectile-element-art")?.children.map((part) => part.name) ?? [],
          })),
      },
      slashSpread: slashSpreadFx.diagnostics,
      dismantleContact: dismantleContactFx.diagnostics,
      surfaceCuts: surfaceCutFx.marks.size,
      surfaceRelief: surfaceRelief.mesh.geometry.instanceCount,
      effects: fxDirector.diagnostics,
      redResolution: redResolution.diagnostics,
      breachVfx: breachDestructionFx.diagnostics,
      renderInfo: { calls: lastSceneRenderInfo.calls, triangles: lastSceneRenderInfo.triangles },
      vectorMode,
      terrainSubstrateFaces: groundLandscape?.substrate.count ?? 0,
      vectorEngine: vectorRenderer.getStats(),
      survey: survey.diagnostics,
      shibuyaWard: shibuyaWardLod.diagnostics,
      macroCity: {
        skyline: macroCityRenderer.skylineMesh?.geometry.instanceCount ?? 0,
        chunks: macroCityRenderer.chunkMeshes.size,
      },
      modelIO: {
        vrmLoader: "@pixiv/three-vrm@3.6.1",
        externalLoaded: Boolean(externalModel),
        isVRM: Boolean(externalVRM),
        humanoidRig: Object.keys(
          actors.get("gojo_satoru")?.humanoidBones ?? {},
        ).length > 0,
      },
      drawingBuffer: [renderer.domElement.width, renderer.domElement.height],
      pixelRatio: renderer.getPixelRatio(),
      webgl: !!renderer.getContext(),
    };
  },
  rigSpec(preset) {
    return rigForPreset(preset)?.rigBinding?.describe() ?? null;
  },
  triggerImpact,
  send,
  setCameraMode,
  setCameraView(position, target) {
    setCameraMode("fixed");
    camera.position.set(position[0], position[1], position[2]);
    controls.target.set(target[0], target[1], target[2]);
    camera.lookAt(controls.target);
    camera.updateProjectionMatrix();
  },
  cycleCameraMode,
  visualBench,
  fpsFeel,
  ...(useWardNightLight && route.get("diag")==="1" ? {
    nightLightProbe(x,y,z){return nightLighting?{...nightLighting.describe(),
      sample:nightLighting.field.sampleWorld(x,y,z),calls:lastSceneRenderInfo.calls,triangles:lastSceneRenderInfo.triangles,
      programs:renderer.info.programs.length,glError:renderer.getContext().getError()}:null;},
    nightLightComparison(on){nightLighting?.setStrength(on===true);},
    twFinishProbe(){return vectorRenderer.twFinish?vectorRenderer.twFinish.describe():null;},
    twFinishComparison(on){return vectorRenderer.setTwFinishEnabled(on===true);},
    // Diagnostic only: keep statistics across all composer passes (normally reset per pass).
    captureNightLight(){
      const old=renderer.info.autoReset, gl=renderer.getContext();
      renderer.info.autoReset=false; renderer.info.reset();
      try{
        const t=performance.now();renderArenaFrame();
        const submitWallMs=performance.now()-t;
        const {calls,triangles}=renderer.info.render;
        const allProgramsLinked=renderer.info.programs.every(p=>gl.getProgramParameter(p.program,gl.LINK_STATUS));
        return {png:renderer.domElement.toDataURL("image/png"),calls,triangles,submitWallMs,
                allProgramsLinked, envSlots:vectorRenderer.getStats().envTotal};
      } finally { renderer.info.autoReset=old; renderer.info.reset(); }
    }
  }:{}),
  captureDataURL() {
    renderArenaFrame();
    return renderer.domElement.toDataURL("image/png");
  },
  benchmarkRender(frames = 240) {
    const count = Math.max(30, Math.min(1200, Math.floor(frames)));
    const gl = renderer.getContext();
    composer.render();
    gl.finish();
    const costs = [];
    const started = performance.now();
    for (let index = 0; index < count; index += 1) {
      const frameStarted = performance.now();
      composer.render();
      costs.push(performance.now() - frameStarted);
    }
    const gpuWaitStarted = performance.now();
    gl.finish();
    const gpuWaitMs = performance.now() - gpuWaitStarted;
    const elapsed = performance.now() - started;
    costs.sort((a, b) => a - b);
    return {
      frames: count,
      elapsedMs: elapsed,
      fps: (count * 1000) / elapsed,
      medianMs: costs[Math.floor(costs.length * 0.5)],
      p95Ms: costs[Math.floor(costs.length * 0.95)],
      p99Ms: costs[Math.floor(costs.length * 0.99)],
      gpuWaitMs,
      qualityDowngrades: 0,
      pixelRatio: renderer.getPixelRatio(),
      drawingBuffer: [gl.drawingBufferWidth, gl.drawingBufferHeight],
    };
  },
};

try {
  setupLighting();
  domainClashVfx.breaks.prepare(renderer,camera,scene);
  buildGround();
  bindUi();
  setCameraMode(opensAsPlayer ? "player" : "cinematic");
  const restored = document.wasDiscarded ? "discard" :
    performance.getEntriesByType?.("navigation")?.[0]?.type === "back_forward" ? "history" : null;
  if (restored) holdRestoredRound(restored);
  else connectWebSocket();
  animate();
} catch (error) {
  showFatal(error);
}
