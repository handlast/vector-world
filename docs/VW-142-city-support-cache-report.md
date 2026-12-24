# VW-142｜构件支撑关系缓存：消掉跨区重复重建

> Historical record of v1, **not the supported entry point or latest benchmark**. For the corrected standalone route see [v2 exact support](VW-142-exact-support.md).

- **基线提交**：`handlast/vector-world @ 373b13d21ccd6fd33e913c68ecfb8be7726bcd3b`
- **简报来源**：`handlast/agent-briefs @ 3c877647e147673d292d654ef020e76d57aefef5` (`tasks/VW-142-city-immutable-support-template-cache-gate.md`)
- **运行环境**：Python `3.11.2` / NumPy `2.1.3` / SciPy `1.15.2` / Node `v18.20.4` / `Linux-6.12.105+-x86_64-with-glibc2.36` / 2 vCPU (`Intel(R) Xeon(R) Platinum 8481C`)
- **真实数据**：`web/tw-buildings/city/{district,grammar}.mjs` 导出 30 栋都市建筑、共 `12,641` 个真实构件（5 类原型：`department`, `curtain_wall`, `office`, `shopfront`, `mansion`）
- **计时单位**：全程统一 **`ms`**（CPU 墙钟时间，**严禁**外推为正式渲染帧率或 GPU 耗时）

## 1. 基准对照（35 次交错采样，单位：`ms`）

对照基线为未修改的 Ward 生产路径 `engine.structural_support_rules._face_contacts`（`@lru_cache(maxsize=4)`，以世界坐标 `xyz` 字节为键）。

| 阶段 | 路径 | n | p50 (ms) | p95 (ms) | max (ms) | 命中/未命中 |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| `cold_build` | Ward 生产 | 35 | 4.7054 | 32.0202 | 62.2275 | cold |
| `cold_build` | VW-142 模板缓存 | 35 | 8.8345 | 64.2455 | 211.6674 | cold（含 SHA-256 拓扑哈希与冻结） |
| `warm_revisit` | Ward 生产（新位置+旋转） | 35 | 4.4635 | 24.2521 | 30.7827 | 0 hit / 39 miss (`maxsize=4`) |
| `warm_revisit` | VW-142 模板缓存 | 35 | 0.0174 | 0.0264 | 0.0278 | 35 hit / 0 miss |
| `clone_instance` | VW-142 模板缓存 | 35 | 0.0056 | 0.0078 | 0.0162 | 新 owner/pose/velocity/damage |
| `ledger_restore` | Ward 生产重建 | 35 | 4.3564 | 23.2954 | 29.8745 | miss |
| `ledger_restore` | VW-142 稀疏账本+BFS | 35 | 0.0850 | 0.2220 | 0.3239 | template hit + 局部支撑重算 |

**整区 30 栋（12,641 构件）汇总**：冷建 Ward `192.9383 ms` vs VW-142 `341.8245 ms`；跨区平移复访 Ward `198.5500 ms` vs VW-142 **`0.2405 ms`**（30/30 命中）。

> 说明：冷建开销高出约 `+4.13 ms`（p50），来自首次计算不可变拓扑 SHA-256、承重角色边统计与只读数组冻结；热回访/复制实例/账本恢复均无需重建 `cKDTree` 与 CSR 图。

## 2. 真值校验与负例对照

- **Ward 局部拓扑等价**：`nw_01`（387 构件）无向边 `1599`（承重边 `812`），`nnz = 3198 == 3198`，拓扑 SHA-256 `00cc8d2125c51afdb2d1e198ff135720144730849a84aad3b3d2ec8087dcbd67` -> `PASS`
- **新位置与旋转复用**：`HIT`，且两实例 `owner_id`、`origin_xz`、`damage_mask`、`live_mask`、`velocity`、`diagnostics` 全部独立 -> `PASS`
- **模板不可变保护**：修改 `tpl.adj_csr.data[0]` 触发 `ValueError` -> `PASS`
- **不同种子 / 变尺寸 / 换材料 / 规则版本变更**：均生成不同缓存键并 `MISS` -> `PASS`
- **被删支撑与账本恢复**：微缩支撑柱删底层 `[0]` 后整柱失撑 `[false,false,false,false]`，账本恢复一致；真实 `city` `nw_01` 损伤 `3` 个承重基底构件，实例 B 损伤保持 `0`，实例 D 账本恢复与实例 A 的 `live_mask` 及支撑真值完全一致 -> `PASS`
- **跨 owner 接触反例**：两实例世界坐标重叠（`0.0` 与 `0.95`），删 `owner_X1` 底层支撑后 `X1` 失撑、`X2` 保持 `[true,true,true,true]`，无跨 owner 串边 -> `PASS`
- **非承重玻璃隔断反例**：底层 `glass` 无法向其上方 `concrete` 传递支撑 -> `PASS`
- **账本拓扑哈希不匹配拒载**：抛 `ValueError` -> `PASS`

## 3. `vector-world-proof` 6 步验证门禁状态

| 步骤 | 状态 | 说明 |
| :--- | :--- | :--- |
| 1. 定义结果 | `PASS` | 消掉跨区/新位置/旋转引起的重复支撑图重建，同时保持实例可变状态严格隔离与拓扑真值一致 |
| 2. 复现原状 | `PASS` | 实测 `engine.structural_support_rules._face_contacts`（`maxsize=4` + 世界 `xyz` 键）在 30 栋 `city` 平移复访中 0/35 命中、p50 `4.4635 ms` |
| 3. 先找已有实现 | `PASS` | 已核对 `engine/structural_support_rules.py`、`engine/building_collapse_connectivity.py` 与 `web/tw-buildings/city/{district,grammar}.mjs`，生产代码保持只读 |
| 4. 让错误可被拦截 | `PASS` | 新增独立 `tests/VW-142-test-support-template-cache.py` 与 `tools/VW-142-support-template-cache.py`，覆盖缓存键全要素、不可变冻结、账本哈希校验与 6 类反例 |
| 5. 同条件复测 | `PASS` | 同一 `city` 数据与交错采样顺序完成 35 次/阶段 `ms` 对比；5/5 单元测试通过 |
| 6. 按证据交付 | `PASS` / `UNTESTED` | Python/Node 参考模型与单测已验（`PASS`）；以下未覆盖项诚实标记如下 |

### 未验证与边界项

- 真实浏览器 WebGL2 / GPU 渲染与玩家实时按键破坏交互：`UNTESTED`（本任务为独立 CPU 支撑图原型，不改前端与 `world_game.py`）
- Rust 重写与原生引擎生产集成：`WAIT_INPUT`（按简报“先不重写 Rust”，待所有者与 Dot 独立复验后决定是否接入）
- `city` 外观预览的室内结构/碰撞与跨栋真实世界碰撞传递：`UNKNOWN`（当前 `/tw-buildings/city/` 为纯外观预览，不包含真实可进入室内与物理绑定）

## 4. 复跑命令

```bash
node tools/VW-142-export-city-parts.mjs --seed 11 --count 30 --out /tmp/VW-142-city-30.json
python3 tools/VW-142-support-template-cache.py --data /tmp/VW-142-city-30.json --samples 35 --out /tmp/VW-142-raw-evidence.json
python3 -m unittest tests/VW-142-test-support-template-cache.py -v
```
