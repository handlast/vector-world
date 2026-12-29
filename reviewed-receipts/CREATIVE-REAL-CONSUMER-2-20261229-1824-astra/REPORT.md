# 街角工坊 · 连绘与晴日手绘

本地候选，未改产品 main，未推任何分支。北京时间 2026-12-29 18:19:42 封存源码。隔离目录 /tmp/vw-astra-1747。复核包在 /tmp/vw-astra-evidence。直接打开 Vector-World-Corner.html，使用支持 WebGL 2、import maps 的现代桌面浏览器。

## 试玩

- 在右上「街区」里选「画风 → 晴日手绘」。用「街面视角」看柜台木纹、砖、反光、树和天空。可随时回到柔和色阶或原版，刷新默认原版。
- 底部选「连绘」，默认陶砖错缝墙。选原木可改为竖栏。高、厚可输入，起点须为平台或构件真实水平上表面。按住左键或单指拖动，松开建造，按一次撤销移除整笔。原墙板按钮仍为单件放置。
- 对比图在 browser/。wide-A1、wide-soft、wide-crisp、wide-A2 是全景，near 同名组是街面近景。ghost-image、wall-image、rail 分别为真实拖绘虚影、砖墙、折线栏。PNG 来自当帧 WebGL 画布，未含 DOM 控件。

## 版本与回滚

- 产品来源 c24d267347167d932f0bc8b84139ff7ddfd53852。增量只适用累计基线 5dd4c1943d799a302a314c49ae98295d1d745831。
- 已核对中断候选 2ee4848186eac5d6f4d38fa90efba022f2058072。随后 03-joint 真实入口、04-paint 画面、05-sunny 离线版、06-final 菜单修复与文档均各自从累计基线生成。各阶段补丁不能串联。
- 最终树 be877b9b22679d4e270b4ed8cc42518af0345d64，回退树精确等于累计基线。MANIFEST 含字节、SHA256 与文件表。app-hunks.txt 列出 app.mjs 的全部变更位置。隔离原目录是无 HEAD 的索引重建，故用独立 GIT_INDEX_FILE 核树并保持原索引不动。
- 在洁净、索引与工作树一致且 git write-tree 等于累计基线的临时副本，执行 git apply --index /tmp/vw-astra-evidence/forward.patch。核对 git write-tree 后可用 git apply --index /tmp/vw-astra-evidence/reverse.patch 还原。不要对产品 main 直接套补丁。
- 已实跑 bash /tmp/vw-astra-evidence/replay.sh。它会从基线索引取出新副本，正反校验、重新打包并逐字节 cmp HTML，跑核心与回归。运行记录在 replay.log。HTML 用原项目 pack.mjs、Node 24 和仓内 Three.js。浏览器依赖本机 Playwright、Pillow 和 Chromium 软件渲染，复跑 bash /tmp/vw-astra-evidence/replay.sh /tmp/vw-astra-1747 browser。浏览器脚本使用本机现有 Chromium 路径及 /tmp/vw-realism-root/out/Vector-World-Corner.html 作为旧版对照。

## 实测与取舍

1. 回归 155/155，含独立批事务及集成测试 8 正 14 反、既有事务、墙洞、材质链。另运行核心 17 正 42 反，见 core-resume.json。二者有覆盖交叉，不相加计作独立验收数。真实 35/35 材质构法走 buildManualPartFromSpec 和 bakeCreativeParts。2、9、81、161 个采样的直线均为 1 段、175 子件、2100 三角，稳定 ID 与六缓冲一致。8 米实墙边界为 [0,8]。正负 .37、正交及反向共七角度，最大垂距 0.060000155 m。0.0000004 m、斜坡、折返、自交、伪预算、重复 ID 拒绝。
2. G 真实成本与简化 2×2 在 ablate-geometry.mjs 和 ablate-geometry.json。诊断副本关闭简化后 9 采样变成 8 段 240 块，恢复后 1 段 175 块。对 5 段高墙关闭真实成本，沿旧 22/米会报 880 并错误通过，真实逐段烘焙为 1225、14700 三角。开启后提交前拒绝。已有 980 加 245 被拒且原板仍可烘焙。90+700 接受，90+980 拒绝，预览 256/257、全局 1024/1025 两侧均已测。超出预览上限可用每段单个外形代替，提交永远重新验完整真实配方。超出全局上限不写入。
3. 实际 app → stroke_input → planGesture → 同一 board.previewCreateBatch → 全板 bake → commit。revision、head、宿主记录、相机、指针所有权均受检。只在成功后替换手建网格。每帧只处理新增预览，不重建街区。一次提交共享一个版本，各段有独立 ID 与 generation。撤销整笔并保留墓碑。新木柱和竖栏写入 meta.grainAxis=y，横梁写入 x，沿用既有局部 UV 消费和显式元数据。旧默认件保持原样。
4. browser/offline.json 记录桌面真实可信指针事件和 CDP 触摸模拟，摄像机一致。8 米鼠标和触摸松手前均为 7 件、175 子件虚影。松手后 8 件，撤销回 7 件。L 形原木栏 19 子件，7→9→7，历史深度 7→8→7。每次撤销六缓冲和记录复原。Esc、移入操作面板、touchCancel 无写。该组和八张同机位图采自 05-sunny 离线 HTML，最终版只增两条菜单 CSS 与说明文档。最初完整页面截图超时，改为 renderer.render 后直接读取同一 WebGL 画布。
5. 三档共享 city.setCelMode、uFc.w 和同一套着色器。Ng 控制日照色阶，保留实际太阳阴影覆盖，bump N 参与反光。晴日手绘采用暖色日光和冷色反弹光、低频木笔触、金属 138/220 周期的双向导数足迹、分层树叶和云彩。800×500 全景与原版像素差依次为 294607、294617，近景为 257622、257627，A2 均为 0。全景 19 draw / 50349 三角，近景 17 draw / 38265 三角，三档不变。实际 WebGL 2 SwiftShader，七个链接状态均真，GL 和页面错误均为 0。切黄昏和种子后仍为第三档。未知模式被拒，模拟 redraw 异常回滚模式。视觉观察为柜台提亮、横纹减弱、树冠与阴影色阶和天空变化明显。建筑、车辆和树的轮廓仍偏几何化，原作者美术验收待定。
6. 最终版 640×420 实际点击街面视角通过。browser/ablation.json 对照原始累计树离线 HTML，原版像素差为 0。用真实 ShaderMaterial 临时替换宏观光阶和金属足迹两处，4 种配置逐一重编译并绘制。关闭宏观光阶变化 67049 像素，关闭金属滤波变化 9100，同时关闭变化 73604，恢复原程序差 0。均为 17 draw、38265 三角、4 纹理，诊断重编译期间程序缓存有变化。故意提交错误 GLSL，实际编译失败并得到 bad_token 未声明日志。像素变化仅证实开关有效。captureMs 含软件 GPU 和读回，不能当实时帧率。
7. browser/controls.json 实测最终版放柱、旋转 15°、精确高 2.11 m、水平拖移、撤销后六缓冲复原、从该柱顶 2.29 m 起笔、双触点取消无写。复跑 python3 /tmp/vw-astra-evidence/browser/controls.py。history.json 独立检查 L 后插入无关木件，以旧 head 撤销被拒，普通撤销先去木件再整笔去 L。按 app 的 board.revision 策略重新规划从连绘 1 变连绘 5，不会复用旧 ID。复跑在候选仓根执行 node --no-warnings --loader ./tools/vw138_three_loader.mjs /tmp/vw-astra-evidence/history.mjs。未另外热卸载、重绑定浏览器控制器。未合入 18:03 回件。
 
## WAIT

没有新增穿墙自动开洞或曲面系统。既有 R3 仅回归，外置前置记录见 r3/test.log。未做新存档 UI、真实刷新恢复、全套材质拓扑接缝、端面年轮、全组合镜头抗闪、完整七组消融、原生 GPU、真机手感、极端资源释放故障注入或生产发布。提交预检会烘焙整块手建板，未做局部提交性能承诺。实图仍有硬直街道与简化车树轮廓，治愈风最终美术验收留给所有者。当前仅为供复核的离线候选。
