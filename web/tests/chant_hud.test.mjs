import assert from "node:assert/strict";
import { test } from "node:test";
import { createChantHud, collectChantCards, ChantHudState, chooseLocalMandarin, createChantSpeech } from "../chant_hud.js";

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

test("manga captions sit beside the speaking actor, not across the reticle or in the fighter HUD",async()=>{
  const {chantPlacement}=await import('../chant_hud.js');
  for(const [w,h] of [[1280,720],[420,790],[320,530]]){
    for(const point of [{visible:true,x:.12,y:.4},{visible:true,x:.86,y:.84},{local:true},null]){
      const a=chantPlacement(G,point,w,h,false), b=chantPlacement(S,point,w,h,true);
      assert.ok(a.x>=0 && a.x+a.w<=w && a.y>0 && a.y<h);
      assert.ok(a.x+a.w<=w/2-16 || a.x>=w/2+16);
      assert.equal(b.left,false);
      assert.ok(chantPlacement(G,point,w,h,true).x+chantPlacement(G,point,w,h,true).w<b.x);
    }
    assert.equal(chantPlacement(G,{visible:true,x:.89,y:.7},w,h,false).left,false);
  }
});

// The two named live regions move as single units; no copy of an utterance
// should be spoken again when the watched actor changes mid-chant.
test("O and P use the actual caster's header; a mid-chant G switch only changes POV labels", () => {
  class Element {
    dataset = {};
    style = {};
    children = [];
    classList = { toggle() {}, remove() {} };
    setAttribute() {}
    addEventListener() {}
    removeAttribute(name) { if (name === "style") this.style = {}; }
    append(...kids) {
      for (const kid of kids) {
        if (kid.parent) kid.parent.children = kid.parent.children.filter(k => k !== kid);
        this.children.push(kid);
        kid.parent = this;
      }
    }
    replaceChildren(...kids) { this.children = []; this.append(...kids); }
  }
  const gojo = new Element(), sukuna = new Element();
  const doc = {
    body: new Element(), head: new Element(), createElement: () => new Element(),
    querySelector: selector => ({ ".fighter.gojo .fighter-name": gojo, ".fighter.sukuna .fighter-name": sukuna })[selector],
  };
  const hud = createChantHud(doc, {});
  const stage = doc.body.children[0];
  const events = [entry(1,G,"release","术式反转「赫」"),entry(2,S,"line","龙鳞")];
  hud.update(events, roster);
  hud.place(() => ({ visible:true, x:.5, y:.5 }), 1440, 810);
  assert.equal(stage.children.length, 2);
  assert.ok(stage.children.every(r => r.style.transform));
  hud.setView("spectate","s");
  hud.place(() => assert.fail("AI POV should never project a balloon"), 1440, 810);
  const [g] = gojo.children, [s] = sukuna.children;
  const [red] = g.children, [scales] = s.children;
  assert.deepEqual([stage.children.length, g.style.transform, s.style.transform], [0, undefined, undefined]);
  assert.deepEqual([g.dataset.pov,s.dataset.pov],["对手","本视角"]);
  assert.deepEqual([red.children[1].textContent,scales.children[1].textContent],["术式反转「赫」","龙鳞"]);
  hud.setView("spectate","g");
  hud.update(events,roster);
  assert.deepEqual([g.dataset.pov,s.dataset.pov],["本视角","对手"]);
  hud.setView("player","s");
  hud.place(() => assert.fail("player POV should never project a balloon"), 640, 400);
  assert.deepEqual([g.dataset.pov,s.dataset.pov],["对手","本视角"]);
  assert.equal(g.children[0],red);
  assert.equal(s.children[0],scales);
  hud.setView("cinematic");
  assert.deepEqual([stage.children.length,gojo.children.length,sukuna.children.length], [2,0,0]);
  assert.equal(g.dataset.pov, undefined);
  hud.place(() => null, 1440, 810);
  assert.ok(stage.children.every(r => r.style.transform));
});

test("local speech follows the event speaker, cancels replaced lines and ignores late callbacks", () => {
  const first = {...mandarin, name:"A"}, second = {...mandarin,name:"B"};
  const started = [], speaking = [];
  let cancels = 0;
  const engine = {
    getVoices: () => [first,{...quiet,name:"remote"},second],
    speak: utterance => started.push(utterance), cancel: () => cancels++,
  };
  const voice = createChantSpeech({engine,Utterance:class {constructor(text) { this.text=text; }},
    now:()=>0, onSpeaking: preset=>speaking.push(preset)});
  const state = new ChantHudState();
  const sync = (...events) => {
    const {cards,fresh} = state.update(events,roster);
    voice.sync(cards,fresh);
  };
  voice.setEnabled(true);
  sync();
  sync({...entry(1,G), actor_id:"s"});
  assert.equal(started.length,0);
  const scales = entry(3,S,"line","龙鳞"), red = entry(4,G,"release","术式反转「赫」");
  sync(entry(2,G,"line","光之柱"),scales);
  sync(red,scales);
  assert.equal(cancels,1);
  started[0].onend();
  assert.equal(started.length,2);
  started[1].onend();
  assert.deepEqual(started.map(u => [u.text,u.voice.name]), [["光之柱","A"],["龙鳞","B"],["术式反转「赫」","A"]]);
  assert.deepEqual(speaking,[G,null,S,null,G]);
  voice.reset();
  assert.equal(speaking.at(-1),null);
});
