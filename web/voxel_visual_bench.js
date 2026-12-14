/**
 * Voxel AO + Bloom Visual Preset Controller & Live Frame Rate Benchmark (F9).
 *
 * Provides:
 * 1. Lightweight 8-tap screen-space cavity AO ShaderPass (no extra depth target).
 * 2. 4 instant A/B presets comparing Baseline vs Zero-Pass Shader Bevel/AO vs
 *    Enhanced Bloom vs Full Screen Cavity AO + Strong Bloom.
 * 3. Built-in automated 4-preset FPS benchmark with Avg FPS, Avg ms,
 *    P95 ms, and FPS delta against Baseline during live rendering.
 */

import * as THREE from "three";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";

export const VOXEL_VISUAL_PRESETS = Object.freeze([
  {
    id: "baseline",
    label: "0 · 原版 Baseline",
    short: "原版",
    bevelAo: 0.0,
    useComposer: null, // preserve arena default
    bloomEnabled: true,
    bloomStrength: 0.15,
    bloomRadius: 0.16,
    bloomThreshold: 0.94,
    cavityAo: 0.0,
  },
  {
    id: "shader_ao_only",
    label: "1 · 着色器AO (关泛光)",
    short: "仅着色器AO",
    bevelAo: 1.0,
    useComposer: false,
    bloomEnabled: false,
    bloomStrength: 0.0,
    bloomRadius: 0.16,
    bloomThreshold: 1.0,
    cavityAo: 0.0,
  },
  {
    id: "shader_ao_bloom",
    label: "2 · 着色器AO + 电影泛光 (推荐)",
    short: "AO+泛光(推荐)",
    bevelAo: 1.0,
    useComposer: true,
    bloomEnabled: true,
    bloomStrength: 0.42,
    bloomRadius: 0.38,
    bloomThreshold: 0.72,
    cavityAo: 0.0,
  },
  {
    id: "full_cavity_ao_bloom",
    label: "3 · 拉满档 (含后处理AO + 强泛光)",
    short: "全开拉满",
    bevelAo: 1.25,
    useComposer: true,
    bloomEnabled: true,
    bloomStrength: 0.52,
    bloomRadius: 0.44,
    bloomThreshold: 0.68,
    cavityAo: 0.55,
  },
]);

const ScreenCavityAoShader = {
  uniforms: {
    tDiffuse: { value: null },
    uResolution: { value: new THREE.Vector2(1, 1) },
    uStrength: { value: 0.0 },
  },
  vertexShader: /* glsl */ `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: /* glsl */ `
    uniform sampler2D tDiffuse;
    uniform vec2 uResolution;
    uniform float uStrength;
    varying vec2 vUv;

    float luma(vec3 c) {
      return dot(c, vec3(0.2126, 0.7152, 0.0722));
    }

    void main() {
      vec4 base = texture2D(tDiffuse, vUv);
      if (uStrength <= 0.001) {
        gl_FragColor = base;
        return;
      }
      vec2 texel = 1.0 / max(uResolution, vec2(1.0));
      float centerL = luma(base.rgb);

      // 8-tap cross + diagonal cavity contrast AO (preserves bright emissive pixels)
      float sumL = 0.0;
      sumL += luma(texture2D(tDiffuse, vUv + texel * vec2( 1.5,  0.0)).rgb);
      sumL += luma(texture2D(tDiffuse, vUv + texel * vec2(-1.5,  0.0)).rgb);
      sumL += luma(texture2D(tDiffuse, vUv + texel * vec2( 0.0,  1.5)).rgb);
      sumL += luma(texture2D(tDiffuse, vUv + texel * vec2( 0.0, -1.5)).rgb);
      sumL += luma(texture2D(tDiffuse, vUv + texel * vec2( 2.5,  2.5)).rgb);
      sumL += luma(texture2D(tDiffuse, vUv + texel * vec2(-2.5,  2.5)).rgb);
      sumL += luma(texture2D(tDiffuse, vUv + texel * vec2( 2.5, -2.5)).rgb);
      sumL += luma(texture2D(tDiffuse, vUv + texel * vec2(-2.5, -2.5)).rgb);
      float avgL = sumL * 0.125;

      // Darken recesses where center is darker than surrounding neighbors; skip bright emissive
      float cavity = clamp((avgL - centerL) * 2.6, 0.0, 1.0);
      float emissiveProtect = 1.0 - smoothstep(0.65, 1.05, max(base.r, max(base.g, base.b)));
      float aoFactor = 1.0 - cavity * uStrength * 0.65 * emissiveProtect;
      gl_FragColor = vec4(base.rgb * aoFactor, base.a);
    }
  `,
};

export function createScreenCavityAoPass() {
  const pass = new ShaderPass(ScreenCavityAoShader);
  // EffectComposer passes physical render-target dimensions, including pixel ratio.
  pass.setSize = (w, h) => pass.uniforms.uResolution.value.set(w, h);
  pass.enabled = false;
  return pass;
}

export function mountVoxelVisualBench({ bloom, cavityAoPass, vectorRenderer }) {
  let activePreset = VOXEL_VISUAL_PRESETS[2];
  let previousPreset = activePreset;
  let panelOpen = false;
  let hudElapsed = 0;

  // Rolling frame-time ring for live HUD
  const recentDeltas = [];
  const MAX_RECENT = 90;

  // Automated 4-preset sweep state
  let benchRunning = false;
  let benchIdx = 0;
  let sampleTime = 0;
  let benchWarmupFrames = 0;
  let benchSamples = [];
  let benchResults = [];
  const BENCH_WARMUP = 18;
  const BENCH_DURATION_MS = 2800;

  function applyPreset(preset) {
    activePreset = preset;
    recentDeltas.length = 0;
    if (vectorRenderer && typeof vectorRenderer.setVoxelBevelAo === "function") {
      vectorRenderer.setVoxelBevelAo(preset.bevelAo);
    }
    if (bloom) {
      bloom.strength = preset.bloomStrength;
      bloom.radius = preset.bloomRadius;
      bloom.threshold = preset.bloomThreshold;
      bloom.enabled = preset.bloomEnabled;
    }
    if (cavityAoPass) {
      cavityAoPass.uniforms.uStrength.value = preset.cavityAo;
      cavityAoPass.enabled = preset.cavityAo > 0.001;
    }
    refreshButtons();
  }

  // Build minimal floating UI
  const root = document.createElement("div");
  root.id = "voxel-visual-bench";
  root.style.cssText = [
    "position:fixed", "top:54px", "right:12px", "z-index:45",
    "font-family:system-ui,-apple-system,sans-serif", "font-size:12px",
    "color:#e8eefc", "pointer-events:auto", "user-select:none",
  ].join(";");

  const toggleBtn = document.createElement("button");
  toggleBtn.type = "button";
  toggleBtn.textContent = "AO/泛光测帧 [F9]";
  toggleBtn.style.cssText = [
    "background:rgba(12,17,28,0.82)", "color:#c9e4ff",
    "border:1px solid rgba(110,175,255,0.35)", "border-radius:8px",
    "padding:5px 10px", "cursor:pointer", "font-size:12px",
    "backdrop-filter:blur(6px)",
  ].join(";");

  const panel = document.createElement("div");
  panel.style.cssText = [
    "display:none", "margin-top:6px", "width:min(295px, calc(100vw - 44px))", "max-height:calc(100vh - 90px)", "overflow:auto",
    "background:rgba(10,14,24,0.90)", "border:1px solid rgba(110,175,255,0.32)",
    "border-radius:10px", "padding:10px", "backdrop-filter:blur(8px)",
    "box-shadow:0 8px 28px rgba(0,0,0,0.45)",
  ].join(";");

  const liveLine = document.createElement("div");
  liveLine.style.cssText = "font-family:ui-monospace,monospace;font-size:11px;color:#8cd4ff;margin-bottom:8px;";
  liveLine.textContent = "FPS: -- | Avg: -- ms | P95: -- ms";

  const btnBox = document.createElement("div");
  btnBox.style.cssText = "display:flex;flex-direction:column;gap:5px;margin-bottom:8px;";

  const presetButtons = VOXEL_VISUAL_PRESETS.map((preset) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = preset.label;
    b.style.cssText = [
      "text-align:left", "padding:5px 8px", "border-radius:6px", "cursor:pointer",
      "font-size:11px", "border:1px solid rgba(120,160,220,0.25)",
      "background:rgba(24,32,50,0.75)", "color:#dbe6fa",
    ].join(";");
    b.addEventListener("click", () => {
      stopBenchmark();
      applyPreset(preset);
    });
    btnBox.appendChild(b);
    return { preset, el: b };
  });

  const runBtn = document.createElement("button");
  runBtn.type = "button";
  runBtn.textContent = "一键自动测 4 档帧率";
  runBtn.style.cssText = [
    "width:100%", "padding:6px 8px", "border-radius:6px", "cursor:pointer",
    "font-size:12px", "font-weight:600", "border:1px solid rgba(90,210,255,0.5)",
    "background:linear-gradient(90deg,#12497a,#1a6b9e)", "color:#ffffff",
    "margin-bottom:8px",
  ].join(";");

  const resultBox = document.createElement("div");
  resultBox.style.cssText = "font-family:ui-monospace,monospace;font-size:11px;line-height:1.45;color:#cfe2ff;";

  panel.append(liveLine, btnBox, runBtn, resultBox);
  root.append(toggleBtn, panel);
  document.body.appendChild(root);

  function refreshButtons() {
    for (const { preset, el } of presetButtons) {
      const active = preset.id === activePreset.id;
      el.style.borderColor = active ? "#5cc8ff" : "rgba(120,160,220,0.25)";
      el.style.background = active ? "rgba(26,76,124,0.88)" : "rgba(24,32,50,0.75)";
      el.style.color = active ? "#ffffff" : "#cfe0fa";
    }
  }

  function setOpen(open) {
    panelOpen = open;
    if (open && document.pointerLockElement) document.exitPointerLock?.();
    panel.style.display = open ? "block" : "none";
  }

  toggleBtn.addEventListener("click", () => setOpen(!panelOpen));
  window.addEventListener("keydown", (ev) => {
    if (ev.key === "F9" && !ev.repeat) {
      ev.preventDefault();
      setOpen(!panelOpen);
    }
  });

  function stopBenchmark() {
    if (!benchRunning) return;
    benchRunning = false;
    runBtn.disabled = false;
    runBtn.textContent = "重新测 4 档帧率";
    resultBox.textContent = "已停止测帧";
    applyPreset(previousPreset);
  }

  function startAutoBenchmark() {
    if (benchRunning) return;
    previousPreset = activePreset;
    setOpen(true);
    benchRunning = true;
    benchIdx = 0;
    benchWarmupFrames = 0;
    benchSamples = [];
    benchResults = [];
    sampleTime = 0;
    applyPreset(VOXEL_VISUAL_PRESETS[0]);
    runBtn.disabled = true;
    runBtn.textContent = "测帧中... (1/4 原版)";
    resultBox.textContent = "正在采样各档游戏帧率，请保持画面不动...";
  }

  runBtn.addEventListener("click", startAutoBenchmark);

  function renderBenchTable() {
    const baseFps = benchResults[0]?.fps || 1;
    const rows = benchResults.map((r) => {
      const diff = r.fps - baseFps;
      const diffStr = r === benchResults[0] ? "基准" : `${diff >= 0 ? "+" : ""}${diff.toFixed(1)}`;
      return `<div>${r.short.padEnd(8, " ")} <b>${r.fps.toFixed(1)} FPS</b> (${r.avgMs.toFixed(1)}ms, P95 ${r.p95Ms.toFixed(1)}ms) [${diffStr}]</div>`;
    });
    resultBox.innerHTML = `<div style="color:#7fe0ff;margin-bottom:4px;">实机 4 档帧率对比：</div>${rows.join("")}`;
  }

  // Apply default preset on startup
  applyPreset(activePreset);

  return {
    getActivePreset: () => activePreset,
    applyPresetById(id) {
      const found = VOXEL_VISUAL_PRESETS.find((p) => p.id === id);
      if (found) { stopBenchmark(); applyPreset(found); }
      return activePreset;
    },
    shouldUseComposer(defaultUseComposer) {
      if (activePreset.useComposer === null) return defaultUseComposer;
      return activePreset.useComposer;
    },
    startAutoBenchmark,
    isBenchmarkRunning: () => benchRunning,
    getLastResults: () => benchResults.slice(),
    tick(frameDeltaMs) {
      if (document.hidden || !Number.isFinite(frameDeltaMs) || frameDeltaMs <= 0 || frameDeltaMs > 2000) return;

      recentDeltas.push(frameDeltaMs);
      if (recentDeltas.length > MAX_RECENT) recentDeltas.shift();

      hudElapsed += frameDeltaMs;
      if (panelOpen && hudElapsed >= 250 && recentDeltas.length >= 8) {
        hudElapsed = 0;
        const sorted = recentDeltas.slice().sort((a, b) => a - b);
        const avg = sorted.reduce((a, b) => a + b, 0) / sorted.length;
        const p95 = sorted[Math.min(sorted.length - 1, Math.ceil(sorted.length * 0.95) - 1)];
        liveLine.textContent = `FPS: ${(1000 / avg).toFixed(1)} | Avg: ${avg.toFixed(1)}ms | P95: ${p95.toFixed(1)}ms`;
      }

      if (!benchRunning) return;

      if (benchWarmupFrames < BENCH_WARMUP) {
        benchWarmupFrames += 1;
        if (benchWarmupFrames === BENCH_WARMUP) {
          sampleTime = 0;
        }
        return;
      }

      benchSamples.push(frameDeltaMs);
      sampleTime += frameDeltaMs;
      if (sampleTime >= BENCH_DURATION_MS && benchSamples.length >= 15) {
        const sorted = benchSamples.slice().sort((a, b) => a - b);
        const avgMs = sorted.reduce((a, b) => a + b, 0) / sorted.length;
        const p95Ms = sorted[Math.min(sorted.length - 1, Math.ceil(sorted.length * 0.95) - 1)];
        const p = VOXEL_VISUAL_PRESETS[benchIdx];
        benchResults.push({
          id: p.id,
          short: p.short,
          fps: 1000 / avgMs,
          avgMs,
          p95Ms,
          samples: sorted.length,
        });

        benchIdx += 1;
        if (benchIdx >= VOXEL_VISUAL_PRESETS.length) {
          stopBenchmark();
          renderBenchTable();
        } else {
          benchWarmupFrames = 0;
          benchSamples = [];
          const next = VOXEL_VISUAL_PRESETS[benchIdx];
          applyPreset(next);
          runBtn.textContent = `测帧中... (${benchIdx + 1}/${VOXEL_VISUAL_PRESETS.length} ${next.short})`;
        }
      }
    },
  };
}
