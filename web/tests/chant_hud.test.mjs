import assert from "node:assert/strict";
import { test } from "node:test";
import { collectChantCards, ChantHudState, chooseLocalMandarin, createChantSpeech } from "../chant_hud.js";

const G = "gojo_satoru", S = "ryomen_sukuna";
const roster = [{ id: "g", preset: G }, { id: "s", preset: S }];
function entry(id, caster_preset = G, phase = "line", text = "偏光", remaining = 1) {
  return { id, caster_preset, actor_id: caster_preset === G ? "g" : "s",
    cast_id: "cast-" + caster_preset, step: id, phase, text, remaining };
}
const mandarin = { lang: "zh-CN", localService: true };
const quiet = { lang: "zh-CN", localService: false };

test("simultaneous chants keep the newest active card under their own fighter", () => {
  const cards = collectChantCards([entry(3, G, "release", "虚式「茈」"), entry(1), entry(2,S), entry(4,S,"line","",0)], roster);
  assert.deepEqual([...cards], [
    [G,{ id:3, actor:"g", preset:G, phase:"release", text:"虚式「茈」" }],
    [S,{ id:2, actor:"s", preset:S, phase:"line", text:"偏光" }],
  ]);
  assert.equal(collectChantCards([entry(8), entry(11,S)], []).size, 0);
  assert.equal(collectChantCards([entry(8,"__proto__"), entry(11,G,"fake")], roster).size, 0);
  assert.equal(collectChantCards([entry(1,G,"line","x".repeat(900))], roster).get(G).text.length, 48);
});

test("only new authoritative steps become speech candidates and reconnect is silent", () => {
  const state = new ChantHudState();
  assert.deepEqual(state.update(undefined, roster).fresh, []);
  assert.deepEqual(state.update([entry(2), entry(3,S)], roster).fresh, []);
  assert.deepEqual(state.update([entry(2), entry(3,S), entry(4,S,"release")], roster).fresh.map(c=>c.id), [4]);
  assert.deepEqual(state.update([entry(4,S,"release")], roster).fresh, []);
  assert.equal(state.update([entry(3,S),entry(4,S,"release","结束",0)], roster).cards.size, 0);
  assert.deepEqual(state.update([], roster).fresh, []);
  state.reset();
  assert.deepEqual(state.update([entry(1)], roster).fresh, []);
  assert.deepEqual(state.update([entry(2)], roster).fresh.map(c=>c.id), [2]);
});

test("speech offers only a suitable local Mandarin voice", () => {
  assert.equal(chooseLocalMandarin([quiet, { lang:"zh-HK",localService:true }]), null);
  assert.equal(chooseLocalMandarin([{ lang:"zh-TW",localService:true }, mandarin]), mandarin);
  assert.equal(chooseLocalMandarin([{ lang:"ja-JP",localService:true }, { lang:"cmn-Hans-CN",localService:true }]).lang, "cmn-Hans-CN");
});

test("speech is opt-in, deduplicated by state, interruptible, and stale queues don't speak", () => {
  const started = [], sv = { stop: 0, voices: [mandarin] };
  const engine = {getVoices:()=>sv.voices, speak:u=>started.push(u), cancel:()=>sv.stop++};
  let elapsed = 0;
  class Utterance { constructor(text) { this.text = text; } }
  const speech = createChantSpeech({engine,Utterance, now:()=>elapsed});
  const state = new ChantHudState();
  function sync(...items) {
    const { cards,fresh } = state.update(items,roster);
    speech.sync(cards,fresh);
  }
  sync();
  sync(entry(1,G,"line","第一句"));
  assert.deepEqual(started, []);
  speech.setEnabled(true);
  sync(entry(1,G,"line","第一句"));
  assert.deepEqual(started, []);
  sync(entry(2,G,"line","第二句"),entry(3,S,"line","宿傩一句"));
  assert.deepEqual(started.map(u=>u.text), ["第二句"]);
  elapsed = 600; started[0].onend();
  assert.deepEqual(started.map(u=>u.text), ["第二句"]);
  sync(entry(4,G,"line","新的咏唱"));
  sync(entry(5,G,"interrupted","咏唱中断"));
  assert.deepEqual(started.map(u=>u.text), ["第二句", "新的咏唱"]);
  assert.equal(sv.stop, 1);
  sv.voices = [quiet];
  assert.equal(speech.setEnabled(true), false);
  assert.equal(createChantSpeech().setEnabled(true), false);
});
