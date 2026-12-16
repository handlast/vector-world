// Render the server's eligibility, never infer it from the energy bar.
import { skillPixelMarkup } from "./skill_pixel_icons.js";

const REASONS = Object.freeze({
  active: "领域正在展开", void_exposure:"无量空处必中：无法行动",
  out_of_range: "两域范围不相交", manual: "等待玩家展开", locked:"施术者被定身", staggered:"施术者硬直",
  ct_burnout: "术式熔断",
  insufficient_energy: "领域咒力不足",
  no_domain: "没有可展开的领域",
  recovery_strain_limit: "损伤已达上限",
  insufficient_hp: "血量不足以强行恢复",
  no_burnout: "术式未熔断",
  unavailable: "当前不能展开",
});
const secs = value => Number.isFinite(value) && value > 0 ? (Math.ceil(value * 10) / 10).toFixed(1) : "0.0";

export function domainHudChips(status) {
  if (!status?.energy) return [];
  const { state, energy } = status;
  const chips = [];
  function add(id, label, hint = label) { chips.push({ id, label, hint }); }
  if (energy.mode === "effective_infinite") add("nearly_infinite", "咒力 ≈∞", "领域用咒力近似无限；术式仍会熔断");
  else if (Number.isFinite(energy.current) && Number.isFinite(energy.maximum)) {
    const rate = energy.regen_per_second;
    const change = rate > 0 ? ` ↑${rate}/s` : "";
    const paused = rate === 0 && energy.current < energy.maximum && ["active", "burnout"].includes(state);
    add("cursed_energy", `咒力 ${Math.floor(energy.current)}/${Math.ceil(energy.maximum)}${change}`,
      `领域储备 · 展开消耗 ${Math.ceil(energy.domain_cost || 0)}${paused ? " · 领域与熔断结束后回复" : ""}`);
  }
  if (state === "ready") add("domain_ready", "领域就绪");
  else if (state === "active") add("domain_active", `领域 ${secs(status.active_remaining)}s`);
  else if (state === "burnout") add("domain_burnout", `熔断 ${secs(status.burnout_remaining)}s`);
  else add("domain_burnout", REASONS[status.expand_reason] || REASONS.unavailable);
  if (status.counter_reason && REASONS[status.counter_reason]) add("domain_ready", "未对拼：" + REASONS[status.counter_reason]);
  if (state === "burnout") {
    if (status.can_force_recover && Number.isFinite(status.next_recovery_hp_cost)) {
      add("domain_recovery", `R 修复 · −${Math.ceil(status.next_recovery_hp_cost)} HP`, "强行恢复术式会积累损伤");
    } else if (status.force_recover_reason && REASONS[status.force_recover_reason]) {
      add("domain_recovery", REASONS[status.force_recover_reason]);
    }
  }
  const arm = status.arm_rct;
  if (arm) {
    const side = arm.zone === "arm_left" ? "左臂" : "右臂";
    add("rct", side + "修复 " + secs(arm.remaining) + "s" + (arm.can_focus ? " · R 加速" : ""),
      "反转术式逐臂修复；熔断期间 R 仍用于恢复术式");
  }
  const furnace = status.furnace;
  if (furnace?.clashing && furnace.state !== "spent") {
    add("fuga_flame", "灶·开 · 对拼中", "领域对拼期间不能引燃粉尘");
  } else if (furnace?.state === "charging") {
    add("fuga_flame", `灶·开引燃 ${secs(furnace.remaining)}s`);
  } else if (furnace?.state === "ready") {
    add("fuga_flame", "3 灶·开就绪", "粉尘已满，按 3 引燃整个核心范围");
  } else if (furnace?.state === "collecting" && Number.isFinite(furnace.fuel)) {
    add("fuga_flame", `粉尘 ${Math.floor(furnace.fuel)}/100`, "粉尘未满时按 3 只会射出普通火焰");
  } else if (furnace?.state === "spent") {
    add("fuga_flame", "灶·开已用");
  }
  if (status.recovery_strain > 0 && Number.isFinite(status.max_recovery_strain)) {
    add("domain_strain", `损伤 ${Math.trunc(status.recovery_strain)}/${Math.trunc(status.max_recovery_strain)}`);
  }
  return chips;
}

export function syncDomainHud(el, status) {
  const chips = domainHudChips(status);
  const key = JSON.stringify(chips);
  if (el.dataset.domainStatusKey === key) return;
  el.dataset.domainStatusKey = key;
  const doc = el.ownerDocument;
  el.replaceChildren(...chips.map(({ id, label, hint }) => {
    const chip = doc.createElement("span");
    chip.className = "domain-buff-chip";
    chip.title = hint;
    chip.innerHTML = skillPixelMarkup(id);
    chip.append(doc.createTextNode(label));
    return chip;
  }));
  el.hidden = chips.length === 0;
}
