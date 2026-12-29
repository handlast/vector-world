# H10/H12｜真实旧开洞适配器与当前五构法的兼容风险（2026-12-30 02:20 北京）
基线：当前有限可玩 `754fd43538a82a850921c900cc053cf67258cbfd`；产品 main `c24d267347167d932f0bc8b84139ff7ddfd53852` 不动。此为只读源和实际几何诊断，不是新功能、浏览器画面或用户实玩，不声称当前玩家已经触发此问题。
旧 `research/vw_657/manualWallOpeningAdapter.mjs` 的 prepareWall 将目标墙用 layeredWallOpening 裁切、其余 board 直接取 item.part，经 bakeSector 一次合并。当前实际创作 `tools/creative_corner/creative_material_consumer.mjs` 则由 bakeCreativeParts 将源展开为真实子件、保留源/子件映射和玻璃 material groups。不能把旧版 sector 接到当前整个工坊而不兼容这一层。
实际建立一个 ManualPartTransactionPort：普通墙4×3×.4m，另五块真实工坊构法2.3×1.7×.19m、yaw=.43、baseY=.18，互距8m。用当前 bakeCreativeParts A，再对同一 board 调用旧 bakeManualWallWithOpenings B。每块独立局部网格31×23=713条法向射线，共3565个采样（DoubleSide 单材质，仅测真实实体，不测透明光学）；门中心A两交点→B零、残墙B六；源/版本/historyHead不变。未改门窗以外几何是预期，然而五邻件降为各12三角：木96→12、砖528→12、水泥108→12、金属384→12、玻璃480→12；A空隙992全部被B填实（木345，砖104，水泥23，金属500，玻璃20），A其它命中全部仍命中。全场1608→168tri（含新门墙108tri）；玻璃13个材质组→0，原color属性别名不再存在。这里只证明旧适配器整个sector不能直接当现有五构法联合输出，非声称旧离线层墙接口本身失效，也非原生GPU视觉证据。
## 可复跑
将 probe.mjs 放当前工作区与 vw-craft-root-2305 同级的 vw-h10-20261230-0220 目录；从精确 lane 根执行 `node --import ../../vw-root-wasd-2105-baseline/three-hook.mjs ../../vw-h10-20261230-0220/probe.mjs`。该hook仅将 three 指向 lane 内已有 vendor 模块；其它环境使用等价现有 three resolver。附 probe.json 原始输出。
## 原任务增量门禁（H10 VW-617/657/658/621/671、H12 VW-637/638、原 H14 统一历史）
- 复用旧真矩形开洞几何/局部坐标合同，不直接采用旧整板 sector。当前源构法展开后按局部矩形裁切真实子件；未被切的远处与邻件不得重新解释为整板。开洞即预览，确认后才真实事务；取消/无效/移走路径不改变源。
- 独立A1/B/A2：上述五家族保住各自原子件/三角与992条空射线、2563条原非空射线；非目标子件按ID的 position/normal/aCol/aUv/aSem/index 独立摘要保持（不要要求全局索引偏移恒定）；玻璃按原子件保留正确组，覆盖索引无重叠遗漏。目标洞内/残墙实际射线及稳定子件身份、开口局部材质锚，要与当前消费者联合验证。
- 反例：不同楼层/横斜墙/多窗/路径不相交或仅擦边/失效宿主或过限/相邻有意缝；不能将矩形开洞等同任意曲墙或拱券。事件及撤销/保存暂仍WAIT。沿原任务不重领，不建第二账本、不新ID。
## 一手参考（不增加未经全库去重的统计）
- [Blender 5.0 Realize Instances](https://docs.blender.org/manual/en/5.0/modeling/geometry_nodes/instances/realize_instances.html)：实例变为实际可编辑几何时应传播属性；只借这一原则，不迁入 Blender。
- [Three.js BufferGeometry](https://threejs.org/docs/pages/BufferGeometry.html) 与 [Raycaster](https://threejs.org/docs/pages/Raycaster)：复用已有参考，材质组索引完整与真实拾取/双面射线；不能将包围盒当实体。 
无新Helium回件，当前7/15核心有33份前置（含修订），8仍待，全部15项尚未最终勾选。未启动重复Astra。
