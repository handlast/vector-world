# H13-R4 独立复验（2026-12-30 18:27 北京）
原件6个43886B，5 patch 38835B，所有声明SHA及邮件各字节长度精确；原报告5051B。仅普通虚构建造轨迹。R3工作区真实依赖子集已复用，不混入正在进行的第一人称Sol候选；R3子集31cd912fef2813271fbcffb467d724949043b275→R4 f007b788b8006b80118ce4bb17024602f135b018→R3→R4精确。完整外部申报树 a25b6e0d2ab8dc4d8fd36136e01118fb81210b81→9e774c0e2784a4d75ac5b34e898571c1bb2192b7 尚未独立复建，WAIT。Node24真实88/88，0 skip，原R2的过宽闭合阈值正控被修改为正确拒绝；完整原播放器558回归未运行。

真实依赖消费者 probe.mjs 与 R3 相同：2次 JSON SHA12986e2750e35c81a781e3b9b39fa5043b5b677e385775fc96cb199310aa262a。新增 r4-independent.mjs 两次字节完全相同 SHA af28971ee147b2b285e63d5e5b2a33fa4b4e00f8ab3b4c92c3a92aff82d6ff9d。真实 planGesture→ManualPartTransactionPort 的有限证据：
- LIMITED_PREP: 稀/密5→3真实1件、端点零误差；1m圆81点26件312tri, 无误撤；双2m圈101点现在polyline并由真实consumer SELF_INTERSECTION 0写（R3错误51件rev1）；.2m/.3m平行折回及有角弯折目前3真实0.04m木墙36tri、端点零误差。4m开弧 .558/.9间隙594子2m高/660子2.4m高、.1显式开隙621/690，原实际直墙计数保持10/30/70/115/175。NaN、10001m过限、覆盖.9m闭合阈值现在均拒，原测试变更符合边界修复。保有效算法。
- REVISE: 真实合法0.04m木墙原路径 [0,0]→[5,0]→[4,z]→[3,z]→[2,z] 在z=.05/.08/.10/.12m四例，R4仍误撤3次、真实写1件12tri代替原实际可写3件36tri，端点偏z。z=.13/.2/.3m及先直转侧向一步的7个对照保留，不能把固定0.12m阈值当意图判定；可见明确回撤/保留自由轨迹选择，薄构件合法窄距必须保。
- REVISE: 圈数 guard已经有效阻止单圈偷换；410/430/450/540/720度标rejected且真实planner均0写（400度真实拒；360度实际51件）。但预算忽略rejected: 410–720全部budgetStatus OK并给出33–60点；sampleFittedGeometry同样返回可用点。预算/预览/提交必须共同拒绝或明确确认可编辑路径，不允许仅靠后端SELF_INTERSECTION。缺实际app接线。
- REVISE: fitOptions.maxSamples=4但连续7个真实采样（5重复）rawTrace=7/active2，无拒。真实保留原始时序应有限存储，先检查硬上限和配置、忽略完全重复或记独立时间样本但不无限复制。forceFreeform='false' 误当true；allowAutoClose='false' 仍自动闭圈。配置明确定型boolean不可用字符串真值；不有效的选项零写。保已通过hard bounds。
- WAIT: 真实现有存量/预览256总预算、每帧时延、UI/PC真实鼠标、第一人称、硬件GPU。非主线真实集成，不把helper标成已可玩。未改产品main。

复跑：隔离R3受影响子集依赖按R3 INDEPENDENT.md构建，按序apply R4五原件并逆再正；node --import ./three-hook.mjs --test lane/tools/creative_corner_stroke_fit/*.test.mjs；node --import ./three-hook.mjs probe.mjs；node --import ./three-hook.mjs r4-independent.mjs。
