# QFRONT 第一人称帧诊断

只在单独启动的受控服务器中采样，不改游戏文件、数值、瞄准或碰撞；
不录屏，不与录像脚本同时跑。测的是同一组输入在两版的代价，不是两条追击路线谁更快。

## Windows · 同机对照

用能启动游戏的 Python 环境，另安装 Playwright Chromium。若要测呈现，需已安装
[PresentMon 2.x 控制台版](https://github.com/GameTechDev/PresentMon/releases)，
并有本机 ETW 采集权限。保持浏览器前台，固定屏幕、刷新率、窗口尺寸、电源模式和驱动设置，不切换窗口或手动操作。

```powershell
# 在候选版本根目录；以下准备命令只需执行一次
python -m pip install playwright
python -m playwright install chromium
git worktree add --detach ..\vector-world-af33cec af33cec463d3c491b6fe8ae21d3d432e3ed14b77

# 每次重跑；将 exe 路径换成本机路径
python -B tools/profile_qfront_frames.py --baseline ..\vector-world-af33cec --presentmon "C:\Tools\PresentMon.exe"
```

去掉 `--baseline 路径` 只跑当前版本。去掉 `--presentmon 路径` 不测呈现。
默认在 `tmp/frames-日期时间/` 写 comparison.md（双版本）、各自的 report.md、
report.json、server.json、browser.json、revision.txt，以及可选的 presentmon.csv。
可用 `--output 新目录` 指定位置。两版顺序跑，建议同一设置至少复测三轮；
只有输入验证通过时才生成对照。脚本不负责合并分支、切换原工作区或安装系统驱动。

## 看什么

- 真实 `/?scene=shibuya_scramble&play=1&fpsRender=fixed`，固定分辨率，AI 不主动行动，保留投射物和破坏模拟。右键甩视角再回正，短按 Shift 到固定点，按 2 打墙；冷却结束后转约 43°，向另一段墙再放一次。重复不是把同一块已经消失的墙再打一遍。核验实际方向、位置、受理、不同投射物 ID 和地形接触；不假定不同版本命中体素量或后续碰撞完全相同。
- empty_turn、dash_and_cast、first、repeat，以及实际地形首碰前 100 ms 到后 1000 ms 的局部窗口。窗口有重叠，不能把计数相加。按样本开始时间归属。默认看超过 16.7 ms 的数量、p95、p99 与最大值。样本少于 100 时 p99 就是最大值，不作稳定性证明。
- serverWork 是后端从模拟起点到 VEC1 打包和公开状态生成结束的工作段，不含输入处理、JSON 传输或屏幕显示。destroy 包含在模拟时间内，不能重复相加。browserRAF 是 rAF 时间戳间隔。事件链按孤立的两次按键、发包、服务端受理、投射物 ID、事件序号、首次观察到它的前端状态核查；时钟对齐采用开始/结束各七次往返的最小延迟样本，误差为估算。同一时间的后端慢帧不代表它必然造成显示卡顿。不是输入到光子的延迟。
- display 只来自 [PresentMon 的 DisplayedTime](https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md)，按 CPUStartQPCTime + DisplayLatency 定位到显示开始。丢弃帧单独按 CPU 开始计数。只采独立 Chromium 的 GPU 进程并核对交换链；反映浏览器合成输出，不等于每个游戏画面都更新。多条交换链时拒绝猜测；仅在独立确认后用 `python -B tools/profile_qfront_frames.py --report <本次候选或基线目录> --chain <地址>` 重算。无有效呈现数据不能声称达标。
- 硬件验收和开发机冒烟分开。Linux 无屏幕：`python -B tools/profile_qfront_frames.py --software --width 512 --height 288`。可将 `CHROME` 指向已有 Chromium。数据不可作为 Windows 帧率。离线单测：`python -B -m unittest discover -s tools/qfront_frames -t tools -p test_report.py`。

## 初始核验 · 云端软件渲染，不是实机结果

同一第一人称输入、Chromium 158 / SwiftShader / 512×288，分别跑一轮：体验版
`af33cec` 对试点 `60a77ed`。首发命中同一墙面点，第二发角度相同但沿途接触和碎块数量不同。

| 后端样本窗口 | 体验版 | 试点 |
|---|---:|---:|
| 首次接触附近最大耗时 | 24.68 ms | 11.41 ms |
| 第二发接触附近最大耗时 | 12.38 ms | 21.82 ms |
| 第二发接触附近超过 16.7 ms | 0/55 | 2/53 |

试点第二发最慢 tick 的破坏计算占 14.08 ms，当时有 100 个活动刚体。
后续应先区分碰撞后生成更多碎片与单次破坏处理变慢，不能从这组数得出同负载回归或 Windows 帧率结论。
