# VW-140｜都市墙体局部破碎：独立原型与守恒验证

- 基线：`handlast/vector-world` `373b13d21ccd6fd33e913c68ecfb8be7726bcd3b`（tree `c48919d077fb105c1a66d04117cf2bf931b6e321`）
- 任务单：`handlast/agent-briefs` @ `3c877647e147673d292d654ef020e76d57aefef5` `tasks/VW-140-city-local-fracture-conservation-oracle.md`
- 边界：生产代码严格只读（未修改预览、着色器、渲染器、服务端、物理、战斗或 `engine/world_game.py`）；仅新增以 `VW-140` 命名的独立文件。

## 6 步验证门禁（`vector-world-proof`）

1. **定义结果 — `PASS`**：在 `web/tw-buildings/city/` 生成的 5 类真实构件（长墙、窗边、玻璃幕墙、楼板、柱）上施加局部命中后，应产生连续局部破口、保留未命中部分、生成非等大小立方的不规则多边形碎块、满足材料/体积/质量守恒、保留原体→子体 ID 关联、重复受击幂等且邻接支撑变化有上限；绝不能删除整构件或整栋楼。
2. **复现原状 — `PASS`**：从基线 `planDistrict(11, 30)` + `generateBuilding(lot, 11)`（12,641 个真实构件）只读提取 5 类构件；确认 `/tw-buildings/city/` 当前为纯外观预览（无运行时破坏与碰撞入口）。
3. **先找已有实现 — `PASS`**：核查现有 `engine/building_collapse_connectivity.py` 与 `engine/test_universal_building_destruction.py`，不重复造生产框架，在独立目录 `tools/VW-140-local-fracture/` 实现纯 Python 原型与 QA Oracle（零特判具体楼栋或技能名）。
4. **让错误可被拦截 — `PASS`**：在 `fracture_oracle.py` 实现 7 项自动不变量门禁及重复受击幂等检查；5 类伪坏实现反例（整件删除、等大小立方、质量泄漏 15%、孤儿 `parent_id`、无界级联）全部被拦截（5/5 `REJECTED`）。开发期门禁还捕获并修复了 `oblique_slice` 分支邻接级联分母不一致缺陷。
5. **同条件复测 — `PASS`（CPU 原型层）**：
   - 正例 5/5 `PASS`（`long_wall`、`window_edge`、`glass_curtain_wall`、`floor_slab`、`column_pier`），体积误差 `1.21e-16`~`5.12e-15`，质量误差 `0.00e+00`~`4.96e-15`，保留比例 `0.926144`~`0.9516`，碎块面积变异系数 `0.334`~`0.5339`，顶点数 `{4,5,6}`，单次耗时 `0.1282`~`0.3103 ms`。
   - 反例 4/4 `PASS`：`different_seed`（`101` vs `202` 不同哈希与 CV，`0.3377 ms`）、`oblique_slice`（保留 `0.790348`，误差 `1.23e-16`，`0.1737 ms`）、`edge_graze`（保留 `0.992743`，误差 `1.23e-16`，`0.1126 ms`）、`miss`（零变化，`0.003 ms`）。
   - 全套耗时：`7.2117 ms`（纯 Python CPU 测量）。
6. **按证据交付 — 分层状态**：
   - Python 算法/QA 守恒与反例：`PASS`
   - 浏览器/WebGL2 GPU 渲染与实时帧耗时：`UNTESTED`
   - 实时物理碰撞、碎块堆叠与玩家穿过洞口：`UNTESTED`
   - 生产都市街区接入验收：`WAIT_INPUT`（待所有者/Dot 复验后决定）

## 复跑命令

```bash
node tools/VW-140-local-fracture/extract_city_members.mjs
python3 tools/VW-140-local-fracture/test_VW-140_local_fracture.py
```

## 新增独立文件

- `tools/VW-140-local-fracture/extract_city_members.mjs`
- `tools/VW-140-local-fracture/fracture_oracle.py`
- `tools/VW-140-local-fracture/test_VW-140_local_fracture.py`
- `data/VW-140-city-members-sample.json`
- `data/VW-140-fracture-evidence.json`
- `docs/VW-140-local-fracture-conservation-oracle.md`
