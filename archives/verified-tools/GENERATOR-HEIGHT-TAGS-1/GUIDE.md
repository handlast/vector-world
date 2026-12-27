# GENERATOR-HEIGHT-TAGS-1 使用指南

VW-605 · Node 24 · 离线静态展示建筑。补丁已累计 VW-588 和 VW-590，使用固定基线的独立干净副本。不要重复叠加两个原件。无需联网或安装 Three。

## 应用与最短调用

在仓库根目录运行，`O` 指向本交付目录。示例按当前目录定位模块。

```sh
O=/absolute/path/to/GENERATOR-HEIGHT-TAGS-1
(cd "$O" && sha256sum -c SHA256SUMS)
test "$(git rev-parse HEAD)" = c24d267347167d932f0bc8b84139ff7ddfd53852
test -z "$(git status --porcelain)"
git apply --check --index "$O/forward.patch"
git apply --index "$O/forward.patch"
git write-tree
node "$O/example.mjs"
node tools/vw_590_source_tags/test_vw_605.mjs
```

候选树应为 `8064656a152d41581a032f381af24a2d52bcbd14`。示例将真实地块 `nw_01` 的首层高度改为 8，校验同次楼体与标签，按零基楼层 1 和本地正面 `front` 选择。实际为 387 个成员中的 20 个。

## 调用约定

从 `tools/vw_590_source_tags/source_tags.mjs` 导入。`generateTaggedBuilding(lot, seed, height)` 在一个生成调用里取得楼体和从实际循环发出的标签。返回只读的 `{lot, seed, edit, building, tags, objectRev, geomRev, sourceVersion}`。消费者以整份记录为单位替换当前版本。

| 需求 | 传入的 height |
| --- | --- |
| 原生成或恢复 | 省略或 `null` |
| 固定层数 | `{mode:'fixed_floors_floor_h',groundH:8}`。可给 `floorH` 或两者，范围分别为首层 [2.8,10]、标准层 [2.4,8]。若给 `floors` 必须等于原值 |
| 指定整数层数 | `{mode:'set_floors',floors:12}`。允许 1–60，不能同时设置层高 |

可选 `totalH` 只核对 `groundH + (floors-1)*floorH`，误差上限 0.0001。退台层数和信标随规格推导。拒绝未知字段、任意 spec、无效或非有限数值。`edit` 是本次归一化结果，含派生值，不能直接当作下一次覆盖输入。每次编辑都相对原生成执行。撤回上一项编辑时重放保存的合法输入。

`lot` 使用 `planDistrict(seed,count).lots[i]` 的完整普通数据对象，`seed` 为安全整数。支持在地块副本上改 `cx/cz/baseY/frontYaw/cornerYaw` 的有限值，数值绝对值限定在本场景 `DISTRICT.extendReach` 内。原非转角允许保留 `cornerYaw:null`。其余字段按该 seed 和地块序号核对，原始边界仍是规划数据。未支持自定义尺寸、任意地块、按名字查回或位置近似匹配。调用方的 lot 保持可变，记录保存独立快照。

```js
const r = generateTaggedBuilding(lot, seed, {mode:'set_floors', floors:12});
validateTagsAgainstBuilding(lot, r.building, r.tags, seed);
const rows = toSelectorMetadata(r.tags);
const chosen = rows.filter(m => m.floor === 0 && m.facade === 'front');
```

验证成功返回 `true`，失败抛异常。应传当前目标的实际楼体，切勿把旧记录和新楼体拼在一起。相同种子、相同几何的再次生成也有新对象版本。旧记录在自身上下文仍有效，工具不维护全局“最新楼体”。跨进程、克隆、反序列化或任意裸楼体不具备来源，须重新生成。只读楼体可交给 `bakeSector(r.building.parts,{owner:r.building.id,keyColors:r.building.paletteColors})`。烘焙物需由消费者释放。

- `sourceVersion` 是七个生成相关模块文件的组合 SHA-256，`geomRev` 来自版本、种子、完整地块快照和实际楼体数据。`objectRev` 是本次唯一对象，序号仅便于本进程诊断。校验依赖模块私有 WeakMap 与原件身份，不接受自填摘要、版本号或 `edited`。前提是本地模块与加载环境可信。没有跨机签名或持久化凭证。
- 标签按 `building.parts` 顺序携带 owner、memberId、role、lod、tier、floorScope/Index、facadeScope/Name。楼层从 0 起，面为本地 front/back/left/right。`multi` 表示生成循环按整段处理，`NOT_APPLICABLE` 和 null 表示没有对应单层或面。屋面和露台不猜楼层。只覆盖静态 parts，不给实例、遮挡体、发光记录或任意表面补造来源。
- `toSelectorMetadata(tags)` 提供 VW-459 形状的 id、owner、role、lod、floor、facade 及版本字段。示例实际过滤元数据，未接入额外选择器。只在校验当前对象后投影，投影本身无验证权。
- 兼容旧 `buildAuthoritativeTags(lot, seed)` 与 `validateTagsAgainstBuilding(lot, seed, tags)`，仅适用于原生成。`generateBuildingWithHeight` 保留 VW-588 结果，第四参数可传同步回调。底层 `generateBuilding(lot, seed, {specOverride, onPartTag})` 只接受受限高度字段与函数钩子。直接回调数据未登记，不能作为来源凭证。原先的两参数及省略 seed 的默认生成未改变。

## 撤回候选

只在刚才应用补丁且没有后续改动的独立副本运行。

```sh
git apply --check --index "$O/reverse.patch"
git apply --index "$O/reverse.patch"
git write-tree
git status --porcelain
```

应恢复 `031f1e56c44b5c59385326641c1f3e8a7841e388`，状态为空。旧固定源码门禁、运行限制及完整复验命令见 REPORT.md。

## 归档限制
这是可调用的受限静态候选，不是既有固定源门禁的替代品。旧 R3 五工具全链路 25/27，VW-425 因 grammar.mjs 精确源漂移拒绝。不要改旧哈希以强过；新源需要单独版本化参考与真实消费再验。产品 main 尚未接入。
