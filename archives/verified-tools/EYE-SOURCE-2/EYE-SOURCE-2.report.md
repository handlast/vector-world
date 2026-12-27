# EYE-SOURCE-2 · 离线复验报告

**限定可用**。从仓库根目录调用 tools.eye_source.capture，示例见 EYE-SOURCE-2.guide.md。只读核对固定地块的编辑数据。包括真实来源识别、给定三角面的局部属性和构件标签。未将 VW-350/351 任务整体验收。没有接生产、外发代码、推 main 或建远程分支和 PR。

## 依据与复现

| 项目 | Git 对象或 SHA-256 |
|---|---|
| handlast/vector-world 基线 | c24d267347167d932f0bc8b84139ff7ddfd53852 |
| 基线树及实测回退树 | 031f1e56c44b5c59385326641c1f3e8a7841e388 |
| EYE-STATIC-1.patch | 0e6adf4136d0914b7b64788b9e05d2f291dea43a14fb7838db864eb61a3e19ab |
| EYE-STATIC-1 应用树 | 2fb4d8353cecd0b0e3779dde66b7b807a389fba0 |
| Helium main 1746 私有归档 | 627526d661c0654168db6593cffd7b815660dbf6afe3e68bb58d219e0d82bfb6 |
| 0003-VW-350-R4-verified-r3-source-registry.patch | 824f6ca5d33a0cc938e0c266179f05a7ca65332b12bdf91d22735f878c98c545 |
| 0004-VW-351-R4-shared-verified-r3-binding.patch | 3c65300aee75f9daa96b1c2ccaac4368c42643eef2a061e3de2c3ea4b8b28e83 |
| 旧版独立树，STATIC 后依次叠加 350、351 | 38074e08bf72759044747e203de5ae121398988f |
| 新候选树 | 9c7c2e0a048daffd1ebaefecdbbf5acd5a097634 |
| 正向补丁 | 77d1c0dffa5e2f660540aaacc6bfab99032285c93268afbd827ffb03772a456e |
| 反向补丁 | 59936d34098e4967a53d96b5e7f18fb2dd00a297796b9535de7a19f8456843f2 |

两份 R4 原件与原归档内文件逐字节相符，邮件头提交标识分别为 ac9ad49d7268f8e349fa5bea41ecdcc570221474 和 7f1da707a79c9cda16888eee5921db327c3d53ab。以上摘要用于定位文件，未验证作者数字签名。原件留在原私有归档，未打入候选。logs/setup.log 是应用顺序和树，logs/lineage.log 给出原文件和新代码摘要及未变行段。

在旧版独立工作树运行 python3 -B -m tools.vw_toolchain.acceptance --out-dir 新目录，状态 STATIC_REFERENCE_PASS。对本次输出调用 reproduce_old.py 的 demonstrate。六条真记录全部被原注册器以 EMPTY_SOURCE_FIELD:world 拒绝。R3 用 world_id、building_id、scene_revision、source_bundle_sha256 和缓冲 path，原注册器读 world、lot、revision、source_bundle 和 file。将七个文本文件均写成 not real geometry 并按旧格式自填摘要，注册与 assert_verified 却均成功。记录摘要 6d3b9134d9296b38549ef9ebd8f9389d2797620a2bea4f85280515e0dd1fc571。见 logs/legacy.log 和 logs/before-vw425.json。要再现，在另一干净基线按表中顺序 git apply --index 三份原件，再从该仓库根运行 python3 -B - < /解压目录/reproduce_old.py，脚本会新采集。不要叠到交付候选上。

## 采用范围

- 350 保留来源六元组、格式检查和 word32 检查，修订号与 R3 一致用整数。删除旧文件注册路径。来源校验由本次采集的闭包完成，同时检查对象身份与六元组。没有公开的登记接口。未采用求交、深度与可见性比较。
- 351 保留共享身份、键和条目绑定、有限值与退化检查、位置与 UV 插值、几何及归一化顶点法线。专用化为面内仿射权重，不提供相机、投影、镜像或外推。离散构件属性直接来自记录，不臆造材质资产 ID。未将原件人造正例当作验收证据。
- EYE-STATIC-1 的默认单栋读取方式保留。新增 lot=None 在一次真实 run_acceptance 中取得两栋，属性模式用同一批次证据校验并解出 aUv 和三顶点法线，跳过剪切变换。原始 R3 生成器、验证器、VW-425 入口及产品目录无改动。没有另写一套 R3 验证器。
- 来源由 VW-425 固定参考树 0738805e6b949020a3b9575502c6ccff714609ed 上的生成与验证链确认。只信任本次执行和私有工作目录，不对抗恶意本机、进程内代码替换或运行中他人改写。历史输出、序列化字段和正确散列都不能注册。缺失输入或环境失败即停止并保持 WAIT_INPUT。

## 实测

Python 3.12.16、Node 24.24.0、Git 2.56.1。world 为 tw-city-tokyo，count 为 10，source_bundle 为 2f1341e4ac6e6bbb15a0a94b0d62c11138b11c6f1fd08bdb3ab033ec548a7bb0。

| 阶段 | seed / revision | nw_01 构件 / 面 | ne_01 构件 / 面 |
|---|---|---|---|
| A1 | 11 / 1 | 387 / 4644 | 1081 / 12972 |
| B | 17 / 2 | 578 / 6936 | 923 / 11076 |
| A2 | 11 / 3 | 387 / 4644 | 1081 / 12972 |

两栋首面 word 均为 1，构件分别为 nw_01/core/main 和 ne_01/core/main，角色 cladding 与 metal。A1 与 A2 的 0、12 面属性一致，修订和记录摘要不同。B 的首面位置改变。VW-425 对全部七缓冲逐字节摘要确认 A/B/A 恢复。

对六份记录合计 53,244 面，用权重 (0.25, 0.125, 0.625) 独立读取原始小端缓冲。用 math.fsum、math.hypot 与 Newell 多边形法线复算，位置、UV、几何法线和着色法线各自向量差小于 1e-9。逐面比对编码、构件、角色、语义、LOD 和反照率。另测默认重心和一个已知顶点。48 个来源文件共 15,233,786 字节，读取前后清单摘要均为 302ba1599bd9d7dd6f4270cbae1e4c97c731a1cd2a45210f733a3dcc8770a485。负例覆盖真实跨楼、跨阶段、错种子、错修订、复制身份、伪摘要、旧目录、七文本重签、非法权重、重复或越界面序号等。

| 干净工作树测试 | 通过数 | 耗时秒 |
|---|---:|---:|
| eye_source | 5 | 40.672 |
| eye_static | 1 | 24.289 |
| vw_visibility_349 | 5 | 0.115 |
| vw_watertight_357 | 4 | 0.184 |
| vw_static_reference | 5 | 63.888 |

20 项通过。仅运行所列套件。VW-425 的四阶段测试是上游回归，新入口只支持三阶段。实跑指南输出在 logs/final/guide.jsonl，实例摘要与六份独立记录一致。logs/final 为交付树的结果，其他日志来自旧版和开发期，包含早期默认重心调用。计时含离线采集或测试开销，不代表运行时性能。

完整正向补丁相对固定基线涉及 14 路径，新增 1322 行。相对 EYE-STATIC-1 涉及 6 路径，增加 407 行，删除 13 行。独立新工作树以 git apply --check --index 和 git apply --index 复原候选，复测后用反向补丁同法回退，树与基线一致、状态为空。原始 checkout 仍干净。见 logs/final/forward.log 和 rollback.log。可在解压目录运行 sha256sum -c SHA256SUMS 核对包内所有其他文件。

未验真实屏幕、GPU、实时可见性、动态世界、生产或实战。仅供虚构建筑的静态离线编辑检查。
