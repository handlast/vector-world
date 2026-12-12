# 十种影法术 · 式神 3D 资产精修版

八种式神，九个展示体（玉犬黑白同型）。独立 Three.js 资产预览，不包含游戏接线、后端战斗或判定。魔虚罗、鄂吐维持既有版本，虎葬没有新增模型或独有技能。造型为游戏美术试作。

解压后在此目录运行 `python -m http.server 8768`（Windows 也可用 `py -m http.server 8768`），打开 http://127.0.0.1:8768/ 。预览不需要网络下载依赖。拖动单张卡片可旋转视角，可暂停自动转台和切换动作。

资产源文件：`quadrupeds.mjs`、`fliers.mjs`、`creatures.mjs`。工厂接收 Three.js 命名空间和式神 ID，返回 `{root, mesh, bones, update, dispose}`。统一 Y 向上、+Z 朝前；预览额外按包围盒取景，不改变模型本身比例。更新使用绝对秒数。用完调用 `dispose()` 并从场景移除根节点。清单中的九个 ID 已对照现有 `engine/ten_shadows_registry.py`。后续只由服务端接纳的召唤事件驱动模型出现，不由预览动画创建战斗实体。

`glb/` 包含九个通用 GLB，每个都含骨架和两个动作片段（待机及该式神的示范动作）。若只需要导入 Blender 或其他编辑器，可直接使用 GLB；Three.js 项目需要可编程动作时可使用源模块。重新导出与验收：`node export-glb.mjs`、`node verify.mjs`、`node verify-glb.mjs`。Three.js 代码见 `vendor/LICENSE`。

[下载式神 GLB 与独立预览](./models-and-preview.zip)。如直接预览仓库中的源模型，在仓库根目录启动 `python -m http.server 8768`，访问 http://127.0.0.1:8768/web/previews/ten-shadows/ 。[角色预览](../character-voxel/)包含魔虚罗与鄂吐；本包没有新增独立虎葬。
