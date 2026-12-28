# Helium 夜间四组体验补丁独立验收

范围：lane3 tree 3fb63f243d0c70b4c76ce10dced1fc93ea6e3e3b、chain tree 62a26eec10611d263654953f232463441af819d9（根已正逆复建）；比较已验 LOOKDEV-1 tree 0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4。只验证普通虚构建造的材质、光照、操控和音效，不写产品、不推送。

四组均只增加研究/工具切片与各自测试文件，并未被目前 app.mjs、真实渲染器、真实事务导入。可以做资源储备，不能计为已实现可用工具或视觉完成。新反例均基于原模块真实调用、原有真实建造 source/编译器/事务，或浏览器实际底层接口。

## 1. CREATIVE-FEEDBACK-1 音效/动效：部分价值 PASS，事务/接口 REVISE

真实 Chromium 158 OfflineAudioContext（48kHz、12000 samples）逐一合成5种原始非音乐声响。5个 PCM SHA 都不同、都有非零信号、每个单件峰值≤.25。wood .15493, brick .10636, concrete .15153, metal .09737, glass .08951。可复用各材质的独立振荡器参数与确定性音调扰动（不等于主观逼真评价；原有创作工具仍统一三角脉冲）。增长动画步进能给出结束高度，但没有连接实际顶点/底部或已有动画速度曲线。真实扬声器仍 WAIT。

需要返工：
- 真实 tile（陶砖）墙板 part.role='tile'；slice 接受 brick 而拒绝 tile，直接挂在旧 app 真 commitPlacement 成功后会抛 INVALID_SFX_MATERIAL。旧 app 先提交真实 board、再 refresh/placementSound；不能让反馈异常假报建造失败。
- 真实浏览器 AudioContext 经可信点击 resume，再刻意 suspend；传入 dispatcher factory，unlockByGesture() 报 running，onTransaction 报 played；suspended 状态还未播放。没有 state 检查或 resume 调用。
- 相同 id/timestamp/commit 重复2次，playedCount=2；touch 后10ms另一独立 click 反被误丢。必须绑定真实提交回执（board.create record=id,sourceId,part,generation,version，真实 revision/history 可读取），而非信任布尔。
- 四个相同水泥音 batch 同时合成，真实PCM总峰 .62043；报告 maxPeakGain 只看单事件 .18。需共享 master gain/声部预算及实际输出门禁。
- events 无界累计；close 可再 unlock、mute 不关闭已经调度的声音。这些生命周期在接线时一起解决。

优先：声音设计本身真实可用且便宜；先改真实 material/transaction/audio-state 适配与资源生命周期，再将参数接到当前 placementSound。在真实预览中验5种材料放置、失败/取消/重复触点不发、mute切换、增长几何依旧精确。

## 2. VW-299/306 光影：稳定正交基及色值静态计算有限 PASS，完整接入 REVISE

- max-abs 安全归一化具有限制范围实用价值；静态三色对比与 ms-only 记录可作候选数据，不等于像素与计时测量。
- 实际 old/new 同名预设冲突：晴日旧 sunDir [.56079,.70098,.44062] vs 新 [.43930,.70100,.56180]，差 .17159；暖斜阳旧 [.81967,.27989,.49980] vs 新 [.89017,.27979,.35959]，差 .15694。暖光旧线性RGB [2.35,1.28,.62] vs 新真实 Color×intensity [1.65,.6461,.2059]。不能用它覆盖已验预设。
- DirectionalLight castShadow=false，实际 mapSize 512×512，snapshot 声称1024；未接 render.mjs 阴影图和光场。请求90°实际75.9638°，声称影长0，但方向水平/竖直比.25；45°实际43.3139°，方向比1.06066而声称1；75°实际69.5678°。不能用报告常值当真实物体阴影。开口/玻璃仅分类，没有实际开洞/遮挡射线。
- evaluateVisibilityAndCapability({}) 无设备证据却返回 native_gpu_shadow。陶砖 tile 被光影分类拒绝。ghost/handle 与 horizon 单静态色样 contrast≥3 不是背景变化中的真实可见性。
- 接入应保留 LOOKDEV-1 共享预设唯一权威，299 的正交基/修订与另份独立报告协调；只修改已有消费者，以真实角色、门窗裁切、阴影/像素验证，不另造灯系统。

## 3. VW-431/434/671 材质瑕疵：参数数据有限 PASS，实际材质/结构 REVISE

- 真源角色 wood/tile/concrete/metal/glass，slice 是 wood/brick/cement/metal/glass；两个真实材质直接拒绝。
- corner/test 真几何从 (1,2)→(3,5) 移动后身份不变，但 aUv 第一个 u 从 .5357039 到 -.4884084（世界米制 UV，不是局部绑定）。候选 only MeshStandardMaterial，map/normalMap/bumpMap/roughnessMap 全 null，无针对 aUv 或板材局部方向的采样，真几何无标准 uv attr。grainDirectionLocal、poreDensity、brushAngleDeg、brickGrit 只在描述对象。所谓 true bevel 仅 eligibility 标签，旧实际12三角没变化。没有证明木纹随转动、砖不漂、微孔和瑕疵可见。
- localAxis=[1.7e308,1.7e308,1.7e308] 溢出，返回 [0,0,0]；seed("a","b|c","wood",0)==seed("a|b","c","wood",0)=145205896，复现分隔符冲突。
- 颜色/粗糙度/金属度范围与 glass refractsPhysically:false 有用；需接现有分组/材质消费者证明，权威父构件ID/几何/开口不能随意修改。材质、局部UV锚定、真实旋转移动出图加 A/B/A；真实 bevel 需几何预算、连接边和开洞守恒，否则标明显示衍生层。不要另造平行材质系统。

## 4. VW-637/638 建造手感：状态机概念有限 PASS，真实宿主和事务 REVISE

- 进入和退出阈值、可读错误标签可作UX参考。旧 suggestPlacement 有 real source ID/version/generation/revision、锚点射线、角度/距离约束。新 slice 仅信 candidate id+distance；传不存在的 corner/nonexistent id 会选中，旧真实 suggestPlacement 拒绝。
- validatePlacementOutcome({}) 返回 LEGAL、historyDelta=1、soundEvents=1、animEvents=1；实际空输入未验证宿主。partCount=256,addParts=-1,subpartCount=1024,addSubparts=-1,widthM=heightM=thicknessM=0,minSizeM=-1 仍返回 LEGAL。
- GestureArbitrator pointerup historyDelta=1，但真实 board.history 没发生写入。touch clamp 不会创建44px触控目标，也没有真实DOM/pointer capture。可把迟滞用作真实候选的排序层，不能替换权威源/射线/提交入口。

## 证据与复跑

node --experimental-loader ./creative-lookdev-joint-1/checkout/tools/vw138_three_loader.mjs helium-material-independent-sol/probe.mjs → probe.log，真实Three r180、原 buildManualPartFromSpec/board.create/bakeCreativeParts/suggestPlacement/previewPreset 与新切片实际接口对比。
python -u helium-material-independent-sol/audio-browser.py → audio-browser.log，实际Chromium AudioContext/OfflineAudioContext，不是对照模型或虚报截图。

## 真软件 WebGL 补证（独立测试场，不是候选游戏画面）

python -u helium-material-independent-sol/lighting-material-browser.py → lighting-material-browser.log。使用原已验 HTML 内实际 Three r180 模块、新切片，仅 harness 将裸 three import 指向已加载的同一模块，不改算法/原件。新建独立256×256实际WebGL2场景，原切片 rig 和真实放置的方块/平面开启 renderer.shadowMap，实际光源未创建影图且像素 SHA7ffb3e87...；正对照仅打开 castShadow 并配置实际 shadow camera/mapSize，创建影图且像素 SHA7fb8c3ff...，两者 GL error=0。证明切片不具备声称的直接阴影光源接线，不能当效果已完成。

材质用原编辑器真实左柱 corner/左柱 的 bakeCreativeParts 实网格。两个新 descriptor 只改 grainDirectionLocal [1,0,0]→[0,1,0]，实际 MeshStandardMaterial 渲染像素 hash 都为 a9a7bf0e3dba9a1862c11c9c425fedebeb08c94626260d2ca0fee453643d921d（GL0）。局部方向只是数据；没有真正木纹旋转或纹理实现。仅为验证差异不存在，不是假装完整街区 A/B。
