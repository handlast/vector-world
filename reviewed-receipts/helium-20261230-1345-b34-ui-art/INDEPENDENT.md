# Batch 34 六份回件独立复验（2026-12-30 北京时间13:48）
认证邮件 05:34:58.289Z，7文件82353B；6补丁与报告7/7 SHA256正确。隔离原main tree 031f1e56c44b5c59385326641c1f3e8a7841e388 → 95db4b5e7836125ad1704d468743c5dc236e89dd → 原树 → 候选，Node24 120/120。无新分支，不触产品main。候选全位于独立 tools/creative_corner_b34，不修改实际 app/index/CITY_FS。实际试玩基线 6419907613e2f81000c983add5cc6e52c00d6728 按BRANCH_POLICY重建后，独立probe两次逐字节一致；probe源和输出随附。旧版的累计回归558不计入本批120。
- UI-01–04 REVISE：真木栏 meta widthM/depthM/height/yawRad；5个句柄中 length/width/thickness三项直接拒 MISSING_INITIAL_VALUE，height/yaw虽move预览但实际唯一board无commit，拒 MISSING_LEDGER、rev仍1。100行动小屏barTop=-20仍ok，inactive delete同时列folded及visible；应接真实 app DOM/投影和实际事务（非虚假 ledger）；保旧预览/鼠键并行、尺寸/旋转/移动/删除和撤销/存档。
- H7/H8 REVISE：同seed同NdotL、roughness .62 vs .95/specular0 vs .14 输出完全相同；night拒，有限极端输入 safeSmoothstep(-1e308,1e308,1e308)返回ok但NaN（JSON null）；无任一真实截图，四个假camera描述仍ok。颜色常量/CPU contract非画风；研发真实shader与输入直接作用、实际WebGL2四格、同机位近中远/晴暮夜、真实手绘默认，不加开关。
- H1/H3 LIMITED_PREP，不能合：真木栏14子168tri，实际子.14×2.4×.2m yaw .43，有限局部盒28tri volume .067159682 ≤.0672，修正以前放大体积原则；仅4条沿X的倒角面，未覆盖真正木杆竖边；零量12tri仍重建，正/零均无真实aUv/aCol，位置/端面身份不能直接代替实际bake，倾斜未支持。只保正确局部坐标原理，没有用户美术改善证据。
- H10 REVISE：直接传实际14子对象及门范围，结果ok但0裁、triCount NaN（JSON null），假墙x/y相交而z=50–51仍裁4子，签名未读z。必须真实子件poly/z/origin/yaw及真实裁片/宿主，保非影响原空隙及玻璃组。
- H11 REVISE：实际 widthM/depthM、origin [x,z] 与helper length/width/thickness/depth/origin[2]不配，NON_FINITE_WALL_GEOMETRY；真实唯一board拒INVALID_SINGLE_LEDGER。需以现有actual part关系和账本建立实际轮廓、真实屋顶及支持；不重复造第二账本，不能称4角实际图证。
- H12 LIMITED_PREP：5/5 canonical角色+meta保留，yaw .43正向(0.908966,-0.416871)正确。但5个真实构法全部被报告为default（slats/runningBond/precast/openFrame/glazedFrame），丢poly/z/color，usage默认为panel；不可回写或实际渲染。仅角色独立和坐标公式参考。
全部不具备本次用户要求的真实UI/画风合装条件，实际玩家入口仍WAIT；不盲开高模。用户要求不新建分支，沿原任务号更新、原owner真实消费者与消融，再Sol，最终同一最新版HTML。
