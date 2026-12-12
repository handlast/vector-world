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
