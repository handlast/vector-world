import assert from "node:assert/strict";
import { test } from "node:test";
import { domainHudChips } from "../domain_hud.js";

test("infinite reserves do not render a ready domain during technique burnout", () => {
  const chips = domainHudChips({state:"burnout", energy:{mode:"effective_infinite"}, burnout_remaining:1.01, can_force_recover:true, next_recovery_hp_cost:90, recovery_strain:1, max_recovery_strain:3});
  assert.deepEqual(chips.map(c=>c.id), ["nearly_infinite", "domain_burnout", "domain_recovery", "domain_strain"]);
  assert.match(chips[1].label, /1\.1s/);
  assert.match(chips[2].label, /90 HP/);
});

test("finite reserve and an unavailable reason are separate badges", () => {
  const chips = domainHudChips({state:"unavailable", energy:{mode:"finite", current:160, maximum:1000, domain_cost:210}, expand_reason:"insufficient_energy"});
  assert.equal(chips[0].label, "咒力 160/1000");
  assert.equal(chips[1].label, "领域咒力不足");
  assert.deepEqual(domainHudChips(null), []);
});

test("a ready fighter can still be unable to counter if the two fields do not intersect",()=>{
 const label=domainHudChips({state:"ready",energy:{mode:"effective_infinite"},counter_reason:"out_of_range"}).at(-1).label;
 assert.equal(label,"未对拼：两域范围不相交");
});

test("distinguishes ordinary flame, ready paid Furnace, and contested windup", () => {
  const base = {state:"active", energy:{mode:"finite",current:30,maximum:100}};
  const show = furnace => domainHudChips({...base, furnace}).at(-1);
  const low = show({state:"collecting",fuel:28.9});
  assert.equal(low.label, "粉尘 28/100");
  assert.match(low.hint,/普通火焰/);
  assert.equal(show({state:"ready",fuel:100}).label, "3 灶·开就绪");
  assert.equal(show({state:"ready",fuel:100,clashing:true}).label, "灶·开 · 对拼中");
  assert.equal(show({state:"charging",remaining:.45}).label, "灶·开引燃 0.5s");
});

test("a finite wallet never rounds an unavailable cast up to its price", () => {
  const energy = {mode:"finite",current:209.8,maximum:1000,domain_cost:210,regen_per_second:12};
  assert.equal(domainHudChips({state:"unavailable",energy})[0].label, "咒力 209/1000 ↑12/s");
  const paused = domainHudChips({state:"burnout",energy:{...energy,regen_per_second:0}})[0];
  assert.doesNotMatch(paused.label,/↑/);
  assert.match(paused.hint,/熔断/);
});

test("arm regrowth is visible and advertises focus only while available", () => {
  const chip = can_focus => domainHudChips({state:"ready", energy:{mode:"effective_infinite"},
    arm_rct:{zone:"arm_right",remaining:1.24,can_focus}}).at(-1);
  assert.match(chip(true).label,/右臂修复 1.3s · R 加速/);
  assert.doesNotMatch(chip(false).label,/加速/);
});
