# CREATIVE-SELECTED-MOVE-1 · 单件水平移动

离线候选通过本地验收。直接打开 `Vector-World-Corner.html`，点选已放置的构件，点底栏「移动」，按住该件的可见表面拖动。松开提交一次，撤销退回原位。按 Esc、拖回起点或移出工作区取消。未抓取时可再点「移动」退出。没有进入移动时，拖动仍用于观察。开启移动后，拖空白处仍可观察。

移动仅改变父件的水平位置，保留高度和自由重叠，不吸附。按真实平台 10 × 10 m 的世界包围盒，限制最低边或底面中心的 X/Z 坐标在 [−5,5] m 内，允许局部悬出。抓取点的水平面决定指针位移，保留它相对构件的偏移。起点 3 CSS px 内视为未移动。任何采样发现越界立即结束本次移动。看不清平面时请先转动观察角度。

**范围**　未验证承重、碰撞、连接或拓扑，其他件不跟随。高处构件移走后可能悬空。界面明确提示保持高度、不检测承重。旋转面板已打开时请先应用或取消旋转。360 × 740 上，原脚本的背板坐标先轻触时，浏览器把可信事件派给相邻水平手柄。保留此行为。关闭角度面板后点「移动」，再从同坐标拖动能完成一次移动，见 evidence/initial-narrow-hit.log。进入移动时暂隐选中手柄，退出恢复。

## 精确交付

| 项目 | 字节 | Git tree 或 SHA256 |
|---|---:|---|
| BASE · R2 | | d33cdacae8309b52054dc778c1ea2c7d741a9c29 |
| TREE · 候选 | | 13c53c12c42becc8a759a51393c0c955a0031da3 |
| R2 原 HTML | 1500463 | d4efe0f8acb9010cab7601bdc980fc8c62fdb4be514621c63b0a6ded1c98a7db |
| Vector-World-Corner.html | 1535553 | 89bd4af92e59a7df41f7fd6369ccc67be7edaa6cc388de529812cfee91654fb0 |
| forward.patch | 19697 | 827289d5a3289636fab469aeaf2b614453c089289919961a31312ae1879a24a0 |
| reverse.patch | 19701 | de60775c9a547d6da775d594c2265e141530166f0db20c8ded5ca611f604d986 |

独立工作目录，仅触及 tools/creative_corner 下的 app.mjs、index.html、selected_move.mjs、README.md。无远端操作，未改产品 main。R1/R2 原目录按各自 SHA256SUMS 验过 51/48 个条目。没有叠加整套 EDITOR-GESTURE-1 补丁。已有核心和对照脚本的摘要见 evidence/provenance.log。

## 实际接入

- 使用 593 从真实画布和相机求射线，按手建网格、平台和街区首个命中认定选中父件。596 用真实抓取面计算水平位移。597 固定指针和源修订，598 只在抓到选中件时暂让观察控制。新按钮接原 R2 离散入口。旧五按钮代码、几何与材质生成器均未改。
- 复用同一 636 事务端口的 previewMove，检测源对象、版本、历史头、相机和视口、捕获及实际命中区域。每次重烘焙所有真实子件作为显示预览，原提交缓冲保留。松手通过原 commitChecked 和 refresh 路径，不生成建造动画和声音。取消释放预览并恢复原显示。未引入第二份历史或新求解器。
- 636 从倾斜多边形重算长宽会有末位漂移。15° 示例高度由 1.8 变成 1.7999999999999998，见 evidence/roundoff.log。仅在尺寸或基高漂移时取消这张草稿，通过同端口 previewControlledEdit 使用 636 已求出的位移和原尺寸元数据。保持同一移动记录和一次提交。

## 浏览器实测

Chromium 158.0.8127.0、WebGL 2、ANGLE SwiftShader。鼠标、键盘、DOM 控件和 CDP Input.dispatchTouchEvent 模拟真实输入。移动验证 DPR 0.75。日志和 PNG 在 evidence 下。新动作均从界面触发，脚本读取导出状态和显示几何做断言。访问基线中另有独立 636 对照板，仅复核原操作依据。未在应用上以脚本直接提交。

| 证据 | 结果 |
|---|---|
| A1-access.json、B-access.json、A2-access.json | 三次均复现四场普通观察拖动，镜头移 4.024、4.024、4.042、4.914 m，源、六缓冲、7 件和 7 项历史不变。独立 636 同源预览无写，36 顶点最大误差 ≤ 1.12e−8 m，提交、撤销和邻件检查通过。 |
| originals.log | 1280 × 800 柜台和背板、430 × 900 柜台、360 × 740 背板，按原命中坐标拖 55 × −25 px。四场均有两次不同的真实中间预览、一次提交和一次撤销。 |
| families.log | 经真实放置生成木条 6、错缝瓦 36、预制板 6、金属框 24、玻璃框 30 个子件。瓦、玻璃先水平旋转和倾斜 15°，混凝土改厚 0.28 m 并切换黄昏灯光。另验木件先移动再旋转，各自可撤销。 |
| raised.log | 在真实板件上放置后倾斜的横梁和触屏点选的原顶棚，最低高度分别保持 0.36 和 2.63 m。 |
| desktop.log、touch.log | 13 + 14 个不应移动的动作，共 17 类。涵盖轻触、轻抖、拖回、Esc、失捕、平台外、工具栏、失焦、视口重排、画布外、按住时切材或撤销、背景观察、按钮外释、触摸取消、第二指与触鼠混合。切材或撤销自身合法执行一次，释放旧指针没有追加操作。两端均另验取消后合法重试。第二指在应用前监听，记录可信双指针，未伪造事件。 |
| audit.log、root-*.png、family-glass-*.png | 11 场不同目标或视口加 2 场恢复，共 13 次正例。抓取重投影误差 < 2e−12 CSS px，烘焙后位移误差 < 3.42e−7 m，其他顶点位移 0。各次预览未改源及历史，提交与末次预览的源、六缓冲完全相同，父 ID、sourceId、generation、尺寸、材料、构法、高度、倾角及邻件保留。撤销一次恢复原 part 对象、历史头和六缓冲，修订号按原规则递增。五组画布 RGBA 在撤销后精确恢复，拖动时有预览边线，故预览与提交画面不同。 |
| A1/B/A2-matrix.jsonl | 独立 390 × 844 同源建造的预览与提交 RGBA、源和六缓冲摘要、可信触点事件顺序和位置、发声次数和振荡器一致。三次均读到非零 Web Audio PCM。时间戳、动画帧数、PCM 分块和瞬时提示文案不作等值判断。 |
| B-controls.log、B-cases.log、B-edge.json、B-matrix.jsonl | 7 组旋转/视角记录，414 × 896 和 360 × 740 各 31 项取消及按键检查，长按 Enter 状态均为 false → true → true → true。确认入口 11 正 24 反，含静音，另复跑原 8 个边内 2 px 至边外 2 px 误放，均保留虚影且无写入、音效、动画。 |
| five-old.log、five-on.log、*-trace.json | 基树默认音与候选材质音五次建造各有非零 PCM，最终源、几何、灯光与画布像素一致。移动时 audioPlays、振荡器启动次数和建造动画渲染计数均无增加。 |
| node.log、core.log、selected/、tilt/ | 原 112/112 通过。另跑 593/596/597/598/636 聚焦测试 16/16，与前项有重合。已放手柄 32/32、预览倾斜等 15/15。 |

## 复核

在本目录运行以下两条命令，校验文件并重新审计日志。

```bash
sha256sum -c SHA256SUMS
python replay/audit.py evidence
```

全量复跑使用 Bash、Git、Node 24、Python、Playwright、Pillow 和本地 Chromium。在原工作根执行下列命令，输出到全新 verify-move.* 目录。脚本读取含 BASE 对象的本地 R2 Git 仓，不改它。仅需重建时，可单独用 bash replay/rebuild.sh 加上基仓路径与全新空目录路径。

```bash
bash creative-selected-move-joint-1/out/replay/run.sh \
  creative-touch-commit-joint-1/r2-work/checkout \
  root-evidence-v32.RXOfpV/bin/chromium
```

evidence/rebuild.log 记录独立 A1 → B → A2 → B 的正逆再正、Git 树核对和离线 HTML 字节比较。三个浏览器版本样本独立启动，均用 file 页面，候选将 40 个模块和许可内嵌。实测各脚本分批运行，run.sh 将同一组检查串行化。原件保留，未推送。

**WAIT**　实体手机、原生 GPU、真实辅助技术、扬声器听感和产品生产环境尚未验证。未测试大场景持续拖动的性能。
