# 涩谷站前西侧—中心街口 连续街面模板分配清单

> 下方盘点与编号图是试铺前快照。连续街景现已试铺 P06/P07/P08；当前状态以 [分配清单](allocation_manifest.json) 和[预览复用说明](../../../../web/previews/shibuya-scramble/facades/README.md)为准。

本目录基于 `dot/shibuya-facade-pilot @ 2312dd1`，在现有涩谷样板范围内选取**涩谷站前西侧（道玄坂口 渋谷駅前ビル）→ 渋谷西村・大盛堂 → 中心街入口两侧 → QFRONT** 连续街面，盘点 **10 个建筑部件** 的模板分配方案与编号俯视图。本轮严格只做分配规则、盘点清单、俯视图与单测，不上材质、不改渲染、不新增着色器、不动 `main`。

## 一、原始 ID 核查、唯一身份与冲突留灰规则

- **原始 ID 核查**：`scripts/tokyo_survey/build_scramble_layout.py`（第 120–123 行）未保留原始 PLATEAU `gml_id` / `bldg_id` 或 OSM ID，仅按父轮廓中心点生成代理来源键 `source_key`（`shibuya2025:<x>:<z>`）。因此本清单将按 `source_key` 去重后的分组统一称为**「来源组」**，不把代理分组当作真实建筑栋数。
- **唯一 `part_id` 规则**：由 `part_fingerprint.mjs` 中的 `computePartFingerprint(building)` 计算：将 `rings` 顶点按 `0.01 m` 量化、去重、规范绕向（外环逆时针 / 内环顺时针）、按字典序循环旋转至最小顶点起算，拼接 `0.1 m` 量化高度与数据版本 `shibuya2025-layout-v1`，取 SHA-256 前 12 位组成 `shibuya2025-layout-v1:<sha256_12>`，不依赖数组序号、面积或中心点位置。
- **冲突强制留灰规则（严禁覆盖或静默命中）**：
  1. **重复 `part_id` 冲突**：若输入数组中同一 `part_id` 出现超过 1 次，一律标为 `conflict_duplicate_part_id`（`conflict: "duplicate_part_id"`）并留灰（`recommended_template: null`），不静默覆盖也不套用模板；
  2. **来源键不符冲突**：若 `part_id` 命中清单记录，但输入部件的 `source_key` 与清单记录的 `source_group_id` 不一致，一律标为 `conflict_source_key_mismatch`（`conflict: "source_key_mismatch"`）并留灰（`recommended_template: null`），不静默命中；
  3. 两种冲突场景下，调换或打乱输入数组顺序，分配结果均保持 100% 一致。

## 二、盘点口径汇总（来源组数与套用部件数分开报）

| 统计项 | 数量 | 说明 |
| --- | --- | --- |
| 盘点来源组数（按 `source_key` 去重） | **8 个来源组** | 代理分组，不等同于真实建筑栋数（其中 2 个来源组各含 2 个切分部件） |
| 盘点建筑部件数（按 `part_id` 计） | **10 个部件** | 对应俯视图编号 `P01`–`P10` |
| 实际拟套用既有模板的部件数 | **4 个部件** | 对应 **4 个来源组**：已落地 3 个（`P01`、`P04`、`P10`）＋ 本模板首批新候选 **1 个**（`P08`） |
| 暂留灰的部件数 | **6 个部件** | 待低层商铺模板 2 个（`P06`、`P07`）＋ 同源邻接副块隔离 2 个（`P02` `idx=10`、`P05` `idx=15`）＋ 边界截断/身份不明 2 个（`P03`、`P09`） |

## 三、连续街面分配清单（`P01`–`P10`）

| 编号 | 来源组 ID（`source_key`） | 部件 ID（`part_id`） | 推荐模板 | 状态 | 需单栋覆盖 | 依据与说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `P01` | `shibuya2025:-57.64:33.12` | `shibuya2025-layout-v1:f34fbe3d3adf` | `street-commercial` | 已落地（打样） | **是** | 渋谷駅前ビル主楼（9F, `35.1m`, `OSM way/60739635`），1F–3F 商铺裙房＋4F–9F 办公窗带（参考 `idx=9`）。 |
| `P02` | `shibuya2025:-57.64:33.12` | `shibuya2025-layout-v1:e72291fdce40` | `null`（留灰） | 留灰（副块隔离） | 否 | 与 `P01` 同来源组的西侧切分副块（对应 `OSM way/155807221` 邻近 3 层楼范围），强制留灰防串样（参考 `idx=10`）。 |
| `P03` | `shibuya2025:-83.62:55.33` | `shibuya2025-layout-v1:7ca0dd26cb69` | `null`（留灰） | 留灰（边界截断） | 否 | 位于西界 `x=-76` 截断处，主体大部分在范围外且临街立面未完整核实（参考 `idx=13`）。 |
| `P04` | `shibuya2025:-55.62:-38.55` | `shibuya2025-layout-v1:373b9ca9e165` | `street-commercial` | 已落地（验证） | **是** | 渋谷西村・大盛堂主楼（6F, `24.1m`, `OSM way/136690966`），1F–2F 商业裙房＋3F–6F 诊所/事务所（参考 `idx=16`）。 |
| `P05` | `shibuya2025:-55.62:-38.55` | `shibuya2025-layout-v1:103db8bc9a4e` | `null`（留灰） | 留灰（副块隔离） | 否 | 与 `P04` 同来源组的东北侧 `41.8 m²` 三角切分副块，强制留灰防串样（参考 `idx=15`）。 |
| `P06` | `shibuya2025:-35.71:-52.40` | `shibuya2025-layout-v1:993d9eae99f2` | `null`（待低层商铺模板） | 待低层商铺模板 | 否 | 中心街口东侧 2 层低矮商铺楼（`9.2m`, `OSM way/1233446448`），无上部办公塔身，不强套 `street-commercial`，留灰待专用低层商铺模板（参考 `idx=18`）。 |
| `P07` | `shibuya2025:-40.67:-56.28` | `shibuya2025-layout-v1:16e20327b344` | `null`（待低层商铺模板） | 待低层商铺模板 | 否 | 中心街口西侧 3 层低矮商业楼（`10.1m`, `OSM way/1233446447`），窄面宽低层体量，留灰待专用低层商铺模板（参考 `idx=17`）。 |
| `P08` | `shibuya2025:-48.72:-64.19` | `shibuya2025-layout-v1:bfd350f9cfad` | `street-commercial` | **本模板首批候选** | 否 | 渋谷平和クワトロビル（7F, `24.2m`, `OSM way/136691389`, `building=office`），唯一列为 `street-commercial` 首批新候选，直接套用模板参数即可（参考 `idx=22`）。 |
| `P09` | `shibuya2025:-25.09:-78.53` | `shibuya2025-layout-v1:bda38a74fde2` | `null`（留灰） | 留灰（身份不明） | 否 | QFRONT 北侧后排在 `z=-72` 截断的跨多栋代理合并块，身份不明，留灰不凑数（参考 `idx=19`）。 |
| `P10` | `shibuya2025:-16.89:-43.19` | `shibuya2025-layout-v1:557eda346632` | `media-retail` | 既有样板锚点 | **是** | QFRONT（8F, `45.9m`, `OSM way/136691386`），东端既有样板锚点，保持不动（参考 `idx=20`）。 |
