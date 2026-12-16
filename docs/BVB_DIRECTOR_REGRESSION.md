# BvB 导演镜头回归：遮挡、破墙、倾倒、交还控制

这项检查只读游戏的实际输出，不给正式入口加测试开关。**真浏览器验接线与控制权，固定步长回放验构图与连续性。** 两者缺一不可，不能把回放的 60 Hz 当作机器帧率。

## 复现

仓库根目录，先激活项目的 Python 虚拟环境。使用支持 `node:module.registerHooks` 的 Node（验证过 22.16+），不需要 npm 包。

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
node --test web/tests/bvb_director_regression_oracle.test.mjs
python tools/verify_bvb_director.py --keep-packets
```

- 有桌面环境可加 `--headed`；自备 Chromium 可传 `--chromium 路径`。无 GPU 的诊断命令：`python tools/verify_bvb_director.py --software --width 480 --height 270 --live-frames 16`。实际驱动见 `controls.json` 的 `renderer`。
- 分别定位可用 `--replay-only`（不启动浏览器）或 `--browser-only`。完整 Python 命令检查用例数、帧数、控制权和所有回放门槛，失败返回非零。用 `--output 目录` 分开保存不同版本，默认写到 `tmp/bvb-director/`。
- `--keep-packets` 额外保留 JSONL 和原始 VEC1 字节，便于同输入反复改前端：在另一个版本的仓库根目录运行 `node tools/bvb_director/replay.mjs 已存在的输出目录 原始目录/controlled.jsonl`。这是重算器，查看输出里的 failures；不是完整验收命令。浏览器录像数据 `browser.jsonl` 保存的是当时的实际镜头，重算不会产生新镜头。

## 验了什么

浏览器用正常入口 `/?scene=shibuya_scramble`（不能加会接管人物的 `play=1`），两个 AI 自主行动，不改 WebSocket 或帧时钟。按已提交的帧取相机、角色与后端 tick，按相应 VEC1 包还原街区；再重开一局测试 F 固定/返回、W 自由移动/松开停止、O 第一人称旁观/按 2、7、8、9、B、R 不接管或重开；再用 N 重开一局（长按不连发）测 P 接管到眼位/方向一致、释放后返回双 AI。核对本地视角、实际发包与服务端控制标记，不把键位变色算通过。自然对局不保证触发特定招式。

回放用 `ArenaBridge`、实际判定、破坏、承重、刚体和 VEC1，再由 Node 调用正式相机和向量解码器。仅脚本控制双方路线、出招和缺口位置，不手填「已破墙」「已倒塌」。种子 324；每次 910 个后端采样分别跑 16:9、9:16，共 1,820 个镜头采样。**场景是受控回放，不是两名 AI 自然选择了这些招式。**

|场景|验收条件|
|---|---|
|corner|沿真实转角移动，双人可读 ≥90%。|
|pursuit|相距额外拉开 20 m 再回来；回到原距离后 550 ms 内连续 6 帧可读，随后 ≥90%。|
|red|直接发射实际「赫」，核对 QFRONT 受损、穿墙事件、角色扣血、碰撞通道打开、对手实际穿出、碎块挡回。通道开启起算重获双人，时限同上；对手穿出前施术者可读 ≥90%。墙面接触点当帧在画面里，首 300 ms 入画 ≥80%；与只去掉破墙提示的同轨对照相比，视野扩大 ≥5% 至少 200 ms，最后回到 ±15%。|
|tilt|切除指定承重点，要求真 `tilt_topple` 且最大楼段实际落稳。双人可读 ≥90%；相对倾倒前半秒，视野扩大 ≥10% 至少 200 ms，同时画面内至少有 20 块原高 ≥8 m、移动 ≥0.6 m 的 QFRONT 向量。落稳 1 秒后回到 ±15%。|

- 双人可读：两人的头脚都在视锥内、每人屏幕高度 ≥3.5%，且各自 25%/55%/87% 身高处至少两条射线没有被活动楼体格挡住。用独立的 Three.js 射线逐格测量，不采信规划器的可见性评分。测的是楼体遮挡，不是贴图逐像素、烟尘或 HUD 的遮挡；移动楼面统计只要求格心入画。
- 任一回放双人同时丢失不得超过 150 ms。连续帧用四元数最短角度、眼位、垂直视角变化量检查，任意一项超过 12°、2.5 m、7° 记一次突跳。视野使用在双人中点距离处的等效垂直跨度，拉远和变焦都有效，不规定镜头必须走哪条轨迹。
- `metrics.json` 给出用例成绩与最慢帧的时间、tick；`trace.json` 可按同一时刻查人物位置、镜头、遮挡、事件。浏览器另存 `controls.json`、`server.log` 和采样结束后单独读取的一张无 HUD 画布 `bvb-live.png`，不是指定事件截图。
- `simMs` 是脚本触发与后端推进，`wireMs` 是生成 VEC1 和状态（不含实际网络），`sightMs` 是街区索引同步，`rigMs` 是相机计算。浏览器 `renderCallbackMs` 是渲染回调耗时，`browserIntervalMs` 是提交帧之间的 rAF 间隔。浏览器的原始 `cuts` 可能跨数十个模拟步，只记录，不套 60 Hz 单步门槛。SwiftShader 的间隔、Node 计算和真机 GPU 帧率不可互换。

## 旧实现确实暴露的问题

对 `pilot/shibuya-chase-and-skill-aftermath@c439ff6` 同树旧实现跑以上检查，8 个受控组合全部失败。转角两人头脚投影始终在屏内，横屏/竖屏却只有 48.0% / 28.7% 的时间都可读，两人连续被挡最长 1.25 / 1.65 秒。追击横屏出现 8.73 m 单步跳变，竖屏追近后没有稳定重获；破墙竖屏接触点首段入画仅 5.3%，单步跳变 6.90 m。两个画幅对破墙和倾倒都没有相应拉宽。单看人物投影或游戏能否启动会漏掉这些问题。
