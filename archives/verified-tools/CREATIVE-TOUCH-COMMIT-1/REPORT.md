# CREATIVE-TOUCH-COMMIT-1　街角工坊按钮确认

试玩入口是 `Vector-World-Corner.html`。选墙板，触摸真实水平面显示虚影。按下「建造」后滑出再放开，虚影仍可继续调整。再次在按钮内按下并松开，应只建造一件。鼠标直接在画布建造、手柄拖动、转视角、建议与构法保留原路径。

## 候选与范围

- SOUND 树 `e9d931ef2ff372e4e31962b8e93dd3af870d41ff`，HTML 1,488,623 B，SHA-256 `6e85bc6623a4f79e8f0553c64d447147a09ad98178477c257dfe79dd1a19bc08`。
- 候选树 `6a241a44098229e0b546a842241acb8c036bd89b`，HTML 1,500,275 B，SHA-256 `9e9c912a2752cb223491b2d21dd184d9d8f59f5d27afeb421df15a430e505e00`。
- 正反补丁仅涉及 `tools/creative_corner/app.mjs` 与 `tools/creative_corner/button_action.mjs`。原件未覆盖，未合并可选背景、STYLE、ABC、606，未动产品 main，未发布或推送。
- SOUND 已含 EDITOR-GESTURE-1 原内核和测试。与指定归档解出文件逐字节比较通过，归档补丁 431,762 B，SHA-256 `f0da04bd2f15acde9d95ba84659b63bfad0c02323cea1ba15d97b414a3c2b09c`。只在四个离散按钮的消费者引用原 VW-597，不叠旧补丁。详见 `evidence/source.log`。
- 按下和释放均用 `elementFromPoint` 检查实际按钮及其子节点。597 固定 pointerId、源和 revision，按钮再核对原预览或草稿身份、历史头、当前控件、捕获与布局。第二指、失焦、丢捕获、取消、Esc、窗口重排会放弃待处理动作。确认仍交原 `commitPlacement` 重验顶面与构法，成功回执才走原音效和动效。允许离开后返回同一有效区域松开，没有距离门槛。原生键盘 click 继续生效，空格松开时另验按下时的源。无全局点击屏蔽或时间冷却。
- 原版在「应用旋转」「取消旋转」「转视角」同样可在上沿外 2 px 释放后执行，实测后才纳入。持续旋转、尺寸、普通拖动、其他按钮未改。

## 实测

Linux，Chromium 158.0.8127.0，ANGLE SwiftShader 软件 WebGL 2。使用离线 file HTML、真实 DOM、CDP Input.dispatchTouchEvent、Playwright 鼠标和键盘。所有页面仅准许本地与 data 资源。没有用构造事件提交，也未直接调用放置函数。

| 联合检查 | 观察 | 证据文件，位于 evidence/ |
|---|---|---|
| 两视口四边 | 430×900、360×740，DPR 0.75。按钮内 2 px 按下、外 2 px 释放，实际落在 touch-actions。SOUND 8/8 误放，候选 0/8，反向恢复后 8/8。候选的 8 次后续触摸 click 均未补交 | A1-edge.json、B-edge.json、A2-edge.json |
| 取消与重试 | 两视口各自的四边连续滑出保持同一有效虚影，revision、件数、历史深度均为 7，历史头未换，0 新动效帧、0 声音。随即靠边按下各成功一次 | B-matrix.jsonl |
| 输入与生命周期 | 新视口 390×844 同 DPR。真实双指、触鼠重叠、右键、鼠标滑出、触点外起内收、长拖、显式取消、提前释放捕获、失焦、窗口重排、Esc、红色预览、切换材质、切换后切回、空格按住更换预览、按住撤销均无额外提交 | B-matrix.jsonl |
| 正常放置与声音 | 三个视口共 11 个正例。10 次开声各 1 个真实振荡器启动且输出非零 PCM，1 次静音无启动。11 次各加一件一步，全部观察到动效中间帧。24 个负例含四边重测，无新增放置、振荡器、动效帧 | B-matrix.jsonl、audit.log |
| 混合输入与其它按钮 | 触摸建造与独立鼠标画布点击间隔约 37.1 ms，产生不同立柱，revision 8、9 各响一次。宽度 500 失败没有新声音。旋转应用、取消及相机均滑出不执行，内按生效。相机触摸开启后立即用鼠标关闭。焦点从 +15° 移到应用时一次提交 | rapid.log、A-controls.log、B-controls.log |
| 真预览与画面 | 三次独立页面的相同合法触点，预览及提交后两帧 RGBA、源、相机与六组几何缓冲摘要相同。五材质真实鼠标放置的源、几何、城市、光照与整帧 RGBA 相同，五种音色均有非零 PCM | A1-matrix.jsonl、B-matrix.jsonl、A2-matrix.jsonl、old.json、on.json、old.png、on.png、on-trace.json |
| 倾斜与尺寸 | 真实桌面及触摸高处支承、水平旋转、倾斜、拉宽、显式确认、撤销等 15 项通过。放置后真实构件源与虚影一致，六组缓冲一致 | tilt.log、tilt/evidence.json |
| 原回归与回退 | 63 城市、15 构法、26 事务与倾斜等、3 声音，107/107。597 原测 5/5，包括释放重入。独立 git 对象库从原树重建，正向、反向、再正向全部通过，HTML 逐字节一致 | node.log、597.log、rebuild.log |

原边缘脚本延迟 300 ms 取样，无法单独排除短动效。额外矩阵逐次观察真实 renderer.render、实际历史头 Symbol 的页内编号、音频启动与 PCM。失焦样本使用页面内空白 iframe 转移焦点，确认浏览器产生可信窗口 blur。丢捕获样本在真实触点上调用 releasePointerCapture，记录丢捕获先于抬起。按住撤销的基准取原生 Ctrl+Z 完成后，核查之后松开不再写入。旧脚本外起点命中 SUMMARY 的两条未列为画布反例。

开发中两次中间失败另存为 `pre-fix-mouse-focus.log` 与 `pre-fix-held-space.jsonl`。前者为焦点转移误取消，后者为长按空格切换预览后误放。最终版在 controls 和 matrix 均复测通过。这两份诊断只记录中间态。

## 复跑与回退

原机在工作根执行以下命令。依赖 git、Bash、Node 24.24.0、Python 3.12、Playwright 1.62.0、Pillow 13.0.0 和现有 Chromium。无需下载。完整复跑创建单独临时目录，打印路径并保留日志。仅查重包时执行 rebuild.sh，传 SOUND checkout 及新建空目录。

```bash
D="<absolute path to this archive>"
(cd "$D" && sha256sum -c SHA256SUMS)
export CHROME="<absolute path to your Chromium executable>"
bash "$D/replay/run.sh" "<exact SOUND tree checkout>"
```

`BASE` 和 `TREE` 记录树对象，不依赖 HEAD 提交。只对独立干净副本使用 `git apply --check --index` 和 `git apply --index`，分别传 `forward.patch` 或候选上的 `reverse.patch`。在相应树根用 `O=已有输出目录 node --experimental-vm-modules /绝对路径/replay/pack.mjs` 重包。`replay/vw-creative-touch-edge.py`、`replay/vw-creative-touch-confirm.py` 为根原脚本副本，前者进入自动验收，后者保留供对照。音频、五材质及倾斜脚本复用了 SOUND 的测试。

未验证实体手机、原生 GPU、真人手感、扬声器听感、其他浏览器或线上运行。软件渲染和非零 PCM 只支持上述限定环境下的结论。交根与 Sol 独验，未替代独验或合入。
