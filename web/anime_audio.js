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
    const unlock = () => this.unlock();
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
      gain.gain.value = 0.36;

      lpf.connect(comp).connect(gain).connect(this.ctx.destination);
      this.master = lpf;
    } catch {
      this.ctx = null;
      this.master = null;
    }
  }

  toggleMute() {
    this.muted = !this.muted;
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
}
