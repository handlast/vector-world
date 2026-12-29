# 17:58｜1744 真实消费者包独验（17:57:48收到）
6 patch + 1 report 67847B；6 SHA与全7字节独立核对，精确真实基线5dd4c1943d799a302a314c49ae98295d1d745831→候选604d1054fa2711cc04cab4eb7b7995c13bf66b53，逆6/6还原基线。Node24用本地vendored three实际loader独立复跑116/116（原报告Node18）；原loader在Node24第一次不能导入three，改用现有兼容loader后全过，非功能失败。新增14文件，确实修改真实render.mjs和shaders.mjs，不再落在旧main；app.mjs/index.html未接。
- G02 LIMITED_PREP：真实deriveCreativeParts五8m×3.2m 1225>1024已拒，取代880假估计，四采样实际175/2100一致。但G05控制器固定 existingChildren:0，真实账本有980子件，再允许245新件并写入，实际bakeCreativeParts随后 CREATIVE_BOARD_CHILD_BUDGET 拒。必须读取同一权威板实际存量，不得先写后拒。
- G04 LIMITED_PREP：实际四角0/±.37/π/2横向偏差≤.060001m，正确yaw负号。但buildWallSpecFromSegment origin使用p0，真实矩形以中心为origin；2m墙沿线范围[-1,1]而非[0,2]；8m 2/9/81/161采样均x[-4,4]而非[0,8]，实际位置错半墙长。改中心(p0+p1)/2，独立测沿线端点和侧向，不能只看无限直线横向。DP无限直线简化还把0→8→1回走静默变成0→1，需保持已经定义的路径语义。
- G05 REVISE：默认idPrefix drag_wall 未带scope，真实ManualPartTransactionPort('creative_corner')首次即 CROSS_SCOPE_ID；使用正确前缀只为验证后续，L型两段仍两笔事务(rev/history2)，单步undo剩1件。实际board已有980子件再提交245后渲染拒，已经破坏权威事务；真正修复用Astra检查点的批事务方向（先审安全/真实预检），真实scope/id/version、全量预检和原子提交，再接真实pointer事件/可见ghost。此前测试20全用mock board，不能算真实玩家入口。
- M03 LIMITED_PREP：真实part.meta.grainAxis=y现直接读出y；仍未在实际bake/app接真实轴，需局部面UV/移动保存及图证。
- M01/M08 LIMITED_PREP：真实render flags与shader已接uFc.w、标准WebGL2检查拒假GL；但实际shader quantize使用扰动法线N·L而非宏观Ng，并把shadow乘进硬阶，细纹抖动风险未解；app/index无真实开关。需真实编译、同机位A/B/A及用户可操作，Astra检查点已加select和实际setter，沿共享契约择优合并，禁止双模式状态/双工具。
- J01 REVISE：报告的2×2都是固定文字分类，主要测独立helper单次，不是真实B−Xi开/关/回退或成对四格。保留真实数值诊断，待实际入口接通后真实消融，不提升验收。
结论：G02/G04/M03/M01M08有价值，G05/J01仍不可直接封装。Astra续跑请以其未完成检查点2ee4848186eac5d6f4d38fa90efba022f2058072为继续源，1744包以基线独立隔离（尤其render.mjs重叠不能整批盲apply），择优借用已验真deriveBudget、yaw负号、真实meta轴及shader前置，纠正上述反例，整合实际UI和真正消融。无生产main改动。
