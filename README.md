# 向量世界 / Vector World

独立的 Three.js 网页游戏。Python 引擎负责战斗、碰撞、领域对拼和建筑破坏；
浏览器负责场景、角色骨骼、镜头和特效。项目包含大涩谷和新宿两张场景，
不依赖原仓库、字符建模器或桌面壁纸。

## 试玩

**Windows，建议 64 位 Python 3.12。** 在游戏目录打开 PowerShell，一次性安装依赖：

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

安装完成后，双击 **`启动黑客松-日漫3D版.cmd`**。服务启动后自动打开
`http://127.0.0.1:8765/`，保持启动窗口开启。若端口被占用，关闭旧的游戏窗口再试。
若未装 `py`，可用指向 Python 3.12 的 `python` 替换第一行。

Linux / macOS 或命令行调试：

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python engine/web_bridge.py --open-browser
```

只在本机试玩；默认绑定 `127.0.0.1`。安装依赖后，网页的 JS、模型资源和渲染
依赖均由本机服务提供，不需要 CDN。必要时打开上述本机地址；程序会自行创建
`tmp/`，无需复制旧工程的存档。

## 操作

- **O**：AI 第一视角，实时随施术显示结印，不接管角色；**G** 切换观战对象。
- **P**：玩家第一视角；**WASD** 移动，**Space / Shift** 瞬步，**1–6** 施术，**G** 换人。
- **C**：切换镜头；**F**：固定镜头；**T**：子弹时间；场景选择器切换涩谷/新宿。
- 底部 **角色库** 可打开同款体素骨骼并检查关节。五条、宿傩、魔虚罗、颚吐用于战场；乙骨和里香此版只提供外观/骨骼预览，尚无战斗逻辑。
- 可拖入自己有权使用的 **VRM / GLB** 模型；也可在底部输入规则，如「召唤魔虚罗」。
- 输入「召唤黑洞吞噬大楼」会攻击实际摩天楼；正式向量模式不叠不可破坏的楼壳。
  **V** 只是在向量战场和简模对照间切换，简模不显示真实破口。

## 文件与验证

- `engine/web_bridge.py`：唯一游戏服务入口。其余 `engine/` 是共用引擎运行依赖。
- `engine/data/scenes/`：涩谷和新宿蓝图；`web/`：前端、程序化美术与本地资源。
- `python -m unittest discover -s engine -p "test_*.py"`：引擎与网页命令回归。
- `node --test web/tests/*.test.mjs`：需要 Node.js 的前端逻辑回归。
- `python -m pip install -r requirements-dev.txt` 后，`python -m playwright install chromium`；
  `python tools/verify_standalone_browser.py` 验证实际浏览器里加载资源、切换场景和召唤。
- 新宿第一拳的玩家/固定侧视回放与逐 tick 遥测：
  `python tools/capture_first_punch.py --scenario wall --replay-dummy`。把 `wall` 换成
  `open` 或 `miss` 可复现空街命中与挥空；`--replay-dummy` 只冻结 AI 以固定物理条件，
  玩家仍通过正常 `J` 四连击入口出拳。
- 新宿跑墙、破坏墙面失足和“上楼→接近→四段重拳”连续回放：
  `python tools/capture_wall_run.py --out-dir tmp/first-punch/m2 --scenario chain --view player`。
  `--scenario full` 记录完整立面到屋顶，`gap` 在跑动中用真实向量破坏形成缺口；
  `--view fixed` 使用同一移动命令的固定侧视回放。
- 已有 GPU 压测工具与普通验收不同，不把云端软件渲染测量当作 Windows 实机帧率。

保留代码与第三方许可；角色与美术出处说明见 [ASSET_NOTICES.md](ASSET_NOTICES.md)。
迁移范围和兼容说明见 [docs/EXTRACTION.md](docs/EXTRACTION.md)。
