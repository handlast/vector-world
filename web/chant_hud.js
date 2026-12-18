const FIGHTERS = Object.freeze({
  gojo_satoru: { name: "五条悟" },
  ryomen_sukuna: { name: "两面宿傩" },
});
const PHASE_LABEL = Object.freeze({ line: "咏唱", release: "术式", interrupted: "中断" });
const owns = (obj, key) => Object.hasOwn(obj, key);

export function collectChantCards(records, actors) {
  const out = new Map();
  if (!Array.isArray(records)) return out;
  const roster = Array.isArray(actors) ? new Map(actors.flatMap(a =>
    typeof a?.id === "string" ? [[a.id, a.preset]] : []
  )) : null;
  for (const item of records) {
    if (!item || !Number.isSafeInteger(item.id) || item.id < 1
      || typeof item.actor_id !== "string" || !owns(FIGHTERS, item.caster_preset)
      || !owns(PHASE_LABEL, item.phase) || !Number.isFinite(item.remaining) || item.remaining <= 0
      || (roster && roster.get(item.actor_id) !== item.caster_preset)
      || typeof item.text !== "string") continue;
    const text = [...item.text.replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, " ").trim()].slice(0, 48).join("");
    if (!text || (out.get(item.caster_preset)?.id ?? 0) >= item.id) continue;
    out.set(item.caster_preset, {
      id: item.id, actor: item.actor_id, preset: item.caster_preset, phase: item.phase, text,
    });
  }
  return out;
}

// The feed contains recent events, not just new events. First packets and
// reset packets may restore the cards, but must never replay their speech.
export class ChantHudState {
  reset() {
    this.initialized = false;
    this.seen = 0;
    this.latestPerFighter = new Map();
  }
  constructor() { this.reset(); }
  update(records, actors) {
    if (!Array.isArray(records)) return { cards: new Map(), fresh: [] };
    const cards = collectChantCards(records, actors);
    for (const [preset, card] of cards) {
      if (card.id < (this.latestPerFighter.get(preset) ?? 0)) cards.delete(preset);
      else this.latestPerFighter.set(preset, card.id);
    }
    const visible = [...cards.values()];
    const max = Math.max(this.seen, ...visible.map(c => c.id));
    const fresh = this.initialized ? visible.filter(c => c.id > this.seen).sort((a, b) => a.id - b.id) : [];
    this.seen = max;
    this.initialized = true;
    return { cards, fresh };
  }
}

export function chooseLocalMandarin(voices) {
  const found = [...(voices || [])].filter(v => v?.localService === true
    && /^(?:zh(?:$|[-_]CN\b|[-_]TW\b|[-_]Hans\b|[-_]Hant\b)|cmn(?:$|[-_]))/i.test(v.lang));
  return found.find(v => /^(?:zh|cmn)[-_](?:CN|Hans)\b/i.test(v.lang)) ?? found[0] ?? null;
}

export function createChantSpeech({ engine, Utterance, now = () => performance.now(), onSpeaking = () => {} } = {}) {
  let enabled = false, active = null, cards = new Map();
  const pending = new Map();
  const available = () => typeof Utterance === "function" && engine && typeof engine.getVoices === "function"
    ? chooseLocalMandarin(engine.getVoices()) : null;
  function stop() {
    pending.clear();
    if (!active) return;
    active = null; // ignore the stale onend callback after cancel()
    onSpeaking(null);
    engine.cancel();
  }
  function pump() {
    if (!enabled || active) return;
    const primary = available();
    if (!primary) return;
    for (const [preset, entry] of pending) {
      pending.delete(preset);
      if (cards.get(preset)?.id !== entry.card.id || now() - entry.queued > 450) continue;
      const { card } = entry;
      // Prefer two distinct local voices in the same language, never a
      // remote voice. A single-voice system still distinguishes the pitches.
      const voice = card.preset === "ryomen_sukuna"
        ? engine.getVoices().find(v => v?.localService === true && v.lang === primary.lang
            && (v.voiceURI || v.name) !== (primary.voiceURI || primary.name)) ?? primary
        : primary;
      const message = new Utterance(card.text);
      message.voice = voice;
      message.lang = voice.lang;
      message.volume = 0.72;
      message.rate = 1.18;
      message.pitch = card.preset === "ryomen_sukuna" ? .85 : 1;
      active = { card, message };
      onSpeaking(card.preset);
      const end = () => {
        if (active?.message !== message) return;
        active = null;
        onSpeaking(null);
        pump();
      };
      message.onend = message.onerror = end;
      try { engine.speak(message); } catch { end(); }
      break;
    }
  }
  return {
    available,
    get enabled() { return enabled; },
    setEnabled(value) {
      enabled = Boolean(value && available());
      if (!enabled) stop();
      return enabled;
    },
    reset() { stop(); cards = new Map(); },
    sync(next, fresh) {
      cards = next;
      if (!enabled) return;
      // A late syllable must not continue over a new line/release. Switching
      // cameras alone is not a new event and must never replay or revoice it.
      if (active && cards.get(active.card.preset)?.id !== active.card.id) {
        active = null;
        onSpeaking(null);
        engine.cancel();
      }
      for (const card of fresh) {
        if (card.phase === "interrupted") pending.delete(card.preset);
        else pending.set(card.preset, { card, queued: now() });
      }
      pump();
    },
  };
}

// Each page-margin stays outside the centre crosshair. An on-screen opponent's
// lettering tracks their chest; a POV caster/offscreen actor uses a named margin
// rather than making a false world-space marker behind the camera.
export function chantPlacement(preset, point, w, h, both) {
  const gojo = preset === "gojo_satoru";
  const seen = point?.visible && Number.isFinite(point.x) && Number.isFinite(point.y);
  const left = both || !seen || point.local ? gojo : point.x < .5;
  const gap = Math.min(35, Math.max(18, w * .035));
  const pad = Math.max(10, Math.min(26, w*.035));
  const columns = Math.min(288, w*.5-gap-pad);
  const x = left ? Math.min(w*.5-gap-columns,Math.max(pad,(seen?point.x*w:0)-columns*.96))
    : Math.min(w-pad-columns,Math.max(w*.5+gap,(seen?point.x*w:w)+8));
  const y = seen ? point.y*h - Math.min(60,h*.10) : (gojo ? .37 : .44)*h;
  return { x:Math.round(x), y:Math.round(Math.max(h*.31,Math.min(h*(w<600 ? .48 : .62),y))), w:Math.round(columns), left };
}

export function createChantHud(doc = document, host = doc.defaultView) {
  const state = new ChantHudState();
  const nodes = new Map();
  const speech = createChantSpeech({
    engine: host?.speechSynthesis, Utterance: host?.SpeechSynthesisUtterance,
    onSpeaking(speaker) {
      for (const [preset, node] of nodes) node.region.classList.toggle("is-speaking", preset === speaker);
    },
  });
  let firstPerson = false, povId = "";
  if (!doc.querySelector("link[data-chant-hud-style]")) {
    const style = doc.createElement("link");
    style.rel = "stylesheet";
    style.href = new URL("./chant_hud.css", import.meta.url).href;
    style.dataset.chantHudStyle = "";
    doc.head.append(style);
  }
  const stage = doc.createElement("div");
  stage.className = "manga-chant-stage";
  doc.body.append(stage);
  for (const [preset, { name }] of Object.entries(FIGHTERS)) {
    const region = doc.createElement("div");
    region.className = "fighter-chant-slot";
    region.id = `chant-hud-${preset}`;
    region.setAttribute("role", "status");
    region.setAttribute("aria-live", "polite");
    region.setAttribute("aria-atomic", "true");
    region.setAttribute("aria-label", `${name}的咏唱与术式`);
    stage.append(region);
    const fighter = preset === "gojo_satoru" ? "gojo" : "sukuna";
    nodes.set(preset, { region, id: 0, heading: doc.querySelector(`.fighter.${fighter} .fighter-name`) });
  }
  const button = doc.createElement("button");
  button.id = "chant-voice-btn";
  button.className = "chant-voice-toggle";
  button.type = "button";
  button.setAttribute("aria-label", "咏唱语音");
  doc.querySelector(".status-strip")?.append(button);
  function refreshToggle() {
    const supported = Boolean(speech.available());
    if (!supported && speech.enabled) speech.setEnabled(false);
    button.disabled = !supported;
    button.setAttribute("aria-pressed", String(speech.enabled));
    button.title = supported ? "开关本机中文朗读，不影响字幕" : "未检测到本机中文语音，字幕仍可使用";
    button.textContent = supported ? `咏唱 ${speech.enabled ? "有声" : "静音"}` : "咏唱 · 字幕";
  }
  button.addEventListener("click", () => { speech.setEnabled(!speech.enabled); refreshToggle(); });
  button.addEventListener("keydown", e => e.stopPropagation());
  host?.speechSynthesis?.addEventListener?.("voiceschanged", refreshToggle);
  refreshToggle();

  function markPerspective(node) {
    // Never infer the speaker from the view. Both sides may chant at once.
    if (!firstPerson || !node.card || !povId) delete node.region.dataset.pov;
    else node.region.dataset.pov = node.card.actor === povId ? "本视角" : "对手";
  }

  function render(cards) {
    for (const [preset, node] of nodes) {
      const next = cards.get(preset);
      if ((next?.id ?? 0) === node.id) continue;
      node.id = next?.id ?? 0;
      node.card = next;
      markPerspective(node);
      if (!next) { node.region.replaceChildren(); continue; }
      const card = doc.createElement("div");
      card.className = `fighter-chant-card fighter-chant-card--${next.phase}`;
      card.dataset.phase = next.phase;
      const phase = doc.createElement("span");
      phase.className = "fighter-chant-phase";
      phase.textContent = FIGHTERS[preset].name + " ／ " + PHASE_LABEL[next.phase];
      const words = doc.createElement("span");
      words.className = "fighter-chant-words";
      words.textContent = next.text;
      card.append(phase, words);
      node.region.replaceChildren(card);
    }
  }
  return {
    // The O spectator and P player share a first-person sightline. G and
    // auto-follow only switch labels, not the actor-bound live regions.
    setView(mode, actorId = "") {
      const fps = mode === "player" || mode === "spectate";
      if (fps === firstPerson && actorId === povId) return;
      const move = firstPerson !== fps;
      firstPerson = fps;
      povId = actorId;
      for (const node of nodes.values()) {
        markPerspective(node);
        if (!move) continue;
        node.position = null;
        node.region.removeAttribute("style");
        (firstPerson ? node.heading ?? stage : stage).append(node.region);
      }
    },
    place(project, width, height) {
      if (firstPerson) return;
      const both = [...nodes.values()].every(n=>n.card);
      for (const [preset,node] of nodes) {
        if (!node.card) continue;
        const pos=chantPlacement(preset,project(preset,node.card.actor),width,height,both);
        const signature=pos.x+":"+pos.y+":"+pos.w+":"+pos.left;
        if(node.position===signature) continue;
        node.position=signature;
        node.region.style.transform=`translate3d(${pos.x}px,${pos.y}px,0)`;
        node.region.style.width=pos.w+"px";
        node.region.dataset.side=pos.left?"left":"right";
      }
    },
    update(records, actors) {
      doc.body.classList.toggle("chant-hud-authoritative", Array.isArray(records));
      const { cards, fresh } = state.update(records, actors);
      render(cards);
      speech.sync(cards, fresh);
    },
    reset() {
      state.reset();
      speech.reset();
      render(new Map());
    },
    dispose() {
      this.reset();
      this.setView("cinematic");
      doc.body.classList.remove("chant-hud-authoritative");
      stage.remove();
      button.remove();
      host?.speechSynthesis?.removeEventListener?.("voiceschanged", refreshToggle);
    },
  };
}
