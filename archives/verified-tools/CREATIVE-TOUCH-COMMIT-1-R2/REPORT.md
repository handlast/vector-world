# CREATIVE-TOUCH-COMMIT-1 · R2

离线试玩入口为 `Vector-World-Corner.html`。选墙板，触摸水平面获得有效虚影。在「取消」内按下，向外滑出后松开，虚影应保留。正常点「取消」才退出，构件和历史不变。聚焦「转视角」后按住 Enter 只切换一次，松开重新按会再次切换。

## 精确增量

- R1 BASE 为 `6a241a44098229e0b546a842241acb8c036bd89b`，原 HTML 1,500,275 B，SHA-256 `9e9c912a2752cb223491b2d21dd184d9d8f59f5d27afeb421df15a430e505e00`。原 R1 的 out/ 和归档保留。原目录 51 个本地文件均通过原清单校验，见 `evidence/r1-unchanged.log`。
- R2 TREE 为 `d33cdacae8309b52054dc778c1ea2c7d741a9c29`，HTML 1,500,463 B，SHA-256 `d4efe0f8acb9010cab7601bdc980fc8c62fdb4be514621c63b0a6ded1c98a7db`。
- R1 上只改 `tools/creative_corner/app.mjs` 和 `button_action.mjs`，新增 3 行、删除 1 行。原取消回调从独立 click 移至已验按钮集合，共用 597 指针事务和 R1 的实际命中、预览身份、历史头及布局检查。不可放置时仍可主动取消。仅在集合内按钮收到可信、自动重复的 Enter keydown 时阻止该次默认行为。没有修改 click、设冷却时间、改变空格或屏蔽全局键盘事件。原来的辅助激活入口保留。
- 未改 597、材质、几何、相机功能、普通拖动、建议、声音或其他在途工作。未改产品 main，未合入或推送。独立离线文件内 36 个模块中 34 个保持逐字节一致。

## 真实入口验收

使用 Chromium 158.0.8127.0，软件 WebGL 2 / ANGLE SwiftShader。文件离线打开，测试只允许 file 与 data 资源。输入来自 CDP Input.dispatchTouchEvent 与浏览器鼠标、键盘。没有合成 DOM 事件或直接调用游戏提交函数。

| 联合检查 | 观察 | evidence/ 内的记录 |
|---|---|---|
| 原事件复现及回退 | 先按原样运行 Sol 脚本，SOUND 与 R1 均发生误取消及 Enter 连翻。独立 A1、B、A2 在 414×896、DPR 0.5 重放。原版及回退版均丢虚影，候选保留。三次 Enter keydown 的相机序列分别为 关开关开、关开开开、关开关开 | original.log、sol-adjacent.py、A1-cases.log、B-cases.log、A2-cases.log |
| 取消按钮四边 | 在 414×896 与 360×740 均内 2 px 按下，外 2 px 松开。浏览器仍产生可信触屏 click，8/8 预览内容和可见性均保留 | B-cases.log 的 slip0 至 slip3 |
| 正常取消 | 每个视口 6 条正例，包括近边触点、鼠标、Enter、空格、短滑出后回来、系统取消后重试。取消后退出放置，历史和部件不变，音效和出现动效均为 0 | B-cases.log 的 valid-* |
| 源变化与中断 | 每个视口 17 条反例，含上述四边、捕获丢失、系统取消、多指、触鼠重叠、右键、按钮外起点、滑到确认、切材和切回、失焦。均无额外动作。切材保留最新预览。窗口失焦沿用原来退出放置的行为，抬起不触发按钮 | B-cases.log |
| 离散键盘与触鼠 | 每个视口 8 组相机操作。三次可信 Enter 的 repeat 依次为假、真、真，只有后两次 defaultPrevented，产生 1 次 click。随后 5 次独立 Enter 或空格均切换，重复空格仅在抬起切换一次，快速触鼠触各切换一次 | B-cases.log 的 held-enter、independent-*、held-space、touch-mouse-touch |
| R1 建造确认 | 原 430×900、360×740 两视口四边均未误放。含 390×844 的矩阵另测 11 次真放置，10 次开声各 1 个振荡器和非零 PCM，1 次静音，均出现动效。24 个反例含四边重测，均无额外放置、声音或动效 | B-edge.json、B-matrix.jsonl |
| 源、几何、事件、像素、声音 | 390×844 独立 A1/B/A2 的合法触点事件序列、放置 revision、振荡器启动和非零 PCM 存在性一致。真预览与实物两帧的源、相机、六组几何缓冲和 RGBA 摘要一致。五材质实放后整帧、账本与缓冲相同，开启材质声音的五次均有非零 PCM | *-matrix.jsonl、old.json、on.json、old.png、on.png、on-trace.json、audit.log |
| 原回归与重包 | 63 城市、15 构法、26 事务等、3 声音、5 原 597 测试。112/112 通过。R1 与 SOUND 两条独立路径均正向、反向、再正向，回退与起始 HTML 字节相同，两次正向均与交付一致 | node.log、597.log、rebuild.log、from-sound.log |

每个专项视口分别有 31 条操作记录，其中 6 条正常取消、8 组相机操作和 17 条反例。统计没有再把四边复测单独累加。窗口失焦使用空白 iframe 转移焦点并观察可信 blur，丢捕获是在真实触点上提前释放捕获。声音观测针对真实 Web Audio 启动与非零输出，未比较波形的绝对时间或做主观听感判断。

## 复跑和回退

原机工作根下执行。使用已有 Node 24、Python 3、Playwright、Pillow、git 与 Chromium。复跑会在单独新目录中留证。原始 Sol 脚本仅作来源留档，其原路径在同级的 touch-commit-independent-sol 目录。复跑脚本 cases.py 沿用其真实触点和按键方法，接受 HTML 路径。

```bash
J="<absolute directory of exact R1 checkout and R2 archive>"
D="$J/out-r2"
(cd "$D" && sha256sum -c SHA256SUMS)
export CHROME="<absolute path to your Chromium executable>"
bash "$D/replay/run.sh" "$J/checkout"
```

`BASE`、`TREE` 记录 Git 树对象。顶层 `forward.patch` 与 `reverse.patch` 分别从 R1 到 R2、从 R2 回到 R1。若只有 SOUND，可改用 `from-sound/` 下的完整补丁及其 BASE，一次仅选一对。以下命令仅验证独立重包和回退。

```bash
bash "$D/replay/rebuild.sh" "$J/checkout" "$(mktemp -d "$J/check-R1.XXXXXX")"
bash "$D/replay/rebuild.sh" "<exact SOUND tree checkout>" "$(mktemp -d "$J/check-SOUND.XXXXXX")" from-sound
```

**WAIT**　实体手机、原生 GPU、真实辅助技术设备、扬声器听感和其他浏览器未测。未进行线上发布。结果供根和 Sol 独立复验。
