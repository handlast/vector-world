# 整合试玩：内容、入口和来源

- **战斗**：`main@92984e9` 已含式神资产、200m 御厨子、对应的灶·开、V5 材质、五条和宿傩的技能与动作。整合枝另含 `dot/gojo-blue-steering`、`dot/tab-target-lock`、`dot/furnace-wave-sync`、`dot/duel-ai-lab`。沿用确认命中反馈和苍／赫强化普攻。黑闪仅在有效体术接触中判定，不能热键主动施放。
- **城市及美术**：`dot/skill-vector-contract` 已包含 `dot/shibuya-facade-pilot` 的沿街漫游。另整合分区流送和碰撞索引、东京纹理和道具接缝、材料库扩展预留、世界斩视觉，以及 V5 纯体素绑骨与布料。2048 是目录容量设计，不是现成的 2048 种运行时材质。
- **引擎**：整合 VEC1 增量编码和一人称移动节奏优化；兼容已有材质编码。文件迁移见 [仓库路径导航](REPOSITORY_PATHS_AND_NAMING.md)。
- **入口**：运行根目录 Windows 启动器后，`/` 是正式战场；`/previews/shibuya-scramble/` 是涩谷样板，`/previews/character-voxel/` 与 `/previews/ten-shadows/` 是资产预览。
- **明确边界**：不把旧版 `codex/vectorfix5-wip` 或其祖先 `test-combined` 整枝覆盖到现版。当前已经有其中的主要玩法与素材的新版，不宣称每项旧试验已移植。全量官方地理源数据未打包；默认可玩场景无需另下源数据。技能交互契约文档不是已启用的新运行协议。
