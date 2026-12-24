# VW-159｜通用都市构件库雏形（无美术绑定）

- 基线：`handlast/vector-world` `main @ 6b2baf162e0a1d8c781e02e47cd035f457ffc820`（tree `4470b7b6b97d73f3f7415b8b98ab58a7632b6acf`）
- 任务单：`handlast/agent-briefs @ fc7262f1a8bdc8c8df91a884a464d4ca67b7960e` `tasks/VW-159-urban-parametric-structure-catalog.md`
- 差异核对（相对 `b5661328da`）：仅合入 1 个 commit `6b2baf1` `feat(render): enable reversible TW material and ambient enhancement (VW-150)`（7 文件，`+552 / -33`：`web/anime_arena.js`、`web/playtest.html`、`web/playtest_modes.js`、`web/tests/playtest_modes.test.mjs`、`web/tests/tw_live_material_bridge.test.mjs`、`web/tw_live_material_bridge.js`、`web/vector_renderer.js`），未改动 `engine/vector_structure_shapes.py`、`engine/voxel_scale_tiers.py`、`engine/bonded_structure.py`、`engine/shibuya_bonded_buildings.py`、`engine/building_frames.py` 或 `engine/ward_interiors.py`。
- 边界：生产代码严格只读（未修改 `engine/world_game.py` 或任何受限核心）；仅新增以 `VW-159` 命名的 4 个独立文件；**无美术/风格绑定**（不含色板、贴图、光照或品牌流派）。

## 交付文件

- `tools/VW-159-structure-catalog/VW-159-schema.json`：独立 JSON Schema（draft 2020-12），约束无风格绑定字段（`style_bound: false`）、公制 `+Y` 坐标、运行上限、`reviewed_constraints` 及 8 类构件枚举。
- `tools/VW-159-structure-catalog/VW-159-catalog-sample.json`：最小构件样本（15 条：13 条可编译晶格正例 + 1 条楼梯 `WAIT_INPUT_ROOM_REGISTRY` + 1 条多边形倒角墙 `REJECTED_BY_RUNTIME_CONTRACT`），覆盖墙梁柱、玻璃窗/窗框、门、檐口、阳台、楼板、楼梯、店面设施全部 8 类。
- `tools/VW-159-structure-catalog/test_VW-159_structure_catalog.py`：直接复用 `engine/vector_structure_shapes.py` 与 `engine/voxel_scale_tiers.py` 的 Schema 校验、无风格字段检查、编译测试、量化误差报告与反例断言。
- `docs/VW-159-urban-parametric-structure-catalog.md`：本说明与 6 步门禁证据。

## 复用来源与已审查限制（VW-149 / VW-151）

- **几何编译**：`engine/vector_structure_shapes.py`（`beam` / `panel` / `angle` / `brace` / `wedge` / `frame`，`MAX_BOX_CELLS = 32768`，仅 90° 右手旋转与共面整数台阶）。
- **尺度量化**：`engine/voxel_scale_tiers.py`（`ENV_MAX_SCALE = 6.0`，字节 `[1,255]`，8 级 2× 阶梯 `0.02–2.56 m`）与 `engine/ward_interiors.py`（`CELL = 0.4 m`，精确对应字节 `17`）。
- **建筑/构件生成**：`engine/bonded_structure.py`（上限 `48/128/512`）、`engine/shibuya_bonded_buildings.py`（`DistrictBuilding` 上限 `300/360/2200`，`STEP = 3.66 m`）、`engine/vector_viaduct.py`（阶梯踏步模式）、`web/tw-buildings/city/grammar.mjs`（仅取构件角色与尺寸范围，剔除色板/灯效）。
- **VW-149 限制**：`engine/building_frames.py:rectangle_lattice` 仅接受 4 顶点矩形（误差 `0.012 m`）且 `FrameIndex` 调色板上限 16；任意多边形、带洞、退台与非 90° 斜板必须显式拒绝，禁止静默填成方块。
- **VW-151 限制**：多层室内与楼梯依赖受支持 `room registry` 与 `CELL = 0.4 m`；未登记的高层/多跑楼梯明确标为 `WAIT_INPUT_ROOM_REGISTRY`。

## 实测编译与量化误差（纯 Python CPU，单位 `ms`）

| 构件 ID | 格数 | 目标尺寸 (m) | 实编译尺寸 (m) | 晶格误差 (m) | VEC1 字节/解码 (m) | 编译耗时 (ms) |
|---|---:|---|---|---|---:|---:|
| `struct.column.steel_3m` | 8 | `(0.4, 3.2, 0.4)` | `(0.4, 3.2, 0.4)` | `(0.0, 0.0, 0.0)` | `17 / 0.4000` (`err=0.0`) | `0.0577` |
| `struct.beam.lintel_1p8m` | 6 | `(1.8, 0.3, 0.3)` | `(1.8, 0.3, 0.3)` | `(0.0, 0.0, 0.0)` | `13 / 0.3059` (`err=+0.0059`) | `0.0326` |
| `struct.wall.bay_panel_2p4m` | 42 | `(2.4, 2.8, 0.4)` | `(2.4, 2.8, 0.4)` | `(0.0, 0.0, 0.0)` | `17 / 0.4000` (`err=0.0`) | `0.0747` |
| `opening.window_frame.std_1p8x1p5m` | 18 | `(1.8, 1.5, 0.3)` | `(1.8, 1.5, 0.3)` | `(0.0, 0.0, 0.0)` | `13 / 0.3059` (`err=+0.0059`) | `0.0904` |
| `opening.window_glazing.panel_1p2x0p9m` | 12 | `(1.2, 0.9, 0.04)` | `(1.2, 0.9, 0.3)` | `(0.0, 0.0, +0.26)` | `13 / 0.3059` (`err=+0.0059`) | `0.0306` |
| `opening.door_frame.clear_1p2x2p1m` | 20 | `(1.8, 2.4, 0.3)` | `(1.8, 2.4, 0.3)` | `(0.0, 0.0, 0.0)` | `13 / 0.3059` (`err=+0.0059`) | `0.0543` |
| `envelope.cornice.edge_wedge_2p4m` | 18 | `(2.4, 0.6, 0.6)` | `(2.4, 0.6, 0.6)` | `(0.0, 0.0, 0.0)` | `13 / 0.3059` (`err=+0.0059`) | `0.0378` |
| `envelope.parapet.roof_lip_3p6m` | 27 | `(3.6, 1.2, 0.4)` | `(3.6, 1.2, 0.4)` | `(0.0, 0.0, 0.0)` | `17 / 0.4000` (`err=0.0`) | `0.0555` |
| `facade.balcony_slab.cantilever_3p2x1p2m` | 24 | `(3.2, 0.4, 1.2)` | `(3.2, 0.4, 1.2)` | `(0.0, 0.0, 0.0)` | `17 / 0.4000` (`err=0.0`) | `0.0410` |
| `facade.balcony_guard.rail_3p2m` | 24 | `(3.2, 1.1, 0.08)` | `(3.2, 1.2, 0.4)` | `(0.0, +0.1, +0.32)` | `17 / 0.4000` (`err=0.0`) | `0.0432` |
| `struct.floor_slab.module_4p8x3p6m` | 108 | `(4.8, 0.4, 3.6)` | `(4.8, 0.4, 3.6)` | `(0.0, 0.0, 0.0)` | `17 / 0.4000` (`err=0.0`) | `0.1338` |
| `retail.storefront.canopy_and_awning_bay` | 27 | `(3.2, 0.8, 1.2)` | `(3.2, 0.8, 1.2)` | `(0.0, 0.0, 0.0)` | `17 / 0.4000` (`err=0.0`) | `0.0445` |
| `retail.storefront.sign_box_2p4m` | 12 | `(2.4, 0.8, 0.4)` | `(2.4, 0.8, 0.4)` | `(0.0, 0.0, 0.0)` | `17 / 0.4000` (`err=0.0`) | `0.0270` |

## 6 步验证门禁（`vector-world-proof`）

1. **定义结果 — `PASS`**：在不修改核心代码、不绑定美术风格的前提下，交付覆盖 8 类都市构件的独立 Schema、最小样本与测试，用真实可表达尺寸编译并显式记录量化误差与不可表达拒绝项。
2. **复现原状 — `PASS`**：核对 `vector-world @ 6b2baf162e` 与 `b5661328da` 差异（仅 `VW-150` 渲染材质桥 7 文件）；确认原仓尚无统一的独立无风格构件目录 JSON Schema 与量化汇总。
3. **先找已有实现 — `PASS`**：直接复用 `engine/vector_structure_shapes.py`、`engine/voxel_scale_tiers.py`、`engine/ward_interiors.py`、`engine/bonded_structure.py`、`engine/shibuya_bonded_buildings.py`、`engine/vector_viaduct.py` 与 `web/tw-buildings/city/grammar.mjs` 构件语义；对齐 `VW-149/151` 限制，未重造编译器。
4. **让错误可被拦截 — `PASS`**：`test_VW-159_structure_catalog.py` 内置 Draft 2020-12 Schema 校验、禁用风格键扫描（`color/hex/rgb/palette/style/theme/texture/...`）、8 类完整性与 ID 唯一性检查、薄玻璃膨胀误差断言、门框-过梁 6 面接触断言、引擎非法输入拒绝断言（立方梁、重叠面）及反例状态校验。
5. **同条件复测 — `PASS`（CPU 单测与编译层）**：
   - `python3 tools/VW-159-structure-catalog/test_VW-159_structure_catalog.py --report`：`5/5 OK`，耗时 `66 ms`（报告编译总耗时 `1.1005 ms`）。
   - `PYTHONPATH=engine python3 -m unittest engine/test_vector_structure_shapes.py engine/test_voxel_scale_tiers.py -v`：`15/15 OK`，耗时 `16 ms`。
6. **按证据交付 — 分层状态**：
   - 独立 Schema / 无风格契约 / 晶格编译 / 量化误差 / 反例拦截：`PASS`
   - 实际 `/playtest` 浏览器 WebGL2 GPU 渲染与实时帧耗时：`UNTESTED`
   - 多层室内楼梯正式 `room registry` 接入：`WAIT_INPUT`（对齐 `VW-151`）
   - 任意多边形/非 90° 斜板运行时支持：`REJECTED_BY_RUNTIME_CONTRACT`（对齐 `VW-149` 与 `STRUCTURAL_CONTACT_AND_DEBRIS_SUPPORT.md`）

## 独立复核修订（当前结论覆盖上面的原始交付自测标签）
13 个可编译记录不等于 13 个精确 VEC1 构件。7 个为 OFFLINE_EXACT，6 个为
WAIT_INPUT_GEOMETRY：0.3m 单元的真实 byte=13 解码为 0.305882m，与原中心间距
产生 5.882mm 正体积重叠，开口也会变窄；薄玻璃 0.04→0.3m，栏杆
0.08→0.4m 且 1.1→1.2m，均不得当作可表达正例。报告中最近的自适应 tier
（例如 .32）不等于实际 VEC1 byte，也不等于 Ward CELL=.4。
OFFLINE_EXACT 仅证明独立构件包围尺寸、单元量化和记录的局部开口尺寸，不证明
摆放组合不重叠、真实载荷支撑、材料语义/像素、房间、实战、流式预算或注册。
material_slot 是抽象语义标签，不是 surface_catalog 的实际材质编号。
目录元件 origin 是各自示意坐标，不是同一栋已组装建筑；组合需用独立输入预检。
