# 向量世界 / Vector World

- 改玩法、操控或画面前，读 [游戏设计准则](docs/GAME_DESIGN_STANDARDS.md)。死斗是玩法；Apex 是反馈标尺，Titanfall 2 是跑图手感标尺，THE FINALS 是拆楼画面标尺。
- 改运行时行为前，按 [vector-world-proof](.agents/skills/vector-world-proof/SKILL.md) 验证。复用已有系统；容易复发的错误用回归测试、类型/校验或 CI 门禁拦住，不靠堆提示词。
- 城市数据导入使用 [vector-world-city-import](.agents/skills/vector-world-city-import/SKILL.md)。不把推定几何标成实测。

- 接手新开发任务前先读 [研发工具索引](docs/RESEARCH_TOOL_INDEX.md)；优先复用已经存在且明确适用的工具。新增、替换、归档研发工具后更新索引、复跑命令、验证范围及未完成门槛。离线预验收、显示预览、实战运行必须分开记录。
