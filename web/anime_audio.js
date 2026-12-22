import { organicJitter } from "./procedural_noise.js";
import { OrbFoley } from "./orb_foley.js";

/**
 * Refined Web Audio synthesizer for Japanese anime combat & chanting SFX.
 * Routed through a soft low-pass filter + dynamics compressor with per-type cooldowns
 * so audio stays warm, punchy, and never clips or screeches.
 */

export class AnimeAudioSynth {
  constructor() {
    this.ctx = null;
    this.master = null;
    this.muted = false;
    this.lastCueId = 0;
    this.lastPlayedByKind = new Map();
    this.orbFoley = new OrbFoley(this);
    this.departed = false;
    const unlock = () => { if (!this.departed && !window.document?.hidden) this.unlock(); };
    window.document?.addEventListener("visibilitychange", () => {
      // Mute the common output, including sources scheduled before hiding.
      if (this.output) this.output.gain.value = window.document.hidden ? 0 : .36;
      if (window.document.hidden) this.orbFoley.stop();
    });
    window.addEventListener("pagehide", () => {
      this.departed = true;
      this.orbFoley.stop();
      if (this.output) this.output.gain.value = 0;
      this.ctx?.close().catch(() => {});
    }, {once: true});
    window.addEventListener("pointerdown", unlock, { passive: true });
    window.addEventListener("keydown", unlock, { passive: true });
  }

  unlock() {
    if (this.ctx) {
      if (this.ctx.state === "suspended") this.ctx.resume().catch(() => {});
      return;
    }
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    try {
      this.ctx = new AudioCtx();
      const comp = this.ctx.createDynamicsCompressor();
      comp.threshold.value = -16;
      comp.knee.value = 18;
      comp.ratio.value = 6;
      comp.attack.value = 0.005;
      comp.release.value = 0.14;

      const lpf = this.ctx.createBiquadFilter();
      lpf.type = "lowpass";
      lpf.frequency.value = 2400;
      lpf.Q.value = 0.6;

      const gain = this.ctx.createGain();
      this.output = gain;
      gain.gain.value = window.document?.hidden ? 0 : 0.36;

      lpf.connect(comp).connect(gain).connect(this.ctx.destination);
      this.master = lpf;
      // Crisp high-presence bus for Overwatch/Apex hitmarkers, swings & movement SFX
      // (bypasses the 2400Hz chant lowpass while staying protected by the compressor).
      const sfxGain = this.ctx.createGain();
      sfxGain.gain.value = 0.85;
      sfxGain.connect(comp);
      this.sfxBus = sfxGain;
      this.orbFoley.unlock(this.ctx);
    } catch {
      this.ctx = null;
      this.master = null;
    }
  }

  toggleMute() {
    this.muted = !this.muted;
    if (this.muted) this.orbFoley.stop();
    return this.muted;
  }

  consumeCues(cues) {
    if (!Array.isArray(cues) || cues.length === 0) return;
    for (const cue of cues) {
      if (!cue || typeof cue.id !== "number" || cue.id <= this.lastCueId) continue;
      this.lastCueId = cue.id;
      this.playCue(cue);
    }
  }

  playCue(cue) {
    if (this.muted || !this.ctx || !this.master || this.ctx.state !== "running") return;
    if (this.orbFoley.cue(cue)) return;
    const nowMs = performance.now();
    const lastMs = this.lastPlayedByKind.get(cue.kind) ?? 0;
    if (nowMs - lastMs < 130) return;
    this.lastPlayedByKind.set(cue.kind, nowMs);

    const now = this.ctx.currentTime;
    switch (cue.kind) {
      case "chant_beat":
        this._chantBeat(now, cue.beat ?? 0);
        break;
      case "technique_release":
        this._techniqueRelease(now);
        break;
      case "domain_release":
        this._domainResonance(now);
        break;
      case "shunpo":
        this._shunpoAir(now);
        break;
      case "wheel_clank":
        this._wheelBell(now);
        break;
      default:
        break;
    }
  }

  _chantBeat(now, beat) {
    const ctx = this.ctx;
    // Warm sub-taiko thump (pure sine pitch-drop, zero harsh harmonics)
    const drum = ctx.createOscillator();
    const dGain = ctx.createGain();
    drum.type = "sine";
    drum.frequency.setValueAtTime(102, now);
    drum.frequency.exponentialRampToValueAtTime(38, now + 0.20);
    dGain.gain.setValueAtTime(0.001, now);
    dGain.gain.linearRampToValueAtTime(0.32, now + 0.012);
    dGain.gain.exponentialRampToValueAtTime(0.001, now + 0.24);
    drum.connect(dGain).connect(this.master);
    drum.start(now);
    drum.stop(now + 0.26);

    // Subtle Japanese pentatonic bell pulse (D4, F4, G4, A4, C5)
    const notes = [293.66, 349.23, 392.0, 440.0, 523.25];
    const freq = notes[beat % notes.length];
    const bell = ctx.createOscillator();
    const bGain = ctx.createGain();
    bell.type = "sine";
    bell.frequency.setValueAtTime(freq, now);
    bGain.gain.setValueAtTime(0.001, now);
    bGain.gain.linearRampToValueAtTime(0.075, now + 0.015);
    bGain.gain.exponentialRampToValueAtTime(0.001, now + 0.30);
    bell.connect(bGain).connect(this.master);
    bell.start(now);
    bell.stop(now + 0.32);
  }

  _techniqueRelease(now) {
    const ctx = this.ctx;
    // Deep cinematic sub-drop (sine + soft triangle, no buzzing sawtooth)
    const sub = ctx.createOscillator();
    const sGain = ctx.createGain();
    sub.type = "sine";
    sub.frequency.setValueAtTime(130, now);
    sub.frequency.exponentialRampToValueAtTime(32, now + 0.55);
    sGain.gain.setValueAtTime(0.001, now);
    sGain.gain.linearRampToValueAtTime(0.40, now + 0.018);
    sGain.gain.exponentialRampToValueAtTime(0.001, now + 0.60);
    sub.connect(sGain).connect(this.master);
    sub.start(now);
    sub.stop(now + 0.62);

    // Soft filtered air-blast
    const len = Math.floor(ctx.sampleRate * 0.32);
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < len; i += 1) {
      data[i] = (Math.random() * 2 - 1) * Math.exp(-i / (len * 0.28));
    }
    const noise = ctx.createBufferSource();
    noise.buffer = buf;
    const bp = ctx.createBiquadFilter();
    bp.type = "lowpass";
    bp.frequency.setValueAtTime(750, now);
    bp.frequency.exponentialRampToValueAtTime(180, now + 0.30);
    const nGain = ctx.createGain();
    nGain.gain.setValueAtTime(0.16, now);
    nGain.gain.exponentialRampToValueAtTime(0.001, now + 0.32);
    noise.connect(bp).connect(nGain).connect(this.master);
    noise.start(now);
  }

  _domainResonance(now) {
    const ctx = this.ctx;
    for (const freq of [55, 82.41, 164.81]) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now);
      osc.frequency.exponentialRampToValueAtTime(freq * 0.88, now + 0.95);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(0.14, now + 0.06);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 1.0);
      osc.connect(gain).connect(this.master);
      osc.start(now);
      osc.stop(now + 1.05);
    }
  }

  _shunpoAir(now) {
    const ctx = this.ctx;
    const len = Math.floor(ctx.sampleRate * 0.14);
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < len; i += 1) {
      data[i] = (Math.random() * 2 - 1) * Math.sin((i / len) * Math.PI);
    }
    const src = ctx.createBufferSource();
    src.buffer = buf;
    const bp = ctx.createBiquadFilter();
    bp.type = "bandpass";
    bp.frequency.setValueAtTime(360, now);
    bp.frequency.exponentialRampToValueAtTime(1100, now + 0.12);
    bp.Q.value = 1.4;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.10, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.14);
    src.connect(bp).connect(gain).connect(this.master);
    src.start(now);
  }

  _wheelBell(now) {
    const ctx = this.ctx;
    for (const freq of [440, 659.25]) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(freq, now);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(0.11, now + 0.01);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.48);
      osc.connect(gain).connect(this.master);
      osc.start(now);
      osc.stop(now + 0.50);
    }
  }

  _sfxReady(kind, minIntervalMs = 35) {
    if (this.muted || !this.ctx || !this.sfxBus || this.ctx.state !== "running") return false;
    const nowMs = performance.now();
    const prev = this.lastPlayedByKind.get(kind) ?? -Infinity;
    if (nowMs - prev < minIntervalMs) return false;
    this.lastPlayedByKind.set(kind, nowMs);
    return true;
  }

  _makeNoiseBuffer(durationSec = 0.14) {
    const ctx = this.ctx;
    this.noiseBuffers ??= new Map();
    if (this.noiseBuffers.has(durationSec)) return this.noiseBuffers.get(durationSec);
    const len = Math.max(64, Math.floor(ctx.sampleRate * durationSec));
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const ch = buf.getChannelData(0);
    for (let i = 0; i < len; i += 1) ch[i] = Math.random() * 2 - 1;
    this.noiseBuffers.set(durationSec, buf);
    return buf;
  }

  /**
   * Overwatch-style tiered hit confirmation SFX ("light" | "heavy" | "crit" | "kill").
   * Pitch gently rises across combo hits for crisp tactile escalation.
   */
  _jitter(spread = 0.055, seed = 0) {
    this._audioStep = ((this._audioStep ?? 0) + 1) % 4096;
    return organicJitter(this._audioStep, spread, Math.floor((Number(seed) || 0) * 997));
  }

  playFpsHit(tier = "light", combo = 1) {
    if (!this._sfxReady(`fps_hit_${tier}`, 28)) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const pitchBoost = (1 + Math.min(6, Math.max(0, combo - 1)) * 0.032) * this._jitter(0.045, combo);

    if (tier === "guarded") {
      const clink = ctx.createOscillator();
      const overtone = ctx.createOscillator();
      const gain = ctx.createGain();
      clink.type = "triangle";
      overtone.type = "sine";
      clink.frequency.setValueAtTime(1180 * pitchBoost, now);
      clink.frequency.exponentialRampToValueAtTime(760, now + 0.075);
      overtone.frequency.setValueAtTime(2240 * pitchBoost, now);
      overtone.frequency.exponentialRampToValueAtTime(1620, now + 0.055);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.linearRampToValueAtTime(0.18, now + 0.004);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.085);
      clink.connect(gain);
      overtone.connect(gain);
      gain.connect(this.sfxBus);
      clink.start(now); overtone.start(now);
      clink.stop(now + 0.09); overtone.stop(now + 0.09);
      return;
    }

    if (tier === "guard_break") {
      const crack = ctx.createOscillator();
      const crackGain = ctx.createGain();
      crack.type = "sawtooth";
      crack.frequency.setValueAtTime(2950 * pitchBoost, now);
      crack.frequency.exponentialRampToValueAtTime(840, now + 0.14);
      crackGain.gain.setValueAtTime(0.001, now);
      crackGain.gain.linearRampToValueAtTime(0.24, now + 0.004);
      crackGain.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
      crack.connect(crackGain).connect(this.sfxBus);
      crack.start(now); crack.stop(now + 0.17);

      const noise = ctx.createBufferSource();
      noise.buffer = this._makeNoiseBuffer(0.22);
      const bp = ctx.createBiquadFilter();
      bp.type = "bandpass";
      bp.frequency.setValueAtTime(3400 * this._jitter(0.07), now);
      bp.Q.setValueAtTime(1.8, now);
      const nGain = ctx.createGain();
      nGain.gain.setValueAtTime(0.001, now);
      nGain.gain.linearRampToValueAtTime(0.26, now + 0.006);
      nGain.gain.exponentialRampToValueAtTime(0.001, now + 0.21);
      noise.connect(bp).connect(nGain).connect(this.sfxBus);
      noise.start(now);

      const sub = ctx.createOscillator();
      const subGain = ctx.createGain();
      sub.type = "sine";
      sub.frequency.setValueAtTime(145, now);
      sub.frequency.exponentialRampToValueAtTime(48, now + 0.14);
      subGain.gain.setValueAtTime(0.001, now);
      subGain.gain.linearRampToValueAtTime(0.26, now + 0.005);
      subGain.gain.exponentialRampToValueAtTime(0.001, now + 0.15);
      sub.connect(subGain).connect(this.sfxBus);
      sub.start(now); sub.stop(now + 0.16);
      return;
    }

    // 1. Crisp OW transient tick (high-passed short snap)
    const tick = ctx.createOscillator();
    const tickGain = ctx.createGain();
    tick.type = "triangle";
    const baseFreq = (tier === "crit" || tier === "kill" ? 3100 : tier === "heavy" ? 2450 : 3650) * pitchBoost;
    tick.frequency.setValueAtTime(baseFreq, now);
    tick.frequency.exponentialRampToValueAtTime(baseFreq * 0.52, now + 0.038);
    tickGain.gain.setValueAtTime(0.001, now);
    tickGain.gain.linearRampToValueAtTime(tier === "light" ? 0.20 : 0.28, now + 0.003);
    tickGain.gain.exponentialRampToValueAtTime(0.001, now + 0.045);
    tick.connect(tickGain).connect(this.sfxBus);
    tick.start(now);
    tick.stop(now + 0.05);

    // 2. Heavy / Crit metallic "dink" + sub punch
    if (tier === "heavy" || tier === "crit" || tier === "kill") {
      const bell = ctx.createOscillator();
      const bellGain = ctx.createGain();
      bell.type = "sine";
      const bellFreq = (tier === "kill" ? 1760 : tier === "crit" ? 2093 : 1396) * pitchBoost;
      bell.frequency.setValueAtTime(bellFreq, now + 0.006);
      bellGain.gain.setValueAtTime(0.001, now + 0.006);
      bellGain.gain.linearRampToValueAtTime(0.24, now + 0.012);
      bellGain.gain.exponentialRampToValueAtTime(0.001, now + (tier === "kill" ? 0.24 : 0.13));
      bell.connect(bellGain).connect(this.sfxBus);
      bell.start(now + 0.006);
      bell.stop(now + 0.26);

      const sub = ctx.createOscillator();
      const subGain = ctx.createGain();
      sub.type = "sine";
      sub.frequency.setValueAtTime(tier === "kill" ? 135 : 115, now);
      sub.frequency.exponentialRampToValueAtTime(42, now + 0.11);
      subGain.gain.setValueAtTime(0.28, now);
      subGain.gain.exponentialRampToValueAtTime(0.001, now + 0.12);
      sub.connect(subGain).connect(this.sfxBus);
      sub.start(now);
      sub.stop(now + 0.13);
    }
  }

  /** Apex-style tight air-cut whoosh on dash / blink / air-strafe. */
  playFpsDash() {
    if (!this._sfxReady("fps_dash", 70)) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const src = ctx.createBufferSource();
    src.buffer = this._makeNoiseBuffer(0.16);
    const bp = ctx.createBiquadFilter();
    bp.type = "bandpass";
    bp.frequency.setValueAtTime(520, now);
    bp.frequency.exponentialRampToValueAtTime(2400, now + 0.09);
    bp.frequency.exponentialRampToValueAtTime(750, now + 0.15);
    bp.Q.value = 1.6;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.linearRampToValueAtTime(0.22, now + 0.018);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.15);
    src.connect(bp).connect(gain).connect(this.sfxBus);
    src.start(now);
  }

  /** Snappy primary attack air-cut swoosh. */
  playFpsSwing() {
    if (!this._sfxReady("fps_swing", 65)) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const src = ctx.createBufferSource();
    src.buffer = this._makeNoiseBuffer(0.09);
    const bp = ctx.createBiquadFilter();
    bp.type = "bandpass";
    bp.frequency.setValueAtTime(1600, now);
    bp.frequency.exponentialRampToValueAtTime(480, now + 0.08);
    bp.Q.value = 1.2;
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.linearRampToValueAtTime(0.15, now + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.085);
    src.connect(bp).connect(gain).connect(this.sfxBus);
    src.start(now);
  }

  /** Titanfall-2 procedural parkour foley ("slide" | "wall_run" | "wall_kick" | "mantle" | "land"). */
  playParkourFoley(kind = "land") {
    if (!this._sfxReady(`parkour_${kind}`, kind === "wall_run" ? 90 : 60)) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const j = this._jitter(0.08);
    if (kind === "slide") {
      const noise = ctx.createBufferSource();
      noise.buffer = this._makeNoiseBuffer(0.26);
      const bp = ctx.createBiquadFilter();
      bp.type = "bandpass";
      bp.frequency.setValueAtTime(1120 * j, now);
      bp.frequency.exponentialRampToValueAtTime(400 * j, now + 0.24);
      bp.Q.setValueAtTime(1.1, now);
      const g = ctx.createGain();
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(0.16, now + 0.02);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.25);
      noise.connect(bp).connect(g).connect(this.sfxBus);
      noise.start(now);
      return;
    }
    if (kind === "wall_kick" || kind === "wall_run") {
      const thump = ctx.createOscillator();
      const g = ctx.createGain();
      thump.type = "triangle";
      thump.frequency.setValueAtTime((kind === "wall_kick" ? 215 : 165) * j, now);
      thump.frequency.exponentialRampToValueAtTime(56, now + 0.09);
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(kind === "wall_kick" ? 0.22 : 0.14, now + 0.006);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.10);
      thump.connect(g).connect(this.sfxBus);
      thump.start(now); thump.stop(now + 0.11);
      return;
    }
    if (kind === "mantle") {
      for (const [offset, freq] of [[0, 320 * j], [0.095, 220 * j]]) {
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(freq, now + offset);
        osc.frequency.exponentialRampToValueAtTime(95, now + offset + 0.065);
        g.gain.setValueAtTime(0.001, now + offset);
        g.gain.linearRampToValueAtTime(0.16, now + offset + 0.008);
        g.gain.exponentialRampToValueAtTime(0.001, now + offset + 0.075);
        osc.connect(g).connect(this.sfxBus);
        osc.start(now + offset); osc.stop(now + offset + 0.08);
      }
      return;
    }
    this.playFpsLand(0.65);
  }

  /** THE FINALS 3-stage structural collapse audio ("tilt_start" | "shear_snap" | "heavy_impact"). */
  playCollapseEvent(kind = "heavy_impact", mass = 40, seed = 0) {
    if (!this._sfxReady(`collapse_${kind}`, kind === "heavy_impact" ? 160 : 120)) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const j = this._jitter(0.09, seed);
    const weight = Math.max(0.45, Math.min(1.4, Math.sqrt(Math.max(10, Number(mass) || 30)) / 9));
    if (kind === "tilt_start") {
      const groan = ctx.createOscillator();
      const lp = ctx.createBiquadFilter();
      const g = ctx.createGain();
      groan.type = "sawtooth";
      groan.frequency.setValueAtTime(72 * j, now);
      groan.frequency.exponentialRampToValueAtTime(45 * j, now + 0.44);
      lp.type = "lowpass";
      lp.frequency.setValueAtTime(250 * j, now);
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(0.16 * weight, now + 0.06);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.48);
      groan.connect(lp).connect(g).connect(this.sfxBus);
      groan.start(now); groan.stop(now + 0.50);
      return;
    }
    if (kind === "shear_snap") {
      const noise = ctx.createBufferSource();
      noise.buffer = this._makeNoiseBuffer(0.18);
      const bp = ctx.createBiquadFilter();
      bp.type = "bandpass";
      bp.frequency.setValueAtTime(1450 * j, now);
      bp.Q.setValueAtTime(1.4, now);
      const g = ctx.createGain();
      g.gain.setValueAtTime(0.001, now);
      g.gain.linearRampToValueAtTime(0.24 * weight, now + 0.005);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.17);
      noise.connect(bp).connect(g).connect(this.sfxBus);
      noise.start(now);
      return;
    }
    const sub = ctx.createOscillator();
    const subGain = ctx.createGain();
    sub.type = "sine";
    sub.frequency.setValueAtTime(64 * j, now);
    sub.frequency.exponentialRampToValueAtTime(23, now + 0.36);
    subGain.gain.setValueAtTime(0.001, now);
    subGain.gain.linearRampToValueAtTime(0.28 * weight, now + 0.012);
    subGain.gain.exponentialRampToValueAtTime(0.001, now + 0.40);
    sub.connect(subGain).connect(this.sfxBus);
    sub.start(now); sub.stop(now + 0.42);

    const rubble = ctx.createBufferSource();
    rubble.buffer = this._makeNoiseBuffer(0.38);
    const lp = ctx.createBiquadFilter();
    lp.type = "lowpass";
    lp.frequency.setValueAtTime(540 * j, now);
    lp.frequency.exponentialRampToValueAtTime(155, now + 0.36);
    const rGain = ctx.createGain();
    rGain.gain.setValueAtTime(0.001, now);
    rGain.gain.linearRampToValueAtTime(0.22 * weight, now + 0.018);
    rGain.gain.exponentialRampToValueAtTime(0.001, now + 0.37);
    rubble.connect(lp).connect(rGain).connect(this.sfxBus);
    rubble.start(now);
  }

  /** Grounded Apex landing thud scaled by fall speed. */
  playFpsLand(strength = 1.0) {
    if (!this._sfxReady("fps_land", 110)) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const s = Math.max(0.35, Math.min(1.5, Number(strength) || 1));
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(92, now);
    osc.frequency.exponentialRampToValueAtTime(34, now + 0.09);
    gain.gain.setValueAtTime(0.20 * s, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.095);
    osc.connect(gain).connect(this.sfxBus);
    osc.start(now);
    osc.stop(now + 0.10);
  }

  /** Overwatch-style crisp ability activation transient. */
  playFpsCast(heavy = false) {
    if (!this._sfxReady("fps_cast", 80)) return;
    const ctx = this.ctx;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(heavy ? 620 : 880, now);
    osc.frequency.exponentialRampToValueAtTime(heavy ? 1240 : 1480, now + 0.075);
    gain.gain.setValueAtTime(0.001, now);
    gain.gain.linearRampToValueAtTime(heavy ? 0.18 : 0.13, now + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.10);
    osc.connect(gain).connect(this.sfxBus);
    osc.start(now);
    osc.stop(now + 0.11);
  }
}
