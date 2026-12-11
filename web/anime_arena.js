import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { createAnimeSkyDome, AnimeCinemaShader } from "/anime_shaders.js";
import { ImpactPulseTracker } from "/impact_pulse.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "/vendor/three-vrm/three-vrm.module.min.js";
import { VectorArenaRenderer } from "/vector_renderer.js?v=20261210-vectorfix6";
import { AnimeFxDirector } from "/anime_fx_director.js";
import { WorldSlashFx } from "/world_slash_fx.js";
import { makeDismantleBlade, isTravelingSlash } from "/slash_contact_fx.js";
import { SurfaceCutFx } from "/surface_cut_fx.js";
import { AnimeAudioSynth } from "/anime_audio.js";
import { AnimeCombatRig } from "/anime_combat_rig.js";
import { DomainClashVfx } from "/domain_clash_vfx.js";
import { CinematicCameraRig } from "/cinematic_camera_rig.js";
import { FpsHandRig } from "/fps_hand_rig.js?v=20261210-vectorfix6";
import { FpsWatchGestures, isFpsDuelist, isWatchableDuelist, preferredDuelist } from "/fps_gestures.js";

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
  domainBars: {
    unlimited_void: { name: "无量", label: $("#void-form"), barrier: $("#void-barrier"), maintain: $("#void-maintain") },
    malevolent_shrine: { name: "御厨子", label: $("#shrine-form"), barrier: $("#shrine-barrier"), maintain: $("#shrine-maintain") },
  },
  gojoHealth: $("#gojo-health"),
  gojoDelay: $("#gojo-delay"),
  gojoHp: $("#gojo-hp"),
  gojoTags: $("#gojo-tags"),
  sukunaHealth: $("#sukuna-health"),
  sukunaDelay: $("#sukuna-delay"),
  sukunaHp: $("#sukuna-hp"),
  sukunaTags: $("#sukuna-tags"),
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

const COLORS = {
  cyan: 0x5cf4ff,
  cyanHot: 0xd9feff,
  red: 0xff315f,
  gold: 0xffd45c,
  violet: 0xb78cff,
  ink: 0x050711,
  white: 0xffffff,
};

const captureMode = new URLSearchParams(location.search).has("capture");
const renderer = new THREE.WebGLRenderer({
  canvas: $("#stage"),
  antialias: true,
  powerPreference: "high-performance",
  stencil: false,
  preserveDrawingBuffer: captureMode,
});
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.08;
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.25));
renderer.setSize(window.innerWidth, window.innerHeight, false);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x03050c);
scene.fog = new THREE.FogExp2(0x080b18, 0.0045);
const vectorRenderer = new VectorArenaRenderer(scene);
const fxDirector = new AnimeFxDirector(scene);
const worldSlashFx = new WorldSlashFx(scene);
const domainClashVfx = new DomainClashVfx(scene);
const animeAudio = new AnimeAudioSynth();
const combatRigs = new Map();
let vectorMode = true;

const camera = new THREE.PerspectiveCamera(46, window.innerWidth / window.innerHeight, 0.1, 420);
camera.position.set(0.5, 7.0, 15);

const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 3.4, -4);
scene.add(camera);
const cinematicRig = new CinematicCameraRig(camera, controls);
const fpsHands = new FpsHandRig(camera);
let fpsYaw = 0;
let fpsPitch = -0.05;
let fpsDashCooldownUntil = 0;

// Player reticle and a small read-only watch label for the two first-person modes.
const fpsUi = (() => {
  const cross = document.createElement("div");
  cross.id = "fps-crosshair";
  cross.innerHTML =
    '<i class="ret-tick ret-t"></i><i class="ret-tick ret-b"></i>' +
    '<i class="ret-tick ret-l"></i><i class="ret-tick ret-r"></i>' +
    '<span class="ret-dot"></span>';
  document.body.appendChild(cross);

  const bar = document.createElement("div");
  bar.id = "fps-skillbar";
  document.body.appendChild(bar);

  const btn = document.createElement("button");
  btn.id = "fps-toggle-btn";
  btn.className = "utility-button";
  btn.type = "button";
  btn.title = "P：进入/退出玩家第一视角，可操控角色";
  btn.setAttribute("aria-pressed", "false");
  btn.innerHTML = "<kbd>P</kbd><span>玩家视角</span>";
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

let crosshairPulseTimer = null;
function pulseCrosshair() {
  if (!fpsUi.cross) return;
  fpsUi.cross.classList.add("pulse");
  clearTimeout(crosshairPulseTimer);
  crosshairPulseTimer = setTimeout(() => fpsUi.cross.classList.remove("pulse"), 110);
}

let fpsBarKey = "";
function renderFpsSkillbar(preset, watching = false, training = false) {
  const key = `${preset}:${watching}:${watching && spectatorAutoFollow}:${training}`;
  if (key === fpsBarKey) return;
  fpsBarKey = key;
  const isSukuna = preset === "ryomen_sukuna";
  document.body.classList.toggle("fps-sukuna", isSukuna);
  const name = isSukuna ? "两面宿傩" : "五条悟";
  if (watching) {
    fpsUi.bar.innerHTML = `<span class="fps-who">${name} · AI 第一视角</span>` +
      `<span class="fps-slot">${spectatorAutoFollow ? "自动跟随施术" : "锁定观战角色"}</span>` +
      '<span class="fps-slot"><kbd>G</kbd>换人</span><span class="fps-slot"><kbd>O</kbd>退出</span>';
    return;
  }
  const slots = isSukuna
    ? [["1","解"],["2","捌"],["3","灶·开"],["4","黑闪"],["5","伏魔御厨子"],["6","世界斩"],["R","反转"],["G","换五条"]]
    : [["1","苍"],["2","赫"],["3","虚式茈"],["4","黑闪"],["5","无量空处"],["6","无限制茈"],["R","反转"],["G","换宿傩"]];
  fpsUi.bar.innerHTML = `<span class="fps-who">${name} · ${training ? "标准体自动索敌" : "玩家第一视角"}</span>` +
    slots.map(([k, lbl]) => `<span class="fps-slot"><kbd>${k}</kbd>${lbl}</span>`).join("") +
    (training
      ? '<span class="fps-slot">技能跟随锁定目标 · 准星不参与判向</span>'
      : `<span class="fps-slot"><kbd>LMB</kbd>平A</span><span class="fps-slot"><kbd>Space</kbd>瞬步</span><span class="fps-slot"><kbd>Shift</kbd>踏空/走壁</span>`);
}
renderFpsSkillbar("gojo_satoru");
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
const bloom = new UnrealBloomPass(
  new THREE.Vector2(window.innerWidth, window.innerHeight),
  0.15,
  0.16,
  0.94,
);
composer.addPass(bloom);
const cinemaPass = new ShaderPass(AnimeCinemaShader);
composer.addPass(cinemaPass);
composer.addPass(new OutputPass());

const animeSky = createAnimeSkyDome();
scene.add(animeSky.mesh);

const gradient = makeToonGradient();
const clock = new THREE.Clock();
const actors = new Map();
const buildings = new Map();
const projectiles = new Map();
const blackHoles = new Map();
const domains = new Map();
const slashEffects = new Map();
const ghosts = [];
const lightning = [];
const floatingLayer = document.createElement("div");
floatingLayer.id = "floating-layer";
document.body.append(floatingLayer);

let socket = null;
let state = null;
let reconnectTimer = null;
let messageTimer = null;
let toastTimer = null;
let currentScene = "shibuya_crossing";
let currentPhase = 1;
let lastMessage = "";
const impactPulses = new ImpactPulseTracker();
let lastStateTick = 0;
let lastImpactKind = "";
let hitstopUntil = 0;
let cameraShake = 0;
let manualCameraUntil = 0;
let cinematicImpactUntil = 0;
let cinematicDomainUntil = 0;
let smoothedFps = 60;
let dragDepth = 0;
let externalModel = null;
let externalVRM = null;
let externalModelSource = "";
let externalAnimations = [];
const DEFAULT_GOJO_MODEL_URL = "/assets/models/gojo_shinjuku.vrm";
let firstStateReceived = false;
let cameraMode = "cinematic";
let playerActorId = "";
let lastPlayerFpsActorId = "";
let spectatorActorId = "";
let lastWatchActorId = "";
let spectatorAutoFollow = true;
const watchedHands = new FpsWatchGestures();
const fpsWatchAim = new THREE.Vector3();
const fpsWatchDirection = new THREE.Vector3();
const pressedKeys = new Set();
let lastPlayerCommand = 0;
let lastPlayerTraverse = 0;
let lastPlayerSkill = "";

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
    new THREE.MeshBasicMaterial({ color: new THREE.Color(COLORS.gold).multiplyScalar(2.5) }),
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
    limbs: { leftArm, rightArm, leftElbow, rightElbow, leftLeg, rightLeg, leftKnee, rightKnee },
    hands: [],
    baseHeight: 5.6,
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
  if (vrm) VRMUtils.rotateVRM0(vrm);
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
      "leftHand",
      "rightHand",
      "leftUpperLeg",
      "rightUpperLeg",
      "leftLowerLeg",
      "rightLowerLeg",
      "leftFoot",
      "rightFoot",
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
  if (preset === "gojo_satoru" && externalModel) {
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
      baseHeight: 5.5,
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

  if (pose !== "combo_launch") {
    setBone("spine", breathing * 0.25, 0, 0);
    setBone("chest", -0.035 + breathing, 0, 0);
    setBone("leftUpperArm", 0.04, 0, -1.16);
    setBone("rightUpperArm", 0.04, 0, 1.16);
    setBone("leftLowerArm", -0.12, 0, -0.10);
    setBone("rightLowerArm", -0.12, 0, 0.10);
  }

  if (pose === "wall_run" || pose === "air_step") {
    const stride = Math.sin(model.time * (pose === "wall_run" ? 18.0 : 13.0));
    const wall = pose === "wall_run";
    setBone("spine", wall ? -0.34 : -0.18, 0, wall ? 0.18 : 0);
    setBone("leftUpperLeg", stride * (wall ? 1.02 : 0.58));
    setBone("rightUpperLeg", -stride * (wall ? 1.02 : 0.58));
    setBone("leftLowerLeg", Math.max(0, -stride) * 0.92);
    setBone("rightLowerLeg", Math.max(0, stride) * 0.92);
    setBone("leftUpperArm", -stride * 0.54, 0, -0.92);
    setBone("rightUpperArm", stride * 0.54, 0, 0.92);
  } else if (pose === "run") {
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
  } else if (pose === "combo_launch") {
    const t = model.poseTime || 0;
    const chamber = THREE.MathUtils.smoothstep(t, 0, 0.08);
    const strike = THREE.MathUtils.smoothstep(t, 0.06, 0.18);
    const release = 1 - THREE.MathUtils.smoothstep(t, 0.18, 0.48);
    const extension = strike * release;
    const cocked = chamber * (1 - strike);
    setBone("hips", 0, -0.12 * chamber + 0.22 * extension, 0.04 * extension);
    setBone("spine", 0.08 * chamber - 0.18 * extension, 0.16 * extension, -0.08 * extension);
    setBone("chest", 0.10 * chamber - 0.26 * extension, -0.44 * chamber + 0.62 * extension, 0);
    setBone(
      "rightUpperArm",
      0.22 * cocked + 1.94 * extension,
      0,
      1.16 - 1.95 * extension,
    );
    setBone("rightLowerArm", -0.74 * cocked, 0, 0.14 * (1 - extension));
    setBone("rightHand", 0, 0, 0);
    setBone("leftUpperArm", -0.28 * chamber, 0, -1.08 + 0.18 * chamber);
    setBone("leftLowerArm", -0.18, 0, -0.20);
    setBone("rightUpperLeg", -0.30 * chamber, 0, 0);
    setBone("rightLowerLeg", 0.44 * chamber, 0, 0);
    setBone("leftUpperLeg", 0.16 * extension, 0, 0);
    setBone("leftLowerLeg", 0.20 * extension, 0, 0);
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

function updateActor(model, actorState, rawDt) {
  const dt = performance.now() < hitstopUntil ? 0 : Math.min(rawDt, 0.05);
  model.time += dt;
  const actorScale = THREE.MathUtils.clamp(Number(actorState.scale) || 1, 0.35, 3);
  model.root.scale.lerp(new THREE.Vector3(actorScale, actorScale, actorScale), 1 - Math.exp(-9 * dt));
  const target = new THREE.Vector3(...actorState.pos);
  model.root.position.lerp(target, 1 - Math.exp(-14 * dt));
  model.root.rotation.y = dampAngle(model.root.rotation.y, actorState.yaw, 16, dt);

  const pose = actorState.pose || "idle";
  model.poseTime = model.pose === pose ? (model.poseTime || 0) + dt : 0;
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
  } else if (pose === "hit") {
    model.torso.rotation.x = 0.32;
    model.torso.rotation.z = Math.sin(model.time * 38) * 0.07;
    model.limbs.leftArm.rotation.z -= 0.35;
    model.limbs.rightArm.rotation.z += 0.35;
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
    model.wheel.rotation.z += dt * (1.4 + (actorState.tags.some((tag) => tag.startsWith("WHEEL")) ? 1.3 : 0));
  }
  model.visual.rotation.x *= Math.exp(-8 * dt);
  model.hips.rotation.y *= Math.exp(-7 * dt);
  model.torso.rotation.y *= Math.exp(-6 * dt);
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
  scene.add(new THREE.HemisphereLight(0x8ebdff, 0x07040b, 1.05));
  const moon = new THREE.DirectionalLight(0xbadaff, 3.15);
  moon.position.set(-32, 54, 22);
  scene.add(moon);
  const cyan = new THREE.PointLight(COLORS.cyan, 75, 62, 1.7);
  cyan.position.set(-18, 8, -6);
  scene.add(cyan);
  const red = new THREE.PointLight(COLORS.red, 92, 72, 1.8);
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
      roughness: 1,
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

function initShibuyaTowerGlb() {
  if (shibuyaTowerGlbRequested) return;
  shibuyaTowerGlbRequested = true;
  try {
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
  if (vectorMode) return;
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
  groundLandscape = { backing: ground, decor };
  scene.add(ground, horizonApron, decor);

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
  scene.add(shrine);
}

function syncRigidBlocks(blocks) {
  if (vectorMode) {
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
const projectileUp = new THREE.Vector3(0, 1, 0);
const projectileDirection = new THREE.Vector3();
const projectileDelta = new THREE.Vector3();
const projectileMid = new THREE.Vector3();
const impactMarks = [];
const surfaceCutFx = new SurfaceCutFx(scene, vectorRenderer.envLayer);
const seenProjectileEvents = new Set();

function disposeSceneObject(object) {
  if (!object) return;
  scene.remove(object);
  object.traverse((child) => {
    child.geometry?.dispose();
    child.material?.dispose();
  });
}

function addImpactMark(position, color) {
  const marker = new THREE.Group();
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(1.15, 1.65, 40),
    new THREE.MeshBasicMaterial({
      color, transparent: true, opacity: 0.95, side: THREE.DoubleSide,
      depthWrite: false, blending: THREE.AdditiveBlending,
    }),
  );
  ring.rotation.x = -Math.PI * 0.5;
  const flare = new THREE.Mesh(
    new THREE.CylinderGeometry(0.08, 1.35, 15, 12, 1, true),
    new THREE.MeshBasicMaterial({
      color, transparent: true, opacity: 0.42, side: THREE.DoubleSide,
      depthWrite: false, blending: THREE.AdditiveBlending,
    }),
  );
  flare.position.y = 7.5;
  marker.position.set(...position);
  marker.add(ring, flare);
  marker.userData.born = performance.now();
  scene.add(marker);
  impactMarks.push(marker);
}

function removeProjectile(projectile, showImpact = true) {
  if (showImpact && !projectile.impactHandled && !projectile.blade) {
    addImpactMark(projectile.effectPoint.toArray(), projectile.color);
  }
  for (const object of [projectile.group, projectile.guide, projectile.trailGlow, projectile.trailCore, projectile.targetMarker]) {
    disposeSceneObject(object);
  }
}

function syncProjectileEvents(items) {
  for (const event of items || []) {
    const key = `${event.seq}:${event.projectile}`;
    if (seenProjectileEvents.has(key)) continue;
    seenProjectileEvents.add(key);
    const active = projectiles.get(event.projectile);
    if (active && Array.isArray(event.contact)) {
      active.effectPoint.set(...(event.destruction_center ?? event.contact));
      active.impactHandled = event.kind !== "miss";
    }
    if (event.kind !== "miss" && event.kind !== "surface_cut" && event.skill !== "dismantle") {
      addImpactMark(event.destruction_center ?? event.contact, event.color);
    }
  }
}

function syncProjectiles(items) {
  const wanted = new Set(items.map((item) => item.id));
  for (const [id, object] of projectiles) {
    if (!wanted.has(id)) {
      removeProjectile(object);
      projectiles.delete(id);
    }
  }
  const now = performance.now();
  for (const item of items) {
    let object = projectiles.get(item.id);
    if (!object) {
      object = makeProjectile(item);
      projectiles.set(item.id, object);
      scene.add(
        object.group, object.guide, object.trailGlow, object.trailCore, object.targetMarker,
      );
    }
    object.serverPosition.set(...item.pos);
    object.origin.set(...(item.origin ?? item.pos));
    object.target.set(...(item.target ?? item.pos));
    if (Array.isArray(item.first_contact)) object.effectPoint.set(...item.first_contact);
    object.velocity.set(...item.velocity);
    object.lastSyncAt = now;
    object.group.position.lerp(object.serverPosition, object.synced ? 0.72 : 1);
    object.synced = true;
    if (object.velocity.lengthSq() > 0.01) {
      projectileDirection.copy(object.velocity).normalize();
      object.group.quaternion.setFromUnitVectors(projectileAxis, projectileDirection);
    }
    updateProjectileGeometry(object);
  }
}

function setProjectileBeam(beam, start, end, radius) {
  projectileDelta.subVectors(end, start);
  const length = projectileDelta.length();
  beam.visible = length > 0.03;
  if (!beam.visible) return;
  beam.position.addVectors(start, end).multiplyScalar(0.5);
  beam.scale.set(radius, length, radius);
  beam.quaternion.setFromUnitVectors(projectileUp, projectileDelta.normalize());
}

function updateProjectileGeometry(object) {
  if (object.blade || object.surfaceProfile === "crater") {
    object.guide.visible = object.trailCore.visible = object.trailGlow.visible = object.targetMarker.visible = false;
    return;
  }
  const current = object.group.position;
  setProjectileBeam(object.trailCore, object.origin, current, Math.max(0.20, object.radius * 0.13));
  setProjectileBeam(object.trailGlow, object.origin, current, Math.max(0.65, object.radius * 0.46));
  setProjectileBeam(object.guide, object.origin, object.effectPoint, Math.max(0.055, object.radius * 0.025));
  object.targetMarker.position.copy(object.effectPoint);
  object.targetMarker.lookAt(camera.position);
  const pulse = 1 + Math.sin(performance.now() * 0.012) * 0.10;
  object.targetMarker.scale.setScalar(pulse);
}

function updateProjectileMotion(dt) {
  const now = performance.now();
  surfaceCutFx.update(now);
  for (const object of projectiles.values()) {
    if (now - object.lastSyncAt < 140) object.group.position.addScaledVector(object.velocity, dt);
    updateProjectileGeometry(object);
  }
  for (let i = impactMarks.length - 1; i >= 0; i -= 1) {
    const mark = impactMarks[i];
    const age = (now - mark.userData.born) / 1000;
    if (age > 0.85) {
      impactMarks.splice(i, 1);
      disposeSceneObject(mark);
      continue;
    }
    const fade = 1 - age / 0.85;
    mark.scale.setScalar(1 + age * 2.8);
    mark.traverse((child) => {
      if (child.material) child.material.opacity = Math.max(0, (child === mark.children[0] ? 0.95 : 0.42) * fade);
    });
  }
}

function projectileBeam(color, opacity) {
  const beam = new THREE.Mesh(
    new THREE.CylinderGeometry(1, 1, 1, 8, 1, true),
    new THREE.MeshBasicMaterial({
      color, transparent: true, opacity, depthWrite: false,
      blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    }),
  );
  beam.frustumCulled = false;
  return beam;
}

function makeProjectile(item) {
  const group = new THREE.Group();
  const blade = isTravelingSlash(item);
  const pale = new THREE.Color(item.color).lerp(new THREE.Color("#fff0fc"), 0.44);
  const core = new THREE.Mesh(
    new THREE.IcosahedronGeometry(item.radius * 0.72, 1),
    new THREE.MeshBasicMaterial({ color: pale, toneMapped: false }),
  );
  core.scale.set(0.68, 0.68, 1.62);
  group.add(core);
  const contour = new THREE.Mesh(
    new THREE.TorusGeometry(item.radius * 0.47, item.radius * 0.065, 4, 18),
    new THREE.MeshBasicMaterial({ color: item.color }),
  );
  contour.position.z = -item.radius * 0.28;
  group.add(contour);
  if (blade) {
    for (const node of [core, contour]) {
      group.remove(node); node.geometry.dispose(); node.material.dispose();
    }
    const cut = makeDismantleBlade(item.radius, item.color);
    cut.rotation.z = Math.PI * .10;
    group.add(cut);
  }
  const targetMarker = new THREE.Mesh(
    new THREE.RingGeometry(1.25, 1.68, 32),
    new THREE.MeshBasicMaterial({
      color: item.color, transparent: true, opacity: 0.92, side: THREE.DoubleSide,
      depthWrite: false, blending: THREE.AdditiveBlending,
    }),
  );
  targetMarker.renderOrder = 3;
  return {
    group, blade, surfaceProfile: item.surface_profile,
    guide: projectileBeam(item.color, 0.12),
    trailGlow: projectileBeam(item.color, 0.20),
    trailCore: projectileBeam(new THREE.Color(item.color).lerp(new THREE.Color("#ffffff"), 0.58), 0.92),
    targetMarker,
    origin: new THREE.Vector3(...(item.origin ?? item.pos)),
    target: new THREE.Vector3(...(item.target ?? item.pos)),
    effectPoint: new THREE.Vector3(...(item.target ?? item.pos)),
    serverPosition: new THREE.Vector3(...item.pos),
    velocity: new THREE.Vector3(...item.velocity),
    radius: Number(item.radius) || 1.5,
    color: item.color,
    lastSyncAt: performance.now(),
    synced: false,
    impactHandled: false,
  };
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

  // Refined Sukuna Dismantle (long-range parallel triple arcs) vs Cleave (close-range spiderweb cross-grid)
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

function syncDomains(items, events, actors) {
  const authoritative = Array.isArray(events);
  const wasClashing = domainClashVfx.wasClashing;
  const clashPoint = authoritative ? events.findLast((event) => event.kind === "clash_start")?.point : null;
  const freshDomain = domainClashVfx.sync(items, { authoritative, clashPoint });
  if (authoritative) {
    fxDirector.syncDomainEvents(events, items, actors);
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
      scene.remove(item.mesh);
      lightning.splice(index, 1);
    }
  }
}

function updateFloatingTexts(items) {
  const active = new Set(items.map((item) => `${item.text}|${Math.round(item.pos[0])}|${Math.round(item.pos[2])}`));
  for (const child of [...floatingLayer.children]) {
    const key = child.dataset.key;
    if (!active.has(key) || Number(child.dataset.until) < performance.now()) {
      child.remove();
    }
  }
  const existing = new Set([...floatingLayer.children].map((node) => node.dataset.key));
  for (const item of items) {
    const key = `${item.text}|${Math.round(item.pos[0])}|${Math.round(item.pos[2])}`;
    if (!existing.has(key)) {
      const node = document.createElement("div");
      node.className = "floating-text";
      node.textContent = item.text;
      node.style.color = item.color;
      node.dataset.key = key;
      node.dataset.until = String(performance.now() + item.remaining * 1000);
      node.dataset.world = item.pos.join(",");
      node.dataset.lift = /矢量对冲|VECTOR (CANCEL|FUSION|DEFLECT)/i.test(item.text) ? "3.1" : "0.8";
      floatingLayer.append(node);
    }
  }
  for (const node of floatingLayer.children) {
    const [x, y, z] = node.dataset.world.split(",").map(Number);
    const projected = new THREE.Vector3(x, y + Number(node.dataset.lift), z).project(camera);
    const visible = projected.z < 1 && Math.abs(projected.x) < 1.25 && Math.abs(projected.y) < 1.25;
    node.style.opacity = visible ? "1" : "0";
    node.style.transform = `translate(-50%, -50%) translate(${(projected.x * 0.5 + 0.5) * innerWidth}px, ${(-projected.y * 0.5 + 0.5) * innerHeight}px)`;
  }
}

const cameraModes = [
  ["cinematic", "电影运镜"],
  ["fixed", "固定视角"],
  ["orbit", "自由环绕"],
  ["spectate", "AI 第一视角"],
  ["player", "玩家控制"],
];

function setFixedSideCamera() {
  const actors = state?.actors ?? [];
  const player = actors.find((actor) => actor.id === playerActorId)
    ?? actors.find((actor) => actor.preset === "gojo_satoru")
    ?? actors[0];
  const opponent = actors.find((actor) => actor.id === player?.target)
    ?? actors.find((actor) => actor.preset === "ryomen_sukuna")
    ?? actors.find((actor) => actor.id !== player?.id);
  if (!player) return;
  const target = opponent ?? player;
  const dx = target.pos[0] - player.pos[0];
  const dz = target.pos[2] - player.pos[2];
  const length = Math.hypot(dx, dz);
  const axis = length > 0.05 ? [dx / length, dz / length] : [0, 1];
  const side = [-axis[1], axis[0]];
  const midpoint = [
    (player.pos[0] + target.pos[0]) * 0.5,
    Math.max(player.pos[1], target.pos[1]),
    (player.pos[2] + target.pos[2]) * 0.5,
  ];
  // Keep the whole first-punch lane in frame rather than inheriting the
  // first-person eye position when the user switches camera modes.
  const focus = [
    midpoint[0] + axis[0] * 34.0,
    midpoint[1] + 7.0,
    midpoint[2] + axis[1] * 34.0,
  ];
  const distance = Math.max(72.0, length * 1.8);
  // The Shinjuku skyline reaches 100m. A fixed replay camera stays above it,
  // so the outcome cannot be hidden by whichever facade happens to sit between
  // the two fighters and the requested side angle.
  const eyeHeight = Math.max(118.0, focus[1] + 96.0);
  const candidates = [1, -1].map((sign) => new THREE.Vector3(
    focus[0] + side[0] * distance * sign,
    eyeHeight,
    focus[2] + side[1] * distance * sign,
  ));
  const insideBuilding = (point) => (state.buildings ?? []).some((building) => {
    const [bx, , bz] = building.pos ?? [];
    const [sw, sh, sd] = building.size ?? [];
    return Number.isFinite(bx) && point.y < sh + 3.0
      && Math.abs(point.x - bx) < sw * 0.5 + 3.0
      && Math.abs(point.z - bz) < sd * 0.5 + 3.0;
  });
  const eye = candidates.find((point) => !insideBuilding(point))
    ?? new THREE.Vector3(focus[0], Math.max(110.0, eyeHeight), focus[2] + 1.0);
  camera.position.copy(eye);
  controls.target.set(...focus);
  camera.lookAt(controls.target);
  controls.update();
}

function setPlayerFpsActor(actor) {
  playerActorId = actor.id;
  fpsHands.clearGesture();
  fpsHands.setPreset(actor.preset);
  renderFpsSkillbar(actor.preset, false, currentScene === "skill_test_range");
  // Bridge yaw points down model +Z, while the manual camera looks along -Z.
  const testLock = currentScene === "skill_test_range" ? state?.target_lock : null;
  if (testLock?.aim?.length === 3) {
    const dx = testLock.aim[0] - actor.pos[0];
    const dz = testLock.aim[2] - actor.pos[2];
    const dy = testLock.aim[1] - (actor.pos[1] + 0.85);
    fpsYaw = Math.atan2(-dx, -dz);
    fpsPitch = Math.atan2(dy, Math.max(0.001, Math.hypot(dx, dz)));
  } else {
    fpsYaw = (actor.yaw ?? 0) + Math.PI;
    fpsPitch = -0.04;
  }
  send({ type: "player_control", actor_id: actor.id, active: true });
}

function setCameraMode(mode) {
  const next = cameraModes.find(([key]) => key === mode);
  if (!next || mode === cameraMode) return;
  if (cameraMode === "player" && playerActorId) {
    send({ type: "player_control", actor_id: playerActorId, active: false });
  }
  if (cameraMode === "player" || cameraMode === "spectate" || mode === "player" || mode === "spectate") {
    pressedKeys.clear();
  }
  fpsHands.clearGesture();
  cameraMode = next[0];
  ui.cameraModeLabel.textContent = next[1];
  const isPlayer = cameraMode === "player";
  const isSpectator = cameraMode === "spectate";
  const isFps = isPlayer || isSpectator;
  controls.enabled = !isFps;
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
    lastPlayerFpsActorId = "";
    const controlled = preferredDuelist(state?.actors ?? [], playerActorId);
    if (controlled) setPlayerFpsActor(controlled);
    showToast(currentScene === "skill_test_range"
      ? "标准体靶场：视角与技能自动锁定 · WASD 移动 · 1–6 施法 · 场内无对战"
      : "玩家第一视角：点击锁定鼠标 · WASD 移动 · 空格瞬步 · Shift 踏空/走壁 · 1–6 结印 · G 换人 · P 退出");
  } else if (isSpectator) {
    spectatorAutoFollow = true;
    spectatorActorId = "";
    lastWatchActorId = "";
    showToast("AI 第一视角：自动跟随施术角色，不影响战斗。G 锁定并切换角色，O 退出。");
  }
  if (ui.fixedCam) ui.fixedCam.classList.toggle("active", cameraMode === "fixed");
  ui.camera.classList.toggle("active", cameraMode !== "cinematic");
  if (cameraMode === "fixed") setFixedSideCamera();
}

function cycleCameraMode() {
  const index = cameraModes.findIndex(([key]) => key === cameraMode);
  setCameraMode(cameraModes[(index + 1) % cameraModes.length][0]);
}

function traverseFps() {
  if (cameraMode !== "player" || !playerActorId) return;
  const forward = (pressedKeys.has("w") ? 1 : 0) - (pressedKeys.has("s") ? 1 : 0);
  const strafe = (pressedKeys.has("d") ? 1 : 0) - (pressedKeys.has("a") ? 1 : 0);
  lastPlayerTraverse = performance.now();
  send({
    type: "player_traverse",
    actor_id: playerActorId,
    forward,
    strafe,
    yaw: fpsYaw,
  });
}

function sendPlayerMovement() {
  if (cameraMode !== "player") return;
  if (!playerActorId || !(["w", "a", "s", "d"].some((k) => pressedKeys.has(k)))) return;
  const now = performance.now();
  // Holding Shift repeats only the public player traversal input. Wall
  // contact, ceiling clearance and cooldown are revalidated on the server.
  if (pressedKeys.has("shift") && now - lastPlayerTraverse >= 1100) traverseFps();
  if (now - lastPlayerCommand < 15) return;
  lastPlayerCommand = now;
  let forward = (pressedKeys.has("w") ? 1 : 0) - (pressedKeys.has("s") ? 1 : 0);
  let strafe = (pressedKeys.has("d") ? 1 : 0) - (pressedKeys.has("a") ? 1 : 0);
  const magnitude = Math.hypot(forward, strafe) || 1;
  forward /= magnitude;
  strafe /= magnitude;
  const nowMs = performance.now();
  const dash = pressedKeys.has(" ") && nowMs > fpsDashCooldownUntil;
  if (dash) fpsDashCooldownUntil = nowMs + 520;
  send({
    type: "player_control",
    actor_id: playerActorId,
    forward,
    strafe,
    yaw: fpsYaw,
    pitch: fpsPitch,
    dash,
    active: true,
  });
}

function updateCamera(dt) {
  if (!state?.actors?.length) {
    fpsHands.setVisible(false);
    controls.update();
    return;
  }
  if (cameraMode === "spectate") {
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
    const eyeY = Math.max(2.6, actor.pos[1] + 0.85);
    fpsWatchAim.set(actor.pos[0], eyeY, actor.pos[2]);
    // Cut directly on a different actor; never drag the camera across the map.
    if (switched || camera.position.distanceToSquared(fpsWatchAim) > 36) camera.position.copy(fpsWatchAim);
    else camera.position.lerp(fpsWatchAim, 1 - Math.exp(-26 * dt));
    const opponent = state.actors.find((target) => target.id === actor.target);
    if (opponent && Math.hypot(opponent.pos[0] - actor.pos[0], opponent.pos[2] - actor.pos[2]) > 0.05) {
      fpsWatchAim.set(opponent.pos[0], Math.max(2.2, opponent.pos[1] + 0.35), opponent.pos[2]);
    } else {
      const yaw = actor.yaw ?? 0;
      fpsWatchAim.copy(camera.position).add(fpsWatchDirection.set(Math.sin(yaw), -0.04, Math.cos(yaw)));
    }
    camera.lookAt(fpsWatchAim);
  } else if (cameraMode === "player") {
    const actor = preferredDuelist(state.actors, playerActorId);
    if (!actor) {
      fpsHands.setVisible(false);
      return;
    }
    if (playerActorId !== actor.id) setPlayerFpsActor(actor);
    fpsHands.setVisible(true);
    const isMoving = ["w", "a", "s", "d"].some((k) => pressedKeys.has(k));
    fpsHands.update(dt, isMoving);
    const lookDir = new THREE.Vector3(
      -Math.sin(fpsYaw) * Math.cos(fpsPitch),
      Math.sin(fpsPitch),
      -Math.cos(fpsYaw) * Math.cos(fpsPitch),
    ).normalize();
    // Eye-level first-person view with subtle stride bob.
    const eyeY = Math.max(2.6, actor.pos[1] + 0.85);
    const bobY = isMoving ? Math.sin(performance.now() * 0.013) * 0.08 : 0.0;
    const eyePos = new THREE.Vector3(actor.pos[0], eyeY + bobY, actor.pos[2]);
    if (lastPlayerFpsActorId !== actor.id || camera.position.distanceToSquared(eyePos) > 36) {
      camera.position.copy(eyePos);
    } else {
      camera.position.lerp(eyePos, 1 - Math.exp(-26 * dt));
    }
    lastPlayerFpsActorId = actor.id;
    const aimPoint = camera.position.clone().addScaledVector(lookDir, 24.0);
    camera.lookAt(aimPoint);
  } else {
    fpsHands.setVisible(false);
    const now = performance.now();
    const domainWide = cameraMode === "cinematic" && now < cinematicDomainUntil;
    const impactClose = cameraMode === "cinematic" && now < cinematicImpactUntil;
    if (cameraShake > 0.05) {
      cinematicRig.addTrauma(Math.min(0.45, cameraShake * 0.32));
      cameraShake = 0;
    }
    // Full WASD + QE + Shift Free-Camera Flight Control whenever not in Player Control mode!
    const moveFwd = (pressedKeys.has("w") || pressedKeys.has("arrowup") ? 1 : 0)
      - (pressedKeys.has("s") || pressedKeys.has("arrowdown") ? 1 : 0);
    const moveRight = (pressedKeys.has("d") || pressedKeys.has("arrowright") ? 1 : 0)
      - (pressedKeys.has("a") || pressedKeys.has("arrowleft") ? 1 : 0);
    const moveUp = (pressedKeys.has("e") ? 1 : 0) - (pressedKeys.has("q") ? 1 : 0);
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
      if (Array.isArray(state?.buildings)) {
        const margin = 2.8;
        for (const b of state.buildings) {
          const bp = b.pos, bs = b.size;
          if (!bp || !bs) continue;
          const hw = bs[0] * 0.5 + margin, hd = bs[2] * 0.5 + margin, bh = bs[1] + 2.0;
          if (camera.position.y < bh && Math.abs(camera.position.x - bp[0]) < hw && Math.abs(camera.position.z - bp[2]) < hd) {
            const ox = hw - Math.abs(camera.position.x - bp[0]);
            const oz = hd - Math.abs(camera.position.z - bp[2]);
            if (ox < oz) {
              camera.position.x = bp[0] + hw * (camera.position.x >= bp[0] ? 1 : -1);
            } else {
              camera.position.z = bp[2] + hd * (camera.position.z >= bp[2] ? 1 : -1);
            }
          }
        }
      }
      controls.update();
      return;
    }
    const activeChant = state?.director?.chant;
    if (cameraMode === "cinematic" && activeChant && !activeChant.released && !state?.world_slash_windup) {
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
    const handled = cinematicRig.update(dt, state, {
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

function updateHud(nextState) {
  const gojo = nextState.actors.find((actor) => actor.preset === "gojo_satoru");
  const sukuna = nextState.actors.find((actor) => actor.preset === "ryomen_sukuna");
  updateFighterUi(gojo, ui.gojoHealth, ui.gojoDelay, ui.gojoHp, ui.gojoTags);
  updateFighterUi(sukuna, ui.sukunaHealth, ui.sukunaDelay, ui.sukunaHp, ui.sukunaTags, true);
  currentPhase = nextState.battle_phase;
  ui.phaseValue.textContent = String(currentPhase);
  ui.phaseLabel.textContent = nextState.battle_phase_label.replace(/^PHASE \d+:?\s*/i, "");
  ui.phaseRail.forEach((item, index) => item.classList.toggle("active", index < currentPhase));
  const domains = nextState.domains;
  const explicitClash = domains.some(({ clashing }) => typeof clashing === "boolean");
  if (domains.length >= 2 && (!explicitClash || domains.some(({ clashing }) => clashing))) {
    const first = nextState.domains.find((domain) => domain.side === "A") ?? nextState.domains[0];
    const second = nextState.domains.find((domain) => domain.side === "B") ?? nextState.domains[1];
    ui.domainMeter.hidden = false;
    ui.domainMeter.style.setProperty("--clash", `${first.clash_percent}%`);
    ui.domainA.textContent = first.id === "unlimited_void" ? "VOID" : "SHRINE";
    ui.domainB.textContent = second.id === "malevolent_shrine" ? "SHRINE" : "VOID";
  } else {
    ui.domainMeter.hidden = true;
  }
  ui.domainDemo.hidden = !Array.isArray(nextState.domain_events);
  updateDomainStrength(domains);
  ui.slowmo.classList.toggle("active", nextState.time_scale < 0.99);
  ui.time.textContent = `${Number(nextState.time_scale).toFixed(2)}×`;
  document.body.classList.toggle("slowmo", nextState.time_scale < 0.99);
  if (nextState.message !== lastMessage) {
    lastMessage = nextState.message;
    if (!Array.isArray(nextState.world_slash_events) && /WORLD CUTTING|空间斩|世界斩/i.test(lastMessage)) {
      triggerImpact("world");
    } else if (/DOMAIN CLASH|BREAK|击碎|破防/i.test(lastMessage)) {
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
    ui.winner.querySelector("strong").textContent = nextState.winner;
    ui.winner.classList.add("show");
  } else {
    ui.winner.classList.remove("show");
  }
  const pulse = impactPulses.consume(nextState.impact_flash);
  if (pulse) triggerImpact(pulse);
}

const DOMAIN_FORM_LABELS = { standard: "标准", compact: "紧凑", inverted: "反转" };

function updateDomainStrength(domains) {
  let hasStrength = false;
  for (const [id, { name, label, barrier, maintain }] of Object.entries(ui.domainBars)) {
    const domain = domains.find((item) => item.id === id);
    const form = DOMAIN_FORM_LABELS[domain?.form];
    label.textContent = form ? `${name}·${form}` : name;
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
  if (!actor) {
    bar.style.transform = "scaleX(0)";
    delay.style.transform = "scaleX(0)";
    text.textContent = "DEFEATED";
    return;
  }
  const ratio = Math.max(0, Math.min(1, actor.hp / Math.max(1, actor.max_hp)));
  bar.style.transform = `scaleX(${ratio})`;
  delay.style.transform = `scaleX(${ratio})`;
  text.textContent = `${Math.ceil(actor.hp)} / ${Math.ceil(actor.max_hp)}`;
  tags.textContent = actor.tags.join(" · ") || (reverse ? "CURSED KING" : "INFINITY");
}

function syncRenderModeVisibility() {
  const vectorCityActive = vectorMode && vectorRenderer.hasReceivedFrame;
  if (groundLandscape) {
    // VEC1 already contains real roads and crosswalks. The simple-mode roads
    // and shallow base otherwise cover the bottom of an authentic crater.
    groundLandscape.decor.visible = !vectorCityActive;
    groundLandscape.backing.position.y = vectorCityActive ? -4.8 : -0.58;
  }
  const useVrmForActors = Boolean(externalModel);
  // Real 24,711-voxel destructible city ALWAYS active in vectorMode;
  // 18-joint articulated AnimeCombatRig drives martial-arts 平A, dashes & skill casting poses!
  vectorRenderer.setMode({
    envEnabled: vectorCityActive,
    actorsEnabled: false,
  });
  for (const shell of glbArenaShells.values()) {
    shell.visible = !vectorMode && shell.userData.intact;
  }
  for (const [id, root] of buildings) {
    root.visible = !vectorMode && !glbArenaShells.get(id)?.visible;
  }
  if (projectiles.rigidBlocks) {
    for (const mesh of projectiles.rigidBlocks.values()) {
      mesh.visible = !vectorMode;
    }
  }
  for (const [preset, rig] of combatRigs) {
    rig.root.visible = !useVrmForActors;
  }
  for (const [preset, model] of actors) {
    model.root.visible = useVrmForActors;
  }
}

function toggleVectorMode() {
  vectorMode = !vectorMode;
  if (ui.vector) ui.vector.classList.toggle("active", vectorMode);
  if (ui.vectorModeLabel) {
    ui.vectorModeLabel.textContent = vectorMode ? "向量引擎" : "简模对照";
  }
  if (state?.buildings) updateBuildings(state.buildings);
  syncRenderModeVisibility();
  showToast(vectorMode ? "向量战场：楼体直接使用引擎向量" : "简模对照：代理楼体不显示真实破口");
}

function connectWebSocket() {
  clearTimeout(reconnectTimer);
  if (socket && socket.readyState < 2) socket.close();
  ui.socketDot.classList.remove("online");
  ui.socketStatus.textContent = "连接领域规则引擎";
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const requestedScene = new URLSearchParams(location.search).get("scene");
  const sceneQuery = requestedScene ? `&scene=${encodeURIComponent(requestedScene)}` : "";
  socket = new WebSocket(`${protocol}://${location.host}/ws?vector=1${sceneQuery}`);
  socket.binaryType = "arraybuffer";
  socket.addEventListener("open", () => {
    ui.socketDot.classList.add("online");
    ui.socketStatus.textContent = "规则引擎在线";
  });
  socket.addEventListener("message", (event) => {
    if (event.data instanceof ArrayBuffer) {
      if (vectorRenderer.applyBinaryFrame(event.data)) {
        syncRenderModeVisibility();
      }
      return;
    }
    let payload;
    try {
      payload = JSON.parse(event.data);
    } catch {
      return;
    }
    if (payload.type === "ack") {
      showToast(payload.message || payload.summary || "术式注入成功");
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
      showToast(`规则拒绝：${payload.message}`);
      return;
    }
    state = payload;
    watchedHands.sync(payload);
    if (!playerActorId && cameraMode !== "player") {
      playerActorId = preferredDuelist(payload.actors, "")?.id ?? "";
    }
    applyState(payload);
  });
  socket.addEventListener("close", () => {
    ui.socketDot.classList.remove("online");
    ui.socketStatus.textContent = "重连领域规则引擎";
    reconnectTimer = setTimeout(connectWebSocket, 1600);
  });
  socket.addEventListener("error", () => socket.close());
}

function send(command) {
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    showToast("规则引擎尚未连接");
    return false;
  }
  socket.send(JSON.stringify(command));
  return true;
}


function setPromptDock(open) {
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

function applyState(payload) {
  const reset = payload.tick < lastStateTick;
  lastStateTick = payload.tick;
  const sceneChanged = payload.scene_id !== currentScene;
  if (reset || sceneChanged) {
    currentScene = payload.scene_id;
    renderFpsSkillbar(fpsHands.preset, false, currentScene === "skill_test_range");
    ui.scene.value = currentScene;
    clearBuildingProxies();
    for (const [preset, model] of actors) {
      scene.remove(model.root);
      actors.delete(preset);
    }
    domainClashVfx.clear();
    for (const object of projectiles.values()) removeProjectile(object);
    for (const mesh of projectiles.rigidBlocks?.values() ?? []) scene.remove(mesh);
    projectiles.rigidBlocks?.clear();
    projectiles.clear();
    seenProjectileEvents.clear();
    surfaceCutFx.clear();
    for (const object of blackHoles.values()) scene.remove(object.group);
    blackHoles.clear();
    fxDirector.clear();
    worldSlashFx.reset();
    domainClashVfx.clear();
    for (const effect of slashEffects.values()) scene.remove(effect.group);
    slashEffects.clear();
    floatingLayer.replaceChildren();
    impactPulses.reset();
    cinematicImpactUntil = 0;
    cinematicDomainUntil = 0;
    manualCameraUntil = 0;
    currentPhase = 0;
    vectorRenderer.clear();
  }
  updateBuildings(payload.buildings);
  syncActors(payload);
  if ((reset || sceneChanged) && currentScene === "skill_test_range" && cameraMode !== "player") {
    setCameraMode("player");
  }
  if (payload.vector_rules) vectorRuleHud.update(payload.vector_rules);
  syncRigidBlocks(payload.rigid_blocks);
  syncProjectileEvents(payload.projectile_events);
  surfaceCutFx.sync(vectorMode ? payload.surface_cuts : []);
  syncProjectiles(payload.projectiles.filter((shot) => !shot.world_slash_lock));
  worldSlashFx.sync(payload);
  syncBlackHoles(payload.black_holes);
  syncSlashArcs(payload.slash_arcs);
  fxDirector.sync(payload);
  animeAudio.consumeCues(payload.director?.audio_cues ?? []);
  syncDomains(payload.domains, payload.domain_events, payload.actors);
  syncRenderModeVisibility();
  const floatingTexts = Array.isArray(payload.world_slash_events)
    ? payload.floating_texts.filter(({ text }) => !/WORLD_CUTTING_SLASH/.test(text))
    : payload.floating_texts;
  updateFloatingTexts(floatingTexts);
  updateHud(payload);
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

function animate() {
  requestAnimationFrame(animate);
  const frameStart = performance.now();
  const dt = Math.min(0.05, clock.getDelta());
  updateCamera(dt); // Select the POV before deciding which world model to hide.
  if (state?.actors) {
    const alivePresets = new Set(state.actors.map((a) => a.preset));
    for (const [preset, rig] of combatRigs) {
      if (!alivePresets.has(preset)) {
        rig.dispose();
        combatRigs.delete(preset);
      }
    }
    const actionsMap = state.director?.actor_actions || {};
    for (const actorState of state.actors) {
      const model = actors.get(actorState.preset);
      if (model && model.root.visible) updateActor(model, actorState, dt);
      let rig = combatRigs.get(actorState.preset);
      if (!rig) {
        rig = new AnimeCombatRig(actorState.preset, scene);
        rig.root.visible = !Boolean(externalModel);
        combatRigs.set(actorState.preset, rig);
      }
      const fpsActorId = cameraMode === "player" ? playerActorId : cameraMode === "spectate" ? spectatorActorId : "";
      const hideOwnFpsBody = actorState.id === fpsActorId;
      rig.root.visible = !Boolean(externalModel) && !hideOwnFpsBody;
      rig.update(actorState, actionsMap[actorState.id], dt);
      const extActor = actors.get(actorState.preset);
      if (extActor?.root) {
        extActor.root.visible = Boolean(externalModel) && !hideOwnFpsBody;
      }
    }
  }
  sendPlayerMovement();
  updateGhosts(dt);
  updateLightning(dt);
  fxDirector.update(dt);
  worldSlashFx.update(dt);

  for (const [key, effect] of slashEffects) {
    effect.group.children.forEach((child) => {
      if (child.material?.transparent) child.material.opacity *= 0.92;
    });
    if (frameStart - effect.created > 450) {
      scene.remove(effect.group);
      slashEffects.delete(key);
    }
  }
  domainClashVfx.update(dt);
  for (const field of blackHoles.values()) {
    field.disk.rotation.z += 0.018;
    field.group.rotation.y += 0.003;
  }

  // Animate the Shibuya night sky and domain tint.
  if (animeSky?.material?.uniforms) {
    animeSky.material.uniforms.uTime.value += dt;
    const domActive = Boolean(state?.domain?.active);
    const domOwner = state?.domain?.owner_preset || "";
    const targetMix = domActive ? 0.55 : 0.0;
    animeSky.material.uniforms.uDomainMix.value += (targetMix - animeSky.material.uniforms.uDomainMix.value) * Math.min(1, dt * 4.0);
    if (domActive) {
      animeSky.material.uniforms.uDomainTint.value.setHex(domOwner === "gojo_satoru" ? 0x0b2a5c : 0x3b0812);
    }
  }
  composer.render();
  performanceProbe.renderedFrames += 1;
  performanceProbe.frameCount += 1;
  performanceProbe.lastFrameMs = performance.now() - frameStart;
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
  window.addEventListener("resize", () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight, false);
    composer.setSize(innerWidth, innerHeight);
  });
  ui.promptToggle.addEventListener("click", () => setPromptDock(ui.promptDock.hidden));
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !ui.promptDock.hidden) {
      setPromptDock(false);
      ui.promptToggle.focus();
      return;
    }
    if (event.target.closest("input, textarea, select")) return;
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
    const key = event.key.toLowerCase();
    if (event.target.closest("input, textarea, select")
      || (key === " " && event.target.closest("button, summary"))) return;
    // Watching is read-only, including keys that would otherwise take control
    // implicitly (skills 1–6), move, dash or punch.
    if (cameraMode === "spectate" && /^[wasdqejr1-6 ]$|^shift$|^arrow/.test(key)) {
      event.preventDefault();
      return;
    }
    if (["w", "a", "s", "d", "q", "e", "arrowup", "arrowdown", "arrowleft", "arrowright"].includes(key)) {
      pressedKeys.add(key);
      event.preventDefault();
    } else if (key === "j") {
      event.preventDefault();
      if (cameraMode === "player" && !event.repeat) {
        fpsHands.triggerGesture("punch");
        pulseCrosshair();
      }
      if (!event.repeat && playerActorId && currentScene !== "skill_test_range") {
        send({ type: "player_attack", actor_id: playerActorId, yaw: fpsYaw });
      }
    } else if (key === " " || key === "shift") {
      event.preventDefault();
      if (key === "shift") {
        pressedKeys.add("shift");
        if (cameraMode === "player" && !event.repeat) traverseFps();
      }
      if (event.repeat) return;
      const forward = (pressedKeys.has("w") ? 1 : 0) - (pressedKeys.has("s") ? 1 : 0);
      const strafe = (pressedKeys.has("d") ? 1 : 0) - (pressedKeys.has("a") ? 1 : 0);
      if (key === " " || cameraMode !== "player") {
        send({ type: "player_dash", actor_id: playerActorId, forward, strafe, ...(cameraMode === "player" ? { yaw: fpsYaw } : {}) });
      }
    } else if (key === "f") {
      event.preventDefault();
      setCameraMode(cameraMode === "fixed" ? "cinematic" : "fixed");
      showToast(cameraMode === "fixed" ? "已锁定固定视角 (F)" : "已切回电影运镜 (F)");
    } else if (key === "t") {
      event.preventDefault();
      send({ type: "toggle_slowmo" });
    } else if (key === "r") {
      event.preventDefault();
      if (event.repeat) return;
      if (cameraMode === "player" && playerActorId) {
        fpsHands.triggerGesture("sign_rct", 0.8);
        send({ type: "rct_ct_recovery", actor_id: playerActorId });
        showToast("反转术式 · 强行修复熔断术式 (R)");
      } else {
        send({ type: "reset" });
      }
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
      if (!event.repeat) setCameraMode(cameraMode === "player" ? "cinematic" : "player");
    } else if (key === "o") {
      event.preventDefault();
      if (!event.repeat) setCameraMode(cameraMode === "spectate" ? "cinematic" : "spectate");
    } else if (key === "g" && (cameraMode === "player" || cameraMode === "spectate")) {
      event.preventDefault();
      if (event.repeat) return;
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
    } else if (["1", "2", "3", "4", "5", "6"].includes(key)) {
      event.preventDefault();
      if (event.repeat) return;
      if (cameraMode !== "player") setCameraMode("player");
      lastPlayerSkill = key;
      const curActor = state?.actors?.find((a) => a.id === playerActorId);
      const isSukuna = curActor?.preset === "ryomen_sukuna";
      const gestureMap = isSukuna
        ? { "1": ["sign_dismantle", 0.55], "2": ["sign_cleave", 0.55], "3": ["sign_fuga", 2.1], "4": ["sign_black_flash", 0.65], "5": ["sign_shrine_seal", 2.2], "6": ["sign_world_slash", 2.3] }
        : { "1": ["sign_blue", 1.8], "2": ["sign_red", 1.8], "3": ["sign_purple", 2.6], "4": ["sign_black_flash", 0.65], "5": ["sign_void_seal", 2.2], "6": ["sign_unlimited_purple", 2.6] };
      const [gName, gDur] = gestureMap[key] || ["punch", 0.4];
      fpsHands.triggerGesture(gName, gDur);
    pulseCrosshair();
      send({
        type: "player_control",
        actor_id: playerActorId,
        skill_key: key,
        yaw: fpsYaw,
        pitch: fpsPitch,
        active: true,
      });
    }
  });
  window.addEventListener("keyup", (event) => {
    pressedKeys.delete(event.key.toLowerCase());
  });
  window.addEventListener("blur", () => pressedKeys.clear());
  fpsUi.btn.addEventListener("click", (event) => {
    if (event.detail > 0) fpsUi.btn.blur();
    setCameraMode(cameraMode === "player" ? "cinematic" : "player");
  });
  fpsUi.watchBtn.addEventListener("click", (event) => {
    if (event.detail > 0) fpsUi.watchBtn.blur();
    setCameraMode(cameraMode === "spectate" ? "cinematic" : "spectate");
  });
  window.addEventListener("mousemove", (e) => {
    if (cameraMode !== "player") return;
    const locked = document.pointerLockElement === renderer.domElement;
    if (!locked && (e.buttons & 2) === 0) return;
    fpsYaw -= e.movementX * 0.0024;
    fpsPitch = Math.max(-1.05, Math.min(1.05, fpsPitch - e.movementY * 0.0022));
  });
  renderer.domElement.addEventListener("mousedown", (e) => {
    if (cameraMode === "player" && currentScene !== "skill_test_range"
        && e.button === 0 && document.pointerLockElement === renderer.domElement) {
      fpsHands.triggerGesture("punch");
    pulseCrosshair();
      if (playerActorId) send({ type: "player_attack", actor_id: playerActorId, yaw: fpsYaw });
    }
  });
  ui.camera.addEventListener("click", cycleCameraMode);
  if (ui.vector) ui.vector.addEventListener("click", toggleVectorMode);
  if (ui.fixedCam) {
    ui.fixedCam.addEventListener("click", () => {
      setCameraMode(cameraMode === "fixed" ? "cinematic" : "fixed");
      showToast(cameraMode === "fixed" ? "已锁定固定视角 (F)" : "已切回电影运镜 (F)");
    });
  }
  let pointerDownPos = null;
  renderer.domElement.addEventListener("pointerdown", (e) => {
    if (e.button === 0) pointerDownPos = [e.clientX, e.clientY];
  });
  renderer.domElement.addEventListener("pointerup", (e) => {
    if (e.button !== 0 || !pointerDownPos) return;
    const dist = Math.hypot(e.clientX - pointerDownPos[0], e.clientY - pointerDownPos[1]);
    pointerDownPos = null;
    if (cameraMode === "player") {
      if (document.pointerLockElement !== renderer.domElement) {
        renderer.domElement.requestPointerLock?.();
      }
      if (currentScene === "skill_test_range") return;
      if (dist < 10 && playerActorId) {
        fpsHands.triggerGesture("punch");
    pulseCrosshair();
        send({ type: "player_attack", actor_id: playerActorId, yaw: fpsYaw });
      }
    } else if (cameraMode !== "spectate" && currentScene !== "skill_test_range"
               && dist < 6 && playerActorId) {
      send({ type: "player_attack", actor_id: playerActorId });
    }
  });
  ui.slowmo.addEventListener("click", () => send({ type: "toggle_slowmo" }));
  ui.reset.addEventListener("click", () => send({ type: "reset" }));
  ui.scene.addEventListener("change", () => {
    send({ type: "switch_scene", scene_id: ui.scene.value });
    ui.scene.blur();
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
    const file = event.dataTransfer?.files?.[0];
    if (file) await loadExternalModel(file);
  });
}

function activateExternalGltf(gltf, label) {
  externalModel = gltf.scene;
  externalVRM = gltf.userData.vrm ?? null;
  externalModelSource = label;
  externalAnimations = (gltf.animations || []).map((clip) => ({
    name: clip.name,
    duration: clip.duration,
    tracks: clip.tracks.length,
  }));
  const gojo = actors.get("gojo_satoru");
  if (gojo) {
    scene.remove(gojo.root);
    actors.delete("gojo_satoru");
  }
  if (state?.actors) {
    syncActors(state);
    syncRenderModeVisibility();
  }
}

async function loadExternalModelUrl(url, label) {
  try {
    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));
    const gltf = await loader.loadAsync(url);
    activateExternalGltf(gltf, label);
    showToast(
      `${label} 已载入 · ${externalVRM ? "VRM 骨骼运行时" : "GLB 模型"}已替换五条悟外观`,
    );
    return true;
  } catch (error) {
    console.error(error);
    showToast(`${label} 解析失败，五条悟暂时使用内置模型`);
    return false;
  }
}

async function loadExternalModel(file) {
  const extension = file.name.split(".").pop()?.toLowerCase();
  if (!["glb", "vrm"].includes(extension)) {
    showToast("仅支持拖入 .glb / .vrm 模型");
    return;
  }
  const url = URL.createObjectURL(file);
  try {
    await loadExternalModelUrl(url, file.name);
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function loadDefaultExternalModel() {
  await loadExternalModelUrl(DEFAULT_GOJO_MODEL_URL, "gojo_shinjuku.vrm");
}

function showFatal(error) {
  console.error(error);
  ui.fatal.hidden = false;
  ui.fatal.textContent = `无法启动 WebGL 战场\n${error?.message ?? error}`;
  ui.loading.classList.add("done");
}

window.__ANIME_ARENA__ = {
  get ready() {
    return firstStateReceived && !!state;
  },
  get state() {
    return state;
  },
  get diagnostics() {
    return {
      ready: firstStateReceived,
      scene: currentScene,
      phase: currentPhase,
      fps: smoothedFps,
      qualityDowngrades: 0,
      renderedFrames: performanceProbe.renderedFrames,
      lastFrameMs: performanceProbe.lastFrameMs,
      actors: [...actors.keys()],
      buildings: state?.buildings?.length ?? 0,
      visibleBuildingProxies: [...buildings.values(), ...glbArenaShells.values()].filter((obj) => obj.visible).length,
      projectiles: projectiles.size,
      blackHoles: blackHoles.size,
      domains: domainClashVfx.size,
      cameraMode,
      cameraPosition: camera.position.toArray(),
      cameraTarget: controls.target.toArray(),
      playerActorId,
      firstPerson: {
        watching: cameraMode === "spectate",
        actorId: cameraMode === "spectate" ? spectatorActorId : cameraMode === "player" ? playerActorId : "",
        preset: fpsHands.preset,
        handsVisible: fpsHands.root.visible,
        handGesture: fpsHands.renderedGesture,
        handProps: ["blueOrb", "redOrb", "purpleOrb", "fugaBow", "sealRing", "bfSpark"]
          .filter((prop) => fpsHands.root.visible && fpsHands[prop].visible),
      },
      lastImpactKind,
      effects: fxDirector.diagnostics,
      surfaceCutCount: surfaceCutFx.marks.size,
      vectorMode,
      vectorEngine: vectorRenderer.getStats(),
      modelIO: {
        vrmLoader: "@pixiv/three-vrm@3.6.1",
        externalLoaded: Boolean(externalModel),
        isVRM: Boolean(externalVRM),
        source: externalModelSource,
        autoAsset: externalModelSource === "gojo_shinjuku.vrm",
        externalActorPresets: [...actors.entries()]
          .filter(([, actor]) => actor.external)
          .map(([preset]) => preset),
        animations: externalAnimations,
        humanoidRig: Object.keys(
          actors.get("gojo_satoru")?.humanoidBones ?? {},
        ).length > 0,
        pose: actors.get("gojo_satoru")?.pose ?? "missing",
        poseTime: actors.get("gojo_satoru")?.poseTime ?? 0,
      },
      drawingBuffer: [renderer.domElement.width, renderer.domElement.height],
      pixelRatio: renderer.getPixelRatio(),
      webgl: !!renderer.getContext(),
    };
  },
  rigSpec(preset) {
    return combatRigs.get(preset)?.rigBinding?.describe() ?? null;
  },
  boneWorldPositions(preset = "gojo_satoru") {
    const bones = actors.get(preset)?.humanoidBones ?? {};
    return Object.fromEntries(Object.entries(bones).map(([name, bone]) => {
      bone.node.updateWorldMatrix(true, false);
      return [name, bone.node.getWorldPosition(new THREE.Vector3()).toArray()];
    }));
  },
  externalModelState(preset = "gojo_satoru") {
    const model = actors.get(preset);
    if (!model?.external) return null;
    return {
      preset,
      yaw: model.root.rotation.y,
      pose: model.pose,
      poseTime: model.poseTime || 0,
      source: externalModelSource,
    };
  },
  triggerImpact,
  send,
  setCameraMode,
  cycleCameraMode,
  setPlayerView(yaw, pitch = 0) {
    fpsYaw = Number.isFinite(yaw) ? yaw : fpsYaw;
    fpsPitch = Math.max(-1.05, Math.min(1.05, Number.isFinite(pitch) ? pitch : fpsPitch));
  },
  setFixedCameraPose(eye, target) {
    if (!Array.isArray(eye) || !Array.isArray(target) || eye.length !== 3 || target.length !== 3) return;
    camera.position.set(...eye);
    controls.target.set(...target);
    camera.lookAt(controls.target);
    controls.update();
  },
  captureDataURL() {
    composer.render();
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
  buildGround();
  bindUi();
  setCameraMode("cinematic");
  connectWebSocket();
  void loadDefaultExternalModel();
  animate();
} catch (error) {
  showFatal(error);
}

let _closingBeaconSent = false;
function notifyClientClosing() {
  if (_closingBeaconSent) return;
  _closingBeaconSent = true;
  try {
    if (navigator.sendBeacon) {
      navigator.sendBeacon("/api/client-closing");
    }
  } catch {
    // ignore unload errors
  }
}
window.addEventListener("pagehide", notifyClientClosing);
window.addEventListener("beforeunload", notifyClientClosing);
