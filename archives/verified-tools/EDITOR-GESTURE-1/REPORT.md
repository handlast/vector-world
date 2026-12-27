# EDITOR-GESTURE-1 / VW-613 · 独立验收

状态：PARTIAL，静态真实鼠标程序化交互 DISPLAY_ONLY + OFFLINE_PREP 通过；真人、触屏、原生GPU、大场景与生产未验。产品 main 固定 c24d267347167d932f0bc8b84139ff7ddfd53852，tree 031f1e56c44b5c59385326641c1f3e8a7841e388 不变。累计补丁含已有 closure、659 和 EDIT-INPUT + 593–599，勿重复叠加。只虚构游戏静态建造编辑。

子任务候选 8c8e70824a3e34b04859ffae030cbfe9116726cc；根在独立干净 clone 复核15/15交付校验、正向树、76/76（41原+24联合+11闭环）以及真实逆向恢复。为公开留档仅将工具 GUIDE 内本机目录换为通用占位，代码完全不变，公开正向树 9731d18792a7de5854c3ac6cb8c0bbd26fa9fe6d；正/反再次实际应用恢复精确产品树及干净状态。脚本使用Node24.24、repo vendored Three r180、已存在Python Playwright和Chromium，未安装依赖。

根独立静态入口实跑浏览器：软件 ANGLE Vulkan SwiftShader，1000×720；宽2.3→3.0070115m，只一次提交，撤销后六缓冲与实际画布恢复；A/A2 PNG SHA256 5f34a38bfed400759021dabcd1a570c567546c30573616c097c38fe73e86f3f9，B 6fb6746bc414f8f2e1f1953b66f415d2c399baf350b334c8ba22267ca69d0b93。高度/厚度/水平平移真实程序化鼠标通过；实际 DOM capture、OrbitControls 仲裁（编辑期间相机不动，空白拖动实际一次 start/end）、取消、失捕、重入、旧版本、错几何、相机/视口变更均过。截图不公存，真实产生的hash可复跑；不将软件WebGL当原生GPU。

额外根独立浏览器 DPR2：CSS宽920，buffer1840。拖动25 CSS px，实际宽2.3→2.767470106881528m，revision2→3、栈2→3，邻件不变；撤销到revision4；合法拖动中隐藏实际mesh后拒绝，revision维持4、栈2、宽2.3，controls恢复；随后合法编辑与外部邻件移动后（rev6）入口不能撤销他人的栈顶。额外3项通过，可在已应用补丁的仓库根用 `CHROME=/absolute/path/to/chromium python -B /absolute/path/to/browser_dpr2_check.py` 复跑（必要时设置 LD_LIBRARY_PATH）。

这不是完整Tiny Glade 建房系统：当前一个独占画布一个真实烘焙网格，仅矩形挤出手建件、没有整栋建筑的自动生成或实际玩家生产入口。自由颜色/厚度原端口仍独立；自由搭建不受自动种子美术约束。没有开新架构/历史栈。后续明确真实触控及复杂场景、宿主开口坐标/持久链接需另外验收。不要为满足图形效果伪造权威几何。
