import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";

registerHooks({
  resolve(s, c, next) {
    return s === "three"
      ? { url: new URL("../vendor/three/build/three.module.min.js", import.meta.url).href, shortCircuit: true }
      : next(s, c);
  },
});

globalThis.window ??= { addEventListener() {} };

const { Scene } = await import("three");
const { BreachDestructionFx } = await import("../breach_destruction_fx.js");
const { AnimeAudioSynth } = await import("../anime_audio.js");

function makeEvent(overrides = {}) {
  return {
    seq: 1,
    id: "r1",
    skill: "reversal_red",
    kind: "red_impact",
    target_kind: "terrain",
    point: [2, 2.5, 5],
    dir: [0, 0, 1],
    breach: { glass: 12, wall: 18, floor_y: 0 },
    ...overrides,
  };
}

function makeParam() {
  return {
    value: 0,
    setValueAtTime() {},
    linearRampToValueAtTime() {},
    exponentialRampToValueAtTime() {},
    setTargetAtTime() {},
  };
}

function setupFullAudio() {
  const audio = new AnimeAudioSynth();
  const sampleVoices = [];
  const noiseVoices = [];
  const oscVoices = [];
  const filters = [];

  audio.ctx = {
    state: "running",
    currentTime: 1,
    sampleRate: 22050,
    createBuffer(channels, length, sampleRate) {
      const data = new Float32Array(length);
      return { channels, length, sampleRate, getChannelData: () => data };
    },
    createBufferSource() {
      const node = {
        buffer: null,
        playbackRate: makeParam(),
        stopped: false,
        onended: null,
        connect(target) { return target; },
        start(t) {
          this.startTime = t;
          if (typeof this.buffer === "string") sampleVoices.push(this);
          else noiseVoices.push(this);
        },
        stop() { this.stopped = true; },
      };
      return node;
    },
    createBiquadFilter() {
      const node = {
        type: "",
        Q: makeParam(),
        frequency: makeParam(),
        connect(target) { return target; },
      };
      filters.push(node);
      return node;
    },
    createOscillator() {
      const node = {
        type: "",
        frequency: makeParam(),
        stopped: false,
        onended: null,
        connect(target) { return target; },
        start(t) { this.startTime = t; oscVoices.push(this); },
        stop() { this.stopped = true; },
      };
      return node;
    },
    createGain() {
      return { gain: makeParam(), connect(target) { return target; } };
    },
  };
  audio.sfxBus = audio.master = {};
  const fx = audio.orbFoley;
  fx.buffers = new Map(["air_inward", "air_outward", "pressure_thud"].map(k => [k, Promise.resolve(k)]));
  return { audio, fx, sampleVoices, noiseVoices, oscVoices, filters };
}

test("BreachDestructionFx ignores red_expire, non-reversal_red, missing breach, and zero counts", () => {
  const scene = new Scene();
  const fx = new BreachDestructionFx(scene);

  fx.sync([
    makeEvent({ seq: 1, kind: "red_expire" }),
    makeEvent({ seq: 2, skill: "lapse_blue" }),
    makeEvent({ seq: 3, breach: undefined }),
    makeEvent({ seq: 4, breach: { glass: 0, wall: 0, floor_y: 0 } }),
  ]);
  fx.update(0.04);

  const d = fx.diagnostics;
  assert.equal(d.breaches, 0);
  assert.equal(d.glassEvents, 0);
  assert.equal(d.wallEvents, 0);
  assert.equal(d.active.flash, 0);
  assert.equal(d.active.glass, 0);
  assert.equal(d.active.rubble, 0);
  assert.equal(d.active.dust, 0);
  assert.equal(d.drawCalls, 0);
});

test("BreachDestructionFx glass-only breach activates flash + glass + dust and keeps rubble at 0", () => {
  const scene = new Scene();
  const fx = new BreachDestructionFx(scene);

  fx.sync([makeEvent({ seq: 1, kind: "red_pierce", breach: { glass: 12, wall: 0, floor_y: 0 } })]);
  fx.update(0.04);

  const d = fx.diagnostics;
  assert.equal(d.breaches, 1);
  assert.equal(d.glassEvents, 1);
  assert.equal(d.wallEvents, 0);
  assert.ok(d.active.flash > 0);
  assert.ok(d.active.glass > 0);
  assert.ok(d.active.dust > 0);
  assert.equal(d.active.rubble, 0);
});

test("BreachDestructionFx wall-only breach activates flash + rubble + dust and keeps glass at 0", () => {
  const scene = new Scene();
  const fx = new BreachDestructionFx(scene);

  fx.sync([makeEvent({ seq: 1, kind: "red_impact", breach: { glass: 0, wall: 18, floor_y: 0 } })]);
  fx.update(0.04);

  const d = fx.diagnostics;
  assert.equal(d.breaches, 1);
  assert.equal(d.glassEvents, 0);
  assert.equal(d.wallEvents, 1);
  assert.ok(d.active.flash > 0);
  assert.ok(d.active.rubble > 0);
  assert.ok(d.active.dust > 0);
  assert.equal(d.active.glass, 0);
});

test("BreachDestructionFx mixed breach activates all 4 airborne layers and settles near floor_y", () => {
  const scene = new Scene();
  const fx = new BreachDestructionFx(scene);

  fx.sync([makeEvent({ seq: 1, point: [2, 2.5, 5], breach: { glass: 12, wall: 18, floor_y: 0 } })]);
  fx.update(0.04);

  const initial = fx.diagnostics;
  assert.ok(initial.active.flash > 0);
  assert.ok(initial.active.glass > 0);
  assert.ok(initial.active.rubble > 0);
  assert.ok(initial.active.dust > 0);

  for (let i = 0; i < 40; i += 1) {
    fx.update(0.04);
  }

  const settled = fx.diagnostics;
  assert.ok(settled.active.settledRubble > 0);
  assert.ok(settled.active.settledGlass > 0);
});

test("BreachDestructionFx reconnect reset advances seq watermark so history never replays", () => {
  const scene = new Scene();
  const fx = new BreachDestructionFx(scene);
  const history = [makeEvent({ seq: 4 }), makeEvent({ seq: 8 })];

  fx.reset(history);
  fx.sync(history);
  fx.update(0.04);
  assert.equal(fx.diagnostics.breaches, 0);

  fx.sync([...history, makeEvent({ seq: 9 })]);
  fx.update(0.04);
  assert.equal(fx.diagnostics.breaches, 1);
});

test("BreachDestructionFx stays strictly bounded across 30 rapid consecutive breaches", () => {
  const scene = new Scene();
  const fx = new BreachDestructionFx(scene);
  const events = Array.from({ length: 30 }, (_, i) =>
    makeEvent({
      seq: i + 1,
      id: `r${i + 1}`,
      point: [(i % 6) - 3, 2.2, i * 0.5],
      breach: { glass: 16, wall: 24, floor_y: 0 },
    })
  );

  fx.sync(events);
  fx.update(0.04);

  const d = fx.diagnostics;
  assert.equal(d.breaches, 30);
  assert.ok(d.drawCalls <= 4, `drawCalls ${d.drawCalls} > 4`);
  assert.ok(d.maxDrawCalls <= 4, `maxDrawCalls ${d.maxDrawCalls} > 4`);
  assert.ok(d.active.glass <= 180, `glass ${d.active.glass} > 180`);
  assert.ok(d.active.rubble <= 240, `rubble ${d.active.rubble} > 240`);
  assert.ok(d.active.dust <= 48, `dust ${d.active.dust} > 48`);
  assert.ok(d.active.flash <= 8, `flash ${d.active.flash} > 8`);
});

test("BreachDestructionFx dispose removes group from scene and is idempotent", () => {
  const scene = new Scene();
  const fx = new BreachDestructionFx(scene);
  assert.ok(scene.children.length > 0);

  fx.dispose();
  assert.equal(scene.children.length, 0);
  assert.doesNotThrow(() => fx.dispose());
  assert.equal(scene.children.length, 0);
});

test("OrbFoley breach synth fires only when breach glass/wall > 0 and stays silent otherwise", async () => {
  // Silent cases: red_expire, non-reversal_red, missing breach, zero breach counts
  {
    const { fx, noiseVoices, oscVoices, filters } = setupFullAudio();
    fx.sync({
      projectile_events: [
        makeEvent({ seq: 1, kind: "red_expire" }),
        makeEvent({ seq: 2, skill: "other" }),
        makeEvent({ seq: 3, breach: undefined }),
        makeEvent({ seq: 4, breach: { glass: 0, wall: 0 } }),
      ],
    });
    await Promise.resolve();
    assert.equal(noiseVoices.length, 0);
    assert.equal(oscVoices.length, 0);
    assert.equal(filters.length, 0);
  }

  // Wall-only breach
  {
    const { fx, noiseVoices, oscVoices, filters } = setupFullAudio();
    fx.sync({ projectile_events: [makeEvent({ seq: 1, breach: { glass: 0, wall: 18 } })] });
    await Promise.resolve();
    assert.equal(noiseVoices.length, 2); // crack + delayed grit
    assert.equal(oscVoices.length, 1);   // low masonry thump
    assert.equal(filters.length, 2);
    assert.equal(oscVoices[0].type, "triangle");
    fx.stop();
    assert.equal(noiseVoices[0].stopped, true);
    assert.equal(oscVoices[0].stopped, true);
  }

  // Glass-only breach
  {
    const { fx, noiseVoices, oscVoices, filters } = setupFullAudio();
    fx.sync({ projectile_events: [makeEvent({ seq: 1, kind: "red_pierce", breach: { glass: 12, wall: 0 } })] });
    await Promise.resolve();
    assert.equal(noiseVoices.length, 1); // highpass glass burst
    assert.equal(oscVoices.length, 3);   // 3 crystalline shard tinkles
    assert.equal(filters.length, 1);
    assert.equal(filters[0].type, "highpass");
    assert.ok(oscVoices.every(o => o.type === "sine"));
  }

  // Mixed breach
  {
    const { fx, noiseVoices, oscVoices, filters } = setupFullAudio();
    fx.sync({ projectile_events: [makeEvent({ seq: 1, breach: { glass: 12, wall: 18 } })] });
    await Promise.resolve();
    assert.equal(noiseVoices.length, 3);
    assert.equal(oscVoices.length, 4);
    assert.equal(filters.length, 3);
  }
});

test("presentation never turns a body receipt into a terrain breach, even with stray metadata", () => {
  const sceneFx = new BreachDestructionFx(new Scene());
  const { fx: audio, oscVoices, noiseVoices } = setupFullAudio();
  const events = [makeEvent({ target_kind: "actor" })];
  sceneFx.sync(events);
  audio.sync({ projectile_events: events });
  sceneFx.update(0.016);
  assert.deepEqual([sceneFx.diagnostics.breaches, oscVoices.length, noiseVoices.length], [0, 0, 0]);
});

test("idle, expired and reset pools are not scanned until the next genuine breach", () => {
  const fx = new BreachDestructionFx(new Scene());
  let reads = 0;
  for (const key of ["flashes", "glass", "rubble", "dust"]) {
    fx[key] = new Proxy(fx[key], { get(a, k, r) {
      if (typeof k === "string" && /^\d+$/.test(k)) reads++;
      return Reflect.get(a, k, r);
    } });
  }
  const assertIdle = () => {
    reads = 0; fx.update(1/60);
    assert.equal(reads, 0);
    assert.equal(fx.diagnostics.drawCalls, 0);
  };
  assertIdle();
  fx.sync([makeEvent({ seq: 11 })]); fx.update(0.016);
  assert.ok(fx.diagnostics.drawCalls > 0);
  for (let i = 0; i < 800; i++) fx.update(0.05);
  assertIdle();
  fx.sync([makeEvent({ seq: 12 })]); fx.update(0.016);
  assert.ok(fx.diagnostics.drawCalls > 0);
  fx.reset(); assertIdle();
});
