// Read-only labels for the same Ten Shadows gates used by the server's AI.
const stageLabels = {
  phase_locked: "第二阶段解锁",
  wait_mahoraga: "需先召魔虚罗",
  burnout: "熔断中",
  ready: "已满足",
  summoned: "已召唤",
};

export function tenShadowsLabels(snapshot) {
  return ["mahoraga", "agito"].map((key) => {
    const entry = snapshot?.[key];
    if (!entry || !Number.isFinite(entry.threshold)) return "";
    const threshold = `<${Math.round(entry.threshold * 100)}% HP`;
    const detail = stageLabels[entry.state] ?? "";
    return detail ? `${threshold} · ${detail}` : threshold;
  });
}
