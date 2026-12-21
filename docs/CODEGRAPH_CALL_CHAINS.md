# Vector World — 核心调用链与模块依赖图谱

> **生成依据**：基于 `CodeGraph v1.6.2` 对当前分支（`codegraph/compiler-audit @ 6de2829`）静态 AST 图谱（`.codegraph/codegraph.db`）自动提取。  
> **用途**：本文件为纯文本轻量版架构导航，可直接随 Git 推送至云电脑/远程仓库；云电脑中的 AI 代理无需下载 250 MB 工具或 42 MB SQLite 数据库即可快速定位核心入口、调用链与高影响面枢纽。

---

## 1. 仓库代码规模与模块分布

- **索引规模**：`529` 文件（Python `297` / JavaScript `231` / Rust `1`），`9,838` 符号节点，`29,656` 关系边（`calls: 14,749`、`contains: 9,317`、`references: 2,522`、`imports: 1,680`、`instantiates: 1,374`）。
- **顶层源码分布**：
  - `engine/`：`258` 文件 — Python 后端物理、AI、技能、领域、场景构建与 WebSocket 桥接（含 `engine/rust_physics`: 1）
  - `web/`：`223` 文件 — Three.js 渲染、骨骼动作、第一人称控制、VFX、预览与前端测试（`web/tests`: 78、`web/previews`: 37、`web/arena`: 25、`web/voxel_models`: 5）
  - `tools/`：`37` 文件 — 自动化视觉证据、通用失败闭环验收器（Universal Verifier）、Chromium 验收、帧分析与消融基准（`qfront_frames`: 5、`bvb_director`: 4、`qfront_pursuit`: 2、`verifier_adapters`: 2）
  - `scripts/`：`10` 文件 — 东京街区测绘与辅助脚本（`scripts/tokyo_survey`: 7）
  - `data/`：`1` 文件 — `data/city-surveys`

---

## 2. 端到端主干架构总览

```text
启动黑客松-日漫3D版.cmd
  └─ python engine/web_bridge.py --open-browser  (main:3237 -> _BrowserLaunchServer)
       ├─ HTTP 路由:
       │    GET /             (engine/web_bridge.py:2988 -> index)
       │    GET /playtest/lab (engine/web_bridge.py:2994 -> playtest_hub)
       │    GET /playtest     (engine/web_bridge.py:2995 -> playtest_hub)
       └─ WebSocket 端点:
            websocket_endpoint (engine/web_bridge.py:3019) / playtest_hub_ws (:3001)
              ├── [上行指令] apply_command (:2262) / apply_prompt (:2833)
              │     ├─ 移动/瞬移: _move_player / _stop_walk / _player_blink
              │     ├─ 技能释放: _spawn_skill / _handle_slash_charge / _cast_loadout_slot
              │     └─ 领域/黑洞: _open_domain / _cast_domain_war / _cast_building_black_hole
              ├── [定时步进] advance (:1790) -> _advance_tick (:1810)
              │     ├─ 引擎世界更新: engine/world_game.py::update (:4788)
              │     ├─ 战斗AI与物理: engine/boss_ai.py::step_all (:1380)
              │     ├─ 投射物与打击感: engine/combat_feel.py::step_projectiles (:734)
              │     ├─ 领域展开与对波: engine/domain_engine.py::update (:954)
              │     ├─ 导演节拍与咏唱: engine/anime_director.py::step (:1245)
              │     ├─ 十种影法术: engine/ten_shadows.py::step_ten_shadows (:253)
              │     └─ 场景破坏与坍塌: engine/scene_destruction.py::update (:2723)
              └── [下行推送]
                    ├─ JSON 状态包: public_state (:1653) ──WS──> web/anime_arena.js::applyMessage (:3319) -> applyState (:3656)
                    └─ 二进制向量帧: vector_frame (:649) ──WS──> web/vector_renderer.js::applyBinaryFrame (:1107)
                                                                       │
                                                                       ▼
                                                            web/anime_arena.js::animate (:3959)
                                                              ├─ updateCamera (:2578)
                                                              ├─ AnimeCombatRig.update (web/anime_combat_rig.js:1033)
                                                              ├─ DomainClashVfx.sync (web/domain_clash_vfx.js:267)
                                                              └─ renderArenaFrame
```

---

## 3. 核心业务调用链详解

### 链 1：后端主循环、指令分发与双通道状态推送（`engine/web_bridge.py`）

1. **步进主入口 `advance` (`:1790`)**
   - `_advance_walk` (`:920`) — 玩家持续步行推进
   - `_advance_tick` (`:1810`) — 单帧物理与系统步进：
     - `_sync_macro_streamer` (`:1419`) — 宏城区块流式同步
     - `_advance_manual_cleave` (`:1990`) — 手动斩击推进
     - `engine/sweep_course.py:181` (`step`) — 扫荡赛道步进
     - `engine/world_game.py:940` (`ground_height`) / `:1017` (`support_height`) — 地面与支撑高度查询
     - `engine/yuta_combat.py:303` (`advance`) — 乙骨/里香协同战斗步进
   - `engine/skill_ab.py:69` (`step`) — 技能 A/B 实验态步进

2. **客户端指令入口 `apply_command` (`:2262`, 46 路分发)**
   - **基础与移动**：`reset` (`:471`), `_setup_skill_ab` (`:477`), `_fps_aim` (`:866`), `_player_direction` (`:870`), `_move_player` (`:887`), `_stop_walk` (`:912`), `_player_blink` (`:963`)
   - **技能与装填**：`_spawn_skill` (`:2032`), `_cast_loadout_slot` (`:2101`), `_handle_slash_charge` (`:2152`), `_world_slash_ready` (`:1983`), `_gojo_technique_denial` (`:2019`)
   - **领域与特殊技**：`_open_domain` (`:1915`), `_cast_domain_war` (`:1924`), `_cast_building_black_hole` (`:1973`)

3. **JSON 状态序列化 `public_state` (`:1653`)**
   - 本地组装：`_serialize_actors` (`:1028`), `_serialize_buildings` (`:1492`), `_serialize_rigid_blocks` (`:1499`), `_serialize_projectiles` (`:1532`), `_serialize_domains` (`:1568`), `_world_slash_windup` (`:1554`), `_impact_flash` (`:1621`), `_sync_macro_streamer` (`:1419`), `_consume_macro_update` (`:1448`)
   - 跨模块采集：`body_links.py:26` (`broken`), `skill_ab.py:156` (`serialize`), `surface_cut.py:296` (`visible_marks`), `sweep_course.py:223` (`status`), `ten_shadows.py:96` (`ten_shadows_status`), `terrain_substrate.py:145` (`consume`), `vector_loadout.py:146` (`catalog`), `vector_surface_relief.py:50` (`snapshot`)

4. **二进制向量帧打包 `vector_frame` (`:649`)**
   - `impact_subcells.py:168` (`frame`) — 冲击子网格帧
   - `terrain_substrate.py:45` (`note`) / `:85` (`note_full`) — 地形基底变更记录
   - `vec1_environment_delta.py:131` (`material_payload`) / `:210` (`env_delta_parts`) — 环境增量与材质载荷
   - `vector_rules_100.py:395` (`record_rule`) — 向量规则审计

---

### 链 2：技能施放、蓄力斩击与投射物结算

1. **`web_bridge.py::_spawn_skill` (`:2032`)**
   - `actor_cues.py:5` (`release`) — 触发角色动画/音效 Cue
   - `boss_ai.py:168` (`resolve_profile`) / `:206` (`slash_release_point`) / `:228` (`cleave_can_reach`) / `:545` (`_apply_damage_to_actor`)
   - `domain_engine.py:31` (`void_controlled`) / `:498` (`activate_falling_blossom`) / `:763` (`shrink_domain`) / `:1108` (`is_furnace_charging`)
   - `shinjuku_duel.py:468` (`record_completed_duel_skill`)
   - `skill_scene_interactions.py:397` (`try_touch_surface`)
   - `ten_shadows.py:141` (`release_shadow`)

2. **`web_bridge.py::_handle_slash_charge` (`:2152`)**
   - 蓄力与几何计算：`slash_charge.py` (`fraction:16`, `direction:20`, `along:25`, `first_solid:66`, `net_lanes:79`, `spiderweb_contact:112`, `spiderweb_segments:160`)
   - 战斗结算：`combat_feel.py` (`spawn_projectile:468`, `resolve_spiderweb:597`, `resolve_charged_slash:664`)

3. **`combat_feel.py::step_projectiles` (`:734`)**
   - 命中与终态：`observe_world_slash` (`:269`), `_blue_contact` (`:280`), `_finish_native_purple` (`:316`), `observe_skill_contact` (`:323`), `_resolve_loadout_terminal` (`:566`), `_dismantle_body_attachment` (`:655`), `resolve_charged_slash` (`:664`)
   - 打击反馈：`trigger_hitstop` (`:361`), `trigger_shake` (`:369`), `spawn_shock_ring` (`:407`), `spawn_text` (`:420`), `sound_fx.py:365` (`play`)
   - 环境交互与破坏：`scene_destruction.py:2281` (`destroy`), `skill_scene_interactions.py` (`rule:58`, `move_loose:62`, `clear_segment:117`, `terrain_contact:207`, `step_flight_scene:354`), `surface_cut.py` (`first_street_contact:109`, `pressure_face:141`), `vector_rules_100.py:422` (`record_clash`)

---

### 链 3：世界主循环、Boss AI、伤害管线与十种影法术

1. **`world_game.py::update` (`:4788`)**
   - `_refresh_loadout` (`:4181`) → `_write_runtime` (`:4268`) → `_update_composites` (`:4541`) → `_update_slash_impacts` (`:4555`) → `_update_black_holes` (`:4706`) → `_update_fields_and_domains` (`:4720`) → `_update_boss_combat` (`:4947`) → `_respawn_after_death` (`:5025`) → `_update_stone_heart` (`:5057`)
   - 角色实体层 `world_game.py::update` (`:3510`)：`body_links.py:145` (`pose_fragments`), `mahoraga_adaptation.py:90` (`step_limb_repair`), `smart_cloth_physics.py:927` (`apply_actor_cloth_physics`), `world_boss.py:190` (`apply_hp_damage`)

2. **`boss_ai.py::step_all` (`:1380`, 56 路编排)**
   - 选敌与战术：`_select_target` (`:458`), `_pick_skill` (`:493`), `_try_evade_incoming_projectiles` (`:1036`), `_try_rooftop_kiting_tactic` (`:1231`), `_try_building_combat_tactic` (`:1281`), `ai_street_pursuit.py:77` (`Pursuit`)
   - 移动与碰撞：`_move_actor` (`:338`), `resolve_actor_motion` (`:436`), `_step_knockback_and_wall_slam` (`:935`), `_step_vertical_physics` (`:1097`), `_separate_overlapping_actors` (`:1346`), `actor_body_contact.py:15` (`contact_radius`)
   - 攻击与伤害：`_apply_damage_to_actor` (`:545`)

3. **`boss_ai.py::_apply_damage_to_actor` (`:545`)**
   - 肢体与适应性：`body_links.py:64` (`record_hit`), `mahoraga_adaptation.py` (`phenomenon_for:20`, `protected:32`, `hit_multiplier:37`)
   - 战斗反馈与领域联动：`combat_feel.py` (`confirm_player_hit:29`, `observe_skill_contact:323`, `trigger_hitstop:361`, `trigger_shake:369`, `spawn_shock_ring:407`, `spawn_text:420`), `domain_engine.py:799` (`notify_owner_damaged`), `skill_scene_interactions.py:242` (`actor_contact`), `tactical_combat.py` (`evaluate_power_scale:114`, `record_tactical_event:226`), `sound_fx.py:365` (`play`)

4. **`ten_shadows.py::step_ten_shadows` (`:253`)**
   - 影兽行为与攻击：`release_shadow` (`:141`), `_move_toward` (`:207`), `_blade_contact` (`:215`)
   - 联动：`boss_ai.py:545` (`_apply_damage_to_actor`), `domain_engine.py` (`can_expand:495`, `_competitors:629`), `mahoraga_adaptation.py:53` (`take`), `tactical_combat.py:226` (`record_tactical_event`)

---

### 链 4：领域引擎与演出导演

1. **`domain_engine.py::expand` (`:674`) & `update` (`:954`)**
   - **展开流程 (`expand`)**：`get_actor_domain_spec` (`:289`) → `with_barrier_form` (`:315`) → `_spend` (`:466`) → `ActiveDomainInstance` (`:141`) → `_publish_visual_domain` (`:432`) → `_refresh_clash` (`:638`) → `_apply_sure_hit` (`:855`) / `_collapse_domain` (`:737`)
   - **每帧更新 (`update`)**：`_choose_pairs` (`:634`) → `_refresh_clash` (`:638`) → `_prune_void_locks` (`:822`) → `_apply_sure_hit` (`:855`) → `_resolve_losses` (`:913`) → `_advance_falling_blossom` (`:944`) → `_shred_for_dust` (`:1080`) → `_step_furnace` (`:1230`) → `_step_furnace_waves` (`:1338`)

2. **`anime_director.py::step` (`:1245`)**
   - 咏唱与演出连段：`_step_combo` (`:540`), `_release_sight` (`:732`), `_release_chant` (`:756`), `_step_limitless_orbs` (`:951`), `_observe_engine_windup` (`:1105`), `_observe_hud_windups` (`:1167`), `_step_gojo_limitless_and_rct` (`:1198`)
   - 跨模块查询：`blue_field.py:233` (`observe_casts`), `domain_engine.py:31` (`void_controlled`), `domain_shell_contact.py:73` (`vertical`), `web_bridge.py:1890` (`_actor`), `web_fps_aim.py:43` (`point`)

---

### 链 5：场景生成与可破坏结构物理

1. **世界生成 `scene_blueprint.py::build_scene_world` (`:1981`)**
   - 街区与道具拼装：`_add_flat_city_ground` (`:269`), `_add_tokyo_flat_city_ground` (`:1117`), `_add_procedural_noise_city` (`:1451`), `build_macro_metropolis_manifest` (`:1625`), `_compile_tokyo_footings` (`:1944`), 路灯/高架柱/车辆/电车/天桥/地铁口/交通龙门架等组件
   - 氛围与裁剪：`chunk_culling.py:33` (`AtmosphereSettings`)

2. **结构破坏 `scene_destruction.py::destroy` (`:2281`) & `update` (`:2723`)**
   - **即时破坏 (`destroy`)**：`_query` (`:351`) → `_deform_terrain` (`:460`) → `_cluster_into_rigid_blocks` (`:571`) → `_trigger_structural_collapse` (`:1323`) → `_vaporize_block` (`:1778`) → `_process_existing_debris_interaction` (`:1832`)
   - **材质与键合物理联动**：`battle_surface_materials.py` (`apply_shrine_slash_surface:68`, `apply_fuga_scorch_surface:77`, `apply_furnace_ruin_surface:99`, `apply_purple_afterglow_surface:123`), `bonded_debris.py:27` (`resolve`), `bonded_structure.py:136` (`sphere`), `impact_subcells.py:134` (`detach_lost_faces`), `shrine_facade_rims.py:86` (`record_rims`), `shrine_vector_field.py` (`inside:176`, `load_bonds:226`, `record_dust_groups:242`, `record_dust:267`)
   - **每帧瓦砾演进 (`update`)**：`drain_collapse_queue` (`:1285`) → `_wake_unsupported_rubble` (`:1651`) → `_settle_block` (`:1610`) / `_split_structural_block` (`:1725`) → `_publish_block_pose` (`:1695`) → `drain_park_queue` (`:2037`)

---

### 链 6：前端 WebSocket 接收、渲染主循环与特效同步（`web/`）

1. **消息接收 `web/anime_arena.js::applyMessage` (`:3319`)**
   - 帧门控与提交：`web/arena/vec1_scene_snapshot_gate.js` (`expectRestart:13`, `stage:17`, `isCompleteVectorSnapshot:58`) → `commitSceneFrame` / `flushSceneFrame` → `applyArenaVectors`
   - 手感/手势确认：`fps_controls.js:57` (`axes`), `fps_feel_rig.js:213` (`acknowledge`), `fps_hand_rig.js` (`triggerGesture:312`, `clearGesture:324`), `skill_ab_controls.js:78` (`acknowledge`)
   - 二进制向量通道：`web/vector_renderer.js::applyBinaryFrame` (`:1107`) → `queueVectorUpload` (`:17`) + `vec1_scene_snapshot_gate.js:42` (`vectorFrameHeader`)
   - 渲染证据采样：`web/arena/visual_evidence_sampler.js`（34 nodes，支持按请求匹配并发证据响应、有界帧历史与归因回执）

2. **状态同步 `web/anime_arena.js::applyState` (`:3656`)**
   - 场景与实体同步：`syncActors`, `updateBuildings`, `syncRigidBlocks`, `syncProjectiles`, `syncSlashArcs`, `syncBlackHoles`, `syncDomains`, `updateLightning`, `updateHud`
   - 音效与特效导演：`anime_audio.js` (`consumeCues:68`, `playCollapseEvent:458`), `anime_fx_director.js:226` (`sync`)

3. **帧循环 `web/anime_arena.js::animate` (`:3959`)**
   - 输入上行：`updateBlueInput`, `sendFpsAction`, `sendPlayerMovement`
   - 相机系统：`updateCamera` (`:2578`) → `cinematic_camera_rig.js:230` (`update`), `fps_target_lock.js:44` (`trackFpsLockTarget`), `fps_walk_eye.js:91` (`present`), `scramble_director_sight.js:11` (`sync`), `body_links.js:98` (`syncLinkedHands`), `camera_mode_policy.js:3` (`firstPersonFov`)
   - 骨骼与动作：`web/anime_combat_rig.js::update` (`:1033`) → `adult_exterior_motion.js:27` (`apply`), `duel_motion_and_camera_framing.js` (`duelRigGround:15`, `motion:72`), `exterior_ground_playback.js:38` (`present`), `basic_attack_motion.js:88` (`sampleBasicAttack`), `gojo_cast_motion.js` (`gojoCastKind:11`, `gojoCastBeat:14`), `mahoraga_adaptation.js` (`sync:63`, `step:94`), `purple_energy_fx.js:97` (`setPurpleEnergy`), `furnace_flame_fx.js:125` (`updateFurnaceEmber`)
   - 领域 VFX：`web/domain_clash_vfx.js::sync` (`:267`) → `domain_break_fx.js` (`liveDomainEvents:11`, `shatterShell:106`, `retire:135`), `domain_presentation.js`, `falling_blossom_counter_fx.js:72` (`syncFallingBlossom`), `shrine_cut_marks.js:329` (`sync`), `shrine_furnace_blast_fx.js:210` (`sync`), `shrine_model.js:7` (`makeShrine`)
   - 其余 VFX 与渲染：`anime_fx_director.js:712` (`update`), `arena/bond_effects.js:190` (`update`), `arena/triple_pillar_vfx.js:288` (`update`), `web/body_links.js:65` (`updateBodyLinks`), `renderArenaFrame`

---

### 链 7：视觉证据、通用失败闭环验收器与自动化测试（`tools/`）

1. **视觉证据总入口 `tools/verify_visual_evidence.py::main` (`:886`)**
   - `run_syntax_and_node_tests` → `test_jacobs_ladder_matrix` / `test_reversal_red_abstraction_reuse` → `run_blind_test_counterintuitive` → `benchmark_overhead` → `test_live_ws_evidence_protocol` → `run_chromium_playtest_acceptance`
2. **通用证据验收框架 `tools/universal_verifier.py::main` (`:1052`) → `verify` (`:795`)**
   - 用例装载与规范化：`load_cases` (`:476`) → `normalize_case` (`:367`) → `_normalize_evidence_keys` (`:332`)
   - 交替采样与断言：`SubprocessAdapter` (`:156`) → `_capture` (`:742`) / `measure_interleaved` (`:298`) → `_evaluate_assertion` (`:540`) → `FirstDiff` (`:92`) / `VerifierResult` (`:114`)
   - 适配器：`tools/verifier_adapters/structural_adapter.py::_evaluate_part` (`:39` → `engine/web_bridge.py::ArenaBridge`, `reset`, `public_state`, `engine/structural_support_rules.py::evaluate_support`)、`tools/verifier_adapters/perf_demo_adapter.py::main` (`:62`)
3. **辅助视觉验收**：`tools/visual_browser.py`、`tools/visual_fixture.py`、`tools/visual_holdout.py`、`tools/verify_bvb_director.py`、`tools/verify_qfront_pursuit.py`、`tools/verify_standalone_browser.py`。

---

## 4. 高影响面承重枢纽（改代码前必查）

### 4.1 被调用最多的核心函数 / 方法（Top 12，排除测试与预览）

| 排名 | 调用者数 | 符号 | 位置 | 职责 |
| :---: | :---: | :--- | :--- | :--- |
| 1 | 247 | `_duelist` | `engine/web_bridge.py:1905` | 获取对决角色句柄 |
| 2 | 112 | `advance` | `engine/web_bridge.py:1790` | 后端帧步进主入口 |
| 3 | 93 | `public_state` | `engine/web_bridge.py:1653` | 构造前端 JSON 权威状态 |
| 4 | 79 | `expand` | `engine/domain_engine.py:674` | 领域展开主入口 |
| 5 | 78 | `apply_command` | `engine/web_bridge.py:2262` | 客户端指令总路由 |
| 6 | 68 | `destroy` | `engine/scene_destruction.py:2281` | 建筑/地形破坏入口 |
| 7 | 60 | `_actor_pos` | `engine/boss_ai.py:186` | 统一读取角色坐标 |
| 8 | 59 | `_set_message` | `engine/world_game.py:4258` | 写入战斗状态播报 |
| 9 | 59 | `vector_frame` | `engine/web_bridge.py:649` | 二进制向量帧编码 |
| 10 | 54 | `void_controlled` | `engine/domain_engine.py:31` | 无量空处硬控判定 |
| 11 | 49 | `_sd_capsule` | `engine/mesh_sculptor.py:56` | 胶囊体有向距离场原语 |
| 12 | 49 | `joinedDetail` / `tuft` | `web/anime_combat_rig.js:155,167` | 角色刚体与发型拼装 |

### 4.2 被导入最多的核心模块（耦合中心 Top 12）

1. `engine/web_bridge.py`（`122` importers）
2. `engine/boss_ai.py`（`59` importers）
3. `engine/scene_destruction.py`（`29` importers）
4. `engine/world_game.py`（`21` importers）
5. `engine/yuta_combat.py`（`19` importers）
6. `engine/domain_engine.py`（`18` importers）
7. `engine/world_runtime.py`（`16` importers）
8. `engine/world_boss.py`（`14` importers）
9. `engine/skill_effects.py`（`14` importers）
10. `engine/shinjuku_duel.py`（`13` importers）
11. `engine/body_links.py`（`12` importers）
12. `engine/skill_runtime.py`（`11` importers）

### 4.3 最强跨文件耦合边（重构高风险区 Top 10）

- `engine/shinjuku_duel.py` → `engine/mesh_sculptor.py`（`69` 条引用）
- `engine/web_bridge.py` → `engine/domain_engine.py`（`51` 条引用）
- `tools/verify_visual_evidence.py` → `engine/visual_evidence.py`（`43` 条引用）
- `web/arena/triple_pillar_vfx.js` → `web/procedural_noise.js`（`39` 条引用）
- `engine/world_game.py` → `engine/world_boss.py`（`34` 条引用）
- `engine/boss_ai.py` → `engine/combat_feel.py`（`31` 条引用）
- `engine/shinjuku_duel.py` → `engine/boss_ai.py`（`30` 条引用）
- `web/anime_arena.js` → `web/fps_controls.js`（`30` 条引用）
- `web/anime_arena.js` → `web/fps_hand_rig.js`（`30` 条引用）
- `web/anime_audio.js` → `web/skill_ab_controls.js`（`29` 条引用）

---

## 5. 维护说明

大幅重构后，如需同步刷新本地图谱并核对变更影响面，可执行：

```powershell
# 使用便携版或全局 codegraph 刷新索引
.\tools\codegraph-portable\codegraph.cmd sync .
.\tools\codegraph-portable\codegraph.cmd impact <符号名>
```
