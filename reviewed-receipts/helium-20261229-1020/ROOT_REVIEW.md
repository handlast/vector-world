# 2026-12-29 10:20 七批原件独立接收审查，非 verified 可用工具
产品 c24d267347167d932f0bc8b84139ff7ddfd53852/tree031f1e56c44b5c59385326641c1f3e8a7841e388；现创作试版 tree13c53c12c42becc8a759a51393c0c955a0031da3。7批28独立纯文本patch+7报告；原件35/35精确字节且28/28 SHA SHA256与报告一致，七组缓存索引干净基线正向精确复现组树且逆向恢复基线。Node24.24.0逐脚本原561/561（81+6x80）通过。此处只是收件隔离归档；没有更改正式程序或声称所有补丁可用。所有56新文件都在独立research目录；没有真实app消费者。实际发布/硬件/真机未测。既有 CREATIVE-SOUND-1/TOUCH/MOVE 等保留。
|组|报告联合树|原脚本复跑|范围|
|---|---|---|---|
|1 02:20–03:20|845dd225cc922b12043a0e571a48255f84663b3b|81/81|承诺/音效/墙洞/屋顶，仅独立原型，尚待真实消费独验|
|2 03:50–04:20|fe8bc733ee3223493a135959638a71e86feacc53|80/80|保存恢复、影接收，仅原型；真实localStorage/影图待测|
|3 04:50–05:20|ebff7d5b05390e9712e05d54866e0c35443dfd5a|80/80|玻璃/局部烘焙/资源有下述真实反例，REVISE|
|4 05:50–06:20|dc50c2ab03e9dfef92c1553eda8ce9aa93bdba2c|80/80|真实材质规则和种子REVISE；触控仅模型，与已通过真实UI前置不重复|
|5 06:50|e0311667a839f70c52e07fc8ce419d0454d7c2ef|80/80|取消/相机独立原型，未验证实际UI|
|6 07:20|d9bdce156bc5387b4cb75b3b3ad7b6739d094c41|80/80|构法端部独立原型，未验证实际烘焙/射线|
|7 08:20|442a3817cffa220eafde98ce8aeec31faadc2da2|80/80|移除独立原型，未验证真实事务或实际UI|
## 独立重点材质复验
在原试版真实 ManualPartTransactionPort + deriveCreativeParts 35组（五种role×七个已支持工法）35/35真生成；新表面策略拒22/35，其中常规水泥precast、金属openFrame、玻璃glazedFrame均被拒。现行允许玩家独立选形和材料，不应将构法映射做硬约束。真实砖由 derivePanelFamily 同一 r0c0/whole 开洞成4片 /left /right /bottom /top，新增stablePieceSeed按冒号截断，4/4颜色种子与原整砖不等；不证明实际渲染颜色已变化，因为未接入。NaN世界点、Infinity原点、NaN yaw均被接受产出非有限UV，JSON显示null；需要真正稳定ID和局部帧、明确非有限输入拒绝。
玻璃合成允许NaN alpha返回OK非有限RGB，NaN深度也OK。局部烘焙纯测试模拟不是原网格：实际35片砖 position 2520、aUv1680、index1260，模型840/560且无其余属性，宣称55440 CPU bytes、实际两数组5600，无真实局部更新；重复ID仍OK且70子只1范围。资源管理以相同字符串ID误认为实际数组同一，两个不同Float32Array(12B)更新返回noop_reuse，可能漏上传，未有真实GPU证据。
复跑 evidence/*.mjs 依赖已有真实候选（绝不重写实际文件），node24 --import evidence/three-hook.mjs，VW_CHECKOUT=真实现行checkout；脚本中隔离测试路径需改为本批原件在实际基线工作区的研究目录。当前只证具体反例，不宣称其余原型通过联合；按既有任务刻画返工，Neon保留材质联合消费，不启动竞争Astra。
