# VW-143｜都市破坏后的视觉与眼睛：LOD不能复活墙体（独立验收报告）

- 任务编号：`VW-143`
- 基线仓库：`handlast/vector-world @ 373b13d21ccd6fd33e913c68ecfb8be7726bcd3b`（tree `c48919d077fb105c1a66d04117cf2bf931b6e321`）
- 任务单来源：`handlast/agent-briefs @ 3c877647e147673d292d654ef020e76d57aefef5` — `tasks/VW-143-city-destruction-render-readout-consistency.md`
- 计时单位：统一 **`ms`**（严禁使用 FPS；CPU/单测耗时不等于 GPU 画面显示延迟）
- 生产代码改动：**无**（严格只读，仅新增带 `VW-143`/`vw143` 编号的独立 QA 文件）

## 1. 6 步验证门禁（`.agents/skills/vector-world-proof/SKILL.md`）

1. **定义结果**：在现代都市区块（`/tw-buildings/city/`）与既有真实破坏控制场景（涩谷区 LOD / 破坏权威链路）中，针对重复受击、跨区卸载重载、近远几何 LOD 切换（`76m/84m` 滞回）与切镜头再回，完整墙、破口、掉落碎块必须分别关联真实成员与状态；同帧提交证据与实际像素可见证据严格分离；不得复活已毁墙、旧影子/旧 AO 遮蔽或误删未命中邻墙，不得用远景壳遮盖破口骗过碰撞。
2. **复现原状**：
   - `/tw-buildings/city/README.md` 明确声明当前为外观预览（无室内平面、无角色碰撞、无破坏与战斗挂钩）。
   - `/tw-buildings/city/render.mjs` 在初始化时生成固定 `occluders`、AO 与光场；阴影在切换光照预设时重烘焙，但沿用原遮挡体。没有按构件失效接口。
   - `/tw-buildings/city/bake.mjs` 的 `bakeSector.apply({ macro, detail })` 直接从初始 `lists.macro`/`lists.detail` 拷贝索引，无 `destroyedSet`/`hiddenMembers` 过滤；一旦接入破坏而不加过滤，切远/切近 LOD 会复活已毁墙体。
   - `web/arena/typed_shape_eye.js` 对 `fracture` 三角形显式标记 `owner: null, member: null, identity: 'frame-local'`，不会伪造持久化成员 ID。
   - 使用模拟渲染器与一次合并数据包的前端逻辑单测显示 `web/arena/shibuya_ward_battle_lod.js` 在 `applyDelta({ remove, add, damaged })` 跨区卸载重载后保持 `damagedMap` 与 `exposed` 状态，未命中邻墙维持 `surveyCovered = 1`。
3. **先找已有实现**：复用既有模块职责边界，不另起生产框架：`web/tw-buildings/city/{render,bake,district}.mjs` 负责都市外观预览与块级 LOD；`web/arena/shibuya_ward_battle_lod.js` 与 `web/shibuya_ward_renderer.js` 负责真实受损账本与跨区同步；`web/arena/typed_shape_eye.js` 负责单 Pass 几何读取与 `frame-local` 诚实标记；`engine/test_city_destruction_authority.py` 与 `engine/test_combat_readout.py` 负责后端权威校验。
4. **让错误可被拦截**：新增独立 QA 数据表 `tools/vw143_city_lod_consistency_data.json` 与独立只读检查脚本 `tools/vw143_city_lod_consistency_check.mjs`，覆盖 3 组正例与 5 组负例拦截（朴素未过滤 LOD 复活墙体、静态阴影遮挡体幽灵影子、仅同帧提交冒充像素可见、远景壳遮盖破口欺骗碰撞、误删未命中邻墙）。
5. **同条件复测**：在干净基线 `373b13d21ccd6fd33e913c68ecfb8be7726bcd3b` 上运行全部独立检查与既有控制测试（见第 2、3 节）。
6. **按证据交付**：逐条区分 `PASS` / `FAIL` / `UNTESTED` / `UNKNOWN` / `WAIT_INPUT`（不以提交状态替代像素可见，不以无头单测替代真实浏览器/GPU 验收）。

## 2. 验收状态矩阵

| 编号 / 检查项 | 状态 | 类别 | 实测耗时 (`ms`) | 证据说明 |
| :--- | :--- | :--- | ---: | :--- |
| `city_preview_lod_contract` | `PASS` | 都市预览静态 | 0.277 | 原报告仅检测源码字样；执行版以第 6 节为准 |
| `city_preview_real_destruction_hook` | `WAIT_INPUT` | 都市预览静态 | 0.000 | `/tw-buildings/city/` 仅为外观预览，未接入真实破坏/碰撞/战斗 |
| `city_preview_bake_sector_naive_lod_risk` | `PASS` | 都市预览静态 | 0.000 | 已锁定基线风险：`apply()` 无已毁过滤，阴影/AO/光场无按成员失效 |
| `typed_shape_eye_fracture_identity_honesty` | `PASS` | 眼睛读取静态 | 0.053 | `fracture` 显式标记 `owner:null, member:null, identity:'frame-local'` |
| `control_shibuya_ward_lod_damage_reload` | `PASS` | 真实破坏控制(单测) | 0.495 | 跨区 `remove+add+damaged` 后 `b_hit` 维持暴露且 `surveyCovered=0`，`b_unhit` 保持 `1` |
| `pos_repeated_hit_breach` | `PASS` | 合成模型正例 | 1.125 | 重复受击移除目标成员与遮挡体，碎块关联源成员，未命中邻墙保留 |
| `pos_lod_hysteresis_no_resurrection` | `PASS` | 合成模型正例 | 0.036 | 穿越 `>84m` 再回 `<76m` 滞回带不复活已毁墙 |
| `pos_cross_zone_evict_and_reload` | `PASS` | 合成模型正例 | 0.020 | 合成成员的隐藏/恢复检查（不是实际阴影图） |
| `neg_naive_lod_resurrects_destroyed_wall` | `PASS` | 负例拦截 | 0.062 | 成功拦截 `no_wall_resurrection` |
| `neg_static_shadow_occluder_ghost` | `PASS` | 负例拦截 | 0.023 | 成功拦截 `no_stale_shadow` |
| `neg_submission_masquerades_as_visible` | `PASS` | 负例拦截 | 0.034 | 成功拦截 `offline_fixture_has_no_verifiable_pixel_readback` |
| `neg_far_shell_hides_breach_for_collision` | `PASS` | 负例拦截 | 0.021 | 成功拦截 `no_far_shell_occlusion_fraud` |
| `neg_unhit_neighbor_collateral_delete` | `PASS` | 负例拦截 | 0.037 | 成功拦截 `preserve_unhit_neighbors` |
| `existing_node_control_suite` | `PASS` | 原始环境 Node 记录 | 1438.315 | `combat_readout`、`shibuya_ward_battle_lod`、`tw-city-perf` 共 9 项通过 |
| `existing_node_registerHooks_tests` | `UNKNOWN` | 环境限制 | - | 沙盒为 Node v18.20.4，缺少 `node:module` `registerHooks`（5 项既有测试无法启动） |
| `existing_python_destruction_control` | `PASS` | 原始环境 Python 记录 | 68251.000 | `test_city_destruction_authority` + `test_combat_readout` 共 23 项 `OK` |
| `live_browser_webgl2_pixel_visibility` | `UNKNOWN` | 硬件/浏览器边界 | 0.000 | 无头沙盒未执行真实交互浏览器 WebGL2 帧读回与肉眼验收 |
| `live_city_destruction_end_to_end` | `WAIT_INPUT` | 集成边界 | - | 待首个小型真实都市街区接入破坏/碰撞/ WebSocket 协议后再验收 |

## 3. 环境与复跑命令

- 运行环境：Linux sandbox、`git 2.39.5`、`Python 3.11.2`（`numpy 2.1.3`）、`Node.js v18.20.4`（无 `pytest`、无 `playwright`）
- 复跑命令：

```bash
node tools/vw143_city_lod_consistency_check.mjs
node --test web/tests/tw-city-perf.test.mjs web/tests/combat_readout.test.mjs web/tests/shibuya_ward_battle_lod.test.mjs
PYTHONPATH=engine python3 -m unittest test_city_destruction_authority test_combat_readout
```

## 4. 新增文件清单

- `docs/VW-143-city-destruction-render-readout-consistency.md`
- `tools/vw143_city_lod_consistency_data.json`
- `tools/vw143_city_lod_consistency_check.mjs`
- `tools/vw143_independent_qa.test.mjs`

## 5. 接入前最小建议（仅供 Dot 后续决策，本任务未改生产代码）

- 在真实都市街区接入破坏时，给 `bakeSector` 增加按成员过滤的 `destroyedMembers` 掩码，避免 `apply()` 在 LOD 切换时从原始 `lists.macro`/`lists.detail` 复活已毁墙体。
- 将 `occluders` 与 `shadow`/`ao` 烘焙改为支持按成员增量失效或局部重烘，消除旧影子残留。
- 接入时保持同帧提交（buffer/drawRange/uniform）与真实可见像素读回分离；未取得真实硬件读回前不标记 `PIXEL_VISIBLE_PASS`。


## 6. 独立复验

- 原附件仍能打印 12 PASS / 1 WAIT_INPUT / 1 UNKNOWN；原版后两项合成正例打的是不存在的 `blkB/blkC` 成员，实际零命中也能 PASS。新校验要求真实命中指定的夹具成员、先卸载后恢复、仅关联已破碎的碎片来源；四类修改后的失败输入均被拒绝。不接受布尔值自报真实像素。
- `node --test tools/vw143_independent_qa.test.mjs`（Node 24.24.0）：3/3。真实 seed=11 区块，76/84m 返回支路按约定，范围内 `37368 → 22428 → 37368` 三角形；同一固定拾取射线仍打到 `nw_01/gf/front/col1`。以实际构件列表重新烘焙、只删除该件，原 0.800m 的首击变为 1.277m 的实心 `nw_01/core/main`，不是可穿破口；同面 `col2` 未动。拿原始列表重烘焙会复原目标构件。这个对照是几何反事实，不是现有功能真实开火。
- LOD 切换未改变阴影、AO、光场的 CPU 纹理数据。夜→日确实重烘焙阴影，日→夜恢复字节一致，但未测构件损伤后的实际画面影子。旧眼睛函数用实际 Three 缓冲读出一个裁限三角；帧回调在不匹配相机时不出记录，匹配时只报 `submitted`，像素/遮挡仍 `unknown`，裁限外不报三角。此处回调由测试驱动，不是 GPU 帧。
- 既有 Node 城市、LOD、战斗回执 19/19；12 项选定 Python 控制 12/12，包括旧涩谷实际后端技能、真卸载回访与旧东京远景回访。新城市战斗/碰撞/同帧画面依然未接入。
- 离线检查默认写报告并允许 WAIT_INPUT；指定 `--require-runtime` 明确退出 2，不能把离线通过当做上线许可。
