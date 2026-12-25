# 向量世界 / Vector World

独立的 Three.js 网页游戏。Python 引擎负责战斗、碰撞、领域对拼和建筑破坏；
浏览器负责场景、角色骨骼、镜头和特效。场景包含涩谷站前调查街区、10 km 程序生成都市和新宿决战废墟，
不依赖原仓库、字符建模器或桌面壁纸。

## 试玩

打开[涩谷死斗](http://127.0.0.1:8767/playtest)，选五条、宿傩或乙骨×里香，再选手操或导演镜头。都在同一个涩谷区战场开局。试试从街口追到 MAGNET 西门，打坏中岛柜后从南门回街上。QFRONT、MAGNET 和公园通店铺的室内是游戏设计，不是实测室内图。

[开发测试](http://127.0.0.1:8767/playtest/lab)单独保留 10 km 程序都市、7 km「解」双线压测及旧站前回归；旧直达链接仍可用。

```powershell
git clone --single-branch --branch main https://github.com/handlast/vector-world.git vector-world-playtest
cd vector-world-playtest
```

**Windows，建议 64 位 Python 3.12。** 已有 `.venv` 的玩家跳过建环境和安装依赖：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
.\.venv\Scripts\python.exe -u engine\web_bridge.py --port 8767 --open-browser
```

刷新、返回菜单或关闭其中一个试玩标签不影响其余连接；最后一个游戏或菜单标签断开后，默认等待 3 秒退出。需要常驻调试时才加 `--auto-shutdown-delay 0`；要立即停止，在本次启动窗口按 **Ctrl+C**。
若端口已被占用，先在旧启动窗口停止旧服务。自动验收或共享机器可加 `--no-host-audio`，防止 Python 在服务器扬声器播放战斗音效；不关闭玩家浏览器的网页音效。

Linux / macOS 或命令行调试：

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -u engine/web_bridge.py --port 8767 --open-browser
```

只在本机试玩；默认绑定 `127.0.0.1`。安装依赖后，网页的 JS、模型资源和渲染
依赖均由本机服务提供，不需要 CDN。必要时打开上述本机地址；程序会自行创建
`tmp/`，无需复制旧工程的存档。

## 操作

- **O**：AI 第一视角，实时随施术显示结印，不接管角色；**G** 切换观战对象。
- 点击 **操控主角** 或按 **P** 进入玩家第一视角；想直接进入可打开
  `http://127.0.0.1:8767/?play=1`。不带参数仍先进入观战。
- 玩家第一视角中，**WASD** 移动，**Space** 跳跃／蹬墙，**Q** 冲刺／空闪，**Z** 滑铲，轻按 **Shift** 也可冲刺或空闪，朝墙按住 **W + Shift** 可攀墙登顶（在空地则疾跑），**1–6** 施术，**G** 换人。
  **左键 / J** 沿准星判定近身平 A，不会自动追敌。方向型咏唱按起手准星定向；领域仍以自己为中心。
  双手模型会随实际施法结印；切到观战或配招对照不会接管玩家。手机可用左右触控区移动、转向，点技能栏施术。
- **F8** 开关玩家第一视角的动态视野、手部惯性、准星扩张和动作音效。**M** 切换静音。
  开启系统的减少动态效果设置后，仍会保留音效。
- **Tab** 锁定／解除目标。五条悟的 **1** 点按引爆「苍」，按住可用视角与滚轮操控，续按吟唱维持，松开留在场上。
  场上引力锚仍可用短条上的缓引、凝引、借势调控，或按 `[`、`]`、`\`。
  借势仍受墙体碰撞约束，弹道也只有经过实际力场时才可能被拉偏。
- **N**：重开战局；**R**：手操时触发反转术式，不会重开。
- **C**：切换镜头；**F**：固定镜头；**T**：子弹时间；地图下拉框可切换调查街区和程序生成都市。
- 可拖入自己有权使用的 **VRM / GLB** 模型；也可在底部输入规则，如「召唤魔虚罗」。
- 输入「召唤黑洞吞噬大楼」会攻击实际摩天楼；正式向量模式不叠不可破坏的楼壳。
  **V** 只是在向量战场和简模对照间切换，简模不显示真实破口。

## 配招对照

点击「技能对照」，依次选择基础斩或三重散射，再点施放。每轮都从相同的
站位和完整的测试柱开始；只换 `multicast_split` 模块。固定镜头下的预警线
是实际斩击轨迹的地面投影，命中、扣血和断柱都由服务器判定。此对照台
使用固定朝向，不是完整的自由配招或 PvE 模式。退出会在原场景开新一局，
不会恢复进对照前的对局进度。

运行 `python tools/verify_standalone_browser.py --skill-ab` 可额外走通两轮网页对照。
运行 `python tools/verify_standalone_browser.py --player-fps-only` 可单独复验第一人称结印。

## 文件与验证

**模型接手先读：[研发工具索引与接手指南](docs/RESEARCH_TOOL_INDEX.md)。** 已验工具、实际运行入口、复跑命令和未接入的研究成果均分类索引。

按任务找入口、查看命名约定和旧路径迁移表：[仓库路径导航](docs/REPOSITORY_PATHS_AND_NAMING.md)。

- `engine/web_bridge.py`：唯一游戏服务入口。其余 `engine/` 是共用引擎运行依赖。
- `engine/data/scenes/`：涩谷和新宿蓝图；`web/`：前端、程序化美术与本地资源。
- `python -m unittest discover -s engine -p "test_*.py"`：引擎与网页命令回归。
- `node --test web/tests/*.test.mjs`：需要 Node.js 的前端逻辑回归。
- `python -m pip install -r requirements-dev.txt` 后，`python -m playwright install chromium`；
  `python tools/verify_standalone_browser.py` 用真实浏览器和 WebSocket 验证本地资源、
  整栋楼体破坏、切图、观战不接管、单次瞬步、结印字幕、召唤与重置。
- 已有 GPU 压测工具与普通验收不同，不把云端软件渲染测量当作 Windows 实机帧率。

保留代码与第三方许可；角色与美术出处说明见 [ASSET_NOTICES.md](ASSET_NOTICES.md)。
迁移范围和兼容说明见 [docs/STANDALONE_GAME_MIGRATION_SCOPE.md](docs/STANDALONE_GAME_MIGRATION_SCOPE.md)。

### 涩谷四角立面样板

启动游戏服务后，打开 [涩谷街景漫游](http://127.0.0.1:8767/previews/shibuya-scramble/)、[角色模型](http://127.0.0.1:8767/previews/character-voxel/) 或 [十影模型](http://127.0.0.1:8767/previews/ten-shadows/)。街景漫游是同一下载包内的独立美术预览，不是整张战斗地图。
