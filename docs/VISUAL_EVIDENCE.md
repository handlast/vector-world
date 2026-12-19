# 浏览器画面取证

在仓库根目录使用 Python、requirements-dev.txt 中的依赖、Node 和 Windows Edge。运行

```powershell
python -X utf8 tools/verify_visual_evidence.py --chromium --chromium-timeout 65
```

只有退出码为 0 且 `tmp/visual_evidence_v3/report.json` 的 `chromium_real_browser.status` 为 `PASS` 才通过。该项的 `artifacts_dir` 指向本轮独立目录。上级目录的模拟图仅供单测。

## 核对一组证据

- `keys.jsonl` 记录 /playtest 选角后的可信按键。`events.jsonl` 记录本地引擎收到的输入、应答、原始接触时间、弹体及撞击记录。`new_hit.json` 给出首次接触。持续帧必须能按事件、施放和目标 ID 追溯到该接触。
- 每组的 `evidence.json` 保留快速观察、选中行、渲染部件 UUID、帧号、相机和判定。`engine_event.json` 是该帧事件。`on1.png`、`off.png`、`on2.png` 是同帧 RGBA 读回样本，开与恢复必须逐字节一致。`diff.png` 为开关两图的 RGB 绝对差。
- `ladder` 与 `no_bloom` 在同一帧分别使用原泛光强度和零强度。`bloom_delta.png` 是两个差分图的绝对差，强度见同名 JSON。`sustained` 复查后续帧。`blocked` 在相机和目标间放入有深度的实体挡板，零差分只说明这组未检测到贡献。
- `flight1`、`moving1`、`impact1` 是第一发赫的两个飞行位置和撞击尾效，第二发在正常冷却结束后按相同方式采集。`unnamed` 为无技能名的实体方块，在施放前移除。

测试进程只监听本机。它将陪练固定为手操待机，放慢短时事件的推进。浏览器使用 Edge 无头模式与 SwiftShader，Playwright 只在测试页追加 `tools/visual_fixture.js` 以布置对照和读取状态。视图包含场景和第一人称手部，不含网页 HUD。采集耗时不代表正常游戏帧率。

## 登记新对象

在 `engine/visual_sources.py` 从真实来源登记实例与事件，并在 `web/anime_arena.js` 的 `effectBindings` 绑定同一实例的专属节点。一个实例有多个独立部件时用 `parts`，共享批次须声明 `isolatedTargetOnly: false`。采样器仅凭实例 ID 查询登记表。没有来源、节点共享或恢复不一致时，不能根据差分描述该实例。

## 同帧泛光盲读

```powershell
python -X utf8 tools/visual_bloom.py --strengths 0.42 4
```

在 Windows Edge 的 /playtest 中重放固定八片几何，锁住同一帧，只调整 bloom.strength。脚本核对相机、部件矩阵和颜色、投影、来源、绘制次数、三图及恢复一致性。它随机分配字母，输出目录见第一行。CAPTURED 只表示取证完成。先把 anonymous.txt 单独交给文本读者，要求分开回答几何块数和肉眼能分辨的亮芯数，允许未知。锁定答案后给真人看各目录 on1.png，再核对。不得把模型判断或自动采集结果记作真人评分。

最终画面读数保存在 evidence.json 的 result.pixel_truth.presented_peaks。几何独立投影只限定长条测区，区内保留全部间隙。开图按 sRGB 反变换取相对亮度，短轴取 P90，长轴用标准差 1 像素的高斯平滑。关图只筛除背景峰。该方法适用于有独立几何投影的横向或纵向长条，不能推出任意形状的视觉块数。

候选峰的突出度用整行或整列计算，多个等高峰可以共用远处的低谷。相邻峰间落差只看两峰之间，用较暗峰值减去中间最低值。两者即使用同一阈值也可能不同。局部米歇尔逊对比度用这个差除以两者之和。strip_contrast 用测区 P95 和 P5 计算。0.08 是信号测量阈值，真人能否分辨仍需目视复核。
