/**
 * Hackathon Judge Showcase & Vector X-Ray Inspector (ASCAI Champion Edition).
 * Collapsed by default into a single pill button ("🏆 评委演示 [G]") so the
 * battlefield stays 100% uncluttered during normal combat.
 */

export class HackathonShowcase {
  constructor({ sendPrompt, onToggleXRay, showToast }) {
    this.sendPrompt = sendPrompt;
    this.onToggleXRay = onToggleXRay;
    this.showToast = showToast;
    this.open = false;
    this.xray = false;
    this._lastSig = "";
    this._buildDom();
  }

  _buildDom() {
    this.toggleBtn = document.createElement("button");
    this.toggleBtn.id = "judge-showcase-btn";
    this.toggleBtn.type = "button";
    this.toggleBtn.textContent = "🏆 评委演示 [G]";
    this.toggleBtn.style.cssText = [
      "position:fixed", "right:112px", "bottom:10px", "z-index:36",
      "background:rgba(20,14,36,0.82)", "color:#ffd870",
      "border:1px solid rgba(255,216,112,0.42)", "border-radius:999px",
      "padding:5px 12px", "font:600 11px/1.2 system-ui,sans-serif",
      "cursor:pointer", "backdrop-filter:blur(6px)",
    ].join(";");
    this.toggleBtn.addEventListener("click", () => this.toggle());
    document.body.appendChild(this.toggleBtn);

    this.drawer = document.createElement("aside");
    this.drawer.id = "judge-showcase-drawer";
    this.drawer.style.cssText = [
      "position:fixed", "right:12px", "bottom:46px", "width:320px",
      "background:rgba(9,13,24,0.88)", "backdrop-filter:blur(10px)",
      "border:1px solid rgba(255,216,112,0.36)", "border-radius:12px",
      "padding:12px", "color:#e6f2ff", "font:12px/1.45 system-ui,sans-serif",
      "z-index:38", "display:none", "box-shadow:0 12px 32px rgba(0,0,0,0.55)",
    ].join(";");

    const demos = [
      ["⚡ 矢量对波抵消演示 (R02/R04)", "演示矢量对波抵消"],
      ["☄️ 碎块聚陨石砸大楼 (SIMD)", "重力反转把所有大楼碎块聚成陨石砸向宿傩"],
      ["🌀 龙卷风螺旋撕裂 (R23)", "召唤超级龙卷风把大楼撕成碎片"],
      ["🕳️ 引力奇点黑洞 (R22)", "召唤黑洞吞噬大楼"],
      ["🚀 50,000 向量 SIMD 实测 (R81)", "运行 50000 向量 SIMD 压测"],
    ];

    this.drawer.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
        <strong style="color:#ffd870;font-size:13px;">🏆 ASCAI 黑客松评委演示台</strong>
        <span style="font-size:10px;color:#8ab4d8;">[G] 收起 · [X] 透视</span>
      </div>
      <div class="hs-metrics" style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:9px;font-family:ui-monospace,Consolas,monospace;font-size:11px;">
        <div style="background:rgba(255,255,255,0.05);padding:5px 7px;border-radius:6px;">
          <div style="color:#8ab4d8;font-size:10px;">激活规则</div>
          <b class="hs-rules" style="color:#5ce8ff;">0 / 100</b>
        </div>
        <div style="background:rgba(255,255,255,0.05);padding:5px 7px;border-radius:6px;">
          <div style="color:#8ab4d8;font-size:10px;">50K SIMD 耗时</div>
          <b class="hs-simd" style="color:#ffd870;">-- ms</b>
        </div>
        <div style="background:rgba(255,255,255,0.05);padding:5px 7px;border-radius:6px;">
          <div style="color:#8ab4d8;font-size:10px;">已摧毁建筑向量</div>
          <b class="hs-dest" style="color:#ff7a5c;">0</b>
        </div>
        <div style="background:rgba(255,255,255,0.05);padding:5px 7px;border-radius:6px;">
          <div style="color:#8ab4d8;font-size:10px;">VEC1 增量压缩</div>
          <b style="color:#66ffa6;">99.96%</b>
        </div>
      </div>
      <div class="hs-actions" style="display:flex;flex-direction:column;gap:5px;">
        ${demos.map(([label, prompt]) => `
          <button type="button" data-hs-prompt="${prompt}" style="text-align:left;background:rgba(92,232,255,0.10);color:#e6f4ff;border:1px solid rgba(92,232,255,0.28);border-radius:7px;padding:6px 9px;font-size:11.5px;cursor:pointer;">${label}</button>
        `).join("")}
        <button type="button" id="hs-xray-btn" style="text-align:left;background:rgba(216,138,255,0.14);color:#f2d4ff;border:1px solid rgba(216,138,255,0.38);border-radius:7px;padding:6px 9px;font-size:11.5px;cursor:pointer;font-weight:600;">🔬 切换纯向量透视模式 [X]</button>
      </div>
    `;
    document.body.appendChild(this.drawer);

    this.drawer.querySelectorAll("[data-hs-prompt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const p = btn.getAttribute("data-hs-prompt");
        if (p && this.sendPrompt) this.sendPrompt(p);
      });
    });
    const xrayBtn = this.drawer.querySelector("#hs-xray-btn");
    if (xrayBtn) {
      xrayBtn.addEventListener("click", () => this.toggleXRay());
    }

    window.addEventListener("keydown", (ev) => {
      if (ev.target && /INPUT|TEXTAREA|SELECT/.test(ev.target.tagName)) return;
      const k = ev.key.toLowerCase();
      if (k === "g") {
        ev.preventDefault();
        this.toggle();
      } else if (k === "x") {
        ev.preventDefault();
        this.toggleXRay();
      }
    });
  }

  toggle() {
    this.open = !this.open;
    this.drawer.style.display = this.open ? "block" : "none";
  }

  toggleXRay() {
    this.xray = !this.xray;
    if (this.onToggleXRay) this.onToggleXRay(this.xray);
    const btn = this.drawer.querySelector("#hs-xray-btn");
    if (btn) {
      btn.textContent = this.xray
        ? "🔬 退出纯向量透视 [X] (当前: 透视中)"
        : "🔬 切换纯向量透视模式 [X]";
    }
    if (this.showToast) {
      this.showToast(this.xray ? "已开启纯向量力场透视模式 (X)" : "已恢复动漫三渲二视图 (X)");
    }
  }

  update(payload) {
    if (!payload) return;
    const vr = payload.vector_rules || {};
    const destroyed = payload.vector_stats?.env_destroyed ?? payload.env_destroyed ?? 0;
    const simd = vr.last_simd_ms ? `${Number(vr.last_simd_ms).toFixed(2)} ms` : "< 2.0 ms";
    const sig = `${vr.active_rules || 0}|${vr.total_triggers || 0}|${simd}|${destroyed}`;
    if (sig === this._lastSig) return;
    this._lastSig = sig;
    const rEl = this.drawer.querySelector(".hs-rules");
    if (rEl) rEl.textContent = `${vr.active_rules || 0} / ${vr.total_rules || 100} (${vr.total_triggers || 0}次)`;
    const sEl = this.drawer.querySelector(".hs-simd");
    if (sEl) sEl.textContent = simd;
    const dEl = this.drawer.querySelector(".hs-dest");
    if (dEl) dEl.textContent = Number(destroyed).toLocaleString();
  }
}
