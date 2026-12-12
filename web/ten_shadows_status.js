// Mirror the server's decisions. Percent HP cannot tell whether the wheel is ready.
const labels = {
  phase_locked: "第二阶段解锁", wait_mahoraga: "需魔虚罗在场",
  wait_pressure: "等待战机", burnout: "术式熔断", lost: "已战败",
  ready: "可召唤", summoned: "在场",
};
export function tenShadowsLabels(snapshot) {
  if (!snapshot) return ["", ""];
  const wheel = Number.isInteger(snapshot.void_turns) && Number.isInteger(snapshot.turns_required)
    ? `无量适应 ${snapshot.void_turns}/${snapshot.turns_required}` : "";
  const maho = snapshot.emergency ? "可迎击结界" : labels[snapshot.mahoraga?.state] ?? "";
  return [[snapshot.reserved ? "潜影" : "", wheel, maho].filter(Boolean).join(" · "),
    labels[snapshot.agito?.state] ?? ""];
}
