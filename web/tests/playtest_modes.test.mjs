import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import * as menu from "../playtest_modes.js";
import { carryFpsAimOptions } from "../arena/fps_aim_response.js";

test("every roster, player or director, enters the same real Ward", () => {
  for (const fighter of ["gojo", "sukuna", "yuta"]) for (const play of ["1","0"]) {
    const url = new URL(menu.wardMatchUrl(fighter, play, true), "https://arena.invalid");
    assert.equal(url.searchParams.get("scene"), "shibuya_ward_2025");
    assert.equal(url.searchParams.get("fighter"), fighter);
    assert.equal(url.searchParams.get("play"), play);
    assert.equal(url.searchParams.get("diag"), "1");
  }
});

test("developer links preserve old course, procedural city and both station-front routes", () => {
  const urls = menu.LAB_MODES.map(m=>m.url);
  for (const link of ["/?scene=tokyo_10km&play=1","/?scene=rift_7000&play=1","/?scene=shibuya_scramble&play=0","/?scene=shibuya_scramble&fighter=yuta&play=1"]) assert.ok(urls.includes(link));
});

test("ward launcher preserves explicit normal maps only on opt in", () => {
  for (const flag of [undefined,false,true]) for (const diag of [false,true]) {
    const url = new URL(menu.wardMatchUrl("yuta","0",diag,flag), "https://arena.invalid");
    assert.equal(url.searchParams.get("diag"),diag ? "1" : null);
    assert.equal(url.searchParams.get("surfaceNormals"),flag ? "1" : null);
  }
});

test("VW-150 default enables only TW finish while other five switches remain off", () => {
  const def = menu.readExperienceState("");
  assert.equal(def.enabledCount, 1);
  assert.deepEqual(def.flags, {keyLayout:false,fpsAim:false,combatReadout:false,surfaceNormals:false,fractures:false,twFinish:true});
  assert.equal(def.anyEnabled, true);
  assert.equal(def.allEnabled, false);
  const keys = menu.EXPERIENCE_OPT_IN_FLAGS.map(f => f.key);
  assert.deepEqual(keys, ["keyLayout", "fpsAim", "combatReadout", "surfaceNormals", "fractures", "twFinish"]);
  for (const fake of ["parkourV2", "VW_PARKOUR_MOMENTUM_V2", "twBuildings", "furniture", "interiors"]) {
    assert.ok(!keys.includes(fake));
  }
  assert.equal(menu.PROCESS_LEVEL_CONFIGS.length, 1);
  assert.equal(menu.PROCESS_LEVEL_CONFIGS[0].key, "VW_PARKOUR_MOMENTUM_V2");
  assert.equal(menu.PROCESS_LEVEL_CONFIGS[0].status, "process_only");
  assert.match(menu.PROCESS_LEVEL_CONFIGS[0].commandPosix, /VW_PARKOUR_MOMENTUM_V2=1/);
  assert.match(menu.PROCESS_LEVEL_CONFIGS[0].commandPowerShell, /VW_PARKOUR_MOMENTUM_V2="1"/);
  assert.equal(menu.UNAVAILABLE_FEATURES[0].status, "unavailable");
});

function realLobby(url, fighter = "gojo", play = "1") {
  const html = fs.readFileSync(new URL("../playtest.html", import.meta.url), "utf8");
  const source = html.match(/<script type="module">([\s\S]+?)<\/script>/)[1]
    .replace(/^\s*import [\s\S]+?;\n/gm, "");
  const element = () => ({
    children: [], dataset: {}, style: {}, handlers: {},
    append(...children) { this.children.push(...children); },
    addEventListener(kind, callback) { this.handlers[kind] = callback; },
  });
  const elements = new Map();
  const document = {
    createElement: element,
    querySelector(sel) {
      if (!elements.has(sel)) elements.set(sel, element());
      return elements.get(sel);
    },
  };
  const match = document.querySelector("#match");
  match.fighter = { value: fighter };
  match.play = { value: play };
  let current = new URL(url);
  const location = {
    get origin() { return current.origin; },
    get pathname() { return current.pathname; },
    get search() { return current.search; },
    get hash() { return current.hash; },
    get protocol() { return current.protocol; },
    get host() { return current.host; },
    assign(target) { current = new URL(target, current); },
  };
  vm.runInNewContext(source, {
    ...menu, carryFpsAimOptions, document, location, URL, URLSearchParams,
    history: { replaceState(_state, _title, target) { current = new URL(target, current); } },
    WebSocket: class { close() {} },
    window: { addEventListener() {} },
  });
  return {
    get current() { return current; },
    element: id => document.querySelector(id),
    all(on) {
      const toggle = document.querySelector("#exp-master");
      toggle.checked = on;
      toggle.handlers.change();
    },
    enter: () => match.handlers.submit({ preventDefault() {} }),
    legacy: () => document.querySelector("#exp-legacy-btn").handlers.click(),
    toggle(key, enabled) {
      const row = document.querySelector("#exp-list").children.find(r=>r.children[0].children[0].children[0].dataset.expKey===key);
      const control = row.children[0].children[0].children[0];
      control.checked=enabled;
      control.handlers.change();
    },
  };
}

test("VW-145 actual lobby events keep root alias on lobby across refresh and old-mode return", () => {
  const original = realLobby("http://localhost/?diag=1#tab");
  assert.equal(original.element("#exp-master").checked, false);
  assert.equal(original.current.pathname, "/");
  original.all(true);
  assert.equal(original.current.pathname, "/playtest", "backend sends query-bearing / to arena");
  assert.equal(original.current.hash, "#tab");
  assert.equal(original.element("#exp-master").checked, true);
  assert.match(original.element("#exp-status").textContent, /进入实战时请求/);
  const refreshed = realLobby(original.current, "sukuna");
  assert.equal(refreshed.element("#exp-master").checked, true);
  refreshed.enter();
  assert.equal(refreshed.current.pathname, "/");
  assert.equal(refreshed.current.searchParams.get("scene"), "shibuya_ward_2025");
  assert.equal(refreshed.current.searchParams.get("fighter"), "sukuna");
  assert.equal(refreshed.current.searchParams.get("diag"), "1");
  for (const item of menu.EXPERIENCE_OPT_IN_FLAGS) {
    assert.equal(refreshed.current.searchParams.get(item.key), item.value);
  }
  const arenaSource = fs.readFileSync(new URL("../anime_arena.js", import.meta.url), "utf8");
  const hubLink = arenaSource.match(/const hub = new URL\("\/playtest", location.origin\);[\s\S]+?\$\("#playtest-hub-link"\)\.href = hub.pathname \+ hub.search;/)[0];
  const returned = {};
  vm.runInNewContext(hubLink, {
    URL, route: refreshed.current.searchParams, location: { origin: refreshed.current.origin },
    carryWardHubOptions: menu.carryWardHubOptions, $: () => returned,
  });
  const back = realLobby(new URL(returned.href, refreshed.current), "yuta");
  assert.equal(back.element("#exp-master").checked, true);
  back.legacy();
  assert.equal(back.element("#exp-master").checked, false);
  assert.equal(back.element("#exp-legacy-btn").disabled, true);
  back.enter();
  assert.equal(back.current.searchParams.get("fighter"), "yuta");
  assert.equal(back.current.searchParams.get("diag"), "1");
  for (const item of menu.EXPERIENCE_OPT_IN_FLAGS) {
    assert.equal(back.current.searchParams.get(item.key), item.defaultEnabled ? "0" : null);
  }
});

test("copy-safe lab round-trip keeps valid options without enabling them in lab matches", () => {
  const url = new URL("http://localhost/playtest?fpsSens=1.5&timberFinish=0");
  const lobby = realLobby(url);
  lobby.all(true);
  const lab = realLobby(new URL(lobby.element("#switch-page").href, url));
  assert.equal(lab.current.pathname, "/playtest/lab");
  assert.equal(lab.element("#match").hidden, true);
  for (const card of lab.element("#lab").children) {
    assert.equal(menu.readExperienceState(new URL(card.children[0].href, url).searchParams).anyEnabled, false);
  }
  const back = realLobby(new URL(lab.element("#switch-page").href, url));
  assert.equal(back.element("#exp-master").checked, true);
  back.legacy();
  back.enter();
  assert.equal(back.current.searchParams.get("timberFinish"), "0");
  assert.equal(back.current.searchParams.get("fpsSens"), "1.5");
  assert.equal(menu.readExperienceState(back.current.searchParams).anyEnabled, false);
});

test("VW-145 rejects invalid/unknown flag values during propagation", () => {
  const dirty = new URLSearchParams(
    "keyLayout=custom&fpsAim=2&combatReadout=yes&surfaceNormals=2&fractures=true&shellIndex=9&nightLight=maybe&parkourV2=1"
  );
  const carried = menu.carryWardHubOptions(dirty, new URLSearchParams());
  assert.deepEqual(Object.fromEntries(carried), {});
  assert.equal(menu.readExperienceState(dirty).enabledCount, 1);
});

test("VW-145 playtest.html includes master toggle, legacy revert, and honest boundaries", () => {
  const html = fs.readFileSync(new URL("../playtest.html", import.meta.url), "utf8");
  assert.ok(html.includes('id="exp-master"'));
  assert.ok(html.includes('id="exp-legacy-btn"'));
  assert.ok(html.includes('id="exp-process-list"'));
  assert.ok(html.includes('id="exp-unavailable-list"'));
  assert.ok(html.includes("一键回旧模式"));
  assert.ok(html.includes("进程级 · 客户端未验证"));
  assert.ok(html.includes("不可用 · 未接入"));
});


test("TW default formal launch, individual explicit disable round-trip and re-enable", () => {
  const first=realLobby("http://localhost/playtest");
  assert.match(first.element("#exp-status").textContent,/1\/6/);
  first.enter();
  assert.equal(menu.isTwFinishEnabled(first.current.searchParams,first.current.searchParams.get("scene")),true);
  assert.equal(first.current.searchParams.has("twFinish"),false);
  const lobby=realLobby("http://localhost/playtest?twPreset=dusk&timberFinish=0");
  lobby.toggle("twFinish", false);
  assert.equal(lobby.current.searchParams.get("twFinish"),"0");
  lobby.enter();
  assert.equal(lobby.current.searchParams.get("twFinish"),"0");
  assert.equal(lobby.current.searchParams.get("twPreset"),"dusk");
  assert.equal(lobby.current.searchParams.get("timberFinish"),"0");
  assert.equal(menu.isTwFinishEnabled(lobby.current.searchParams),false);
  const target=menu.carryWardHubOptions(lobby.current.searchParams,new URLSearchParams());
  const back=realLobby("http://localhost/playtest?"+target);
  assert.equal(menu.readExperienceState(back.current.searchParams).enabledCount,0);
  back.toggle("twFinish",true);
  assert.equal(back.current.searchParams.get("twFinish"),"1");
  assert.equal(back.current.searchParams.get("twPreset"),"dusk");
  assert.equal(back.current.searchParams.get("timberFinish"),"0");
  back.all(false);
  assert.equal(back.current.searchParams.get("twFinish"),"0");
});

test("TW arena entry semantics, direct lab scope and carry of literal 0", () => {
  for (const scene of ["shibuya_ward_2025","shibuya_scramble","tokyo_10km","rift_7000"]) {
    for (const [raw,enabled] of [["",scene==="shibuya_ward_2025"],["twFinish=0",false],["twFinish=1",true],["twFinish=oops",scene==="shibuya_ward_2025"]]) {
      const source=new URLSearchParams(raw);
      assert.equal(menu.isTwFinishEnabled(source,scene),enabled);
      const forwarded=menu.carryTwFinishOptions(source,new URLSearchParams());
      assert.equal(menu.isTwFinishEnabled(forwarded,scene),enabled);
    }
  }
});
