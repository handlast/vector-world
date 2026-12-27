# FREE-BUILD-CLOSURE-1 独立复验

**OFFLINE_PREP 通过。可以解锁 VW-659 的离线事务消费者开发。** 可复用 636 的同一 ledger、受控单件预览、提交、取消和撤销。659 的换材、专用厚度和业务校验未实现。浏览器显示、原生 GPU、玩家输入、实战运行和生产接入均为 WAIT_INPUT。没有建筑样板、生产改动、推送或 PR。

## 来源与复现

| 对象 | 字节 | SHA-256 |
| --- | ---: | --- |
| MANUAL-PART-1 forward.patch | 45653 | 9dc2f2c38411e13811462cb7c4bb99788e4a94e08744ec138edd2863ec4bbe8c |
| WALL-OPENING-1.patch | 60540 | 98daf59dd2a262615b32bb7ef8ef98070f99b15c511d32b0a14b3f96544538fd |
| VW-636.patch | 29566 | bcc96ca19e6ccedfd244b4c4f2eaceca2f822db22693dd6c8b7e08b10a94cf6d |
| VW-657.patch | 35047 | e342110d930dde9c99dad92458859414089b8c577a25064973c1c9f9a19d2e78 |
| 原始三反例 probe.mjs | 1995 | 433ef21620939a45777112fafb74a006a3178f4141d3f99689fe33498396518c |
| 累计 forward.patch | 195975 | fe66e0a79987d845b028604dc09f8a85685ac8ad2d4c1927b6659ded682b96a1 |
| 累计 reverse.patch | 196067 | af0c5c1b3f0934d4c82d148fec952121a2ce36a3e35ca62821539625c3e7d3f8 |

本地输入按上表实测。前置归档定位为 handlast/vector-world 的 ea8f50b2325144eb2887f5431adf95d335512618 下 archives/verified-tools。未重取远端。复验脚本仅调整导入相对路径。原输入和原验收目录均未修改。

| 阶段 | Git 对象 |
| --- | --- |
| 产品基线 commit | c24d267347167d932f0bc8b84139ff7ddfd53852 |
| 产品基线 tree | 031f1e56c44b5c59385326641c1f3e8a7841e388 |
| 四份输入合并，暂排除两前置公共索引 | 1a028557e1015f87daf647aafae895e336a3ae11 |
| 含合并索引、修复、使用说明和新增测试的候选 tree | eabd017d425408570cd2c011bacb3e9488bb3985 |
| 第二个干净副本应用 forward 后 tree | eabd017d425408570cd2c011bacb3e9488bb3985 |
| 在该副本直接应用 reverse 后 tree | 031f1e56c44b5c59385326641c1f3e8a7841e388 |

两个方向均执行 git apply --check --index 与 git apply --index。正向 git diff --cached --check 通过。反向后 git status --porcelain 为空。累计补丁从产品基线增加 23 个文件、修改 1 个研发工具索引，共 4163 新增行。索引分别应用两原始条目并加入累计工具入口。相对四输入联合树，差异仅为公共索引、636 README、636 事务、657 适配器、657 新增联合测试。原 633/634/635、636 移动、617/621、墙体分片及全部旧测试字节保持一致。原 bake、loader 和仓内 Three 均未改。

## 测试与失败复现

Node v24.24.0，tools/vw138_three_loader.mjs，仓内 Three r180。原联合树 18/18 通过仍可复现下列三个失败。修复后在新副本应用交付补丁，原 18 项与新增 10 项共 28/28 通过，失败、跳过、取消均为 0。GUIDE 的 example.mjs 在该副本实跑，返回 revision 3、恢复 version 1、静态组合 144 个三角形。新增测试文件 research/vw_657/test_free_build_closure.mjs 可单跑。

| 原反例 | 修复前 | 修复后 |
| --- | --- | --- |
| 移动再撤销，使用旧 version 1 | revision 4 恢复 version 1，旧版本仍被接受 | 拒绝仅旧版本。保留原 record。新 revision 4 与 version 1 一起可提交，产生 version 5。未变邻件不被误拒 |
| 变换中移动邻件再返回错 ID | 报 INSTANCE_ID_MUTATION，revision 2→3，邻件 [0,0]→[1,0] | 先报 REENTRANT_EDIT，revision 2→2，邻件 [0,0] 未变。原单独错 ID 检查仍通过 |
| 墙宽 4→6，邻件高 3→4，再撤销墙体 | 旧会话误撤邻件，revision 4→5，高度回到 3 | STALE_SESSION_HISTORY，revision 4→4，邻件高 4、墙宽 6、旧会话快照与实际记录保留。原脚本的 expectedWallWidth=4 仅适用于合法撤销 |

原 ManualParts 与新 Port 双路径均验证误撤拒绝。636 通过真实原栈顶条目的进程内身份判断归属。先由集合撤销邻件，再用原会话撤销墙时，宽度恢复 4。657 只按实际提交记录保留原开口与恢复所需的记录引用。旧 ManualParts 不公开栈顶，外部写后保守拒绝。两会话共用同一宿主、外部撤销再改至相同尺寸、嵌套会话撤销、连续两层正确撤销分别验证。过期会话 current 是保留的旧快照，不能当作最新组合显示。

新增反例还覆盖取消、重复提交、过期草稿、过期队列的六类命令、删除恢复、退休复用、重入取消或提交既存草稿、吞掉重入错误、候选 getter、变换抛错、非法 max 锚点、开口越界、层厚超额、未授权比例缩放。失败路径对照实际记录身份、revision、版本、历史深度与栈顶、邻件和烘焙缓冲，另用后续正确撤销验证历史。开发中发现 dispatchAt 校验后未传递 revision 导致合法恢复后复制被拒，已改为传到实际命令并复验。

## 几何和六缓冲证据

原 MANUAL-PART-1 测试覆盖创建、倾斜件三轴、复制、退休与撤销。原 636 覆盖空集合、真实城市单件、移动及 18 个拒绝用例。原 657 的 15 组 yaw/厚度回归最大局部误差从 0.300000121 m 降至 2.628e-7 m，4→6 中心开口旧做法覆盖数 6、固定中心 0、两侧各 6。原 20 组 z 变化与 11 个拒绝用例通过。原墙层测试覆盖已有城市来源、层交换、总厚度、共边、无芯层及非法输入。

新增 25 组均在同一 636 实例创建邻件、复制出宿主、通过 657 调用真实 previewResize，检查未提交的竞争草稿失效、原 ledger 的身份和实际组合三角形。yaw 取 0、0.37、π/2、π、3π/2，各测下表五项。原宽 4、高 3、深 0.4，u 为 [1.5,2.5]，v 为 [1,2]。逆投影组合顶点检查 x 与 z 两端，以及开口中心无覆盖、左右有覆盖。实测最大边界误差 2.0553336366191388e-7 m，门槛 2e-6 m。

| 编辑 | 开口策略 | 新 u | 新 z |
| --- | --- | --- | --- |
| x +2 center | fixed_center | [2.5,3.5] | [-0.2,0.2] |
| x +2 min | fixed_edge left | [1.5,2.5] | [-0.2,0.2] |
| x +2 min | fixed_edge right | [3.5,4.5] | [-0.2,0.2] |
| z +0.2 min | fixed_center | [1.5,2.5] | [-0.2,0.4] |
| z +0.2 center | fixed_center | [1.5,2.5] | [-0.3,0.3] |

25 组全部核对初始 A、编辑 B、撤销 A2。revision 为 2→3→4，墙 version 为 2→3→2，generation 为 2，sourceId 为 test/other。历史深度 2→3→2 且恢复原栈顶。A2 的整件及分层组合六缓冲与 A 相同，B 的 position 必须变化。邻件以实际归属的 12 个三角形索引和其引用的属性字节核对，三阶段完全一致。下表为 yaw 0.37、x center +2 的组合与邻件 SHA-256。

| 缓冲 | A 与 A2 | B | 邻件 A、B、A2 |
| --- | --- | --- | --- |
| index | 5eaddee09ce8544ee7d0fcfc309b74a7f35664867783edccfd557cce2a35ebc0 | 5eaddee09ce8544ee7d0fcfc309b74a7f35664867783edccfd557cce2a35ebc0 | 15e4544087ac886e83ea2c6f84406b56b09370208d305b0ed3c2a2cae4bdf76b |
| position | f3034452341ff4a5bd9c50cd66f4a694cdaa5bb4e66bfcdb8946318aa6323701 | 3815b268664a5139bd2875d0d2e304dc16b383a1b6dea16bde89e21051217cef | 85ca746e5dd88f3d1b1befa433195d3f8ce449ea9b88191704030ab1ee1e880b |
| normal | 4df2079dcd13fb8b1f8c9ddbeafa4ec8bb65a9e276dfaef4b6486b3b7fed1aee | 4df2079dcd13fb8b1f8c9ddbeafa4ec8bb65a9e276dfaef4b6486b3b7fed1aee | b9a563d51914957b76dc89f0bdcec80e76bec4c8a9943b3d49d08639147856c9 |
| aCol | b162621d2aacd384ea544d53240b7f3635f88ac2cc43b0677050e3d500fb2aa9 | b162621d2aacd384ea544d53240b7f3635f88ac2cc43b0677050e3d500fb2aa9 | 8156b8e49a745ec7d9fc1bb9c22d56251f668ed6f5e8bbd9981a3f8cc08050c7 |
| aUv | b92717c7895f3ccb7d589dafd97d1913caa1db355a4ca2ab5d9fa4b08c751181 | b55f9941beafd60a6c549d8fd55ffa81932c336da50f7543ef3708b1c5f79fa6 | 3eb6eb1a869bd2ef6cdd5b57ec87f9811b7b724e998b22823fe0e33479c327cf |
| aSem | 8ad90cd22ba73cc78b4ebb2d4bbd99df28f6a00ba3ee8dc192dd9c7419159b85 | 9686a796be7a998c665416815f6be545d659a2fb51f99c91a96fb5580f0def22 | 1fc85e844e917429f9292f2de9f24731fc847c23d40c44ecc1d41936163c80c0 |
