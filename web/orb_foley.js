// Natural air and body transients, routed through AnimeAudioSynth's existing
// compressed SFX bus. See assets/audio/orb-foley/README.md for provenance.
const CLIPS = ["air_inward", "air_outward", "pressure_thud"];

export class OrbFoley {
  constructor(audio) {
    this.audio = audio;
    this.live = new Set();
    this.reset();
    // Fetch before the first keypress; only decode once a gesture unlocks Web Audio.
    this.files = new Map();
    if (typeof window.fetch !== "function") return;
    for (const clip of CLIPS) {
      const url = new URL("./assets/audio/orb-foley/" + clip + ".wav", import.meta.url);
      this.files.set(clip, window.fetch(url.href)
        .then(response => response.ok ? response.arrayBuffer() : null).catch(() => null));
    }
  }

  unlock(ctx) {
    this.buffers = new Map();
    for (const [clip, file] of this.files) {
      this.buffers.set(clip, file.then(data => data && ctx.decodeAudioData(data)).catch(() => null));
    }
  }

  stop() {
    this.generation = (this.generation ?? 0) + 1;
    for (const source of this.live) {
      try { source.stop(); } catch { /* Already ended or context closed. */ }
    }
    this.live.clear();
    this.charge = null;
  }

  reset(projectileHistory) {
    this.stop();
    this.lastBlue = this.lastRed = 0;
    // Unlike short-lived Blue events, Red shares a rolling log with other
    // projectiles. Match RedResolutionFx's reconnect watermark.
    for (const event of projectileHistory ?? []) {
      if (Number.isSafeInteger(event?.seq)) this.lastRed = Math.max(this.lastRed, event.seq);
    }
    this.fieldId = null;
    this.lastInhale = this.lastPierce = this.lastBreachAudioMs = -Infinity;
  }

  _play(clip, level, rate = 1, delay = 0, charge = null) {
    const { ctx, muted, sfxBus } = this.audio;
    if (muted || !sfxBus || ctx?.state !== "running") return;
    const generation = this.generation;
    const time = ctx.currentTime;
    this.buffers?.get(clip)?.then(buffer => {
      // Do not replay an old explosion after a slow fetch, mute or restart.
      if ((charge && this.charge !== charge) || !buffer || generation !== this.generation || this.audio.muted ||
          ctx.state !== "running" || ctx.currentTime - time > .15) return;
      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.playbackRate.value = rate;
      const gain = ctx.createGain();
      gain.gain.value = level;
      source.connect(gain).connect(sfxBus);
      if (charge) charge.voice = { source, gain };
      source.onended = () => {
        this.live.delete(source);
        if (charge?.voice?.source === source) charge.voice = null;
      };
      this.live.add(source);
      source.start(Math.max(ctx.currentTime, time + delay));
    });
  }

  // ACKs are not releases. The director supplies real chant beats + release;
  // manual Blue placement can appear as a field without a director release.
  cue(cue) {
    if (cue.kind === "chant_beat" && ["lapse_blue", "reversal_red"].includes(cue.skill)) {
      const beat = Math.min(3, Math.max(0, cue.beat ?? 0));
      // Red builds pressure over existing chant beats, never on key-down.
      if (cue.skill === "reversal_red") this._play("air_inward", .18 + .05 * beat, .85 + .12 * beat);
      else this._play("air_inward", .12, 1.12 + .09 * beat);
    } else if (cue.kind === "technique_release" && cue.vfx === "blue_vortex") {
      this._inhale();
    } else if (cue.kind === "technique_release" && cue.vfx === "red_blast") {
      this._play("air_outward", .44, 1.12);
    } else return false;
    return true;
  }

  _inhale() {
    const now = performance.now();
    if (now - this.lastInhale < 100) return;
    this.lastInhale = now;
    this._play("air_inward", .43, .93);
  }

  _endCharge() {
    const voice = this.charge?.voice;
    this.charge = null; // also cancels a pending decode
    if (!voice) return;
    const now = this.audio.ctx.currentTime;
    try {
      voice.gain.gain.setTargetAtTime?.(0, now, .004);
      voice.source.stop(now + .02);
    } catch { /* The sample may already have ended. */ }
  }

  _chargeBlue(field, actors, beats) {
    const actor = field && actors?.find(a => a.player_controlled && a.id === field.owner);
    const control = actor?.blue_control;
    if (!control || control.field_id !== field.id || actor.hp <= 0 || actor.pose === "stun" ||
        actor.void_controlled || !["steer", "sustain"].includes(control.stage) ||
        this.audio.muted || this.audio.ctx?.state !== "running") {
      if (this.charge) this._endCharge();
      return false;
    }
    const now = this.audio.ctx.currentTime;
    if (this.charge?.id !== field.id || this.charge.stage !== control.stage) {
      this._endCharge();
      this.charge = {id: field.id, stage: control.stage, next: now, step: 0, lastBeat: 0};
    }
    const charge = this.charge;
    const sustain = control.stage === "sustain";
    // Sustaining consumes the server's actual chant lines. Skip missed lines
    // rather than playing a burst on a slow frame. Steering is a soft intake.
    if (sustain) {
      const previous = charge.lastBeat;
      for (const line of beats ?? []) {
        if (line.actor_id === actor.id && line.cast_id?.startsWith("blue-sustain:" + field.id + ":")
            && Number.isSafeInteger(line.id)) charge.lastBeat = Math.max(charge.lastBeat, line.id);
      }
      if (charge.step && previous === charge.lastBeat) return true;
    }
    if (now < charge.next) return true;
    charge.next = now + (sustain ? .44 : .41);
    const first = charge.step++ === 0;
    if (first && performance.now() - this.lastInhale < 100) return true;
    this._play("air_inward", sustain ? .34 : first ? .39 : .22,
      sustain ? [.78, .85, .90, .81][charge.lastBeat % 4] : first ? .93 : 1.04, 0, charge);
    return true;
  }

  sync({ director, projectile_events, actors }) {
    const field = director?.limitless_orbs?.find(orb => orb.kind === "blue_persistent");
    const charging = this._chargeBlue(field, actors, director?.hud_chants);
    if (field?.id && field.id !== this.fieldId && !charging) this._inhale();
    this.fieldId = field?.id ?? null;

    // Both lists are server-sequenced histories; consume even while muted.
    // Never infer detonation from a disappearing orb (fusion and punches).
    for (const event of director?.blue_resolutions ?? []) {
      if (!Number.isSafeInteger(event.seq) || event.seq <= this.lastBlue) continue;
      this.lastBlue = event.seq;
      if (event.kind === "detonated") {
        this._play("air_inward", .58, 1.8);
        this._play("pressure_thud", .61, 1.18, .093);
      } else if (event.kind === "impact" || event.kind === "pierce") {
        this._play("pressure_thud", event.kind === "impact" ? .54 : .25, 1.29, .045);
      } else if (event.kind === "expired") {
        this._play("air_inward", .22, .83);
      }
    }
    for (const event of projectile_events ?? []) {
      if (event.skill !== "reversal_red" || !Number.isSafeInteger(event.seq) ||
          event.seq <= this.lastRed) continue;
      this.lastRed = event.seq;
      if (event.kind === "red_impact") {
        this._play("pressure_thud", .85, .91);
        this._play("air_outward", .51, .70, .013);
      } else if (event.kind === "red_pierce" && performance.now() - this.lastPierce > 65) {
        this.lastPierce = performance.now();
        this._play("pressure_thud", .27, 1.55);
      } else if (event.kind === "red_expire") {
        this._play("air_outward", .19, .84);
      }
      if (event.target_kind === "terrain" && (event.kind === "red_impact" || event.kind === "red_pierce")) {
        const breach = event.breach;
        const glass = Number(breach?.glass) > 0 ? Number(breach.glass) : 0;
        const wall = Number(breach?.wall) > 0 ? Number(breach.wall) : 0;
        if (glass > 0 || wall > 0) this._playBreachFoley(glass, wall, event.seq);
      }
    }
  }

  _getBreachNoiseBuffer(ctx) {
    if (typeof this.audio._makeNoiseBuffer === "function") {
      try {
        const buf = this.audio._makeNoiseBuffer(0.28);
        if (buf) return buf;
      } catch { /* Fall through to local cache if ctx lacks createBuffer. */ }
    }
    if (typeof ctx.createBuffer !== "function") return null;
    if (!this._breachNoiseBuf || this._breachNoiseCtx !== ctx) {
      const sampleRate = ctx.sampleRate || 22050;
      const len = Math.max(64, Math.floor(sampleRate * 0.28));
      const buf = ctx.createBuffer(1, len, sampleRate);
      const ch = buf.getChannelData?.(0);
      if (ch) {
        for (let i = 0; i < len; i += 1) {
          const v = Math.sin(i * 12.9898 + 0.5) * 43758.5453;
          ch[i] = (v - Math.floor(v)) * 2 - 1;
        }
      }
      this._breachNoiseBuf = buf;
      this._breachNoiseCtx = ctx;
    }
    return this._breachNoiseBuf;
  }

  _playBreachFoley(glass, wall, seed = 0) {
    const { ctx, muted, sfxBus } = this.audio;
    if (muted || !sfxBus || ctx?.state !== "running") return;
    if (typeof ctx.createBiquadFilter !== "function" || typeof ctx.createOscillator !== "function") return;
    const nowMs = performance.now();
    if (nowMs - (this.lastBreachAudioMs ?? -Infinity) < 75) return;
    this.lastBreachAudioMs = nowMs;

    const now = ctx.currentTime;
    const jitter = (salt, spread = 0.07) => {
      const x = Math.sin((Number(seed) || 0) * 12.9898 + salt * 78.233) * 43758.5453;
      const u = x - Math.floor(x);
      return 1 + (u * 2 - 1) * spread;
    };
    const track = node => {
      this.live.add(node);
      node.onended = () => { this.live.delete(node); };
      return node;
    };
    const noiseBuf = typeof ctx.createBufferSource === "function" ? this._getBreachNoiseBuffer(ctx) : null;
    const playFilteredNoise = (type, f0, f1, q, delay, dur, peak, attack = 0.006) => {
      if (!noiseBuf) return;
      const t = now + delay;
      const src = track(ctx.createBufferSource());
      src.buffer = noiseBuf;
      const filter = ctx.createBiquadFilter();
      filter.type = type;
      filter.Q.value = q;
      filter.frequency.setValueAtTime(f0, t);
      if (f1 != null) filter.frequency.exponentialRampToValueAtTime(f1, t + Math.max(0.01, dur - 0.01));
      const gain = ctx.createGain();
      gain.gain.setValueAtTime(0.001, t);
      gain.gain.linearRampToValueAtTime(Math.max(0.002, peak), t + attack);
      gain.gain.exponentialRampToValueAtTime(0.001, t + dur);
      src.connect(filter).connect(gain).connect(sfxBus);
      src.start(t);
      src.stop(t + dur + 0.01);
    };
    const playTone = (type, f0, f1, delay, dur, peak, attack = 0.004) => {
      const t = now + delay;
      const osc = track(ctx.createOscillator());
      osc.type = type;
      osc.frequency.setValueAtTime(f0, t);
      if (f1 != null) osc.frequency.exponentialRampToValueAtTime(f1, t + Math.max(0.01, dur - 0.005));
      const gain = ctx.createGain();
      gain.gain.setValueAtTime(0.001, t);
      gain.gain.linearRampToValueAtTime(Math.max(0.002, peak), t + attack);
      gain.gain.exponentialRampToValueAtTime(0.001, t + dur);
      osc.connect(gain).connect(sfxBus);
      osc.start(t);
      osc.stop(t + dur + 0.01);
    };

    if (wall > 0) {
      const w = Math.min(1, 0.45 + 0.55 * Math.min(1, wall / 20));
      playFilteredNoise("bandpass", 1350 * jitter(1), 420 * jitter(2), 1.3, 0, 0.13, 0.16 * w, 0.005);
      playFilteredNoise("bandpass", 780 * jitter(3), 260 * jitter(4), 0.9, 0.075, 0.22, 0.08 * w, 0.015);
      playTone("triangle", 118 * jitter(5), 44 * jitter(6), 0, 0.095, 0.09 * w, 0.005);
    }
    if (glass > 0) {
      const g = Math.min(1, 0.45 + 0.55 * Math.min(1, glass / 16));
      playFilteredNoise("highpass", 4200 * jitter(7), null, 0.8, 0, 0.11, 0.11 * g, 0.004);
      const tinkles = [
        [0.025, 4900, 0.052, 0.050],
        [0.080, 3450, 0.075, 0.042],
        [0.160, 5350, 0.048, 0.035],
      ];
      tinkles.forEach(([delay, freq, dur, peak], idx) => {
        const f = Math.min(5900, Math.max(2900, freq * jitter(10 + idx, 0.07)));
        playTone("sine", f, null, delay, dur, peak * g, 0.003);
      });
    }
  }
}
