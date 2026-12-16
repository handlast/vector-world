# QFRONT：第一人称绕墙与破墙的可复现对照

在仓库根目录、已有游戏 Python 环境里执行：

```sh
python -B tools/verify_qfront_pursuit.py
```

只验证物理和命中可加 `--simulation-only`，仅依赖 `requirements.txt`。完整录像还需要 `python -m pip install -r requirements-dev.txt`、`python -m playwright install chromium`、PATH 中带 libx264 的 FFmpeg 和中文字体（微软雅黑、Noto Sans CJK 或苹方；也可用环境变量 `QFRONT_FONT` 指向字体文件）。可用 `--chromium <路径>` 指定本机 Chromium；无 GPU 的云环境加 `--software`。每次对照用不同的 `--output <目录>` 以免旧录像混入新结果。

默认输出在 `tmp/qfront-pursuit/`。仅在进程正常退出后取用：

* `route.json`：逐 tick 位置、朝向、累计水平路程、目标 HP、QFRONT 破坏计数、输入和确认、投射物事件及接触点。tick 从 0 开始，采样时间为 (tick+1)/60 秒。
* `qfront-pursuit.mp4`：上方 A 绕墙，下方 B 破墙。右上为模拟时钟；每路数字为已走路程，到位后换成首次到位时间。中段放慢三倍，结尾定格。无音频。
* `around/` 和 `breach/`：原始画布帧、`camera.json`。默认每 3 tick 一帧，可用 `--stride 2` 提高采样率。

## 移动与贴身接触

米制场景下，当前第一人称步行 8.5 m/s，地面疾跑 16.469 m/s（原 13.175 m/s，提高 25%），爬墙 14 m/s。Shift 按住 180 ms 后疾跑／攀附，短按抬起时冲刺；地面与空中最远 14 m，成功后冷却 2 秒，空中每次离地只可消耗一次。旧版 player_dash 独立指令不是 Shift 测试入口。跑速调整后，A/B 起点沿原来方向后退，确保第 129 tick 仍在同一路口；帧时间测试也按该版本的冲刺距离反推起点，保持射击位不变。

玩家与对手共用瞄准所用的身体半径和高度；两名标准角色的中心距约 0.70 m 即接触。迎面冲刺停在对手身前，不穿人、不把对手推走，擦边走可侧滑。J 或已锁定鼠标后的左键平 A，挥空有动作但不扣血、不推进连击。第四击命中的击退和撞墙结算单独验证。专项测试：

```sh
python -B -m unittest discover -s engine -p "test_first_person_body_contact.py"
python -B -m unittest discover -s engine -p "test_melee_wall_slam.py"
```

## 通过条件

三个案例分别新建 shibuya_scramble 场景，固定起点、对手、种子和 60 Hz 输入。靶子不自主决策，保留真实投射物推进；不跳过吟唱、不改伤害、碰撞或冷却，不预挖墙洞。用玩家第一人称命令，经 ArenaBridge 执行，逐条检查 ACK。A/B 前 129 tick 玩家位置必须相同。到位要求水平距离 ≤ 2.6 m，而且第一人称 3 m 短射线直接命中对手，不能隔墙计数。

- A：长按 Shift 疾跑，抬键后拐角，短按 Shift 冲刺。近路仍被墙挡住，QFRONT 完整，目标未掉血。
- B：起跑同时按 2，赫先穿墙再命中靶子一次，玩家短按 Shift 穿过真实开口；必须比 A 更早到位且路程更短。末帧重测同一条冲刺线，必须有受破坏后移位的向量块再次挡路。这是碰撞复测，不是又冲了一次，也不等同于每次都会整楼倒塌。
- 偏射：同一起点，吟唱中向侧面转 0.21 rad。投射物必须产生非角色事件并结束，靶子不掉血。此例只记数据，不入视频。

`shortcut_fraction` 为同一段地面冲刺线在出手前、冲刺前、场景末帧的可通行比例，1 表示完全畅通，不是概率。另查完整实体墙挡弹、移动态与承重楼段阻路：

```sh
python -B -m unittest discover -s engine -p "test_metric_fps_projectile_contacts.py"
python -B -m unittest discover -s engine -p "test_qfront_chase_route.py"
```

## 边界

这两条是预设路线，不是最优路径竞赛、自由操作实录或 BvB。长按、短按和射击在后端按预设 tick 输入；浏览器打开游戏原页 `/?scene=shibuya_scramble&play=1`，通过回放插口按样本发送原始状态与 VEC1 帧、控制显示时钟并模拟鼠标转向。不替换渲染器或直接设置相机；逐帧核对玩家、双手、眼位、水平朝向和新提交画面。录像取自 WebGL 画布，不含独立 HTML HUD。软件渲染速度和编码帧率不能证明真人瞄准、端到端延迟或 Windows GPU 帧率；实机帧时间请另跑 `tools/profile_qfront_frames.py`，不要和录像并行。
