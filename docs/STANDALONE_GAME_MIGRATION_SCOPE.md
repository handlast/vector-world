# 独立迁移范围

来源快照：`handlast/ascii-desktop` 的
`23369512f6d20c4ec4e42fd2446a956952c44884`。从提交导出，
未混用源仓库工作区中的未提交改动。本游戏不需要同时检出原仓库。

## 保留

- 以 `engine/web_bridge.py` 及其运行依赖为基准迁移引擎、场景、碰撞、战斗、
  领域、技能、提示词规则、数学与向量几何源码。项目内只有一份 `engine/skill_runtime.py`。
- 包含延迟加载的 `semantic_plan`、`representative_models`、`semantic_composition`、
  `semantic_engine` 和向量数据/投影辅助模块。普通角色召唤也经过这个路径；
  只复制启动阶段的 import 闭包会导致启动成功、召唤失败。
- 场景蓝图 `shibuya_crossing.json` / `shinjuku_ruins.json`、技能和 Boss
  蓝图样例、语义计划样例，全部网页、GLB、离线依赖和许可，以及正式启动脚本。
- `world_game.py` 同时包含共享战斗与渲染入口代码。独立项目使用它的 CPU/raster
  后端；保留这份内核不是重新附带字符终端或桌面安装产品。

## 排除

- 字符建模器、字符/像素预览启动器、原生桌面与壁纸安装/卸载、旧日光谷启动器；
  不含深海 demo、鱼群资源、鱼类审批模型和水族馆目录。
- `world_game.py` 中原工程可选的桌面/pixel/GPU 显示路径，以及语义引擎的
  水族馆 `catalog()` 聚合入口，不作为这个网页游戏的独立入口支持。
  网页 WebGL 渲染依然正常；这里的可选 Python GPU 路径是另一条链路。
- 源仓库的历史、工作目录、临时状态、安装包、环境目录及非游戏依赖，
  均不提交到新项目。
