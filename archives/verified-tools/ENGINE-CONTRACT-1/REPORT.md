# ENGINE-CONTRACT-1 根独立复验与结构审查（北京时间02:23）

**PARTIAL：单栋静态共同属性范围及校色已可调用。** 基线 c24d267347167d932f0bc8b84139ff7ddfd53852/tree031f1e56c44b5c59385326641c1f3e8a7841e388，DISPLAY前置5bb9fa940834264d341befb75a952fcafba3a29e，候选943f3d09e1e45a46eebb113e2cfe85c4b5927335。根全22项交付清单核对；独立干净副本累计、增量正逆均实际得到指定树，最终干净。

## 三处结构审查
1. 来源/版本：605 → HOST → PREVIEW/612/573 的真实同进程来源和代次已受限覆盖。不能把配方、字符串、裸字典或哈希当权威。
2. 资源/读者：DISPLAY → 565 → 582 的真实共享与所有权已受限覆盖；606异常关闭监听器仍待修，不把所有生命周期宣称通过。
3. 显示属性范围：现实际 generateBuilding → bakeSector 按 tier-local ranges 写索引，而原563/564/567各自误读全局。使用已有 PREVIEW/buffers.activeBuffers，消除重复解释；564/567共用成员写色及恢复，按实际 urbanAlbedoFor 校色，颜色输入与573线性RGB明确区别。

根独立重放三seed11/17/23，各8正12反及联合6正8反，原三票8正12反分别过，PREVIEW30正30反、DISPLAY37项过；开发方实际前置605、HOST、原归档脚本均过。根真实 frameT0 错改24→0、目标0→24，567真实撤回从不一致到逐字节一致。额外根每seed在真独立生成楼、真实角色输入下与另一份重新烘焙颜色比对逐字节一致；切macro后旧span不可用，隐藏成员拒写，detail选择可恢复，共享同一存储的第二写入者拒绝，恢复后可交接567并按原值逐字节撤回，重复色0计划字节。原始几何不变。

**保留限制**：额外根打开写色会话后故意外部更改真实 position 数组一项，写色仍接受并报 BAKE_MATCH。它仅表示创建时实际内容匹配，不保证后续外部几何写入；限独占可信静态副本，不作生产或跨代验证。564无楼体旧接口UNVERIFIED，支持的输入hex与573线性RGB不得混用。606异常关闭留后续。GPU/真实上传/像素/生产未验，288B仅计划范围。旧R3/VW425固定源仍WAIT，不改pin。

复跑见 GUIDE；原三票 `node --no-warnings --loader ./tools/vw138_three_loader.mjs web/tw-buildings/research/vw-563/member_spans.test.mjs` 及564/567对应 test；新增 `... research/preview/test_member_colors.mjs`。以仓根运行 `bash "$D/regression.sh"` 可复跑适用前置；probe.mjs按 GUIDE 复制到独立repo根。该包累计包含DISPLAY/PREVIEW/HOST/605，不重复叠加。产品main未改。
