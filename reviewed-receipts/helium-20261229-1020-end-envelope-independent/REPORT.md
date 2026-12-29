# 2026-12-29 10:50｜真实构法端部与接边回执独验（07:20组）
本轮沿原07:20研究#435–437与10:28七批回执，不新造任务、不重复计算研究来源；材质优先，兼容10:05用户轨迹建造纠正。精确候选13c53c12c42becc8a759a51393c0c955a0031da3，产品main c24d267347167d932f0bc8b84139ff7ddfd53852。隔离原件 archive/verified-tools 0ff8a0c3ff3fc0c1da6a5c6c6d719d10eac6f2e7，reviewed-receipts/helium-20261229-1020/第6组（本地5），原80/80已复跑、4/4逆向、候选joint tree d9bdce156bc5387b4cb75b3b3ad7b6739d094c41；本轮不重复算上述测试。
参考官方[Three.js Raycaster](https://threejs.org/docs/pages/Raycaster)、[Picking](https://threejs.org/manual/pages/picking.html)、[Box3](https://threejs.org/docs/pages/Box3.html)，包围范围只作为粗筛，真正局部接边须核实际子三角。参考链接不新增论文计数；不声称Tiny Glade内部算法。 

## 独立实证
真实 ManualPartTransactionPort → bakeCreativeParts → THREE.Raycaster（Node24.24 / 实际Three vendor），六独立真实件，均真实几何，取逻辑宽度方向范围与末端实际顶点派生；从边缘外3mm向内射线，最大6mm。六个实体正对照均1命中。砖墙2×1.6m(35子件)及水泥2.1×1.6m(4子件)整体右端均满覆盖，候选 contactGapGuard 宣称physical_contact_verified；砖y=.23m、水泥y=.81m缝隙各0命中；对应实体y=.11、.4m各1。仅一维包络无法判定局部接触，两个反例明确。不是生产碰撞验收。
默认 leave_gap 不等于现有配方：真实砖首行5子件/实际外包络无尾隙，候选4件/0.125m；水泥首行2件/实际无尾隙，候选1件/1m；0.1m木条真实裁切1件却候选拒绝。另三组常规木条1.79/1.75及肋1.32m计数与尾隙一致（6/6/5，.15/.11/.17m），可保留为有限一维准备，不可默认替换实际构法。候选ID test/part:0 不是真实 test/part/derived/panel/r0c0/whole，需明确映射及稳定真实身份。极小1e-8m、minTrimWidth .01候选返回ok零宽区间；有限logicalStart=logicalSpan=1e308相加溢出却ok（非有限输出JSON null）。真实当前引擎范围门禁不放宽。原gate五例回放手填区间且A1/A2用同一数据，不能作为真几何/独立重建验收。

## 结论
b1 范围测量有限准备但须修有限域；b2/b3/b4 REVISE（b2至少保留现有裁切默认，b3只可标潜在接触而非确认，b4真消费者独立A/B/A）。整组不得推广工具。保持玩家自由选择完整模数、裁端、留空、端件/调整步距；任何新策略必须显式选定且可回撤，绝不把有意缝隙填掉或偷偷改用户的墙。不作新产品主线改动。
 
## 原P012精准增量（依据当前状态/认领，不重领、不改级别）
- 671/640：绑定实际族、裁切、二维行列/错缝和真实子ID；常规6/6/5正例与0.1m、砖、水泥反例；显式新策略不覆盖默认，非法超预算/零宽/非有限拒。
- 635/613：新建轨迹与拖动预览真实逻辑尺寸和实际子几何一致，长短变化实时反映；先真实来源与局部轴，再画虚影，确认一次/取消零写。独立控制全部真实构件而非硬编码材料搭配。
- 656/657：辅助线可显示逻辑对齐但真实连接建议须局部面/范围及实际子件证据，砖缝3mm射线0不得判连接；开洞或修改墙后重算且不被过期资料覆盖。射线为独立取证之一，不以单射线代替整个实体几何；曲线/实战/原生设备仍WAIT。
- 联合沿原P0公共实际验收：每独立真代码包≥8正/12代表反，联合≥6/8；现有真实6件和有意缝、0.1m、无穷/零出件等旧反例全部重跑；独立A1/B/A2、真实执行真实烘焙与必要真实UI、精准正逆tree/hash/bytes。当前本报告不宣称已修好或具备UI/真机。
复跑：`VW_CHECKOUT=/path/to/current/checkout node --import /path/to/three-hook.mjs end-contact-real-probe.mjs /path/to/current/checkout /path/to/extracted/receipt/research`。原件归档同目录提供probe及JSON；hook只将bare three解析至当前checkout/web/vendor/three/build/three.module.min.js。无新编号，674任务，455来源保持。