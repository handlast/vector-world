# 街角工坊 · 首轮试玩候选

先打开 [Vector-World-Corner.html](Vector-World-Corner.html)，详见 [试玩说明](PLAY.md) 和 [初始实拍](file/start.png)。独立离线页面，可拖动环视和切换到街面机位。第一人称自由移动、角色和保存还未接入。

## 来源与边界

- handlast/vector-world 本地 Git 精确提交 c24d267347167d932f0bc8b84139ff7ddfd53852，起点树 031f1e56c44b5c59385326641c1f3e8a7841e388。
- 采用上一阶段已校验的 [合装归档](https://github.com/handlast/vector-world/tree/6d02fe09e13c43eb79245e3866443f9b7091c061/archives/verified-tools/CONSOLIDATED-MAIN-CHAINS-1) 同一正向补丁，SHA256 aedb8517bb5a3fbdd44f004ab9b95e5e98e9c20792e40cc582185a21869115b6。应用后精确起始树 926cd4e7fc78a058d4e16bbdd77a4cca14620be9。
- 本轮增量仅增加 tools/creative_corner 下的 index.html、app.mjs、README.md 和 browser_check.py。最终树 ae5528119e288117b0ba4f15cf2ad48741d2ab6d。原页面、主线、旧测试、引擎与其他玩法均未改动，没有远端操作。
- 依 [分工](https://github.com/handlast/agent-briefs/blob/ef59b60227a4758b310a419dd970e9c27bbd4389/batches/helium-first-person-creative-demo-20261228-1810.md) 保留原模块所有权。现成 fps_controls.js 依赖其他玩法，本轮直接复用 Three OrbitControls，不启用锁鼠、WASD 或角色。未加载不同基线 ART 和 LOOKDEV，也未叠装在途或 REVISE 成果。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| Vector-World-Corner.html | 1326355 | 6c675b4b09276b0a4f8fe61457e9715dd0a3fb3f407116a7fe19c111a8f82b39 |
| forward.patch | 37773 | a7f0889f444c89eb70cc2f3e818aae33c05c9afb1c95906b07f0e28bc7d52963 |
| reverse.patch | 37789 | 72c4dacb04e70254d0e5c263ff26696b5e48d8691b3a0596bb20c5cb80b74d44 |

## 实际试玩路径与判据

Chromium 158.0.8127.0、Three r180、WebGL 2、ANGLE Vulkan SwiftShader、1280 × 800、DPR 1。对 [本地 HTTP](http/evidence.json) 和 [单文件](file/evidence.json) 两个正常入口分别从头执行相同 50 项检查，各通过 13 正、17 反、联合 10 正和 10 反。未把两次运行累计为不同用例。两次均无页面错误及外网请求。证据中的请求为 file 或回环 HTTP，内嵌 data 模块不计。真实浏览器自动化产生可信点击、按键和输入。本轮没有真人或原生 GPU 结论。

- 选择顶棚，取消错误放置，在网格坐标约 (3.0212, -0.1685) 放置 1.8 × 1.8 × 0.18 米墙板，点击切换并重新点选，柜台等七个原件的面归属和索引顶点数据保持一致。
- [A1 陶砖](file/A1.png) → [B 金属](file/B.png) → [A2 撤销](file/A2.png)，版本 8 → 9 → 10。观察者独立从实际 Mesh 读位置、法线、aCol、aUv、aSem、有效 index，并由烘焙器 memberAt 逐面取得第七通道。按每个真实 id 复查索引与属性散列。相机世界/投影矩阵、未选构件、街区批次保持一致。两次实测全画布均有 42964 像素随换材变化，撤销后零像素差，七通道散列全等。
- 首轮截图裁区受到提示阴影的 19 个像素干扰，正式证据保留带界面原图及仅隐藏 HTML 覆盖层的整幅 1280 × 800 画布。A1-canvas.png 和 A2-canvas.png 的 SHA256 均为 f3aa8320d0949f00169e0c218c91d862e7f9cfc9cb5bee9460f9d6ca55a61f41，B-canvas.png 为 01ebc1b54648ed0e359a037a7aa8449d0c1b0786c5c6fb8e347c04f5ed5fdd39。没有修图、交换机位或重新造 A2。
- 撤销后从 0.18 加厚至 [0.72 米](file/thickness.png)，角色、颜色与未选件保持。再改宽 2.5、高 2.25。原事务高度读回 2.2499999999999996，尺寸比较使用 1e-12 m 绝对误差，撤销、缓冲与像素仍严格比较。街区 11 → [17](file/seed17.png) → 11 真实重烘、手建不变，街区批次回到原值。切 [街面机位](file/street.png)、拖动旋转、键盘与按钮撤销、再编辑后关闭重载。
- 直接事务反例只用于页面无法输入的非法角色、混入字段、跨宿主、旧版本、废弃草稿、旧撤销凭证、错误锚、未知字段和退役 ID。检查替换与关闭时实际几何释放事件。原始结果见 [file 日志](file/results.log)、[HTTP 日志](http/results.log)。[额外窗口失焦试验](focus.log) 中无头浏览器切换标签后原窗口仍报告有焦点，未观察到 window blur，故失焦取消实际表现 WAIT。Esc 和输入框快捷键互斥已验。没有指针锁流程。
- 原回归使用 Node v24.24.0，编辑 65/65、接缝 61/61、其余 45 份脚本成功、合装联合 33/33。原手势浏览器真实输入和像素回退也通过，见 old-browser.log。系统 chromium 包装器缺实际二进制，使用本机已有 Chromium 与 SwiftShader。未下载外部依赖。
- 单文件 25 个模块来自候选源码和仓内 Three，使用静态 import map，保留两份许可证。在第二个独立 Git 副本，重复安装被拒，重建 HTML 与交付逐字节相等，逆向先回合装树，再用原合装逆向回主线树并核对干净。见 [回退记录](roundtrip.log)。

## 颜色与浏览器加载复查

仓根服务从 tools/creative_corner/ 进入，不从 web 子目录提供服务。单文件不需要 HTTP 服务。仅使用已验浏览器模块，未导入含 node:fs 的预览总入口，也未临时删除导入或绕开检查。街景由 createCity 的原城市着色器消费，手建使用真实 bake 的 aCol 作为标准 color 属性的同一引用，MeshStandardMaterial 开启 vertexColors。每次状态读取核对引用身份。两种入口都在墙板内同一点 (776, 515) 读取到 RGB (162, 77, 56) → (58, 86, 80) → (162, 77, 56)。这里只显示角色烘焙色与光照，未实现每种材质单独的 PBR 反射模型。未引入 Helium 的待修包。

## 从仓库安装与复查

普通试玩无需此节。以下 Bash 在独立副本中运行。D 是本包绝对路径，C 是合装包绝对路径，SRC 是持有上述主线提交的本地克隆。

```bash
set -eu
(cd "$D" && sha256sum -c SHA256SUMS)
(cd "$C" && sha256sum -c SHA256SUMS)
git clone --no-checkout --no-hardlinks "$SRC" corner-check
cd corner-check
git checkout --detach c24d267347167d932f0bc8b84139ff7ddfd53852
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
git apply --index "$C/forward.patch"
test "$(git write-tree)" = 926cd4e7fc78a058d4e16bbdd77a4cca14620be9
git apply --index --check "$D/forward.patch"
git apply --index "$D/forward.patch"
git diff --cached --check
test "$(git write-tree)" = "$(cat "$D/TREE")"
# Node 24 下重建单文件，独立输出目录
tmp=$(mktemp -d)
O="$tmp" node --no-warnings --experimental-vm-modules "$D/pack.mjs"
cmp "$tmp/Vector-World-Corner.html" "$D/Vector-World-Corner.html"
# CHROME 指向本机 Chromium，浏览器复跑依赖 Playwright 和 Pillow
EVIDENCE="$tmp/http" python -B tools/creative_corner/browser_check.py
CORNER_HTML="$D/Vector-World-Corner.html" EVIDENCE="$tmp/file" python -B tools/creative_corner/browser_check.py
python -B tools/editor_gesture/browser_check.py
# 依 C/GUIDE.md 的复跑段执行全部原 Node 测试，仍从本副本仓根运行
```

回退时先确认没有后续编辑或未跟踪文件。只希望退到合装树可在第一份逆补丁后停止。

```bash
set -eu
git diff --quiet
test -z "$(git ls-files --others --exclude-standard)"
test "$(git write-tree)" = "$(cat "$D/TREE")"
git apply --index --check "$D/reverse.patch"
git apply --index "$D/reverse.patch"
test "$(git write-tree)" = 926cd4e7fc78a058d4e16bbdd77a4cca14620be9
git apply --index "$C/reverse.patch"
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
test -z "$(git status --porcelain)"
```

**未覆盖**　正式第一人称漫游、花枝鼠、建造碰撞与开洞、重做、存档、其他风格、坡地、原生 GPU、联机和其他玩法。页面保留拖动观察及本次会话内的撤销。仅供所有者本地试玩和反馈。
