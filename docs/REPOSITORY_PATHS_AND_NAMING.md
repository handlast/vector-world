# 向量世界｜从路径判断职责

**目录交代运行环境，文件名交代对象和动作。** 接手一项任务时，先找谁做决定，再找谁显示结果。不要根据文件大小、更新时间或版本号猜入口。

## 按任务找入口

| 想改什么 | 从哪里读起 | 不应混淆 |
| --- | --- | --- |
| 启动、网络、切图 | [游戏服务](../engine/web_bridge.py) → [网页入口](../web/index.html) → [战场](../web/anime_arena.js) | 服务发送场景状态；[浏览器切图门控](../web/arena/vec1_scene_snapshot_gate.js) 等待完整 VEC1 帧，不生成地图 |
| 新增技能或 Boss | [技能蓝图](../engine/data/skills/) / [Boss 蓝图](../engine/data/bosses/) → [注册加载器](../engine/skill_boss_blueprint_loader.py) → [技能运行时](../engine/skill_runtime.py) | [配招面板](../web/arena/vector_loadout_editor_panel.js) 提交方案，不计算命中 |
| 城市场景、坍塌与落地 | [场景蓝图](../engine/data/scenes/) → [场景构建](../engine/scene_blueprint.py) → [破坏结算](../engine/scene_destruction.py) | [建筑连通性](../engine/building_collapse_connectivity.py) 判失去支撑，[残骸接触](../engine/debris_support_contacts.py) 查落点，[增量编码](../engine/vec1_environment_delta.py) 负责传输 |
| 角色、动作、镜头 | [角色适配](../web/voxel_roster_adapter.js)、[战斗骨架](../web/anime_combat_rig.js)、[第一人称手势轨迹](../web/arena/fps_cast_hand_tracks.js)、[对决取景](../web/arena/duel_motion_and_camera_framing.js) | `web/previews/` 中有独立预览，也有适配器直接导入的模型工厂。不能把整个目录视为可删演示 |
| 验证和离线检查 | [测试命令](../README.md#文件与验证)、[浏览器联调](../tools/verify_standalone_browser.py)、[屋顶破坏对照](../scripts/ablation_rooftop_destruction.py) | `engine/test_*.py` 验证服务与规则，`web/tests/*.test.mjs` 验证前端；都不代替真机帧率测量 |

## 命名约定

- Python 和战场 JS 用 `snake_case`；新测试用 `engine/test_<行为>.py`、`web/tests/<模块或行为>.test.mjs`。保留已有独立资源包和语言生态约定。
- 写明具体职责：`debris_support_contacts.py` 表达查询，`building_collapse_connectivity.py` 表达连通性。不要用 `new`、`reworked`、`followup`、`opt` 或轮次号代替职责。协议名 VEC1、明确的版本基线和统计快照保留版本。
- `web/arena/` 放战场页面的内部模块，`web/tests/` 仍保持一层，避免漏过现有发现命令。先追踪 HTML、绝对路径、相对路径和动态导入，再决定是否移动。Python 保留现有平铺导入方式，尤其检查 `debris_batch.warmup()` 按字符串加载的加速模块。
- 保持启动脚本、服务地址、资源 ID、存档名、蓝图与材质标识稳定。不要机械重命名已有 CLI、被外部导入的公共接口、第三方依赖、导出包或历史基线数据。仅大小写不同的名字不能共存。

## 内部路径迁移表

基线 `92984e9`。旧路径只用于查历史；已有私有脚本若直接导入这些内部模块，需要按表迁移。不提供旧 URL 的重定向。更新时完整部署同一提交，重启服务并刷新页面，避免新旧浏览器模块混用。

| 原路径 | 现路径 |
| --- | --- |
| `docs/EXTRACTION.md` | [`docs/STANDALONE_GAME_MIGRATION_SCOPE.md`](../docs/STANDALONE_GAME_MIGRATION_SCOPE.md) |
| `docs/natural_vector_presets.md` | [`docs/NATURAL_PRESET_GEOMETRY_AND_COLLISION.md`](../docs/NATURAL_PRESET_GEOMETRY_AND_COLLISION.md) |
| `docs/structural-contact-followup.md` | [`docs/STRUCTURAL_CONTACT_AND_DEBRIS_SUPPORT.md`](../docs/STRUCTURAL_CONTACT_AND_DEBRIS_SUPPORT.md) |
| `engine/blueprint_loader.py` | [`engine/skill_boss_blueprint_loader.py`](../engine/skill_boss_blueprint_loader.py) |
| `engine/collapse_batch.py` | [`engine/building_collapse_connectivity.py`](../engine/building_collapse_connectivity.py) |
| `engine/compact_grid.py` | [`engine/glyph_color_depth_grid.py`](../engine/glyph_color_depth_grid.py) |
| `engine/support_batch.py` | [`engine/debris_support_contacts.py`](../engine/debris_support_contacts.py) |
| `engine/test_building_shatter_opt.py` | [`engine/test_building_fragment_integrity.py`](../engine/test_building_fragment_integrity.py) |
| `engine/test_chant_hud_truth.py` | [`engine/test_chant_hud_confirmed_events.py`](../engine/test_chant_hud_confirmed_events.py) |
| `engine/test_shinjuku_style.py` | [`engine/test_shinjuku_duel_decisions.py`](../engine/test_shinjuku_duel_decisions.py) |
| `engine/test_v4_batch_kernels.py` | [`engine/test_destruction_and_vec1_kernel_parity.py`](../engine/test_destruction_and_vec1_kernel_parity.py) |
| `engine/test_v5_furnace_and_park.py` | [`engine/test_furnace_shockwave_and_debris_parking.py`](../engine/test_furnace_shockwave_and_debris_parking.py) |
| `engine/test_void_furnace_followup.py` | [`engine/test_void_control_and_furnace_boundaries.py`](../engine/test_void_control_and_furnace_boundaries.py) |
| `engine/vec1_batch.py` | [`engine/vec1_environment_delta.py`](../engine/vec1_environment_delta.py) |
| `web/arena_scene_frames.js` | [`web/arena/vec1_scene_snapshot_gate.js`](../web/arena/vec1_scene_snapshot_gate.js) |
| `web/duel_readability.js` | [`web/arena/duel_motion_and_camera_framing.js`](../web/arena/duel_motion_and_camera_framing.js) |
| `web/fps_reworked_cast_poses.js` | [`web/arena/fps_cast_hand_tracks.js`](../web/arena/fps_cast_hand_tracks.js) |
| `web/impact_pulse.js` | [`web/arena/hit_pulse_deduplication.js`](../web/arena/hit_pulse_deduplication.js) |
| `web/loadout_lab.js` | [`web/arena/vector_loadout_editor_panel.js`](../web/arena/vector_loadout_editor_panel.js) |
| `web/tests/arena_scene_frames.test.mjs` | [`web/tests/vec1_scene_snapshot_gate.test.mjs`](../web/tests/vec1_scene_snapshot_gate.test.mjs) |
| `web/tests/duel_readability.test.mjs` | [`web/tests/duel_motion_and_camera_framing.test.mjs`](../web/tests/duel_motion_and_camera_framing.test.mjs) |
| `web/tests/fps_reworked_cast_poses.test.mjs` | [`web/tests/fps_cast_hand_tracks.test.mjs`](../web/tests/fps_cast_hand_tracks.test.mjs) |
| `web/tests/impact_pulse.test.mjs` | [`web/tests/hit_pulse_deduplication.test.mjs`](../web/tests/hit_pulse_deduplication.test.mjs) |

回滚时在工作分支上对整笔命名提交执行 `git revert <命名提交的SHA>`，让文件移动、调用点和热身加载同时退回；不要只还原一个模块。用根目录 README 的回归命令复查启动、配招面板和切图。
