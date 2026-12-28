# 静态建筑两链合装候选 · 第一阶段

**结论为 OFFLINE_PREP / 部分可用。** 从精确基线只安装一份累计补丁，即可用一个 Node 入口调用手建、尺寸输入、当前源、局部外观、规划和显示资源。原 26 个归档及其回退证据完整保留。本候选覆盖其中 21 包的两条安装链，ART4 和固定眼睛共 5 包另留原树。未提交、推送、发信或修改远端、生产工作区、实战和物理核心。

## 可复核身份

| 对象 | 精确值 |
|---|---|
| 基线 commit | c24d267347167d932f0bc8b84139ff7ddfd53852 |
| 基线 tree | 031f1e56c44b5c59385326641c1f3e8a7841e388 |
| 归档 commit | 152e1a320752155c4c0ef3153c649ed522a3d6a3 |
| 归档 tree | d229efd8cc70ceff366c16d8aa6058b932ea2561 |
| Helium 文本 SHA256 | f2c901cb203f1e49b78a77b9339f9442ecfc8bb310c9ea01d260a66ea918374d |
| 编辑链独立 tree | 9731d18792a7de5854c3ac6cb8c0bbd26fa9fe6d |
| 预览链独立 tree | b636c68dfae332e889c43d84bde83a1f0163923c |
| 排除预览索引的复建中间树 | e87b694e57c0b118af84aeb5e6d48b004b6cfe86 |
| 最终候选 tree | 926cd4e7fc78a058d4e16bbdd77a4cca14620be9 |
| forward.patch SHA256 | aedb8517bb5a3fbdd44f004ab9b95e5e98e9c20792e40cc582185a21869115b6 |
| reverse.patch SHA256 | e57d62fc7ddae3af14bd802aacb64e18c2c409b16b3718142284ab28d97dbbc5 |

安装、复跑、回退及分树前提见 [GUIDE.md](GUIDE.md)，调用示例见 [API.md](API.md)。[roundtrip.log](roundtrip.log) 记录干净副本单补丁安装、重复安装拒绝、复测后树不变、反向恢复及工作区干净。

## 安装、路径和调用分别核算

- 归档各包 SHA256SUMS 均通过。按有增量优先核算，26 包共 279 次路径出现、189 个唯一路径、55 个多包涉及路径。详见 [archive-path-counts.tsv](archive-path-counts.tsv)。该表用于审计，安装时 LOCAL-EDIT-COMMAND-1 必须取累计 forward.patch。不能按表逐包叠装。
- 编辑链只取 EDITOR-GESTURE-1 累计包，已覆盖 WALL-OPENING、MANUAL-PART、EDIT-INPUT、FREE-BUILD-CLOSURE、MANUAL-MATERIAL。预览链只取 LOCAL-EDIT-COMMAND-1 累计包（已覆盖生成高度标签、HOST、预览配方、显示资源、引擎契约、资源关闭和语义源），再按 EDITABILITY-ABA、APPEARANCE-HISTORY、VARIANT-ROLE、INSTANCE-APPEARANCE、LAYOUT-EDIT、ORNAMENT-PLAN、SEAM-PLAN 顺序取 7 个增量。两条链分别正向、逆序回退，逐步比对目标树。随后编辑链完整应用，预览链 8 步只排除 docs/RESEARCH_TOOL_INDEX.md 复建中间树。每步 SHA256 和实际树见 [rebuild.log](rebuild.log)。
- 两条链相对基线分别改 62 和 95 条路径，唯一交点是索引。中间树遗漏的预览 11 行全部回填。原编辑 7 行与预览 11 行各恰好一次，保留原文和链接，补 1 行统一调用说明。索引由 docs/RESEARCH_TOOL_INDEX.md 单点维护。其余内容按 [ownership.tsv](ownership.tsv) 的 owner 列给出候选维护归属，archive_history 仅列来源。五次触及的 member_bridge.mjs 由 source 单点维护。每列包含文件模式与 Git blob，缺失为横线。表还列出 33 条仅属于等待分支的路径和 3 条新增路径，艺术与眼睛涉及的共享索引未混入其条目。
- 基线 933 个文件全保留，931 个逐字节且模式相同。除索引外唯一原文件变化是累计 605 已有的 web/tw-buildings/city/grammar.mjs（高度选项与标签，+86/-2），未再修改。候选共 1090 文件。中间树的 156 个差异路径中 150 个原样保留，另 5 个示例切换导入，1 个索引合并。仅新增 24 行 research/preview/index.mjs、同目录 README 和 editability_aba/consumers.test.mjs。[comparison.log](comparison.log) 记录比对结果。[索引与示例差异](index-and-callers.diff.txt) 只供审阅，无需应用。
- MANUAL-MATERIAL-1 的两个新增文件正文按字节与累计 659 一致。另在隔离副本独立装旧 EDIT-INPUT 树 400ad98081aafa410427925793c37716356cdade，旧输入 index.mjs 185 行保留，累计仅追加空行、说明及 viewSignatures/editRay 导出。输入示例两组输出完全一致，旧副本按其反向包先退回基线，未把旧包叠到候选上。

**实际收益**　同基线 9 个正向步骤加索引协调缩为 1 次安装、1 次回退。semantic_source、variant_role、layout_edit、ornament_plan、seam_plan 的 example.mjs 都只依赖一个公共模块路径，原有 12 条直接 import 变成 5 条。默认输出 cmp 完全相同。没有增加独立工具编号、第二份业务函数、补丁调度程序或验收平台。

**没有变化的部分**　9 个旧正向输入共 1,109,494 B，累计正向 1,109,556 B，增加 62 B。收益来自调用与安装简化。静态入口不是浏览器包，导入会加载 Node 依赖。用 Node 24 SourceTextModule 解析相对静态导入，入口直接依赖 14 个模块，本地闭包 76 个文件，含外部引用共 210 条边，未见静态环或测试层依赖，详见 [imports.tsv](imports.tsv)。该分析不涵盖动态导入或浏览器解析。未证实内存、性能、包体或 GPU 收益。

## 联合验证

Node v24.24.0、Three r180，沿用 tools/vw138_three_loader.mjs（原 blob b3e01c286c52879896cf034484d39b27ac76449b）。没有引入新 570、537、539、540，也没有改旧测试。未将 570 的 query URL 边界算作通过。测试代码复用既有 VW-464 独立读取、真实烘焙和 Three 资源。实际引用见 [API 示例输出](api-example.log)。

| 入口 | 结果 |
|---|---|
| [编辑、输入、手势和 659](editor.log) | 65/65，跳过 0 |
| [接缝](seam.log) | 61/61，9+23+9+20，12 条真实记录 |
| [其余原回归](legacy.log) | 45/45 脚本成功，合计覆盖 [56 个原测试文件](legacy-files.txt)，[原输出](legacy-output.log) |
| [新增既有测试层联合回归](joint.log) | 7 种正例、9 种反例。1 项共同函数身份和两栋各 6 正 9 反，共 31 子项，Node 加 2 个外层用例计 33/33，跳过 0 |

两组均用 districtCount=10、LOD all、真实 createMemberBridge 与独立 createEditInput。每次比对 position、normal、color、uv、aSem、index、triangle_member。最后一项由真实有效面归属经既有 activeBuffers 得到。相同字节可比较，授权必须依赖当前桥、记录、定位器和会话的真实引用。

| seed / 楼 | 有效构件 | 选中两行外观仅 color 变化字节 | 撤销后七通道 |
|---|---:|---:|---|
| 11 / nw_01 | 387 | 528 | 全等 |
| 17 / ne_01 | 923 | 576 | 全等 |

1. 两栋实际尺寸输入的初始七通道和成员顺序均等于原桥。宽度改为 16.125 m，提交、撤销、取消、过期票据均检查。显式把已提交尺寸交给配方再生，两个新显示与各自尺寸输入七通道和成员 ID 全等，但都是 UNVERIFIED，规划和配色历史拒绝借用原记录。这一边界保留。
2. 玩家独立板上旋转木件显式厚度 0.02 m，换混凝土保留厚度及几何，固定下界加厚到 0.60 m 保留角色与颜色，两次撤销恢复。初测预期仅 color 与 aSem 改变，真实数据还改变 uv。核对原 bake.mjs 的 faceBasis 对木材采用长轴，新增测试据此精确要求三项变化，不改烘焙器。自动楼使用 building.paletteColors，手建独立板保留原中性 key 和显式颜色。未机械补齐手建 keyColors。
3. 同一当前记录才让语义源、角色预设、历史、布局及接缝共同消费。仅两行明确选择进入历史，真实显示与预期顶点逐字节匹配。接缝局部偏离 1e-8 m，规划残差为零，取消不写回。0.02 m 异深即使放宽容差仍拒绝。各域动作期间反向核验独立板、尺寸输入和预览其余所有者七通道不变。
4. 不同对象同 ID、同字节跨桥 key、异源 layout、旧手建版本、其他计划选择、第二写者、撤销后的旧计划、过期布局、关闭借阅和同值换代均被拒绝。真实 Three 资源在最后读者归还后几何、材质各释放一次。独立实例有自己的重烘与持有期。

## 留待后续

A/B/A 保持在既有测试层。未打通跨域事务、自动吸附、拓扑写回或持久化。固定 EYE-SOURCE-2 需另核 VW-425 原始树与阶段身份。ART4 需另核艺术基线和来源绑定，尚无公共同源证明。原生鼠标、屏幕、浏览器导入映射、原生 GPU、生产、实战与物理均 WAIT。旧 586 私有工作及其他阶段未动。

参考 [优先顺序](https://github.com/handlast/agent-briefs/blob/340e01cd9ee20ed9012d5e4eed3b1f5c0c748261/batches/tool-consolidation-priority-refill-20261228-0914.md)、[路径审计](https://github.com/handlast/agent-briefs/blob/7d6f08187713a76e51958597d957f745f6cf97bd/batches/tool-consolidation-path-audit-20261228-0916.md)、[模块边界](https://github.com/handlast/agent-briefs/blob/31d06ff57118c601e5b0aaa4e1a4c49edf66f8d0/batches/research-20261228-0920-module-boundaries-and-single-loader.md)。安装顺序依据实际补丁和目标树复核。

## 根独立复验（2026-12-28 09:57）
从独立干净 c24d267 工作区应用完整累计补丁，candidate 926cd4e7fc78a058d4e16bbdd77a4cca14620be9 exact。Node24 33/33 新联合、65/65 编辑/手势、61/61 接缝独立复跑通过。另 seed83 nw_01、89 ne_01，手建木板2cm改混凝土再改60cm，选材不动位置、尺寸不改材质，逐次撤销恢复；当前真实两楼七缓冲均不动，真实规划和外观方案可调用。root-extra.jsonl 含真实摘要。最后完整逆向回到 main 精确tree、工作区干净。原生屏幕、固定眼睛、ART4、生产仍WAIT。本候选是21历史包的替代安装入口，不是第27套独立功能工具。Demo后续必须沿用相同向量/身份/材质事实源与命令接口，不另造演示数据模型。
