# GENERATOR-HEIGHT-TAGS-1 独立复验（01:04 北京）
 
**PARTIAL / 可用的离线静态生成接口。** VW-605 合并 VW-588/590 原实际补丁，不重复叠加。未加入生产或修改其入口。基线 `c24d267347167d932f0bc8b84139ff7ddfd53852` / tree `031f1e56c44b5c59385326641c1f3e8a7841e388`，正向候选 `8064656a152d41581a032f381af24a2d52bcbd14`；独立根应用与逆向恢复精确、恢复状态干净。

- 本包正向 47539 B SHA256 cecfe88730e4dd6b0b1fdb5c07811342146cce2bb9d18281bc3558b6aa326bf2；逆向 47687 B b5f93a332a3adaa9a035ad15900cfe6d1b6873335a26846e8c7ddac8f5062b81。根核交付方全24文件校验清单。
- 根在干净基线独立复跑：原588/590脚本2/2，605新增52/52，城市相关回归16/16及漏掉真实一次生成标签的故障注入拒绝，例子真实输出387件，二层正面选20件。另三真实 seed 11/17/23 nw_01：首层为8m，实际成员387/578/795，二层正面选20/26/25，逐件 memberAt 对应；所有默认几何属性和 index 与基线精确，A2独立恢复相同，合法编辑 position 实际变化。
- 根额外18个实际拒绝（每seed错位地块、旧标签和新编辑楼、克隆标签、同几何另一对象、复制数组、错seed），全部拒绝。不是静态自报。
- 开发方报告90栋默认对象精确、真18次 A1/B/A2、六对原 R3 独立真实捕获七缓冲比较（52344三角、7118784字节每侧）。根独立确认3栋实际七类数据中六属性/index以及 memberAt；未把开发方全量原始记录当根重复实测。
- 开发方旧R3整套25/27，两个原固定旧源工具失败在 grammar 源校验；根再实际运行 VW-425 入口0项、准确拒绝 source drift: web/tw-buildings/city/grammar.mjs。保留旧门禁不改固定哈希。**旧五工具整套和VW-425新生成器默认参考 WAIT_INPUT**，新静态标签版本可用但不是整个旧工具链通过。
- API只接受同次同进程真实不可变生成记录；同内容重生成也是新对象版本。支持生成层高/层数、有限合法位置及标签投影；不宣称跨进程持久化凭证。示例可复跑，不涉及真实显示、物理、游戏权威、生产、原生GPU或触摸（WAIT）。

复跑按 GUIDE；原588/590命令：`node --no-warnings --loader ./tools/vw138_three_loader.mjs tools/vw_588_height_port/test_vw_588.mjs` 与 590 对应脚本；`node tools/vw_590_source_tags/test_vw_605.mjs`；`node --test web/tests/tw-city.test.mjs web/tests/tw-city-perf.test.mjs tools/vw138143_city_adapter.test.mjs`。固定源拒绝复验 `python3 -B -m unittest discover -s tests -p test_vw_static_reference.py -v`，预期退出并明确 WAIT。后续以本包为实际依赖修宿主与端口，不重复开发605。不盲并入与之存在源版本冲突的归档工具。
