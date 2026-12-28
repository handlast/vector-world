# CREATIVE-GHOST-1 · 无网格连续虚影搭建

- 基线 CREATIVE-DIRECT-1 d140b79c1f61f13a8023a17f59d567f88cdef4aa；候选精确 tree 18498fe27a1182a6710560373a6d8d882918358a。独立正逆补丁均实际应用并验证树，旧版不动，未推远端。
- 可双击 Vector-World-Ghost.html（离线桌面 Chromium/WebGL2 + import maps）。点墙板工具，鼠标移入场景即出现跟随鼠标的半透明真实墙板。选择色板调整待放置材料而不是涂旧件；点击合法平台顶面提交一次，并保持工具开启；Esc/选择工具取消、拖动空白旋转不放置，撤销仍走原账本。
- 原 1.8×1.8×0.18 m 墙板配方共享同一 partSpec。每个待放置候选采用 createManualVectorPart → resizeManualMemberAxis → bakeSector，与现存事务板创建路径相同。预览引用真实 aCol 作为 color，透明材质，非法位置单独红色且禁提交，移出画布安全隐藏。预览完全不持有第二账本、不提交或写入 board。普通点击提交 exact preview spec 和 revision，虚影及已提交独立烘焙 position/normal/aCol/aUv/aSem/index 六通道精确一致。
- 默认与放置时均完全不显示网格；连续投影坐标不吸附或人为量化，实测 3.3,−1.4 和 3.6,2.4 连续位置。保留旧规则：点击平台顶面且没有更近构件/城市面遮挡；不假称材质物理、碰撞全覆盖或整个地形自由建造。红色表示不满足现有实际命中规则，不是结构碰撞计算。
- 保留真实直接拖动宽高厚、选择、原城市 seed、材质色板、事务撤销。此版仅改预览和网格/提示等交互，不处理 PBR 质感、第一人称、角色、碰撞、开洞、保存和重做、任意轮廓，均未提供。独立拖动/选中范围仍限轴对齐矩形构件。学习公布的 Tiny Glade 交互思路，无复制代码或艺术资产。

## 实测
原样 file:// Chromium（软件 WebGL2）1280×800，17/17 项（final-evidence/evidence.json）。测试真实鼠标/键盘，读取原 board 与真实 preview geometry。悬停两位置事务版本7不变，金属待建改色/语义缓冲但原构件完全不变，红色点击拒绝，合法点击版本7→8，仅新增一个实际构件且六通道散列逐项等同（134a3291,7c041705,730c6e65,4bab6f79,394af155,4db830c5）。下一件虚影继续显示且版本仍8，拖动观察无提交，Esc 安全清除预览，撤销精确恢复初始七构件数据，无页面异常/外部网络请求。网格在默认与放置状态均隐藏。有效/无效截图检查过；从无效移回有效位置时同步移除错误提示，避免误导。回退正确；独立组装 pack.mjs 结果与交付 HTML 逐字节一致。
- 复验从候选仓根运行 `CHROME=/path/to/chromium CORNER_HTML=/path/to/Vector-World-Ghost.html EVIDENCE=/tmp/corner-ghost python tools/creative_corner/browser_check_ghost.py`。
- screenshot: final-evidence/preview-tile.png、preview-metal.png、blocked.png、valid-click.png、next-preview.png、final.png。无原生 GPU、真人或移动端验收。

额外两个真实浏览器回归（regression.log）：鼠标已在画布时，键盘 Enter 激活工具无需鼠标再次移动即显示有效虚影，版本7不变；Esc 后直接宽度手柄拖动仍预览、不改版本，释放版本8、宽度3.71米。
