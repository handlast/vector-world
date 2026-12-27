# STYLE-SOURCE-1 独立恢复与验收

云任务在客户端整理期间终态 interrupted，未正式提交报告。根从已保存实际源码/测试取得完整候选（不是假称云任务完成），复制并独立重新应用、复跑、回退，限定成果可归档。

基线艺术树 9c7ac29492ce8518ccd5242b0c2521561c07c578（commit60b086bf），候选18df90a273de93c3f9812e845d6bdb617b9b12fc。forward33366B SHA073e22d431de17c14262a75ccb232dcad0edd77f36572ce8c30f8ba10d735c8c；reverse33394B SHAab44d24d6173c781c7f6ada4a78d01fa2ebcedb1fef068e620a709a4fe12f6c7。干净艺术基线实际正反恢复精确，仅7个 research/vw_art_v2 源和测试/示例文件增加，不改原生产/基础生成器，不叠646/647。

Node24.24、vendored Three r180：根17/17（两项原入口修订测试+15个联合：11/23/31四种真实楼型12组；真实源身份/非法字段、显式角色发光编辑、自报mask WAIT 3组）；再15/15城市/艺术回归 + 2/2测量回归，共34/34。额外根独立真实种子7/17/47 × stock/terrace、同nw_01 ID每组两合法独立素材分叉，6/6共12分叉恢复成功：全部非显示几何六缓冲中的position/normal/aUv/index bit-exact；新色各自正确恢复，互不影响，跨分叉expectedSource拒，原始A保持不变。每次实际创建自真实生成器，非重签假信息。

R3原根反例：旧Map依据缺失lot/seed/version，三seed六楼正常恢复仅4/6；合法改色6/6被抹掉；完整伪像素6/6被标PROVIDED。新候选无需全局Map，绑定真实源、明确新revision/独立快照，伪对象及跨身份拒；没有画面捕获接口时一律拒requirePixelQuantification，不把公式当真实像素。固有边界：仅源自种子真实生成器的静态显示快照和显式源编辑，不能替代通用手建事务；调色与发光是实际烘焙属性变化而非完整运行时灯光场；真实屏幕/真实玩家/原生GPU/实战/整体风格未验，仍WAIT_INPUT。645/648限定PARTIAL，不重复返修这一静态范围。646/647保持另行REVISE。产品main不改。
