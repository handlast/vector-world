# VW-163｜都市楼体比例与形态参数公式草稿

- **最新基线**：`handlast/vector-world` `main @ a47c6e5ee7ab64d34fbd57ef2d2c0d52810b5009`
- **相对任务书参考基线核对（`6b2baf162e` → `a47c6e5ee7`）**：仅新增 1 个 commit（`a47c6e5`，`23 files changed, 4930 insertions(+)`），全部为 `VW-157–162` 独立文档、数据、预检脚本与测试；未改动 `engine/`、`web/` 或受限核心。
- **任务单**：`handlast/agent-briefs @ ac4facb6c0d64a061e2190825712f01043125420` `tasks/VW-163-urban-massing-formula-drafts.md`
- **边界声明**：纯离线数学与参数公式草稿；**不指定唯一风格、不含色板/贴图/光照、不使用内部样板截图、不改生产/受限核心、不把纯公式或 CPU 单测当作 GPU 渲染或实战验证**。

## 范围区分（相对 VW-157–162）

| 编号 | 范围 |
|---|---|
| `VW-157` | 真实都市建筑案例与来源核验、开放数据授权 |
| `VW-158` | 材质与光照美术参考 |
| `VW-159` | 8 类构件级目录、JSON Schema 与量化诊断 |
| `VW-160` | 前端中性风格配置模板与校验器 |
| `VW-161` | 设计导入预检工具（`vw-design-import/1`） |
| `VW-162` | 前端交接卡与验收模板 |
| **`VW-163`** | **楼体级比例与形态参数公式草稿（楼层/开间、退台、长宽高、沿街边界、屋顶变化）** |

## 公共量化与不变量（对齐现有 VEC1 合同）

- **坐标与单位**：米制 `m`，右手 `y_up_rhs`（`+Y` 向上）；`origin_m` 为旋转后最小占据格的世界中心，`size_m` 为旋转前局部长宽高（对齐 `docs/VW-159-161-neutral-engine-contract.zh.md`）。
- **网格量化**：`s(b) = b × ENV_MAX_SCALE / 255`，其中 `ENV_MAX_SCALE = 6.0 m`（`engine/voxel_scale_tiers.py`），`b ∈ [1, 255]`。常用精确格距：`b=17 → 0.4 m`（误差 `0.0`，与 Ward 室内一致）、`b=34 → 0.8 m`、`b=68 → 1.6 m`；**陷阱**：`b=13 → 0.305882 m`，相对 `0.3 m` 偏差 `+5.882 mm > 1 µm`。
- **单箱上限**：`MAX_BOX_CELLS = 32768`（`engine/vector_structure_shapes.py`）。超高/大裙房必须按楼层段或开间拆分，禁止把整栋压成单一超限包围盒。
- **确定性种子**：`rng = Random(int(sha256("VW-163:{seed}:{salt}")[:8]))`，同种子输出严格一致。
- **硬不变量（防随机破坏真实开口）**：
  1. 量化先于细分：`err_quant(x, s) ≤ 1e-6 m`。
  2. 首层与标准层净高：`h_floor - h_slab ≥ h_door_clear + h_lintel_min`（`frame` 保持 `+Y`，门 `door=true` 去下槛，窗保留下槛）。
  3. 开间与墙垛：`n_bays = floor((W_cells - 2·p_min_cells) / w_bay_cells)`，余量对称吸收进端垛，净洞口 `w_open = (w_bay_cells - 2·jamb_cells)·s ≥ w_open_min`。
  4. 单调退台：`W_k ≤ W_{k-1}` 且 `D_k ≤ D_{k-1}`，禁止无支撑悬挑。

## 四种可选参数化形态思路

| 思路 | 案例依据（VW-157 已核验） | 关键公式 | 核心变量（单位） / 范围来源 | 限制与替代方案 |
|---|---|---|---|---|
| **M1 窄深沿街商住/商铺模块** | `R-01 Aesop Shibuya`（1F 宽 `2.6 m`、深 `7.8 m`、最大净高 `3.9 m`，3 层宿主总高未知） | `H = h_ground + j_h·s + (N-1)·h_upper + h_parapet`；严禁 `H_total / N` 均分 | `lot_w_m, lot_d_m`（`m`，假设 `4.0×10.0`）；`h_ground_m`（`m`，假设 `4.0`）；`h_upper_m`（`m`，假设 `3.2`）；`j_h ∈ [0, jitter]`（`cell`） | **限制**：`2.6 m` 非 `0.4 m` 整数倍，直接输入会产生量化偏差。**替代**：改用 `b=17` 对齐为 `2.4 m` 或 `2.8 m`，或独立室内 `room_profile`。 |
| **M2 商业裙房退台与转角公共界面** | `C-03 PARCO`（19F/3B 外部步行系统）、`C-01 Harakado`（10F/2B 露台）、`O-02 Sakura Stage`（多层平台） | `W_k = W_{k-1} - 2·s_{x,k}`，`D_k = D_{k-1} - 2·s_{z,k}`；转角退距仅取正交阶梯 `step_cells` | `s_{x,k}, s_{z,k} ≥ 0`（`m`，假设 `1.2–1.6`）；`corner_step_m`（`m`，假设 `1.2`）；`b=34`（`0.8 m`） | **限制**：`rectangle_lattice` 仅接受 4 顶点矩形，禁止斜切多边形墙。**替代**：用离散正交阶梯近似转角开放界面。 |
| **M3 高层塔楼比例与机电冠部** | `A-01 Park Court`（39F/503 户）、`O-01 Scramble Square East`（47F/7B，约 `230 m`）、`O-03 Shibuya Stream`（35F/4B，约 `180 m`） | `λ = H_total / min(W_tower, D_tower) ≤ λ_max`；`mech = (W_t//2, D_t//2, h_mech)` | `λ_max`（`1`，假设 `8.0`）；`h_podium/h_tower/h_mech`（`m`，假设 `4.8/3.2/6.4`）；`b=68`（`1.6 m`） | **限制**：粗网格 `1.6 m` 不适合直接切分细门窗；细部须交由子层/开间模块。**替代**：按楼层段切分，保持每箱 `≤ 32768`。 |
| **M4 双体量/庭院多空隙组合** | `A-03 Fudomae Apartment`（5F/14 户，前后双体量 + 6 竖向采光空隙，位于目黑） | `d_front + d_court + d_rear ≤ lot_d`；`n_void·w_void + (n_void+1)·p_min ≤ lot_w` | `n_void`（`1`，案例 `6`）；`w_void_m`（`m`，假设 `1.2`）；`d_court_m`（`m`，假设 `4.8`）；`b=17`（`0.4 m`） | **限制**：双体量连接楼梯依赖真实 `room registry`（对齐 `VW-151`）。**替代**：保留空隙占位与 `WAIT_INPUT` 接口，不擅自填实。 |

## 中性伪代码（通用管线）

```text
function eval_massing(family, params, seed):
    s = params.vec1_byte * 6.0 / 255.0
    assert 1 <= params.vec1_byte <= 255
    assert all(quant_error(d, s) <= 1e-6 for d in enforced_dims)
    rng = sha256_rng("VW-163", seed, family)
    tiers = build_orthogonal_tiers(family, params, s, rng)
    assert all(t.w_c <= prev.w_c and t.d_c <= prev.d_c for prev, t in pairs(tiers))
    assert all(t.w_c * t.h_c * t.d_c <= 32768 for t in tiers)
    openings = subdivide_bays(tiers[0].w_c, s, pier_min, bay_target, open_min)
    assert floor_clear >= door_clear + lintel_min
    assert no_forbidden_style_keys(output)
    return output   # 仅离线公式诊断，不代表已注册/渲染/可通行
```

## 确定性正负例实测输出（纯 Python CPU）

执行 `python3 tools/VW-163-massing-formulas.py`（总耗时 **`42.361 ms`**）：

| 用例 ID | 状态 | 总高 (`m`) | 最大单箱体素 | 拦截违规数 | 说明 |
|---|---|---:|---:|---:|---|
| `POS-M1-narrow-3F` | `OFFLINE_FORMULA_PASS` | `10.4` | `4000` | `0` | 首层 `4.0 m` + 上层 `2×3.2 m` |
| `POS-M2-podium-10F` | `OFFLINE_FORMULA_PASS` | `34.4` | `4500` | `0` | `b=34`（`0.8 m`），三段单调退台 |
| `POS-M3-tower-35F` | `OFFLINE_FORMULA_PASS` | `124.8` | `16740` | `0` | `b=68`（`1.6 m`），高宽比合规 |
| `POS-M4-courtyard-5F` | `OFFLINE_FORMULA_PASS` | `16.0` | `16800` | `0` | 前后双体量 + `6` 空隙槽位 |
| `NEG-M1-byte13-drift` | `OFFLINE_FORMULA_FAIL` | `9.17647` | `7488` | `6` | 拦截 `b=13`（`0.305882 m`）量化漂移 |
| `NEG-M1-crushed-floor` | `OFFLINE_FORMULA_FAIL` | `8.8` | `4000` | `1` | 拦截净高不足（压扁门洞+过梁） |
| `NEG-M2-illegal-overhang` | `OFFLINE_FORMULA_FAIL` | `34.4` | `4992` | `2` | 拦截负退台造成的无支撑悬挑 |
| `NEG-M3-over-slender-and-cells` | `OFFLINE_FORMULA_FAIL` | `241.2` | `40500` | `2` | 拦截超高高宽比与单箱超 `32768` |
| `NEG-M4-void-overflow` | `OFFLINE_FORMULA_FAIL` | `16.0` | `16800` | `1` | 拦截 `9` 空隙+墙垛超地块总宽 |

## 6 步验证门禁（`vector-world-proof`）

1. **定义结果 — `PASS`**：在不修改核心代码、不指定唯一美术风格的前提下，交付 ≥3 种（实为 4 种）可调参数化楼体形态公式、独立评估器与单元测试，证明合法开口与量化不变量可自动拦截非法随机输入。
2. **复现原状 — `PASS`**：核对 `vector-world @ a47c6e5ee7` 相对 `6b2baf162e` 仅新增 `VW-157–162` 23 个独立文档/工具/数据文件；确认仓内尚无楼体级 `VW-163` 参数公式草稿与对应离线校验器。
3. **先找已有实现 — `PASS`**：严格对齐 `engine/voxel_scale_tiers.py`（`ENV_MAX_SCALE = 6.0`）、`engine/vector_structure_shapes.py`（`MAX_BOX_CELLS = 32768`）、`VW-157` 已核验案例及 `VW-159-161-neutral-engine-contract.zh.md` 量化/开口合同，未重造编译器。
4. **让错误可被拦截 — `PASS`**：`tools/VW-163-massing-formulas.py` 内置量化误差（`≤ 1 µm`）、净高/洞口/墙垛、单调退台、地块边界、空隙总数、`MAX_BOX_CELLS` 与禁用风格键自动检查；初跑即真实拦截 `POS-M2`/`POS-M3` 在过细格距下的单箱超限并修正为合理粗网格参数。
5. **同条件复测 — `PASS`（CPU 单测与离线公式层）**：
   - `python3 tools/VW-163-massing-formulas.py`：`4/4` 正例 `OFFLINE_FORMULA_PASS`，`5/5` 反例 `OFFLINE_FORMULA_FAIL`，总耗时 **`42.361 ms`**。
   - `python3 -m unittest tests/test_VW-163_massing_formulas.py -v`：`8/8 OK`，总耗时 **`51.677 ms`**（用例体 `~1 ms`）。
6. **按证据交付 — 分层状态**：
   - 参数公式草稿 / 量化与开口不变量 / 反例拦截 / 无风格检查：`PASS`
   - 浏览器 WebGL2 GPU 渲染与实时帧耗时：`UNTESTED`
   - `ArenaBridge` / `/playtest` 真实 owner 注册与碰撞破坏实测：`WAIT_INPUT`
   - 斜切多边形外墙与未登记多层楼梯运行时支持：`UNKNOWN` / 需上游契约另行扩展（对齐 `VW-149/151`）

## 独立公式审查（以上原回执的 PASS 仅为概念草稿）
- 原始 M1 奇数剩余格只输出同一端数，可能少算一格；修订分别分配左右端垛并
  精确守恒。门、过梁与板厚最低值向上取整，净高按真实候选层高减板厚计算，
  不以连续请求宽度/高度代替离散候选。M1 total_height_m 只统计叠层，
  roof_envelope_height_m 单独包含其檐口候选高度。
- M2/M3 候选中确有原尺寸漂移（例如0.8格上的4.4层高、1.6格上的36宽）；
  输出原参数及各维度到网格的余差。保留粗网格草稿供选择，但不称原尺寸
  精确表达；退台最小值向上取整。M2/M3/M4 未实现可用层净高，标记 UNKNOWN。
- 双体量前后是平行体，不是竖向退台；后体可深于前体，须验证前体+庭院+后体
  不超地块。空隙与最小墙垛使用整数格复核，而非仅连续宽度比较；输出各自格数。
  不生成实际开洞、楼板或门窗，不证明支撑/采光/通行。
- 64个种子复跑 M1 的可选0..3格抖动，结果可重复且覆盖四种高度；M2/M3/M4
  当前种子只是记录，未实现随机变化，不能据此声称多样性。高宽比、悬挑、
  退台比例等是设计假设而非真实法规、承重或美术评分。
- 零/负楼层、不有限输入拒绝。单体 box_cells_est 只是包围盒格数量估计，
  不是实际构件/传输/运行槽位预算。所有输出 runtime_status=WAIT_INPUT。
案例来源沿用 VW-157，本次独立复核只检查公式实现，未重新调研外部建筑；
案例事实不等于脚本的尺寸、层高或格距，后者仍是可替换的设计参数。
