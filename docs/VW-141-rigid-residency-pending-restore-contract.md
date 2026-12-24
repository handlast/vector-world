# VW-141｜碎片跨区恢复：满槽也不能瞬移或复生（独立合同与原型验证）

- **基线**: `handlast/vector-world main @ 373b13d21ccd6fd33e913c68ecfb8be7726bcd3b`（tree `c48919d077fb105c1a66d04117cf2bf931b6e321`）
- **任务书**: `handlast/agent-briefs @ 3c877647e147673d292d654ef020e76d57aefef5` — `tasks/VW-141-rigid-residency-pending-restore-contract.md`
- **边界声明**: 生产代码严格只读（未修改预览、着色器、渲染器、服务端、物理、战斗或 `engine/world_game.py`）；当前都市版 `/tw-buildings/city/` 为外观预览，不宣称可进入或可破坏。所有耗时均为 Python 无头 CPU 测量，单位统一为 **`ms`**。

## 1. 合同要点（`engine/vw141_rigid_residency_contract.py`）

- **有限双池 + 明确待恢复态**:
  - `RESIDENT_ORDINARY`（有限 `ordinary_capacity`）与 `RESIDENT_RESERVE`（有限 `reserve_capacity`）均为活跃可见且可碰撞态。
  - 双池均满时，溢出或返回的碎片进入 `PENDING_RESTORE`：`visible = False`、`collidable_as_live = False`。
  - `DESTROYED` 为永久墓碑态，禁止在跨区返回或再次准入时复生。
- **禁存可复用 slot 号**:
  - 递归拒绝 `slot` / `slot_id` / `slot_index` / `slot_start` / `slot_stop` / `glyph_index` / `glyph_indices` / `env_slot` / `env_index` / `indices` / `raw_slot`。
  - 唯一逻辑身份：`LogicalOwner(scene, chunk_key, owner_id, member_id)`，并保存 `group_id`、`phase`、`collapse_mode`、`collapse_phase`、`fracture_stage`、`parent_fragment_id`、`base_position`、`centroid`、`velocity`、`omega`、`local_offsets`、`radius_y`、`support_ref`、`settled`、`damage_by_member`、`destroyed_members`、`destroyed`。
- **不挤掉未命中普通活体 / 原子恢复**:
  - `request_evict_ordinary` 对 `unhit_ordinary=True` 的普通活体直接拒绝驱逐。
  - `restore_active_chunks` 按确定性 FIFO 跨双窗口恢复；先做完整快照校验与唯一性检查再提交，任意异常回滚且不改池状态，不丢损伤、不强制停车、不瞬移回 `base_position`、不重复克隆。
- **待恢复被范围命中政策**:
  - `PendingAoEPolicy.DEFER_LOGICAL_HIT_RECORD`（默认）：按 `(owner, wave_token)` 幂等记录延迟命中意图，待恢复态期间保持不可见不可碰撞，容量释放原子恢复时一次性叠加。
  - `PendingAoEPolicy.REJECT_UNTIL_RESIDENT`：待恢复期间直接拒绝范围命中。
  - **生产引擎接入状态**: `UNKNOWN`（现有引擎尚未接入此钩子）。

## 2. 六步验证门禁（`.agents/skills/vector-world-proof/SKILL.md`）

| 步骤 | 状态 | 证据与观察 |
| --- | --- | --- |
| 1. 定义结果 | `PASS` | 有限普通/备用池满槽下，零位移/已运动/二次碎裂/满池/双窗口同时返回碎片必须进入 `PENDING_RESTORE`（非活动），释放容量后原子回到正确逻辑成员，不瞬移、不停死、不复生、不挤掉未命中普通活体。 |
| 2. 复现原状 | `PASS` | 真实 `shibuya_ward_2025`（`-1,-1` 与 `0,-1` 往返）实测：**128** 栋建筑在跨区换块前后 `slot_start/slot_stop` 发生偏移（如 `bldg_390aef14-...`: `[30928,31219]→[48662,48953]`）；现有 `ChunkDestructionLedger` 仅存 `damage, destroyed, offsets, total`，缺少 `logical_owner/group_id/phase/velocity/omega/support_ref/fracture_stage/parent_fragment_id/pending_restore`。 |
| 3. 先找已有实现 | `PASS` | 核对 `engine/shibuya_ward_battle.py`（`ChunkDestructionLedger`, `ShibuyaWardStreamer.build_active_arrays`）、`engine/scene_destruction.py`（`RigidBlock`, `_park_structural_block`, `_sync_restored_rubble`, `drain_park_queue`）、`engine/debris_batch.py`；确认不改生产代码，以独立 `VW-141` 模块交付。 |
| 4. 让错误可被拦截 | `PASS` | 在 `engine/vw141_rigid_residency_contract.py` 中内建 `reject_forbidden_slot_fields`、`validate_snapshot`、`request_evict_ordinary`、`assert_invariants` 与原子回滚，配套负例测试确保旧式 slot 依赖/复生/丢损伤/驱逐未命中活体会被立即拦截。 |
| 5. 同条件复测 | `PASS` | `PYTHONPATH=engine python3 -m unittest -v engine.test_vw141_rigid_residency_ward` → **7/7 OK（337 ms）**；涵盖零位移、已运动、二次碎裂、满池拒逐、双窗口同时返回、原子回滚、两种 AoE-on-pending 政策及真实 Ward 双窗口往返。 |
| 6. 按证据交付 | `PASS` | 实测耗时（Python CPU）：`pack_load_ms = 171.74 ms`，`visit_chunk_a_ms = 143.446 ms`，`depart_far_ms = 0.439 ms`，`simultaneous_return_ms = 21.471 ms`，`contract_step_ms = 0.943 ms`。证据见 `data/vw141_rigid_residency_evidence.json`。 |

## 3. 未验证与等待项

- `UNKNOWN`: 生产引擎（`scene_destruction.py` / `shibuya_ward_battle.py`）接入 `VW-141` 双池与待恢复 AoE 命中钩子。
- `WAIT_INPUT`: 真实浏览器 / WebGL2 GPU / 244Hz 显示与真实玩家输入验收（当前为无头 Python 合同与真实 Ward 数据路线验证）。

## 4. 复跑命令与环境

- 环境：Python `3.11.2`, NumPy `2.1.3`, `Linux-6.12.105+-x86_64-with-glibc2.36`
- 复跑单测与 Ward 路线：`PYTHONPATH=engine python3 -m unittest -v engine.test_vw141_rigid_residency_ward`
- 重生证据 JSON：`PYTHONPATH=engine python3 engine/test_vw141_rigid_residency_ward.py --emit-evidence data/vw141_rigid_residency_evidence.json`
