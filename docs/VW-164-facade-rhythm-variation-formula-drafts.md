# VW-164｜立面窗格、层次与构件节奏公式草稿

- **状态**：离线数学与工程草稿（`READY` → 待强前端模型独立选型、组合与实战验证）
- **基线核对**：`handlast/vector-world main @ a47c6e5ee7ab64d34fbd57ef2d2c0d52810b5009`（任务书参考 `6b2baf162e0a1d8c781e02e47cd035f457ffc820`）。`git diff --stat 6b2baf162e..a47c6e5ee7` 仅含 23 个 `VW-157–162` 独立文档/数据/工具/测试文件（`+4930` 行），零生产代码改动。
- **范围边界（与 VW-157–162 区分）**：`VW-157`（外部建筑事实与来源）、`VW-158`（材质光照艺术参考）、`VW-159`（参数构件目录/Schema）、`VW-160`（中性风格档起手器/校验）、`VW-161`（导入预检与几何合同）、`VW-162`（验收模板/交接卡）。**VW-164** 仅提供多种**可选的立面数学公式与反例护栏**；不锁死单一风格、不使用内部样板截图、不修改生产代码，且**不得将纯公式或离线 Python 耗时当作真实画面、GPU 或实战验证**。

## 1. 坐标系、网格与保护不变量

- 坐标：`m`（米制），立面局部二维平面 $(u, v)$，$u \in [0, W]$ 为水平宽度（沿墙面切向），$v \in [0, H]$ 为垂直高度（$+Y$ 向上），$d$ 为沿立面法向的退深（$+d$ 向内凹进，$-d$ 向外挑出）。
- 量化步长：若导出至 VEC1 网格，取统一 `cell_size_m` $= b \cdot 6 / 255\text{ m}$，$b \in \{1,\dots,255\}$（单次量化误差上限 $\epsilon_q \le 1\times 10^{-6}\text{ m}$）。所有保护开口与退深值均先做连续计算，再按 $\text{snap}(x, s) = s \cdot \text{round}(x / s)$ 离散化并复核不变量。
- **开口与真实形状保护（硬约束）**：
  1. 窗洞与门洞均保持真实空口（对应 `frame` 语义）：$w_o \ge w_{o,\min}$、$h_o \ge h_{o,\min}$，不得被分格、装饰线或相邻阳台实体覆盖。
  2. 门洞（`door = true`）底边固定对齐所属楼层地坪且保留无下槛 $+Y$ 通行；窗洞（`door = false`）保留窗台高度 $h_s \ge h_{s,\min}$。
  3. 任意相邻洞口间距满足结构墙垛约束：$u_{i+1}^{\min} - u_i^{\max} \ge w_{p,\min} > 0$。

## 2. 确定性种子与连续低频控制场

**禁止**对每个窗格 $(i, j)$ 直接做独立伪随机哈希（易产生高对比「拼块/花屏感」）。采用**分层确定性哈希 + 连续低频场**：

$$\text{seed}_g = \text{SplitMix64}\big(S_{\text{world}} \oplus H(\text{bldg\_id}) \oplus H(\text{facade\_id}) \oplus H(\text{group\_id})\big)$$

连续低频标量场 $N(u, v) \in [-1, 1]$（二维 Hermite Smoothstep 值噪声，可选最多 $K \in [1, 3]$ 个八度，衰减 $\alpha \in [0.25, 0.5]$）：

$$\phi(t) = 3t^2 - 2t^3, \qquad N(u, v) = \frac{\sum_{k=0}^{K-1} \alpha^k \, \mathcal{V}_k\!\left(\frac{2^k u}{L_u}, \frac{2^k v}{L_v};\, \text{seed}_f\right)}{\sum_{k=0}^{K-1} \alpha^k}$$

- **反拼块频率门禁**：基频特征波长满足 $L_u \ge 2 \cdot w_{\text{bay,group}}$、$L_v \ge 2 \cdot h_{\text{floor}}$（单位：`m`），即空间截止频率 $f_c \le 1/(2 w_{\text{group}})$。
- **拼块翻转率指标**（相邻格状态差异率，越低越成组）：
  $$C_{\text{chk}} = \frac{1}{|E|} \sum_{(a,b) \in E} \mathbf{1}\!\left[\text{state}(a) \neq \text{state}(b)\right] \in [0, 1]$$
  在成组控制下应显著低于逐格随机基线（独立伯努利 $p=0.5$ 的理论期望 $C_{\text{chk}} \approx 0.50$）。

## 3. 可选立面公式族（无唯一风格绑定）

### 3.1 窗口节奏与开间划分（三选一或按层段混合）

| 模式 | 公式 | 适用特征 | 可调参数与单位 |
|---|---|---|---|
| **A. 模数+重音节拍** (`A-B-A` / `A-A-B`) | $w_i = \bar{w} \cdot r_{i \bmod P},\; \bar{w} = W / \sum_{j=0}^{n-1} r_{j \bmod P}$ | 秩序明确、周期可读 | 周期 $P \in \{2,3,4\}$；比例权重 $r_j \in [0.6, 1.8]$（无量纲） |
| **B. 谐波/黄金分割非对称** | 递归切分或权重 $r_i \propto \gamma^{\,q(i)}$，$q(i) \in \{-1,0,1\}$ | 立面有主次重心，避免机械均分 | 比例基数 $\gamma \in [1.15, 1.618]$（无量纲）；最小开间 $w_{\text{bay},\min}$（`m`） |
| **C. 成组簇开间** | 将 $n$ 个开间聚为 $G$ 组，组内均分 $w_{\text{sub}}$，组间插入主墙垛 $w_{\text{pier,major}}$ | 强调体量群组，降低碎感 | 组大小 $g \in \{2,3,4\}$；主/次墙垛比 $\beta_p = w_{\text{pier,major}}/w_p \in [1.5, 3.5]$ |

洞口净宽与墙垛：$w_o = \text{snap}\big(w_i \cdot (1 - \rho_p), s\big)$，$w_p = w_i - w_o$（$\rho_p \in [0.18, 0.55]$）。若 $w_p < w_{p,\min}$ 或 $w_o < w_{o,\min}$，则夹紧或触发校验失败。

### 3.2 纵横分格（Mullion Subdivision）

在已保护净洞口 $[w_o, h_o]$ 内生成分格（仅影响次级窗棂层，不缩减真实开口占位）：

- 竖向分格数 $m_x = \text{clamp}\!\left(\lfloor w_o / w_{\text{pane}} \rfloor, 1, m_{x,\max}\right)$；横向分格数 $m_y = \text{clamp}\!\left(\lfloor h_o / h_{\text{pane}} \rfloor, 1, m_{y,\max}\right)$。
- 实际净玻璃宽：$w_{\text{glass}} = \frac{w_o - (m_x - 1) t_m}{m_x}$，要求 $w_{\text{glass}} \ge p_{\min} > 0$（否则分格压死开口，判 `FAIL`）。
- 层次深度：$d_{\text{frame}} = 0$（外框），$d_{\text{mullion}} = d_{\text{frame}} + \Delta d_1$，$d_{\text{glazing}} = d_{\text{frame}} + \Delta d_2$，要求 $0 \le \Delta d_1 < \Delta d_2$。

### 3.3 檐口、腰线与水平标高带（Cornice & Belt Course）

按楼层带角色 $R(k) \in \{\text{podium}, \text{shaft}, \text{crown}\}$ 控制水平线，避免每层机械扫线：

$$z_k = \sum_{j=0}^{k-1} h_j, \qquad d_{\text{cornice}}(k) = \begin{cases} -d_{\text{crown}} & R(k) = \text{crown} \\ -d_{\text{belt}} & R(k) \neq R(k-1) \\ 0 & \text{otherwise} \end{cases}$$

挑出可按台阶函数离散化：$d(t) = -d_{\text{max}} \cdot \text{round}\big(n_s \cdot t^{\kappa}\big) / n_s$（$t \in [0, 1]$，阶数 $n_s \in \{1, 2, 3\}$，曲率 $\kappa \in [0.6, 1.8]$）。

### 3.4 阳台、凹廊与退深（Balcony, Loggia & Recess）

采用**空间滞后阈值** $\tau_{\text{on}} > \tau_{\text{off}}$ 作用在连续低频场 $N(u_g, v_b)$（按组索引 $(g, b)$ 取样而非单格）：

$$I_{\text{balc}}(g, b) = \mathbf{1}\!\left[N(u_g, v_b) > \tau_{\text{on}}\right] \quad\text{或沿水平成组连续至少 } L_{\min} \ge 2 \text{ 个开间}$$

- 三种可选构型：(1) **通长带状阳台**（整段连续出挑 $-d_b$）；(2) **错落成组凹廊**（组间退深 $d_r \in \{0, \Delta d, 2\Delta d\}$）；(3) **分阶退台包络**（高层段 $d(k) = d_0 + \lfloor \max(0, k - k_0)/B \rfloor \cdot \Delta d_{\text{set}}$）。
- 悬挑与净空约束：$d_{\text{proj}} \le d_{\text{proj,max}}$ 且悬挑比 $d_{\text{proj}} / h_{\text{slab}} \le r_{\text{cant,max}}$（默认保守假设 $\le 4.0$，单位无量纲，具体工程需另行结构核算）。

## 4. 伪代码（确定性分层流程）

```text
function build_facade_draft(seed, bldg_id, facade_id, W, H, floor_heights, cfg):
    assert cfg.cell_size_m > 0 and cfg.w_o_min > 0 and cfg.w_p_min > 0
    facade_seed = splitmix64(seed ^ hash(bldg_id) ^ hash(facade_id))
    bays = partition_bays(W, cfg.rhythm_mode, cfg.rhythm_params, cfg.cell_size_m)
    groups = cluster_bays(bays, cfg.group_size)
    layout = []
    for k, h_k in enumerate(floor_heights):
        role = classify_band(k, len(floor_heights))
        cornice = eval_cornice(k, role, cfg)
        for g in groups:
            n_val = smooth_value_noise_2d(g.center_u, z_of(k), cfg.L_u, cfg.L_v, facade_seed)
            balc_on = (n_val > cfg.tau_on) if cfg.grouped_balcony else (role == "shaft")
            recess_d = snap(eval_recess(k, role, n_val, cfg), cfg.cell_size_m)
            for bay in g.bays:
                opening = protected_opening(bay, h_k, role, cfg)
                mullions = subdivide_mullions(opening, cfg)
                assert opening.w >= cfg.w_o_min and mullions.pane_w >= cfg.pane_min
                layout.append(MemberDraft(bay, k, opening, mullions, recess_d, balc_on, cornice))
    assert checkerboard_flip_rate(layout) <= cfg.max_checkerboard_rate
    return layout
```

## 5. 参数来源、假设与限制

- **有出处/规范约定**：米制 `Y`-up 右手坐标与 VEC1 网格步长 `byte * 6 / 255 m`、开口保护语义（`frame`、`door=true` 无下槛）来自本仓 `docs/VW-159-161-neutral-engine-contract.zh.md`。
- **设计假设（待强前端模型独立调整，非唯一标准）**：住宅/办公层高常见区间 $2.8\text{–}4.2\text{ m}$；开间模数 $2.4\text{–}6.0\text{ m}$；窗洞最小净宽 $0.6\text{ m}$、门洞最小净宽 $0.9\text{ m}$；墙垛最小宽度 $0.3\text{ m}$；分格净玻璃最小宽度 $0.25\text{ m}$；悬挑参考上限 $d_{\text{proj}} \le 2.4\text{ m}$；成组反拼块上限 $C_{\text{chk}} \le 0.30$。
- **限制**：(1) 纯数学草稿不验证真实光线、材质、阴影、结构承重与碰撞；(2) 未接入 `engine/world_game.py` 或 WebGL2 前端，离线 Python 校验耗时（`ms`）**不是** 244Hz 显示器下的 GPU 渲染帧耗时（`ms`）；(3) 若 `cell_size_m` 过粗，细小窗棂需降级为贴图/着色器或保留在设计意图层，避免假称 VEC1 几何精确表达。

## 6. 极端参数反例（必须被拦截）

1. **逐格高频随机（拼块感反例）**：关闭分组并令 $L_u = 0.25\text{ m} \ll w_{\text{bay}}$，或独立随机哈希每格 → $C_{\text{chk}} \approx 0.50 > 0.30$（`FAIL`）。
2. **分格压死开口**：$w_o = 1.0\text{ m}$、$m_x = 5$、$t_m = 0.25\text{ m}$ → $w_{\text{glass}} = 0.0\text{ m} < p_{\min}$（`FAIL`）。
3. **阳台过挑越界**：$d_{\text{proj}} = 4.5\text{ m} > d_{\text{proj,max}} = 2.4\text{ m}$ 或超过退界 →（`FAIL`）。
4. **门窗重叠/墙垛坍缩**：$\rho_p = 0.0$ 或洞口宽超出开间 → $w_p = 0 < w_{p,\min}$ 或开口交叠 →（`FAIL`）。
5. **门洞下槛误封**：`door = true` 但 `sill_h > 0` → 破坏 $+Y$ 通行约束 →（`FAIL`）。

## 7. `vector-world-proof`（6 步验证门禁）

| 步骤 | 状态 | 证据与边界说明 |
|---|---|---|
| 1. 定义结果 | `PASS` | 目标：为立面窗格/层次/构件节奏提供多选确定性公式与极端反例；不变项：不改生产代码与 `VW-157–162` 文件，保护真实开口。 |
| 2. 复现原状 | `PASS` | 已核对 `a47c6e5ee7ab64d34fbd57ef2d2c0d52810b5009` 与 `6b2baf162e` 仅差 `VW-157–162`（23 个独立文件，零生产变更）。 |
| 3. 先找已有实现 | `PASS` | 复核 `docs/VW-159-161-neutral-engine-contract.zh.md` 既有网格/开口契约，避免重复定义或冲突。 |
| 4. 让错误可被拦截 | `PASS` | 新增独立参考实现与单测 `tests/test_VW-164_facade_rhythm.py`（支持 `--report`），拦截 5 类极端反例。 |
| 5. 同条件复测 | `PASS`（离线）/ `UNTESTED`（GPU/实战） | 离线 Python 单测与正/负例校验通过，CPU 耗时见报告（`ms`）；浏览器 WebGL2 GPU 渲染耗时（`ms`）与玩家实测未执行。 |
| 6. 按证据交付 | `PASS` | 已附独立 `.patch`、干净基线 `git am` tree SHA 与补丁 SHA256；未推送、未建分支/PR、未改 `main`。 |

## 独立复核修订：候选几何与独立设计意图分开
原默认连续开间分割和4.2m首层不在0.4m栅格，原测试只验洞宽与退深，
不能保证相邻墙垛或洞口坐标可表达。修订保持三种自由节奏权重，以最大
余数法将总整数格宽守恒分摊，每个开间和楼层候选按同一网格摆放；保留
原请求宽度/层高与实际候选值。例如4.2m首层向下为4.0m，明确差异。
洞口实际四边界、左右至少一格墙垛、向上取整的窗台和过梁预留都独立校验。
门洞不得放横/竖窗棂；对上次0.55m半径、1.8m高的离线角色代理，新增仅
必要的净宽/高度门禁（1.1/1.8m，按格向上取整），仍非路线证明。
窗格同时校验横纵方向的实际最小整数格玻璃宽/高；除去棂宽后的余格可
确定性分给各窗格，草稿只报告最小值，不生成棂、玻璃或完整占据。
薄棂请求0.06m在0.4m网格不可精确表达；整数候选0.4m明确标注为不同
提案，原设计细节应保留给下一种表示，不得将候选误称为等价美术。
预检未实现立面法向深度占据、窗玻璃/阳台/檐口实体交叠、真实透过/阻挡，
也没有验证滞后阈值、连续斜面或悬挑承重。文中多种方案仍可独立选配。

种子对 world/building/facade 做带标签序列哈希，避免旧 XOR 对调字段
相互抵消；组中心取实际候选开间的起止中点。当前仅一个连续立面场，
分组独立盐、滞后与所有形态变体是可选公式并未在脚本实现。低频及翻转率
是可调设计统计，不是物理/引擎条件或审美排名，不能为强前端锁死阈值；
超过阈值只单独报告 rhythm_policy_status，不再否决几何候选。
严格重复验证三模式×64种子（192例）及零/负/非有限和压死窗棂、
低门洞等反例，所有输出 runtime_status=WAIT_INPUT。
