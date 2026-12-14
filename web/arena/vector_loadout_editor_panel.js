import { skillPixelMarkup } from "/skill_pixel_icons.js";
// The panel edits validated server plans; it never touches damage or geometry.
const el = document.createElement("details");
el.id = "vector-loadout-panel";
el.style.cssText = "position:fixed;z-index:40;right:12px;bottom:82px;max-width:calc(100vw - 24px);color:#e8edf8;font:13px system-ui;background:#101929;border:1px solid #385b75;border-radius:12px;box-shadow:0 8px 30px #0008";
el.innerHTML = `<summary style="padding:10px 14px;cursor:pointer">向量技能装配 · 实验</summary>
<form style="width:min(342px,calc(100vw - 30px));padding:0 12px 12px;display:grid;gap:8px">
<div>先选角色与槽位，再选载体和修饰。玩家与 Boss 发射同一种已校验投射物。</div>
<label>角色 <select name="actor" aria-label="装配角色"></select></label>
<label>槽位 <select name="slot" aria-label="装配槽位"></select></label>
<label>载体 <select name="carrier" aria-label="技能载体"></select> <span data-carrier-icon></span></label>
<fieldset style="margin:0;padding:6px;border:1px solid #385b75"><legend>修饰模块</legend><div data-mods style="display:grid"></div></fieldset>
<div style="display:flex;gap:6px"><button type="submit">装入</button><button type="button" data-cast>测试施放</button><button type="button" data-clear>清空槽位</button></div>
<output aria-live="polite" style="min-height:2em;white-space:normal">等待引擎</output>
<small data-terminal aria-live="polite"></small>
</form>`;
const styles = document.createElement("style");
styles.textContent = `
#vector-loadout-panel button,#vector-loadout-panel select {
  color:#e8f0ff;background:#202e42;border:1px solid #4e6b87;border-radius:6px;padding:4px 8px;font:inherit
}
#vector-loadout-panel button { cursor:pointer; }
#vector-loadout-panel :focus-visible { outline:2px solid #83d4ff;outline-offset:2px; }
#vector-loadout-panel[open] form { max-height: min(460px, 65vh);overflow:auto; }
`;
document.head.append(styles);
document.body.append(el);
const form = el.querySelector("form"), actor = form.elements.actor, slot = form.elements.slot;
const carrier = form.elements.carrier, mods = el.querySelector("[data-mods]"), status = el.querySelector("output");
const carrierIcon = el.querySelector("[data-carrier-icon]");
const updateCarrierIcon = () => { carrierIcon.innerHTML = skillPixelMarkup(carrier.value); };
carrier.addEventListener("change", updateCarrierIcon);
const terminalLine = el.querySelector("[data-terminal]");
let sourceCatalog, rosterKey = "", pending = null, lastRequest = null;
const localNames = {gojo_satoru:"五条悟", ryomen_sukuna:"宿傩", mahoraga:"魔虚罗", merged_beast_agito:"颚吐"};
const labelSlot = {LMB:"左键",RMB:"右键"};
const arena = () => window.__ANIME_ARENA__;
function selectOptions(select, values) {
  const previous = select.value;
  select.replaceChildren(...values.map(([id,label]) => new Option(label, id)));
  if (values.some(([id]) => id === previous)) select.value = previous;
}
function tick() {
  if (!el.open) return;
  const state = arena()?.state, catalog = state?.loadout_catalog;
  if (!catalog) return;
  if (!sourceCatalog) {
    sourceCatalog = catalog;
    selectOptions(slot, catalog.slots.map(id => [id,labelSlot[id] || id]));
    selectOptions(carrier, catalog.carriers.map(({id,label}) => [id,label]));
    updateCarrierIcon();
    mods.replaceChildren(...catalog.modifiers.map(({id,label}) => {
      const item = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox"; input.name = "modifier"; input.value = id;
      item.append(input);
      item.insertAdjacentHTML("beforeend", skillPixelMarkup(id));
      item.append(" "+label);
      return item;
    }));
    status.textContent = "同一个投射物只能有一个载体；可加属性和散射。";
  }
  const actors = state.actors || [];
  const key = actors.map(a=>a.id).join();
  if (rosterKey !== key) {
    rosterKey = key;
    selectOptions(actor, actors.map(a=>[a.id,localNames[a.preset] || a.preset || a.id]));
  }
  const equipped = state.vector_loadouts?.[actor.value]?.[slot.value];
  if (lastRequest) {
    const events = (state.loadout_terminals || []).filter(e => e.cast_id === lastRequest.id && e.caster === lastRequest.actor);
    const labels = {on_hit:"命中", on_block:"被挡", on_expire:"到期"};
    const actions = {impulse:"施加冲量", signal:"位置回响"};
    terminalLine.textContent = events.map(e => [
      labels[e.event], e.action === "surface_chip" ? (e.changed ? `额外凿落 ${e.changed} 个场景块` : "无额外破坏") : actions[e.action],
    ].filter(Boolean).join(" · ")).join(" / ");
  }
  if (pending?.kind === "equip" && pending.actor === actor.value && pending.slot === slot.value) {
    const accepted = JSON.stringify(equipped?.components ?? []) === JSON.stringify(pending.components);
    if (accepted) {
      status.textContent = equipped ? "引擎确认已装入。可以按键或测试施放。" : "引擎确认槽位已清空。";
      pending = null;
    } else if (performance.now() > pending.until) {
      status.textContent = "未收到装配确认。检查角色、场景状态与模块组合。";
      pending = null;
    }
  }
  if (pending?.kind === "cast") {
    const impacts = state.loadout_impacts || [];
    const impact = impacts.find(hit => hit.cast_id === pending.id && hit.caster === pending.actor);
    if (impact) {
      const names = {thermal:"火",electric:"雷"};
      status.textContent = `引擎命中：${impact.damage.toFixed(1)}` +
        impact.payloads.map(p => ` · ${names[p.attribute] || p.attribute} ${p.damage.toFixed(1)}`).join("");
      pending = null;
    } else if (performance.now() > pending.until) {
      status.textContent = "未确认命中：可能落空、被挡或仍在冷却。";
      pending = null;
    }
  }
}
function equip(components) {
  if (!actor.value || !slot.value) return;
  if (!arena()?.send({type:"set_loadout",actor_id:actor.value,slot:slot.value,components})) {
    status.textContent = "当前场景正在切换，稍后再试。"; return;
  }
  pending = {kind:"equip",actor:actor.value,slot:slot.value,components:[...components].sort(),until:performance.now()+4000};
  status.textContent = "引擎正在校验…";
}
form.addEventListener("submit", event => {
  event.preventDefault();
  if (!carrier.value) return;
  const selected = Array.from(mods.querySelectorAll("input:checked"), input => input.value);
  const events = sourceCatalog.modifiers.filter(m => selected.includes(m.id) && m.terminal_event).map(m => m.terminal_event);
  if (new Set(events).size !== events.length) {
    status.textContent = "同一种触发只能装一个模块：命中推离和命中回牵不能同时装备。";
    return;
  }
  equip([carrier.value,...selected]);
});
el.querySelector("[data-clear]").onclick = () => equip([]);
el.querySelector("[data-cast]").onclick = () => {
  const state = arena()?.state;
  if (!state?.vector_loadouts?.[actor.value]?.[slot.value]) {
    status.textContent = "先给这个槽位装入技能。"; return;
  }
  const id = "lab-" + (globalThis.crypto?.randomUUID?.() || Date.now().toString(36) + Math.random().toString(36).slice(2));
  if (!arena()?.send({type:"cast_loadout",actor_id:actor.value,slot:slot.value,request_id:id})) return;
  lastRequest = {actor:actor.value,id};
  pending = {kind:"cast",actor:actor.value,id,until:performance.now()+6500};
  status.textContent = "等待引擎命中回执…";
};
el.addEventListener("toggle", tick);
setInterval(tick, 250);
