# CREATIVE-STYLE-1 独立复核（2026-12-29 北京 01:40）
结论：REVISE（正常美术预览可有限试玩，不能升为正式已验工具）。不改产品 main，不并入待返工 ABC。
- 181 份原件校验全通；独立 Git 对象重放正→逆→正精确，基树 0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4，候选 f83c2e6cec32bd2d48730b8c4691e78e05582627；HTML 重包逐字节等于 1498068 B 原件（SHA256 915865bcfeb8442d775608bdb1e0c070446bcb55f841d0a47ee057f64567013f）。
- 根实际复跑 72 城市/15 材料/26 手建/54 高度及标签测试均通过，32城市子集未重复计入。原 ART 17/17、三种子与材料浏览器由候选报告给出，不冒充根复跑。
- 根实际 Chrome SwiftShader 1120x740，warm 真实拖动及缩放，stock/terrace/stock 同机位恢复像素精确、手建/版本/相机/光照不漂移，0 外联及页面错误。
- 原生 Sol 独立桌面同机位 A/B/A，stock 对应基线像素完全一致；实际新增 30 个子构件的玻璃板跨风格不变，历史、六缓冲及玻璃材质引用不变，撤销只撤销玻璃；320x568 模拟屏七个控件中心命中自身。
- 新负例：真正的木墙放置动画活动时，冻结测试时钟并给旧动画临时几何 dispose 注入一次异常，随后由键盘实际选择 terrace。真实结果 stock 城市/terrace 选择框不一致、画面几何仍非 canonical、RAF 已取消但动画 active=true、候选 15 个子对象仍脱场未释放、1 pageerror，事务 revision8 不变。重新手动 Home/End 恢复正常；并非声称无注入必定发生。证据 appearance-fault.log/.py。必须修风格提交前置动画收尾、资源回收和一致回退，与既有 VW-606 seed 路径联合；沿 565/582 共享资源回归、P0 424/425/464 实际源/独立回放，不重复领新号。
- 旧种子切换 dispose 异常、643 树位、历史 ghost/旧遮挡测试失败、纯原生触屏浮层选择均不升格。新光影、材质和 ABC 在途返工未装；物理、生产、真实手机、原生 GPU WAIT_INPUT。
- 视觉判断：影格移除了大片抢眼广告牌，支持细分真实立面、较多砖色与檐口，暖斜阳令街景色调分层，但手建物仍显规整色块、玻璃反射过整齐，阴影硬且互相投影不足，天空/地面与远景断边，距 Tiny Glade 的自然材质细节及交互完成度仍远。下一轮优先材质真实构法、接触阴影、交互可靠与屋顶/开洞联合，不再新建相似分析工具。
- 复现：先从已有 CREATIVE-LOOKDEV-1 基树 clean worktree apply forward.patch，按候选报告重新打包。将候选 HTML 放置于测试目录旁 terrace-joint-review/out/Vector-World-Corner.html，基线 HTML 放到同一目录的 baseline.html；环境变量 CHROME 指向可用 Chromium，python appearance-fault.py。故障脚本本身断言缺陷复现，修复后应反转断言验证行为恢复，不把原故障测试全绿写作修复。
