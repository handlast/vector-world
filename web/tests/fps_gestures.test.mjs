import test from "node:test";
import assert from "node:assert/strict";
import { FpsWatchGestures, preferredDuelist } from "../fps_gestures.js";

const gojo = { id: "g", preset: "gojo_satoru" };
const sukuna = { id: "s", preset: "ryomen_sukuna" };
const beast = { id: "m", preset: "mahoraga" };
const cast = (actor, skill, remaining, id = skill) => ({ ...actor, skill_windup: { id, skill, remaining } });
const snapshot = (tick, actors, more = {}) => ({ tick, scene_id: "arena", actors, ...more });
const sample = (watch, id) => watch.forActor(id);

test("concurrent windups are actor-specific; telemetry takes precedence over the shared chant", () => {
  const watch = new FpsWatchGestures();
  const getActors = (a, b) => [cast(gojo, "lapse_blue", a), cast(sukuna, "dismantle", b)];
  const more = { director: { chant: { caster_id: "g", skill: "reversal_red", progress: 0.9 } } };
  watch.sync(snapshot(1, getActors(1, 2), more));
  watch.sync(snapshot(2, getActors(0.75, 1), more));
  assert.deepEqual(sample(watch, "g"), { name: "sign_blue", progress: 0.25, stage: "windup" });
  assert.deepEqual(sample(watch, "s"), { name: "sign_dismantle", progress: 0.5, stage: "windup" });
  assert.equal(watch.choose(getActors(0.75, 1), "s", true).id, "s", "simultaneous casts don't oscillate");
});

test("a new cast ID resets the progress, and idle never replays a stale sign", () => {
  const watch = new FpsWatchGestures();
  watch.sync(snapshot(1, [cast(gojo, "hollow_purple", 1, "v1")]));
  watch.sync(snapshot(2, [cast(gojo, "hollow_purple", 0.2, "v1")]));
  assert.equal(sample(watch, "g").progress, 0.8);
  watch.sync(snapshot(3, [cast(gojo, "hollow_purple", 0.7, "v2")]));
  assert.equal(sample(watch, "g").progress, 0);
  watch.sync(snapshot(4, [gojo]));
  assert.equal(sample(watch, "g"), null);
  assert.equal(watch.windups.size, 0);
});

test("auto-view follows the caster, manual watch lock and manual preset are separate", () => {
  const watch = new FpsWatchGestures();
  const actors = [gojo, cast(sukuna, "fuga_flame", 0.8), beast];
  watch.sync(snapshot(1, actors));
  assert.equal(watch.choose(actors, "g", true).id, "s");
  assert.equal(watch.choose(actors, "g", false).id, "g");
  const controlled = [{ ...sukuna, player_controlled: true }, gojo, beast];
  watch.sync(snapshot(2, controlled));
  assert.equal(sample(watch, "s"), null);
  assert.equal(watch.choose(controlled, "s", false).id, "g");
  assert.equal(preferredDuelist(controlled, "s").id, "s");
  assert.equal(watch.choose([beast], "m", true), null);
});

test("older snapshots can use the correct actor's chant; release does not restart a windup", () => {
  const watch = new FpsWatchGestures();
  watch.sync(snapshot(1, [gojo, sukuna], { director: {
    chant: { caster_id: "s", skill: "malevolent_shrine", progress: 0.7 },
  } }));
  assert.equal(sample(watch, "g"), null);
  assert.equal(sample(watch, "s").name, "sign_shrine_seal");
  watch.sync(snapshot(2, [gojo, sukuna], { director: {
    chant: { caster_id: "s", skill: "malevolent_shrine", progress: 1, released: true },
    actor_actions: { s: { action: "cast_shrine_seal_release", progress: 0 } },
  } }));
  assert.deepEqual(sample(watch, "s"), { name: "sign_shrine_seal", progress: 0, stage: "release" });
});

test("spectator hand timing uses authoritative duration and release outside the director, never stale after a hit", () => {
  const watch = new FpsWatchGestures();
  const cleave = { id:"c1",skill:"cleave",duration:.4,remaining:.1 };
  const winding = { ...sukuna, skill_windup: cleave };
  watch.sync(snapshot(1, [winding]));
  assert.deepEqual(sample(watch,"s"), {name:"sign_cleave",stage:"windup",progress:.75});
  const releasing = {...winding,skill_release:{...cleave,duration:.2}};
  watch.sync(snapshot(2,[releasing]));
  assert.deepEqual(sample(watch,"s"), {name:"sign_cleave",stage:"release",progress:.5});
  watch.sync(snapshot(3,[{...releasing,pose:"hit_heavy"}]));
  assert.equal(sample(watch,"s"),null);
});

test("instantaneous domain open yields only a brief owner-bound sign", () => {
  const watch = new FpsWatchGestures();
  watch.sync(snapshot(1, [gojo, sukuna], { domains: [
    { owner: "g", id: "unlimited_void", age: 0.2 },
    { owner: "s", id: "malevolent_shrine", age: 1.3 },
  ] }));
  assert.equal(sample(watch, "s"), null);
  assert.equal(sample(watch, "g").name, "sign_void_seal");
  assert.equal(sample(watch, "g").stage, "open");
  watch.sync(snapshot(2, [gojo, sukuna], { domains: [{ owner: "g", id: "unlimited_void", age: 0.55 }] }));
  assert.equal(sample(watch, "g"), null);
});

test("scene or reset tick restarts progress and wrong-preset skills remain idle", () => {
  const watch = new FpsWatchGestures();
  watch.sync(snapshot(10, [cast(gojo, "black_flash", 0.9), cast(sukuna, "unlimited_void", 1)]));
  watch.sync(snapshot(11, [cast(gojo, "black_flash", 0.1), cast(sukuna, "unlimited_void", 0.2)]));
  assert.equal(sample(watch, "s"), null);
  assert.ok(sample(watch, "g").progress > 0.8);
  watch.sync(snapshot(3, [cast(gojo, "black_flash", 0.1)]));
  assert.equal(sample(watch, "g").progress, 0);
  watch.sync(snapshot(4, [cast(gojo, "black_flash", 0.05)], { scene_id: "new" }));
  assert.equal(sample(watch, "g").progress, 0);
});
