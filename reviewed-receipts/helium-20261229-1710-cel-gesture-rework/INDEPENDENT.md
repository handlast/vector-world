# 17:10 独立复查：1633 返修包
原邮件收到北京时间 17:00:18（UTC 09:00:18.743Z），8 patch + 1 report；独立核对 9/9 SHA256 与字节。实际基线树 031f1e56c44b5c59385326641c1f3e8a7841e388，全部应用树 a6d26361e2e749926ba23912ed0501b2c26e625b，逆序逆应用回基线精确一致。Node v24.24.0 自测复跑 160/160 PASS。所有新增文件仅 research/，无实际 app、render、shader 或 HTML 接线。真实候选消费者来自 tree 5dd4c1943d799a302a314c49ae98295d1d745831。独立 probe.mjs/probe.json 附后（真实 lane 和候选本地 checkout，需现存 three loader）。
- A1 LIMITED_PREP：真实 THREE.Vector4 接受模式值 w=1；但假 GLSL "this is not GLSL" 被 validateShaderSource 认成 ok，仍缺真实编译和实际 render preset 连续切换。
- A2 LIMITED_PREP：之前 overlap 反例 0.5829472 直接一致；仍不是实际 GLSL 执行/真实光照像素。
- B1 REVISE：真实木柱 role=wood，meta 没有 structuralKind/partType，仍 MISSING_WOOD_AXIS_METADATA:wood；需真实创建时的 grainAxis 或规范的形状/角色元数据，不使用长宽猜轴。
- B2/B3 REVISE：用 AABB 邻距当真表面判定不够；即便远离缝的面（x=0）仍 mortarAllowed=true，不能作为防假缝和真实子件开口依据。需真正来源构件 ID、面/射线、无假缝证据。
- B4 LIMITED_PREP：旧 15/35 变为 35/35 目录标签匹配，真实五材七形共 35 组均可 bake；helper 只输出 recipe 描述，未实际绘制或接线，不能声称漆面/材质完成。
- B5 LIMITED_PREP：真实合法零单轴导数通过，负号导数仍拒绝（如方向反转时）；无真实着色器及同机位像素。
- R1 REVISE：4e-7m 短线拒绝有效，但再次引入采样依赖。真实 8m 墙 2/9/81/161 输入点，函数生成 1/8/80/98 段，实际 175/240/800/980 子件（2100/2880/9600/11760 三角），估算却 176/176/176/175 全允许；预览256上限失效。childrenPerMeter=0 可伪造通过1000m。保持上一轮有效直线简化路径，基于真实编译预估/预算而非传入常数；实际笔划一致+同一提交，禁止回退。
- R2 REVISE：35/35 目录标签正确，但原样 0/35 能交给真实 buildManualPartFromSpec（UNKNOWN_FIELD:yaw，真实 yawRad、role、origin 为二维、id 必需，字段 comboKey 不在约定）。必须通过原样真实 consumer 35/35 及正逆交互/撤销。
结论：A1/A2/B4/B5有限前置，B1/B2B3/R1/R2返修；均未封装成可玩版本或实际改进画面。所有档案仅保存为审查回件，产品 main 不动。禁止重开重复任务，复用已有 38 项及 1633 返工。
