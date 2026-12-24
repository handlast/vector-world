# VW-161｜后端建筑设计数据导入与约束检查雏形

- **基线**：`handlast/vector-world main @ 6b2baf162e0a1d8c781e02e47cd035f457ffc820`
- **任务来源**：`handlast/agent-briefs @ fc7262f1a8bdc8c8df91a884a464d4ca67b7960e` (`tasks/VW-161-urban-backend-design-import-preflight.md`)
- **与 `b5661328da` 差异核对**：`b5661328da..6b2baf162e` 仅合入 `VW-150`（7 个 `web/` 文件，`+552/-33`：`anime_arena.js`, `playtest.html`, `playtest_modes.js`, `playtest_modes.test.mjs`, `tw_live_material_bridge.js`, `tw_live_material_bridge.test.mjs`, `vector_renderer.js`），后端 Python 解析/生成/编译模块 **零变更**。

## 复用范围（无重写、不与 VW-149/151 重复）
- `engine/vector_structure_shapes.py`：`KINDS` (`beam`, `panel`, `angle`, `brace`, `wedge`, `frame`), `MAX_BOX_CELLS` (`32768`), `compile_shape`, `LatticeShape.contact_faces`, `physical_bounds`, `_transform`
- `engine/bonded_structure.py`：`MATERIAL` (`glass`, `steel`, `concrete`, `brick`), `MAX_MEMBERS` (`48`), `MAX_EDGES` (`128`), `MAX_SAMPLES` (`512`)
- `engine/building_frames.py`：`rigid_basis`
- `tools/tw_preview_roles.py` 线格式对齐：VEC1 字节估算 = `24 + 18 * occupied_cells`

## 新增独立文件
- `tools/VW-161-design-import-preflight.py`：独立导入前检查工具与 CLI
- `data/VW-161-design-import-samples.json`：9 组确定性正/反样例
- `tests/test_VW-161_design_import_preflight.py`：6 项单测与回归测试
- `docs/VW-161-design-import-preflight.md`：本说明

## 约束检查清单
1. 版本字段：`schema_version == "vw-design-import/1"`, `units == "m"`, `coord_frame == "y_up_rhs"`。
2. 米制坐标与量化：`origin_m`, `size_m`, `cell_size_m > 0`, 有限值；量化误差默认 `<= 0.015 m`；可选 `forward_dir` 经 `rigid_basis` 校验。
3. 来源 ID：`bldg_id`, `member_id`, `source_id` 非空且 `member_id` 唯一。
4. 角色与材质：显式白名单，禁止推断。
5. 形状：严格限定 `vector_structure_shapes.KINDS`，**禁止将不支持几何（如 `bezier_arch`）退化为随机方块**。
6. 重复与交叠：`DUPLICATE_MEMBER_ID`、`DUPLICATE_GEOMETRY`、`MEMBER_OVERLAP`。
7. 真实开口：`door_frame`/`window_frame` 必须为 `frame`（否则 `FAKE_OPENING_SHAPE`），且贯通内孔不得被其他构件封堵（`BLOCKED_OPENING`）。
8. 预算估算：对照 `MAX_MEMBERS=48`、`MAX_EDGES=128`、`MAX_SAMPLES=512` 与 VEC1 字节估算。

## 土豆姐技能（`vector-world-proof`）6 步门禁
1. **定义结果**：`PASS` — 对设计模型输出的通用构件 JSON 执行独立输入预检，合法构件返回编译后体素/开口/预算摘要，非法/不支持输入按错误码拒绝且零方块退化；生产核心保持只读。
2. **复现原状**：`PASS` — 已核对 `6b2baf162e` 与 `b5661328da` 差异（仅 `web/` 材质桥改动），确认后端已有 `vector_structure_shapes.py` / `bonded_structure.py` / `building_frames.py` 缺少面向外部设计模型 JSON 的统一预检入口。
3. **先找已有实现**：`PASS` — 直接复用上述 3 个现有后端模块及 `tw_preview_roles.py` VEC1 字节公式，未重写编译器、未改 `engine/world_game.py` 或受限核心。
4. **让错误可被拦截**：`PASS` — 新增工具与 9 组正反样例，覆盖 `UNSUPPORTED_SHAPE`、`FAKE_OPENING_SHAPE`、`BLOCKED_OPENING`、`DUPLICATE_MEMBER_ID`、`DUPLICATE_GEOMETRY`、`MEMBER_OVERLAP`、`QUANTIZATION_OUT_OF_TOLERANCE`、`INVALID_VERSION`、`INVALID_UNITS`、`MISSING_SOURCE_ID`、`INVALID_ROLE`、`INVALID_MATERIAL`、`INVALID_BUILDING_FRAME`、`BUDGET_EXCEEDED`。
5. **同条件复测**：`PASS` — CLI 全量 9 组样例 `9/9 matched`（总耗时 `3.761 ms`，`valid_entry_bay` 占用 `67` 格 / `1230` B / `0.972 ms`）；单测 `6/6 OK`（`10 ms`）。
6. **按证据交付**：
   - Python CPU 预检与单测：`PASS`
   - 干净基线 `git am` 与补丁 SHA256：待提交生成后回填实测值
   - 实机浏览器 WebGL2 / 游戏内加载与战斗破坏：`UNTESTED`（本任务为独立后端导入预检雏形，未接实机场景与渲染端）
   - 远端推送/PR/合并：`UNTESTED`（按红线禁止推送与修改 `main`）

## 独立审查修订（替换上面原版的判定和数值）
- 原正例使用 0.3m，实际 VEC1 width byte 13 解码 0.305882m，不能把它当成精确
  geometry PASS。修订样例使用 0.4m（byte 17），精确预检最大尺寸/位置/实际
  float32 中心误差均限定 1µm。仅计算格点误差不等于 wire 位置/尺寸一致。
- `origin_m` 是旋转之后最小占据格点的世界**中心**，默认格心原点 0，
  可选 `zero_center_m`（三个米值）；`size_m` 是旋转之前局部尺寸；
  单独的非单位 building forward frame 未参与真实编译，明确拒绝，使用每构件
  turns/mirror 表达正交旋转。门窗保持 +Y 向上，门有开口、窗有槛。
- 任意多边形、曲面、额外未知几何字段一律拒绝；不再接受被忽略的信息。
  可记录真实 `surface_name`（surface_catalog 非保留条目）与独立设计的 RGB
  元数据（24bit 整数）；bonded MATERIAL 四类别不等于实际渲染材质。
- 成功状态改名 OFFLINE_GEOMETRY_PASS，任何结果的 runtime_status 均为
  WAIT_INPUT，不允许注入游戏。开口检查只证明 frame 的格点孔洞无占据，
  不证明角色可走进房间或存在支撑、门扇状态。closed/glazed 窗口需要独立
  端点合同，当前预检仍拒绝把占据的开口称为开通。
- 固定 48/128/512 是旧 bonded arcade 预算，不是所有建筑的全局预算。
  `--geometry-only-report` 仅将此旧 prefab 超量报告为警告以测独立几何，
  绝非绕过实际运行时预算。当前实测 Ward 91999/92000 个槽仅剩一个。
  24+18N 只是独立 N 个环境单元的全量 mat16 行估算，不是实际 VEC1 封包，
  不含演员、已有槽位、差分、所有权和元数据。估计接触边也不是支撑/破坏证明。
- 样例 CLI 9/9 和测试 7/7；追加真实编译+坐标/旋转、角色和字段负控。
  当前没有任意新 owner/室内的运行时接入口。
