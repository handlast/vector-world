# VW-1836 独立验收（20:02回件）
- 收件：2026-12-29T11:50:30.209Z，7 patch + 1 report，107968 bytes，共8/8原件大小及7/7 SHA256吻合。认证发送渠道与历批一致。原件仅作候选。
- 真实基线 be877b9b22679d4e270b4ed8cc42518af0345d64，从产品main c24d267 经既有累计重建包+1824 Astra正向补丁得到。独立索引实际顺序apply每步树：8747b456cd415e941dd034fced29b973573afbdc → 15a04c6b9a8f586863a95d9e354fd76132d0b390 → 48e0ec019fb6b986720613a3e9a9372a9cd07907 → 90b23b159d4b5ff1075160d1b392e8db4b71551f → 7adf886f03dab5c53c8b2b80371b64024971897f → 2172c874291aa859b6ed89a4d976734560aa1735 → da34bdeb4d674ec84f37944408cbb4d72bb2c499，逆向顺序精确原树，再正精确候选树。
- Node24.24.0真实兼容Three loader：提交自报159项复跑159/159；原ASTRA 155项+137新增全量292/292。旧工具照常，不推产品main。
- HTML实际独立打包复用1824 pack.mjs（在archive既有审查目录），47模块 1656316B，SHA256 0c76d77554fc97b1cb72f107e31a4581ecbaf2e554dd2b285b689c3e4d805e5d。真实Chromium软件WebGL2，不等于原生GPU。
## 实际通过项
- A1：实际初始 cel_crisp，全7个renderer程序LINK_STATUS=true，glError=0；代码真实玩家UI无cel-mode选择框；默认真实渲染见default.png。本轮不称日系治愈画风最终美术通过。
- E2-E5：桌面真实点击删除按钮7次，记录7→6→5→4→3→2→1→0，rev7→14；空场Delete为0写；真实undo恢复上一单体及六缓冲，再Backspace清除；空场真实放置玻璃1件（rev17）；0 GL错误，空场控件禁用且撤销可用。见desktop-lifecycle.json/empty.png。
- E1+E2：430×900真实Chromium CDP触摸，连绘墙预览7件rev7零写，提交8件rev8；新单体移动按钮63×42可拾取，实际拖移rev9 origin[1.250139,2.267631]→[1.225677,1.816300]；新拆除按钮63×42触摸后7件rev10、六缓冲等于初始；实际undo 8件rev11、六缓冲等于已移动前拆除状态；0 GL/页面错/外联，未测试物理手机。
## 独立反例/局限
- B1-B3 REVISE：真实ManualPart+creative bake 4个木实体均明确局部grainAxis，candidate shader却用 abs(Ng.y)>.72（世界Y）做切端识别。x轴水平/yaw0、x轴yaw.47、y轴倾60°三种6面中各4面判错，y轴竖直正控6面全对。真实目录只有 natural_grain idx0 / planed_varnish idx1，实际bake idx1，新增shader fi1=planed(.42-.70 roughness)与旧刨光清漆名称不一致，fi>=2 清漆路径不可经现有消费者触达，varnished真实接口拒绝。测试只检查shader字符串/区间，未验真实转动与材质目录。修复需使用局部轴/真实面语义、完整真实饰面选项和兼容旧存档，别引第二材质权威。
- D3 REVISE：精确旧/新 CREATIVE_GLASS_FS 主体与finishCol函数逐字节相同（见glass-source-audit.json）；真实手建玻璃仍无uFc.w或paintedSurface调用，证明19:20已验玻璃路径未真正修。候选默认画面不能替代透明片同机位真消融。D1/D2有限材质候选，C组有限shader候选，等待逐材同底色近中远/昼暮夜实拍与消融，不先晋升。
- F组单测与实际删除链部分通过；逐材料真2×2屏幕消融仍WAIT，现有测试多为源码/CPU诊断。复杂交叉玻璃、物理Mobile、原生GPU、真实玩家全量交互未测试；未开发第二工具、未推main。 
- 结论：LIMITED_PLAYABLE_CANDIDATE（交所有者体验新编辑）；A1、E1/E2/E5已证实有限真实入口通过，B与D3明确返工，其余待实图/完整验收。未改正式发布状态，等待Helium修完再Sol独验/Astra收束。

## 20:10 新候选透明片真实WebGL2复验（非CPU）
空板恢复为1真实手建玻璃后，同相机800×500，实际晴/暮/夜光照选择，开发诊断 realistic→cel_crisp，逐次真实显示/隐藏玻璃组、取像素贡献并复原可见性。三档掩模皆6003px；整个画布分别281296/281287/254526px改变，掩模均0变化，透明叠加平均差0。全程0 GL/页面异常/外联、实际各程序链接为真。此前19:20旧候选结论已在新候选再次实证；1真实透明片特定场景，不泛化所有背景。12张原PNG及probe.json、mask.py/json均附；这不是逐材完整消融。D3必须真实透明shader与默认画风接入，保透明、反光与拾取，不可仅修改opaque金属shader。
