# 涩谷调查街区楼体结构支撑与倒塌规则交接说明

## 1. 在哪里体验

- 仓库：`handlast/vector-world`；分支：`pilot/shibuya-structural-fps`。
- 基线：`dot/integrated-playtest` @ `b45c4d0`。在同一套第一人称体验版上增加两栋楼的承重实验，不需要另外应用补丁。
- Windows 用仓库根目录的 `启动黑客松-日漫3D版.cmd`，打开 [涩谷调查街区 · 第一人称](http://127.0.0.1:8765/?scene=shibuya_scramble&play=1)。也可手动启动：

```bash
python engine/web_bridge.py --host 127.0.0.1 --port 8765
```

`shibuya_scramble` 由网页查询参数选定，不是后端的命令行选项。精细楼体仅作用于 QFRONT 和涩谷站大厅；原体验分支和 `main` 没有合入此实验。

## 2. 本次性能验收

- 同一受控 QFRONT 首次断柱场景，原实验版和本版各 3 次，后端耗时中位数约 **194 ms → 38 ms**；两边均认领 6,203 个体素。本版分批处理剩余楼段，不再将它们留在队列。
- 后端 24 项、第一人称渲染预算专项 3 项通过。这里的耗时不是 Windows GPU 帧时；首刀仍可能看见卡顿。
- 第一人称自适应画质、强制原分辨率和低分辨率对照，见 [第一人称帧时间说明](FIRST_PERSON_FRAME_PACING.md)。

### 运行自动化回归测试
```bash
PYTHONPATH=engine python3 -m unittest -v \
  engine/test_structural_support_rules.py \
  engine/test_shibuya_scramble_battle.py \
  engine/test_live_walk_and_roof.py \
  engine/test_live_climb_contacts.py \
  engine/test_furnace_shockwave_and_debris_parking.py
```

## 3. 核心改动与文件职责
- `engine/data/structural_profiles/shibuya_scramble_structural_rules.json`：数据驱动的 5 类构件角色（`load_bearing`、`floor_slab`、`exterior_wall`、`facade_glazing`、`decoration`）、默认承载/悬挑/碎块预算、`explicit_links` 跨楼显式连接表，以及两栋不同体量建筑的独立配置（QFRONT `557eda346632` 与 Shibuya Station Concourse `f97bb1f81daf`）。**注**：新增的内部柱网与楼板均为游戏代理结构，不宣称是实际建筑内部施工图，且未改动官方 PLATEAU 白模轮廓与高度。
- `engine/structural_support_rules.py`：通用结构编译、面接触连通图（拒绝角碰角、无跨楼误焊）、角色承重传递（玻璃/装饰不传力）、逐层水平截面承载预算、楼板悬挑跳数判定、按 `(story_tier, connected_component)` 分段刚体生成、每帧碎块生成限额（`max_blocks_per_frame=10`、`max_voxels_per_frame=3600`）及跨楼显式连接判定。
- `engine/shibuya_scramble_battle.py` / `engine/scene_destruction.py` / `engine/web_movement.py`：沿用现有斩击（Dismantle/Cleave）、赫（Red）、灶·开（Furnace）环境破坏入口，不改人物伤害与按键；碰撞、攀附（`W+Shift`）与渲染共用同一破坏状态（已断旧墙立即停止阻挡与攀附，幸存墙与楼板仍可通行攀附，重置后完整恢复）。
- `engine/test_structural_support_rules.py` & `engine/test_shibuya_scramble_battle.py`：覆盖分级破坏、配置复用、邻楼隔离、角接触不粘连、破口与攀附、三技能统一入口与显式天桥连接等自动化回归。
- `web/anime_arena.js`：补充 `window.__ANIME_ARENA__.setCameraView(position, target)` 供同机位验收录屏使用。

## 4. 原始试验的功能记录与性能参考
### 已测验收场景（全部通过，22/22 单元测试通过）
1. **玻璃碎、楼不倒**（QFRONT）：击碎 500 块幕墙玻璃，`bearing_claimed=0`、`slab_claimed=0`，屋顶仍保持 `45.9 m`。
2. **局部断开、只掉一段**（QFRONT）：切开 1 根角柱（`hit=7`），仅该角跨楼板脱落（`slab_claimed=27 / 3737`），主楼稳定。
3. **关键支撑全断、上段坠落且邻楼不受影响**（QFRONT）：底部承重低于承载预算阈值后上部楼段整体坠落（`rooftop=0.0 m`），北侧邻楼 `bda38a74fde2` 与 MAGNET `7f2b5a232aed` 均为 `0` 受损。
4. **不同体量配置复用**（Shibuya Station Concourse `f97bb1f81daf`，11.6m 高 / 32.3×55.8m）：仅换 JSON 配置，无需任何代码特判即可通过同套规则。
5. **破口通行、幸存墙攀附、三技能入口与重置**：破口可通行、断开墙不可攀附、幸存墙可 `W+Shift` 攀附，重置后 `rooftop` 恢复 `45.9 m`。

### 原始试验性能基准（供追溯，不代表本分支）
- **测试环境**: Linux 6.12.105+ x86_64，2 vCPU，Python 3.11.2；浏览器端为无头 Chromium + ANGLE SwiftShader 纯 CPU 软件 WebGL2（`1280×720`，无独立 GPU，未测 Windows/硬解 GPU 帧率）。
- **后端物理与破坏单步耗时 (`dt=1/60s`, `shibuya_scramble`)**:
  - 破坏前（60 ticks）：均值 `1.02 ms`，P50 `0.92 ms`，**P95 `1.39 ms`**，**最大单帧 `1.67 ms`**。
  - 破坏后（玻璃 + 局部断柱 + 整段上层倒塌 + 110 ticks）：均值 `4.94 ms`，P50 `3.56 ms`，**P95 `7.34 ms`**，**最大单帧 `141.83 ms`**（首次建图与整段倒塌求解峰值）。
  - **碎块峰值**：`5` 个 `DebrisChunk`、`112` 个分段 `RigidBlock`、`4,266` 个已认领体素（按楼段/连通块合批并受每帧生成上限控制，非逐体素独立刚体）。
- **无头软件渲染端到端帧+截图读回耗时（ANGLE SwiftShader CPU WebGL2，`1280×720`，0 console/JS 报错）**:
  - 破坏前：均值 `10,767.4 ms`，P95 `17,449.4 ms`，最大 `18,289.7 ms`。
  - 破坏后：均值 `13,442.2 ms`，P95 `15,605.1 ms`，最大 `15,915.3 ms`。

## 5. 尚未实现的边界
1. **整区扩张暂未开启**：目前仅对 `shibuya_scramble` 内的 2 栋示范建筑（QFRONT、Shibuya Station Concourse）启用精细结构配置，其余调查街区建筑沿用 `38a1712` 的单路径面接触外壳规则，全涩谷区批量模板化配置留待样板验收后推进。
2. **跨楼天桥/连廊当前为空列表**：`explicit_links` 机制与单元测试已就绪，但 `shibuya_scramble` 调查街区当前配置表未写入实景天桥实例。
3. **动态倾覆力矩与二次撞击连锁未做**：倒塌采用按 `(story_tier, connected_component)` 分段坠落与既有碎块物理，未模拟真实有限元弯矩、偏心倾倒或坠落楼段砸穿邻楼的连锁破坏。
4. **未实测 Windows / 独立显卡帧率**：本次验收仅覆盖 Linux 2 vCPU 后端与 ANGLE SwiftShader 软件渲染。
