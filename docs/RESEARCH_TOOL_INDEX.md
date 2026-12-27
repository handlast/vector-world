# 向量世界：研发工具索引与模型接手指南

这份文件是工程接手入口，不是美术提示词，也不是已上线功能清单。先通过 `git rev-parse HEAD` 确认版本；对照本文再读相应源码、工具契约和测试。已有能力优先复用，不重复造同类工具，不把被拒绝的原型悄悄换成近似实现。

## 1. 状态的含义

- **RUNTIME**：已有实际游戏路径，是否默认开启及兼容性仍须核对对应版本。
- **DISPLAY_ONLY**：独立显示预览或观察，不赋予碰撞、走路、破坏或权威状态。
- **OFFLINE_PREP**：已通过限定输入域的离线检查，能作为开发组件或复验工具；不自动接入游戏。
- **DRAFT / PARTIAL**：资料、公式或受限内核；仅复用已通过的部分，不应把任务整体写成完成。
- **REVISE / WAIT_INPUT**：未满足门槛，或缺真实输入/设备/证据。不用自报 PASS、截图或理论收益替代。

本指南记录截至 `80e248e1023161841b8cf4207fea72cf64d94302` 的仓内工具。后续新增或替换工具必须同步更新此索引和相应说明，不需要借助某个聊天记录才能使用。任务账本在 [agent-briefs](https://github.com/handlast/agent-briefs)；任务账本中的 PREP_REVIEWED、PARTIAL 与本仓实际存在的工具是两个概念，不能把待审补丁当成已安装模块。

## 2. 眼睛 / 向量编译器（优先阅读）

| 需求 | 可复用入口 | 边界 |
| --- | --- | --- |
| 读取真实当前帧的向量几何、尺寸、方向、形状身份 | [TYPED_SHAPE_EYE.md](TYPED_SHAPE_EYE.md)、[typed_shape_eye.js](../web/arena/typed_shape_eye.js)、[实际试玩文本探针](../tools/probe_typed_shape_eye.py) | RUNTIME 观察接口；box/scalar/fracture 各有不同支持范围。捕获 ID 对应不可变页集合，超时/未观测不是空场景。禁止推断像素可见性、墙体接触、空间是否可通行。 |
| Windows 指定候选的眼睛复验 | [verify_eye_windows.py](../tools/verify_eye_windows.py) | OFFLINE/浏览器 QA；固定旧候选基线与树，独立 worktree，不是当前任意 main 通用验收。运行前读脚本 CLI 和现有依赖；不要另外下载脚本。 |
| 向量建筑输入合同、形状、量化、稳定身份 | [中性工程合同](VW-159-161-neutral-engine-contract.zh.md)、[构件目录](VW-159-urban-parametric-structure-catalog.md)、[真实形状编译器](../engine/vector_structure_shapes.py)、[预检工具](../tools/VW-161-design-import-preflight.py) | 预检回用真实 compile_shape，非生产导入，不支持的任意曲面/多边形明示拒绝，不能填随机方块；门窗开口与角色、材质声明须独立查验。 |
| 规则语言/向量规则（不是建筑编译） | [prompt_rule_compiler.py](../engine/prompt_rule_compiler.py)、[llm_vector_compiler.py](../engine/llm_vector_compiler.py)、[规则编译测试](../engine/test_prompt_rule_compiler.py) | 规则解析与建筑构件表达职责不同；先追当前调用者和约束，勿将任意输入当已支持。 |
| 共享前后端记录 | [vec1_environment_delta.py](../engine/vec1_environment_delta.py)、[浏览器帧门控](../web/arena/vec1_scene_snapshot_gate.js)、[可见实例显示整理](../web/arena/vec1_visible_instances.js) | RUNTIME；完整权威记录与显示流、版本及时序不可混淆。新增眼睛字段须明确来源、版本、采样预算、不可用状态。 |

开发眼睛时优先真实提交的几何、原始帧 ID、可核验身份与观测差异，文本输出最小必要字段。用同机位真实画面独立判断外观；报告实际字节数、CPU 采集时延、是否等待 GPU、真值/未知/错误，不从对象标签猜视觉。

## 3. 已入库的联合研发工具

| 工具/编号 | 入口与来源 | 验证边界 |
| --- | --- | --- |
| 建筑挤出 VW-183–188 | [复跑说明](EXTRUSION_PREP_R4.md)、[capture.mjs](../tools/extrusion_prep/capture.mjs)、[compose.py](../tools/extrusion_prep/compose.py)、[测试](../tests/test_extrusion_prep.py)；归档提交 `b93a871` | OFFLINE_PREP，有限正交剖面、轴对齐局部盒体、小批事件、预验证稳定身份、整数纹理周期。30实际构件原形通过、26拆层通过、4薄带退化拒绝；角柱重叠和真实最终立面材质策略仍阻断产品接入。 |
| 遮挡 VW-189–195 | [复跑说明](CHC_OFFLINE_R3.md)、[tools/chc_offline](../tools/chc_offline/)、[测试](../tests/test_chc_offline.py)；归档提交 `2891b6b` | OFFLINE_PREP，静态正交 CPU 几何/模拟票据诊断，387实际构件、4644三角形、768独立射线对照。draw始终保留所有源 ID；真实查询0。独立CPU额外约12.18ms，未证实提速。长期模拟票据饥饿、真实查询/像素/GPU仍待验，不得启用跳绘。 |

| 眼睛深度/法线与线性光照 VW-260–267 | [复跑说明](VW_DEPTH_LIGHT_OFFLINE.md)、[实际展示抓取](../tools/vw_depth_light/capture.mjs)、[组合工具](../tools/vw_depth_light/compose.py)、[测试](../tests/test_vw_depth_light.py)；归档提交 `8aee916` | OFFLINE_PREP，固定静态展示子集正交深度/法线与线性光照：4225深度及近构件样本精确，436严格法线样本，1条完整场景树冠命中不在单楼范围；真实像素/实际游戏眼睛权威/GPU仍未验。不是任意JSON解析或渲染管线。 |

| 编译器精确几何真值 VW-307–314 | [复跑说明](research/VW307-314-NUMERIC-TRUTH.md)、[tools/numeric_truth](../tools/numeric_truth/)、[测试](../tests/test_numeric_truth.py)；归档提交 `80e248e` | OFFLINE_PREP，严格有限 binary64/可无损表示整数；12测试及独立1000组det2、6561线段组合、263二维/1827三维定向/10969边对通过。原308/309可靠内核、310–312的EXACT路径；禁未经验证的原adaptive FAST。独立本机整批额外6.411ms/86.585ms，非实时。原文保留候选阶段记录，回归独立证据已完成；游戏权威、跨语言和实际眼睛未接入。 |

| 立面单件材质周期 VW-339（原生受限工具） | [复跑说明](FACADE_MEMBER_PERIOD_PREP.md)、[实际烘焙抓取](../tools/facade_member_period_prep/capture.mjs)、[诊断工具](../tools/facade_member_period_prep/audit.py)、[测试](../tests/test_facade_member_period_prep.py)；归档提交 `c1bf8aa` | OFFLINE_PREP，严格已知矩形单件/建筑身份/六材质物理格尺寸、只报告假定整数N与误差。实际30栋12641源成员、3892合格单件与独立真实底边一致、7784次N精确复算、21非法输入拒绝，最大端点2.744µm、周长13.096µm。1763/3892满足假设2%非批准缩放，真实相位差不等可见接缝；无整栋连续立面、UV或生产材质修改。 |
| 单栋都市建筑工具链封装（Phase 1） | [封装说明](VW_SINGLE_BUILDING_TOOLCHAIN.md)、[二进制采集](../tools/vw_toolchain/capture_building.mjs)、[总调度器](../tools/vw_toolchain/__main__.py)、[IR校验](../tools/vw_toolchain/ir_validator.py)、[适配器](../tools/vw_toolchain/adapters/)、[原子发布](../tools/vw_toolchain/publisher.py)、[测试](../tests/test_vw_toolchain.py)；基于基线 `10a9fb3` | OFFLINE_PREP，单一事实源封装（默认 `planDistrict(11,1)` `nw_01`：387构件/205 macro+182 detail/9288顶点/4644三角/14角色/631584B 7个二进制类型数组），独立复跑 generator 逐项绑定 `seed`/`count`/`lot`/构件几何，全通道校验（含 `aSem.y`）与闭合流形面双射拓扑、单源单汇无孤立 DAG、严格五适配器实跑门禁及 9 文件完整 manifest/防 `current` 丢失重置/安全恢复重试。不改原工具与 `world_game.py`；`chc_offline` 387/387 同源一致，`vw_depth_light` 387/387 同楼定机位一致，`extrusion_prep` 10/387 原快照交集精确+全楼158通过/229量化拒，`facade_member_period_prep` 133/387 零差，`numeric_truth` 原历史数据集0交集独立执行+全楼精确谓词评估。19项工具链测试、8项发布回归和38项原工具回归。R3 仅恢复有提交凭据且核验完整的最新版本，旧版无日志目录需人工核验；生产引擎、原生 GPU 及玩家实测均 WAIT_INPUT。可完整删除新文件回退。 |
| VW-425 工作包 A 公共静态参考 | [复跑与回退说明](research/VW-425-STATIC-REFERENCE.md)、[R3 实采入口](../tools/vw_toolchain/acceptance.py)、[回归](../tests/test_vw_static_reference.py) | PARTIAL，基线 9b03fe4。两栋或完整 30 地块，逐栋独立 A/B/A 和可选四阶段、七缓冲及构件身份校验。只认本次采集，旧观察器、真实编辑、GPU 与实战 WAIT_INPUT。 |

**从仓库根目录复跑（Node 24、Python 3.12；输出为本地临时文件）**：

```powershell
# 建筑联合工具，不启动游戏
node tools/extrusion_prep/capture.mjs . | Set-Content -Encoding utf8NoBOM (Join-Path $env:TEMP 'vw-extrusion-parts.json')
python -B tools/extrusion_prep/compose.py (Join-Path $env:TEMP 'vw-extrusion-parts.json')
python -B tests/test_extrusion_prep.py -v

# 遮挡联合工具，不创建或修改任何真实查询
python -B -m unittest discover -s tests -p test_chc_offline.py -v
python -B -m tools.chc_offline

# 深度与法线诊断（默认固定快照；实际数据捕获与compose命令见说明）
python -B tests/test_vw_depth_light.py -v

# 编译器离线精确几何真值
python -B -m unittest discover -s tests -p test_numeric_truth.py -v
python -B -m tools.numeric_truth

# 单件材质周期诊断（严格固定9个源码blob，不会修改纹理或几何）
node tools/facade_member_period_prep/capture.mjs . | Set-Content -Encoding utf8NoBOM (Join-Path $env:TEMP 'vw-facade-member-capture.json')
python -B tools/facade_member_period_prep/audit.py (Join-Path $env:TEMP 'vw-facade-member-capture.json')
python -B tests/test_facade_member_period_prep.py -v

# 单栋都市建筑第一阶段工具链（串联上述五套原工具 + 二进制类型数组 + 原子发布，不改生产/原工具）
python -B -m tools.vw_toolchain --building nw_01 --seed 11 --out-dir (Join-Path $env:TEMP 'vw-toolchain-nw01')
python -B -m tools.vw_toolchain --aba --building nw_01 --seed 11 --b-building nw_01 --b-seed 17 --out-dir (Join-Path $env:TEMP 'vw-toolchain-aba')
python -B -m unittest tests/test_vw_toolchain.py -v
```

需在当前 Node/Python 环境执行。若固定源校验或样本哈希失败，报告 WAIT_INPUT，不擅自重签源/固定结果哈希。Linux/macOS 复跑见各工具说明。PowerShell 7 的输出文件编码为 UTF-8 无 BOM；其他 shell 采用文档中的重定向方法。

## 4. 都市前端设计资料、通用构件、公式

先保持创意独立：强前端模型优先阅读 [创意交接卡](VW-162-frontend-handoff-card.md) 的上半部分；自行决定美术语言，再查工程边界。不要让参考参数、内部样板或测试分数替代审美决定。

| 研究编号 | 文件或检验入口 | 用途与边界 |
| --- | --- | --- |
| 157–158 | [建筑事实与来源](VW-157-urban-architecture-sources.md)、[一页参考](VW-157-urban-architecture-one-page-ref.md)、[材质光照美术](VW-158-urban-material-light-art-reference.md) | DRAFT 可选择参考；不限定唯一风格 |
| 159–161 | [结构目录](VW-159-urban-parametric-structure-catalog.md)、[Schema](../tools/VW-159-structure-catalog/VW-159-schema.json)、[中性样式校验](../tools/VW-160-style-profile-validator.mjs)、[导入预检说明](VW-161-design-import-preflight.md) | OFFLINE_PREP，字段支持边界、真实形状、量化误差、预算；工具报告不等于产品支持 |
| 162 | [验收模板](VW-162-acceptance-template.json)、[验收工具](../tools/VW-162-art-acceptance.mjs) | 独立同机位 A/B/A 验收契约；主观评分与客观证据分开 |
| 163 | [楼体规模/退台/比例](VW-163-urban-massing-formula-drafts.md)、[公式工具](../tools/VW-163-massing-formulas.py) | 离线，非生产楼体生成 |
| 164 | [窗格/层次/立面节奏](VW-164-facade-rhythm-variation-formula-drafts.md)、[测试](../tests/test_VW-164_facade_rhythm.py) | 多个候选公式，不强制同一种造型；保留真开口 |
| 165 | [连续材质与噪声](VW-165-continuous-surface-noise-formula-drafts.md)、[检查器](../tools/VW-165-noise-reference/check_vw165_formulas.py) | 不制造材质接缝假通过，真实屏幕足迹与法线另测 |
| 166 | [解析城市假光](VW-166-analytic-city-light-formula-drafts.md)、[检查器](../tools/VW-166-analytic-city-light-check.py) | 假光不是GI/真实阴影 |
| 167 | [沿街设施布局](VW-167-streetscape-organic-layout-formula-drafts.md)、[草稿工具](../tools/VW-167-streetscape-layout-draft.py) | 局部直线街带数学，不代表真实交通法规、碰撞或全地图 |
| 168 | [远近细节预算](VW-168-visual-detail-budget-formula-drafts.md)、[计算器](../tools/VW-168-lod-budget-calculator.mjs) | 表现预算不修改权威状态，理论字节不是实际显存 |

快速预检/回归：

```sh
python tools/VW-161-design-import-preflight.py data/VW-161-design-import-samples.json
python tests/test_VW-161_design_import_preflight.py
node --test tests/VW-160-style-profile.test.mjs web/tests/tw_live_material_bridge.test.mjs web/tests/playtest_modes.test.mjs
node --test tools/tests/VW-162-art-acceptance.test.mjs
```

## 5. 显示预览、物理与实际入口的分界

| 需求 | 当前入口/资料 | 避免误用 |
| --- | --- | --- |
| ART-GRAMMAR-1 · 可选站前街楼型规则 | [调用与回滚](ART-GRAMMAR-1.md) · [规则](../web/tw-buildings/city/art.mjs) · [联合测试](../web/tests/tw-city-art.test.mjs) | DISPLAY_ONLY，city/?art=terrace，默认 stock。保留五类，低层住宅是公寓子型。无真实室内、碰撞或生产接入。 |
| 建筑造型、finish 与连续都市街景 | [TW预览](../web/tw-buildings/README.md)、[真实构件预览](../web/tw-buildings/form/README.md)、[finish](../web/tw-buildings/finish/README.md)、[city](../web/tw-buildings/city/README.md) | DISPLAY_ONLY，分别对应 /tw-buildings/、/tw-buildings/form/、/tw-buildings/finish/、/tw-buildings/city/，不是实战入口。 |
| 都市展示构件ID与移除证据 | [VW-138/143 显示适配](VW-138-143-DISPLAY-ADAPTER.md)、[适配工具](../tools/vw138143_city_adapter.mjs)、[测试](../tools/vw138143_city_adapter.test.mjs) | DISPLAY_ONLY，CPU射线不证明实际像素、碰撞或破口。 |
| 建筑样板与后端兼容、破碎及支撑 | [VW-140 几何QA](VW-140-independent-geometry-qa.md)、[VW-141独立审查](VW-141-independent-review.md)、[VW-142支撑缓存](VW-142-independent-review.md) | PARTIAL/研究，具体否决和边界见文档。不得把原型变成正式物理合同。 |
| 实战正式房间与家具 | [Ward室内构建](../engine/ward_interiors.py)、[家具规划](../engine/room_furniture_planner.py)、[空间索引](../engine/spatial_cells.py)、[VW-144试用说明](VW-144-live-furniture.md) | RUNTIME；家具试验由独立服务器环境变量控制，读说明核实当下默认状态。预览房子不等于房间可进入。 |
| 实战材质/光照 | [现有材质桥](../web/tw_live_material_bridge.js)、[真实入口参数说明](VW-160-urban-frontend-style-parameter-starter.md)、[夜景工具](../tools/verify_ward_night_light.py) | RUNTIME；已有 bridge 的支持字段不等同任意实时材质 JSON、GL 真实阴影。 |
| 游戏联调 | [README试玩](../README.md#试玩)、[仓库路径导航](REPOSITORY_PATHS_AND_NAMING.md)、[浏览器回归](../tools/verify_standalone_browser.py) | 选择页 /playtest 不等于进入真实对局。按当前真实路由选择角色，测试前后状态和真实 WebSocket。 |

## 6. 接手与验收纪律

1. 先读索引和准确工具契约；根据需求追到真正生产调用点、固定基线、实际读写权威及退出/回退路径。已有算法先验证适用范围，再扩展，不要重写同一个计算器。
2. 新增模块前查 [任务账本](https://github.com/handlast/agent-briefs) 是否有同主题或已独立复核的成果。找不到源码/精确输入时标 WAIT_INPUT，别捏造。只保留可证明的受限内核，按源码来源与使用范围引用。把合成用例和真实数据分开。
3. 运行时接入先通过 [vector-world-proof](../.agents/skills/vector-world-proof/SKILL.md)；统一真实产品几何/渲染/碰撞/眼睛身份和时间版本。保留旧路径，明确默认与开关，不允许显示性能优化改变权威状态。
4. 真实功能应精确记录：入口、版本、操作序列、原证据、同机位A/B/A回退、正负例、实际新增资源。CPU 提交/运行、GPU timer、像素、显存与推断必须单列；浏览器软件渲染不是原生GPU验收。碰撞、通行和状态持久须以真实对局独立验证。
5. 每次落库时更新本索引，标明新增工具、相对路径、测试入口、适用范围、尚未验证内容、真实版本及可回退方式；确保未来接手无需查看以前聊天。未合入者保存在任务账本中，不冒称 main 已具备。

所有离线准备不是正式玩法或画面升级。用户批准新的生产接入后才进入实际入口验收。
