# VW-138｜都市构件统一身份：渲染、命中、碰撞、眼睛

- 任务单：`handlast/agent-briefs @ 3c877647e147673d292d654ef020e76d57aefef5` → `tasks/VW-138-city-authoritative-member-identity-oracle.md`
- 基线：`handlast/vector-world main @ 373b13d21ccd6fd33e913c68ecfb8be7726bcd3b`（tree `c48919d077fb105c1a66d04117cf2bf931b6e321`）
- 边界：生产代码严格只读；仅新增独立文件 `docs/VW-138-city-member-identity-oracle.md`、`tools/vw138_three_loader.mjs`、`tools/vw138_city_identity_qa.mjs`、`tools/vw138_independent_qa.test.mjs`。下方原始用时是早期执行记录，不是独立复测。所有耗时单位统一为 `ms`。

## 1. 跨层统一成员 ID 与版本引证草案（`vw138.member-identity.v1`）

```text
member_uid = <district_id>:<seed>:g<generation>:<layer>:<owner_id>:<local_id>
```

必填引证字段：`schema_version`、`district_id`、`seed`、`generation`、`layer`（`render_static | street | render_instanced | occluder | emitter | hit_ray | collision_proxy | eye_shape`）、`owner_id`、`local_id`、`lod_tier`（`macro | detail | always`）、`authority_tier`（当前 `/tw-buildings/city/` 预览固定为 `DISPLAY_ONLY`，不得宣称可进入或可破坏）、`tri_range_tier`、`normal_ok`、`geometry_sha256`（原型仅存整个区块 position buffer 的 16 字符摘要前缀，不是构件摘要，不可作权威引证）。

与现有生产模块映射关系：
- `engine/city_building_registry.py`：`bldg_id` / `scene_id` / `chunk_key` / `tier`（`DISPLAY_ONLY` | `COLLISION_PROXY` | `DESTRUCTIBLE_ENTITY`）/ `slot_start..slot_stop`。当前都市版尚无 `bldg_id` 命名空间与实体体素槽位桥接；按下面的独立复验不得将这个原型作为生产身份验收。
- `docs/TYPED_SHAPE_EYE.md`：`box` / `scalar` / `fracture` 帧捕获需携带 `captureId` / `draw seq` / `revision`，槽位下标不是身份；空列/遮挡/未提交均标 `UNKNOWN`。

## 2. 证据分层

| 证据层 | 内容 | 状态 |
| :--- | :--- | :--- |
| Layer A | 当前 `web/tw-buildings/city/` 静态生成/bake 数据与独立 QA/反例（Node.js `v18.20.4`） | `PASS`（发现 3 项既有身份缺口，见第 4 节） |
| Layer B | 既有生产 Python VEC1 与破坏权威性阳性控制（`test_vec1_delta.py` + `test_city_destruction_authority.py`） | `PASS`（23/23，`64747 ms`） |
| Layer C | 新都市版 ↔ 生产 VEC1/碰撞/破坏/眼睛实战桥 | `WAIT_INPUT`（基线 `373b13d21c` 尚不存在） |
| Layer D | 真实浏览器 WebGL2 GPU 渲染、244Hz 实机输入、像素可见性 | `UNKNOWN` / `UNTESTED` |

## 3. `vector-world-proof` 6 步验证门禁

| 步骤 | 定义与实测结果 | 状态 |
| :--- | :--- | :--- |
| 1. 定义结果 | 在 `/tw-buildings/city/`（`seed=11/23/47, count=30`）下建立跨层唯一成员 ID 与版本引证，确保不篡改渲染器/着色器/物理/`world_game.py` 的前提下可拦截重名、旧代、LOD 偏移与 AABB 误判。 | `PASS` |
| 2. 复现原状 | 直接导入真实 `planDistrict`/`generateBuilding`/`buildStreetscape`/`bakeSector`/`createCity`：发现 `occluders` 存在重名（`seed=11/23/47` 分别 `39/42/41` 处）、`PROP_TEMPLATES` 5/9 模板重名且无实例 ID、`pickMember` 仅覆盖静态街区与街道（遗漏 10 个实例化 mesh）。 | `PASS`（缺口已复现） |
| 3. 先找已有实现 | 已对照 `web/tw-buildings/city/bake.mjs`（`bakeSector`、`compact`、`memberAt`）、`render.mjs`（`pickMember`、`76m/84m` LOD 迟滞）、`engine/city_building_registry.py`、`docs/TYPED_SHAPE_EYE.md`。 | `PASS` |
| 4. 让错误可被拦截 | 新增独立 `tools/vw138_city_identity_qa.mjs` 与 `CityMemberIdentityOracle`，在受限样例拦截重复 ID、旧代查找、跨街区同种子冲突、LOD `faceIndex` 失效与旋转体 AABB 误判。真实跨层生命周期不在本原型测试范围，原型仍有反例（第 6 节）。 | `PASS` |
| 5. 同条件复测 | `seed=11/23/47` 静态审计（法线最小点积 `minDot=1`，`badNormals=0`，`contiguous=true`）+ CE1–CE8 全反例通过（总耗时 `2008.7 ms`）；Layer B 阳性控制 23/23 通过（`64747 ms`）；`web/tests/tw-city.test.mjs` 因本机 Node `v18.20.4` 缺少 `node:module.registerHooks` 未直接跑通（已用独立 `tools/vw138_three_loader.mjs` 绕过且不改原测试）。 | `PASS`（Layer A/B）/ `UNTESTED`（原 `tw-city.test.mjs` 需 Node 22+） |
| 6. 按证据交付 | 静态 JS 与生产 Python VEC1 均已实测附原始数据与复跑命令；新城市实战桥标 `WAIT_INPUT`，浏览器 GPU/实机输入标 `UNKNOWN`。 | `PASS` |

## 4. 实测摘要（`ms`）与已复现身份缺口

静态审计（`count=30`，无头 Node.js `v18.20.4`）：
- `seed=11`: `build=440.75 ms`, `audit=65.04 ms`, `parts=12641`, `street=137`, `inst=421`, `dupStatic=0`, `dupStreet=0`, `dupOcc=39`, `badNormals=0`, `contiguous=true`。
  - `block-NW`: `ranges=3114`, `tris=37368`, `minDot=1`, `posSha16=f5b3fc412ef8c5c2`
  - `block-NE`: `ranges=3748`, `tris=44976`, `minDot=1`, `posSha16=eb0375610ebcd031`
  - `block-SW`: `ranges=2641`, `tris=31692`, `minDot=1`, `posSha16=d0e1e581f46291de`
  - `block-SE`: `ranges=3138`, `tris=37656`, `minDot=1`, `posSha16=b7250b87fd3085d8`
- `seed=23`: `build=377.57 ms`, `audit=44.41 ms`, `parts=12798`, `street=137`, `inst=318`, `dupStatic=0`, `dupStreet=0`, `dupOcc=42`, `badNormals=0`, `contiguous=true`。
- `seed=47`: `build=271.28 ms`, `audit=39.73 ms`, `parts=12297`, `street=137`, `inst=320`, `dupStatic=0`, `dupStreet=0`, `dupOcc=41`, `badNormals=0`, `contiguous=true`。

已复现的 3 项既有身份缺口（未改生产代码，仅登记为接入前置）：
1. **`occluders` 重复 ID**：`grammar.mjs` 主体与退台均写入 `{ id: lot.id }`，导致 `seed=11` 下 39 处重复（如 `nw_01`: 3、`ne_01`: 3、`nw_02`: 3）。
2. **`PROP_TEMPLATES` 模板重名且无实例 ID**：5/9 模板内重复 `tpl/<role>`（`streetlight`: 3/5、`signal`: 3/6、`vehicle`: 8/12、`bollard`: 1/2、`treeTrunk`: 2/3）。
3. **`pickMember` 覆盖缺口**：仅检索 `[...blockMeshes, streetMesh]`，遗漏 `city-inst-streetlights`、`city-inst-signals`、`city-inst-vehicles`、`city-inst-vending`、`city-inst-bollards`、`city-inst-treeTrunks`、`city-inst-acUnits`、`city-inst-hvacUnits`、`city-inst-beacons`、`city-tree-canopies`。

反例验证（CE1–CE8）：
- `CE1_lod_switch_range_shift`: `PASS` (`256.16 ms`) — `block-NW` `macroTris=22428` / `detailTris=14940`，`detail` 末面 `nw_08/roof/waterTank` 在远距 LOD 返回 `null`，`position.version` 未变。
- `CE2_CE3_slot_reuse_and_old_gen_delete`: `PASS` (`0.29 ms`) — 旧代删除返回 `DELETED_GENERATION`，新代复用槽位查旧 UID 返回 `STALE_GENERATION`。
- `CE4_duplicate_id_rejected`: `PASS` (`0.06 ms`) — 抛 `DUPLICATE_MEMBER_ID:render_static:block-NW:nw_01/dup`。
- `CE5_cross_district_same_seed`: `PASS` (`0.27 ms`) — 原始 `lot.id` 冲突 `30/30`，命名空间 `member_uid` 冲突 `0/30`。
- `CE6_moving_camera_hysteresis`: `PASS` (`273.29 ms`) — 距 `block-NW` 中心 `[50,80,85,80,75] m` 对应 `lodFar=[false,false,true,true,false]`。
- `CE7_aabb_vs_rotated_exact`: `PASS` (`1.35 ms`) — `yaw=PI/4` 旋转体角点 `(2.4,10,2.4)` 粗筛 AABB 命中为 `true`，精确网格命中为 `0`。
- `CE8_empty_column_occlusion_and_instanced_gap`: `PASS` (`236.72 ms`) — 隐藏街道后 `(0,5,0)` 竖直射线返回 `null`（标记 `UNKNOWN`）；遮挡射线首击 `nw_01/gf/front/glass1`（后方可见性 `UNKNOWN`）；10 个实例化 mesh 未被 `pickMember` 覆盖。

## 5. 复跑命令与环境

- 环境：Linux / Python `3.11.2` / Node.js `v18.20.4` / Git `2.39.5`
- Layer A（独立 QA 与反例）：
  ```bash
  node --no-warnings --experimental-loader ./tools/vw138_three_loader.mjs tools/vw138_city_identity_qa.mjs --json-out /tmp/vw138_evidence.json
  ```
- Layer B（既有生产 VEC1 阳性控制）：
  ```bash
  cd engine && python3 -m unittest test_vec1_delta.py test_city_destruction_authority.py
  ```


## 6. 独立复验：原型与真实数据分开

- `node --test tools/vw138_independent_qa.test.mjs`（Node 24.24.0）：4/4。对真实 90 栋楼的 37,736 个构件逐个验源顶点、三角法线和索引区间；近/远/返回时保持幸存构件几何摘要和位置缓冲，重算了 1,167,672 个楼体三角实例（同一三角在切换前后重复）。注入四种错误可拦截：越界索引、缩短绘制区、错移构件区间、非法顶点法线。
- seed=11 实际 17 辆车：由真实模板索引和每份实例的位姿/缩放纯 CPU 重建，向下射线先打中每辆车，再碰到路；现有 `pickMember` **17/17 都返回街面 ID**，并未包含车辆。本证据不等于浏览器实际可见像素。10 个实例/树冠 mesh 被当前拾取排除；5/9 模板同角色子部件重名。39/42/41 个重名遮挡条目覆盖主体、退台和屋顶设备等，不等于画面必有闪烁。
- 同一原型能够拒绝普通旧代查找，但允许冒号字段碰撞、外部传入伪权威层级、通过返回对象原地篡改权威/摘要、清退整代后再次登记同一 UID（登记成功但查询仍为已清退）。这些是**已确认的原型失败**，不是生产漏洞或已修复功能。后续需结构化无歧义键、不可变且可核对的每件引证、明确挂载代与生命周期，不能复用这套标签作为统一权威身份。
- 在 Node 24 下现有 Node 城市／渲染状态／战斗回执控制 19/19；使用已有含 Numba 的 Python 3.12.16 环境跑 12 项选定旧引擎/VEC1/战斗回执控制 12/12。两组控制均不证明新都市接入。
- 新都市的碰撞、战斗、眼睛跨层同身份依然 `WAIT_INPUT`；浏览器硬件读回和真实像素可见为 `UNKNOWN`。
