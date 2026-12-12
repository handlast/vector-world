import { lanesForComparison, resolveComparisonRequest } from "./skill_ab_view.js";

const labels = { ready: "就绪", windup: "蓄力中", resolved: "已结算" };
const modules = { spatial_slash: "空间斩", multicast_split: "分裂" };

export class SkillComparisonControls {
  constructor(find, send, hidePrompt) {
    this.send = send;
    this.hidePrompt = hidePrompt;
    this.toggle = find("#ab-toggle");
    this.dock = find("#skill-ab-dock");
    this.basic = find("#ab-setup-basic");
    this.spread = find("#ab-setup-spread");
    this.cast = find("#ab-cast");
    this.exit = find("#ab-exit");
    this.status = find("#ab-status");
    this.progress = find("#ab-progress");
    this.loadout = find("#ab-loadout");
    this.readout = find("#ab-readout");
    this.connection = false;
    this.supported = false;
    this.demo = null;
    this.request = null;
    this.error = "";
    this.bound = false;
  }

  get active() { return Boolean(this.demo); }

  bind() {
    this.bound = true;
    this.toggle.addEventListener("click", () => this.setOpen(this.dock.hidden));
    for (const [variant, element] of [["basic", this.basic], ["spread", this.spread]]) {
      element.addEventListener("click", () => this.start({ type: "skill_ab_setup", variant }));
    }
    this.cast.addEventListener("click", () => this.start({ type: "skill_ab_cast" }));
    this.exit.addEventListener("click", () => {
      if (this.active) this.start({ type: "skill_ab_exit" });
      else {
        this.setOpen(false);
        this.toggle.focus();
      }
    });
    this.syncUi();
  }

  setOpen(open) {
    if (!open && (this.active || this.request)) return;
    if (open) this.hidePrompt();
    this.dock.hidden = !open;
    this.toggle.setAttribute("aria-expanded", String(open));
  }

  connect(connected) {
    this.connection = connected;
    if (!connected) this.finishRequest();
    this.syncUi();
  }

  start(command) {
    if (this.request || !this.send(command)) return;
    this.error = "";
    this.request = { ...command, boardCommitted: false };
    this.timer = setTimeout(() => {
      this.finishRequest("向量引擎响应超时；可以重试。");
    }, 9500);
    this.syncUi();
  }

  finishRequest(error = "") {
    clearTimeout(this.timer);
    this.timer = null;
    this.request = null;
    this.error = error;
    this.syncUi();
  }

  acknowledge(payload) {
    if (!this.request || payload.command !== this.request.type) return false;
    if (!payload.ok) this.finishRequest(payload.message || "引擎未接受本次操作。");
    return true;
  }

  sync(snapshot, reset) {
    this.supported = Object.hasOwn(snapshot, "skill_ab");
    const previous = this.demo;
    this.demo = snapshot.skill_ab ?? null;
    if (this.request) {
      if (reset) this.request.boardCommitted = true;
      if (resolveComparisonRequest(this.request, previous, this.demo)) this.finishRequest();
    }
    if (this.active && !previous) this.setOpen(true);
    if (!this.active && previous) {
      this.setOpen(false);
      this.toggle.focus();
    }
    this.syncUi();
  }

  syncUi() {
    if (!this.bound) return;
    const demo = this.demo;
    const phase = demo?.phase;
    const pending = this.request?.type;
    const locked = !this.connection || !this.supported || Boolean(pending) || phase === "windup";
    this.basic.disabled = locked;
    this.spread.disabled = locked;
    this.cast.disabled = locked || phase !== "ready";
    this.exit.disabled = pending != null || (demo != null && !this.connection);
    this.exit.textContent = demo ? "返回原战场" : "关闭";
    this.basic.setAttribute("aria-pressed", String(demo?.variant === "basic"));
    this.spread.setAttribute("aria-pressed", String(demo?.variant === "spread"));
    document.body.classList.toggle("skill-ab-active", Boolean(demo));
    this.readout.hidden = !demo;
    let status = "选择 A 或 B，进入同一个对照场地。";
    if (!this.connection) status = "正在连接向量引擎…";
    else if (!this.supported) status = "当前服务未加载技能对照。";
    else if (pending === "skill_ab_setup") status = "载入对照场地…";
    else if (pending === "skill_ab_exit") status = "返回原战场…";
    else if (pending === "skill_ab_cast") status = "等待引擎施放…";
    else if (phase === "ready") status = "点击施放，观察地面轨迹与两侧标柱。";
    else if (phase === "windup") status = "蓄力中 · 地面线条标示引擎判定路径";
    else if (phase === "resolved" && demo.result) {
      const { target, damaged_props: props, damage } = demo.result;
      status = `${target === "hit" ? "命中靶标" : "未命中靶标"}${damage > 0 ? ` · ${damage} 伤害` : ""} · 标柱受损 ${props?.length ?? 0}/${demo.props?.length ?? 0}`;
    }
    if (this.error) status = this.error;
    if (this.status.textContent !== status) this.status.textContent = status;
    this.progress.hidden = phase !== "windup";
    this.progress.value = Number.isFinite(demo?.progress) ? demo.progress : 0;
    if (demo) {
      const count = lanesForComparison(demo.lanes).length;
      const loadout = demo.components?.map((id) => modules[id] ?? id).join(" + ") || "—";
      const readout = `${demo.variant === "basic" ? "A" : "B"} / ${labels[phase] ?? "对照"} · ${count} 条判定路径`;
      if (this.loadout.textContent !== loadout) this.loadout.textContent = loadout;
      if (this.readout.textContent !== readout) this.readout.textContent = readout;
    } else if (this.loadout.textContent !== "尚未装配") this.loadout.textContent = "尚未装配";
  }
}
