# 单栋真实都市建筑研发工具链封装（Phase 1：OFFLINE_PREP）

本文档说明 `tools/vw_toolchain/` 第一阶段单栋研发工具链封装的设计契约、适配器边界、复跑命令、限制与回退方式。

> **状态界定**
> - **离线工具链**：`OFFLINE_PREP`（单栋真实建筑 `nw_01` 已通过独立验证、A/B/A 与全量负例矩阵）。
> - **生产引擎接入**：`WAIT_INPUT`（未接入，未修改 `world_game.py`、物理、碰撞、破坏或生产渲染器；留待第二阶段）。
> - **真实原生 GPU / 像素 / 玩家实测**：`WAIT_INPUT`（离线 CPU 验证不替代 GPU 计时、屏幕像素或实机试玩）。

---

## 1. 单一事实源管线

```text
planDistrict(seed, count) + generateBuilding(lot, seed)
  -> Three.js bakeSector(building.parts, { keyColors, owner })          [Node.js 22/24: capture_building.mjs]
  -> Unified Building Record:
       record.json (vw-unified-building-record-v1, 确定性元数据 + 源摘要)
       buffers/{position,normal,aCol,aUv,aSem}.f32 + {index,triangle_member}.u32  [原始小端二进制类型数组]
  -> 独立 IR / 二进制缓冲 / 材质 / 源哈希 / 权威边界校验                 [Python: ir_validator.py]
  -> 5 套已归档工具的只读适配器（保留原校验、原参数与原固定快照边界）       [Python: adapters/*.py]
  -> 原子暂存 / 锁保护 / 单调修订提交 / 失败回退                          [Python: publisher.py]
  -> 统一验收报告 (vw-toolchain-phase1-report-v1)
```

### 关键不变量（吸取 VW-388/390/392/395、VW-396–411 与候选 `21fc4fa` 独立复核教训）

1. **真实生成器逐项绑定**：校验器不只核对 8 个工作树源文件的 SHA256 / git blob SHA1，还从精确基线源码独立执行 `planDistrict(seed, count)` 与 `generateBuilding(lot, seed)`，逐项绑定 `seed`、`count`、`lot`、建筑元数据、调色板以及全部构件的 `member_id`、`role`、`color_hex`、`lod_tier`、`emis`/`room`/`seed_val` 和 `source_geometry`（拒绝自洽重签的假楼/假构件）。
2. **真实全局 LOD 范围与完整三角拓扑**：`bakeSector` 的 `ranges` 为分层局部索引（`lists.macro` / `lists.detail`），`apply({macro:true, detail:true})` 实际拼接顺序为 `[...lists.macro, ...lists.detail]`。采集器与校验器同时保留 `tier_local_index_range` 与 `global_index_range`（`macro` 偏移 `0`，`detail` 偏移 `lists.macro.length`），逐三角核对 `memberAt({faceIndex})` 与 `triangle_member.u32`，并对每个构件验证闭合二维流形有向半边配对、规范扇形三角化以及与解析棱柱 `n+2` 个定向面的一一双射（拒绝重签后的重复面、漏面、掉面与孤立顶点）。
3. **全七缓冲全属性与材质校验**：每个构件显式保留真实 `role`（`nw_01` 共 14 种角色）与 `lod_tier`，绝不用 `tier` 冒充材质；校验器独立复算 `urbanAlbedoFor`、`faceBasis` 世界米制 UV 以及 `web/tw-buildings/finish/rng.mjs` 的 `unit(id)`，逐顶点校验全部七个二进制缓冲的每一个通道（`position`、`normal`、`aCol`、`aUv`、`aSem.{x,y,z,w}`、`index`、`triangle_member`）。
4. **严格单源单汇 DAG 与只读边界**：`may_write_authoritative=false`，`provenance_graph` 强制校验唯一根 `src:city-js`、唯一汇 `dg:<building_id>`、全节点前后可达（零孤立节点、零错源/跨楼节点、零绕过 `VectorMember`、零环、零显示/观测向权威反写）。
5. **五适配器实跑门禁**：空适配器列表或重复适配器直接 `FAIL` 且不提交；仅当五套原工具 CLI 与适配器全部实际执行且通过（无 `FAIL`/`WAIT_INPUT`）时方可宣称 `OFFLINE_PREP_PASS` 与 `all_five_tools_verified=true`，子集或跳过原 CLI 诚实标为 `WAIT_INPUT_PARTIAL`。
6. **9 文件完整 Manifest 与崩溃/丢失保护**：`publisher.py` 使用跨平台锁（`fcntl`/`msvcrt`）、唯一 `staging/<run_id>`、9 文件完整 manifest（`record.json`、`report.json` 与全部 7 个二进制缓冲，强制核对磁盘文件集合与版本/目录名一致）及单调修订。`current.json` 丢失（且 `releases/` 已有有效版本）、损坏或中途崩溃时严格保留上一个有效版本，拒绝静默重置为 rev 1 或删除有效数据，并支持显式 `recover_latest_valid_publication()` 恢复后安全重试递增提交。

---

## 2. 五套已归档工具适配器兼容矩阵（默认基线：`planDistrict(11,1)` / `nw_01`）

原工具代码零修改；适配器同时执行原工具未改动的 CLI（保留全部源码 pin 与快照校验）并通过原工具 Python API 消费统一构件记录。凡原工具固定快照与当前目标楼体不一致者，诚实标记不兼容并独立执行，绝不重签哈希或外推交集。

| 工具 | 原始 CLI 固定范围 | 对 `nw_01` (seed=11) 的快照兼容性 | 原 CLI 构件交集 | 统一记录适配器行为与限制 |
| --- | --- | --- | --- | --- |
| `tools/extrusion_prep` | `planDistrict(11,3)` 3 栋 30 个选定立面件 | `PARTIAL_FIXED_SNAPSHOT` | `10 / 387` | 10/10 交集与原 CLI 逐项一致；对全楼 387 件调用 `compose.audit_member`：158 通过基础校验（137 通过拆层）、229 薄构件被 `vw185` 量化诚实拒绝。角柱重叠与材质策略仍阻断生产。 |
| `tools/chc_offline` | `planDistrict(11,1)` `nw_01`（13 个源码 pin + capture pin） | `EXACT_SAME_SOURCE` | `387 / 387` | 直接用二进制 `position.f32` + `index.u32` 全局 AABB 调用 `baseline`/`Replay` 及伪票据反例，与原 CLI `draw`/`frustum_candidates`/`rectangle_pairs`/4644 三角 100% 一致。`physical_queries=0`，禁止跳绘。 |
| `tools/vw_depth_light` | `createCity(11,1)` `nw_01` 固定正交 65×65 相机快照（`ae859a4b...`） | `SAME_BUILDING_PINNED_CAMERA` | `387 / 387` | 逐顶点/逐三角交叉核对 387 成员标签、`position.f32`、`index.u32`、`aCol.f32`（最大差 `0.0`），保留 1 条楼外树冠全场景命中记录；非 `(11, nw_01)` 目标诚实标 `INCOMPATIBLE_FIXED_SNAPSHOT` + `WAIT_INPUT`，绝不重签快照。 |
| `tools/numeric_truth` | 历史固定数据集（`scramble_source_layout` + 5 个 `.vec1` + `VW-140` 样本） | `INCOMPATIBLE_FIXED_SNAPSHOT` | `0 / 387` | 原 CLI 独立执行验证历史 pin（诚实标 0 交集）；适配器直接调用 `numeric_truth.polygon` 与 `query("orient2d"/"orient3d")` 校验 `nw_01` 全部 387 轮廓与 4,644 真实三角外向绕序。 |
| `tools/facade_member_period_prep` | `planDistrict(11,30)` 30 栋 12,641 件中 3,892 个六材质矩形件 | `PARTIAL_FIXED_SNAPSHOT` | `133 / 387` | 从二进制 `position.f32` + `normal.f32` + `aUv.f32` + 全局 `index.u32` 提取 133 个合格构件（另 254 件属非支持材质角色）四条竖墙底边调用 `audit.audit_one`，与原 30 栋 CLI 的 `nw_01` 子集零差异。 |

### 新增工具适配方式

后续接入新工具只需：
1. 在 `tools/vw_toolchain/adapters/` 下新增子类继承 `ToolAdapter`（设置 `may_write_authoritative = False`）。
2. 在 `tools/vw_toolchain/adapters/__init__.py` 的 `ADAPTER_CLASSES` 中注册，无需改动采集、二进制 IR、校验器或发布器。

---

## 3. 复跑命令（仓库根目录执行）

推荐环境：Node.js 24（若本机为 Node 22.15+，如 `v22.23.5`，`detect_node_binary()` 会自动检测并如实记录实际版本，优先选用 Node 24）+ Python 3.12。输出目录建议置于系统临时目录，避免污染仓库工作树。

### Linux / macOS

```sh
# 1. 单栋真实建筑 nw_01 全链路执行（调用全部 5 套原工具 + 统一报告 + 原子发布）
python3 -B -m tools.vw_toolchain --building nw_01 --seed 11 --out-dir /tmp/vw-toolchain-nw01

# 2. 真实独立 A/B/A 复验（A1=seed 11 nw_01, B=seed 17 nw_01, A2=全新独立重跑 seed 11 nw_01）
python3 -B -m tools.vw_toolchain --aba --building nw_01 --seed 11 --b-building nw_01 --b-seed 17 --out-dir /tmp/vw-toolchain-aba

# 3. 完整正例、独立 oracle、A/B/A 与全量负例测试矩阵
python3 -B -m unittest tests/test_vw_toolchain.py -v

# 4. 确认原有 5 套归档工具单测零回归
python3 -B tests/test_extrusion_prep.py -v
python3 -B -m unittest discover -s tests -p test_chc_offline.py -v
python3 -B tests/test_vw_depth_light.py -v
python3 -B -m unittest discover -s tests -p test_numeric_truth.py -v
python3 -B tests/test_facade_member_period_prep.py -v
```

### Windows PowerShell 7

```powershell
python -B -m tools.vw_toolchain --building nw_01 --seed 11 --out-dir (Join-Path $env:TEMP 'vw-toolchain-nw01')
python -B -m tools.vw_toolchain --aba --building nw_01 --seed 11 --b-building nw_01 --b-seed 17 --out-dir (Join-Path $env:TEMP 'vw-toolchain-aba')
python -B -m unittest tests/test_vw_toolchain.py -v
```

---

### R3 发布与恢复

在同一台机器、同一文件系统上使用独占的离线输出根目录。写入、读取和显式恢复都持有 `.publish.lock`。保留 `.commits/`、`.current.*.tmp` 和 `releases/` 的原始内容。日志是受信任的本地提交依据，SHA256 用于检查内容一致性。拥有整个目录写权限的人可以伪造或回放整套历史，本工具不提供外部签名或异机防回滚。

1. 直接调用和流水线提交都复用原 `validate_record_dir`，要求本工具所在源码树的八个源文件、Node 生成器和七缓冲校验通过。读取及恢复重新执行同样的校验。发布集合恰含九个普通文件。核对 record 字节数与 SHA256、各缓冲规范路径、类型、形状、端序、字节数及 SHA256。以实际 record 核对报告、指针和凭据中的目标、源、run 与修订链。直接调用必须给出主目标、源摘要和 record 摘要，可从已验证文件补齐缺省的扩展字段。发布完整性不证明调用者实际执行了五个 CLI，五工具可用性以原流水线门禁为准。
2. 文件与目录同步后，先持久化临时指针及独立的 `.pending` 清单。再移动 release，复核实际文件，原子替换 `current.json`。同步父目录后将清单原子改名为 `.json` 提交凭据并同步日志目录。磁盘报告中的 `STAGED_FOR_ATOMIC_COMMIT` 仅描述准备阶段。临时指针仍在说明交换未发生，这类候选绝不参与恢复。
3. 首次发布在交换前退出，没有可恢复版本。已有历史时只认最后一份连续关联的提交凭据。交换后立即退出时，锁内首次读取可依据已安装且逐字节吻合的指针、已消耗的临时指针和复核通过的 release 补完凭据。若在此之前又丢失指针，返回 `COMMIT_UNCERTAIN`，保留数据并等待人工核验。R2 无日志目录、缺失凭据、日志冲突或损坏的最新提交均不可自动恢复。请保留原目录核验，需要重新运行时使用全新输出目录。
4. 指针丢失、损坏或回放旧版时，读取返回 `UNKNOWN`，阻止新发布。仅在存在可信的最新提交且完整校验通过时才允许显式恢复。恢复后新提交修订号须大于已提交高水位。重复 run_id 明确拒绝。所有历史和孤儿均保留。可选 `max_disk_bytes` 计算峰值逻辑字节，覆盖保留的 release、日志、当前与未完成的指针、新 release 和两份新清单，排除工具工作目录、其他 staging、失败诊断、锁与文件系统分配开销。
5. 以下命令在仓库根运行，替换路径为待核验的输出根目录。恢复只重建当前指针。没有提交证明时会抛出 `PublicationError`，请勿手动把 pending 改名或删除历史来解除阻断。

```sh
python3 -B -c 'from pathlib import Path; from tools.vw_toolchain.publisher import read_current_publication as read; print(read(Path("/tmp/vw-toolchain-nw01")))'
python3 -B -c 'from pathlib import Path; from tools.vw_toolchain.publisher import recover_latest_valid_publication as recover; print(recover(Path("/tmp/vw-toolchain-nw01")))'
python3 -B tests/test_vw_toolchain.py -v -k test_2
```

新增 8 项回归覆盖子进程真实退出、指针丢失及回放、重复 run、并发、保留目录预算、重签身份与错误缓冲。POSIX 文件及目录 fsync 路径以 Linux 子进程测试。Windows 锁和目录持久性、硬件断电均为 WAIT_INPUT。


## 4. 限制说明与回退路径

- **未验证项（WAIT_INPUT）**：真实原生 GPU 计时与显存占用、真实浏览器 WebGL 像素输出、`world_game.py` 引擎接入、实体碰撞/破坏/通行、玩家实测手感；Phase 1 不追求运行时提速，也不做 Rust 重写（留待第三阶段热点测量）。
- **单栋适用边界**：当前仅面向 `web/tw-buildings/city` 参数化单栋静态 `bakeSector` 构件（不含街道实例化 prop、树木冠层或 `VEC1` 实战房间流）。
- **可逆回退**：本工具链完全独立，未改动任何原工具或生产代码。删除 `tools/vw_toolchain/`、`tests/test_vw_toolchain.py`、`docs/VW_SINGLE_BUILDING_TOOLCHAIN.md` 并还原 `docs/RESEARCH_TOOL_INDEX.md` 即可 100% 回退到基线 `10a9fb36c11c9680e0d15a9a3065eeae7227d437`。
