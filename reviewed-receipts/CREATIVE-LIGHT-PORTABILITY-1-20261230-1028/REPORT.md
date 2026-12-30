# CREATIVE-LIGHT-PORTABILITY-1

2026-12-30 北京时间。独立候选，限定 CRAFT-2 上的 B30-01。未改产品 main，未推分支。离线试玩文件为 Corner.html。

| 项目 | 标识 |
|---|---|
| BASE | 754fd43538a82a850921c900cc053cf67258cbfd |
| TREE | 6362b1f97723a99bd49b27b1a6cd4b782876c7af |
| 正向 SHA256 | e822dc2b64f2b9b7ec51c8a970ada3a783f93e619ec1760cac8c9b2243129533 |
| 逆向 SHA256 | 13460a4ac0e7575f7f6a615293111095cee2633c1d8f53016cc381e92a46f6f2 |
| Corner.html SHA256 | 7a57b70bcb9c4758a32448d81f8c3fd794d9343c8b687e1f72b405363e732fd7 |
| A1 和 A2 HTML SHA256 | 8ed1aef426a366210faf0e441e5484d9dedd76115d6d5f07ec937c62c3787ddd |

## 修改和边界

GLSL ES 的 smoothstep 在 edge0 >= edge1 时结果未定义。五处改为低边在先，取一减去递增曲线，明确表达原有递减意图。旧驱动输出未受规范保证。本次不承诺各设备逐位相同。保留变量符号、曲线区间、外部乘数和括号，未调整光照比例、阴影、材质、界面和玩家默认 cel_crisp。

| web/tw-buildings/city/shaders.mjs 行号 | 内容 | 升序区间 | 输入 |
|---|---|---|---|
| 26 | 非共享天空地平线分支 | [-0.35, 0] | y，原共享分支的 -y 不变 |
| 77 | 近地面衰减 | [0, 2.4] | wp.y |
| 238 | 混凝土近地面污迹 | [0.2, 2.2] | wp.y |
| 336 | 触觉铺装凸点 | [0.18, 0.34] | length(f) |
| 850 | 星空点亮斑 | [0, 0.55] | length(fract(q)-.5) |

changes.log 仅上述文件 5 增 5 删。replay.log 记录独立副本正向、逆向、再正向。objects.log 记录三次打包。A1 与原 CRAFT-2 离线包字节相同。A2 从逆补丁恢复的源重新生成，B 再次正向打包也与首次 B 字节一致。

前置来自 handlast/vector-world 58d7a69a4fbb652f8761da8fb2ec0aae4c1f05cf 的 reviewed-receipts/helium-20261230-1020-b30/0001。H7 目录内为原件解析出的原始扫描器与测试，只用于验收，未进入产品树或 HTML。没有并入 B30 其他辅助模块。

## 实测

- 原版、修复、还原的常量反序或同边命中分别为 5、0、5。扫描器覆盖其正则可识别的十进制常量，不能排除动态参数、宏、表达式或其他 GLSL 可移植性问题。
- B30-01 原测试 8 正 12 反全过。curves.json 对照源文件逐行确认替换，5 条曲线共 35 个外域、端点、四分点及中点样本，输出依次为 1、1、0.84375、0.5、0.15625、0、0。另验 6,405 个 CPU 样本，独立递减三次多项式误差上限 4.45e-16。该误差是 JavaScript 双精度结果。
- Node 24.24.0 在实际修复树上运行 CRAFT-2 全量 475/475，其中仓库跟踪部分独立复跑 449/449，另含两份原 R2 测试的 26 项。世界锚及木端等补充用例 14/14。详见 craft.log、tracked.log、world.log、H7.log。
- 三个独立 Chromium 158.0.8127.0 进程依次载入 A1、B、A2，使用 ANGLE Vulkan SwiftShader 软件 WebGL2。每次从默认摊位的光照菜单切换，摄像机、底色、时间、账本和材质设置逐组核对。街景先按日、暮、夜拍摄，再拍共享天空中性晴日和温暖斜阳。五材质行用原应用 board.previewCreateBatch 在诊断阶段一次添加木、砖、水泥、金属和两片非相交玻璃，统一底色 0xb08b68。保留玩家 HTML 默认场景，未内置测试件。
- A1/、B/、A2/ 分别含 8 张 WebGL2 画布直读 PNG 和 result.json。每帧检查真实着色器 COMPILE_STATUS、程序 LINK_STATUS，逐行核对 WebGL 返回的片元源码是否匹配对应补丁。街景 7 个程序、材质行 8 个程序，共 24 帧均通过，无 GL 错误、页面错误或外部请求。编译成功不等于逐片元证明所有分支都被执行。
- 每帧 544×340，逐像素比较 RGBA。A1 与 A2 全部相同。B 与两个 A 的差异都只有共享天空中性晴日街景零基坐标 (330,208) 的蓝色通道，RGBA 从 (65,96,110,255) 变为 (65,96,109,255)。另外七组完全相同。详见 comparison.json。没有发现明显的视觉改变，未以调色掩盖数值差异。

原生硬件和跨厂商 GPU 验证为 WAIT。该修复移除了五处已知未定义调用，不构成完整着色器可移植性证明或体积感、美术、性能改善结论。

## 本机复跑

在新复制的 CRAFT-2 精确基线根目录运行。原重建仓库缺少无关对象，部分索引用 --missing-ok。完整仓库可以用普通 git write-tree。测试资料留在产品树外。默认使用本机安装的 Chromium、Python Playwright、NumPy 与 Pillow。复跑图片与日志写入临时副本，保留原证据。

~~~bash
set -eu
R=/workspace/scratch/47c84ac6d5b2/vw-astra-light-1023/receipt
(cd "$R" && sha256sum -c SHA256SUMS)
D=$(mktemp -d)
cp -a "$R/." "$D/"
S=web/tw-buildings/city/shaders.mjs
test "$(git write-tree --missing-ok)" = "$(cat "$D/BASE")"
cp "$S" "$D/A1.mjs"
node --experimental-vm-modules "$D/pack.mjs" "$D/A1.html"
git apply "$D/forward.patch"
git apply --cached "$D/forward.patch"
test "$(git write-tree --missing-ok)" = "$(cat "$D/TREE")"
node --experimental-vm-modules "$D/pack.mjs" "$D/B.html"
cmp "$D/B.html" "$R/Corner.html"
git apply "$D/reverse.patch"
git apply --cached "$D/reverse.patch"
test "$(git write-tree --missing-ok)" = "$(cat "$D/BASE")"
cp "$S" "$D/A2.mjs"
node --experimental-vm-modules "$D/pack.mjs" "$D/A2.html"
cmp "$D/A1.html" "$D/A2.html"
git apply "$D/forward.patch"
git apply --cached "$D/forward.patch"
test "$(git write-tree --missing-ok)" = "$(cat "$D/TREE")"
node "$D/curves.mjs" "$D/A1.mjs" "$S" "$D/A2.mjs"
node --test "$D"/H7/*.test.mjs
cp -n "$D"/r2-supplement/*.mjs tools/creative_corner/
node --import "$D/three-hook.mjs" --test tools/creative_corner/*.test.mjs
node --import "$D/three-hook.mjs" --test "$D/world.test.mjs"
cd "$D"
for n in A1 B A2; do python3 visual.py "$n" "$n.html"; done
python3 compare.py
python3 ui.py
python3 verify_irregular.py human
python3 craft-visual.py craft-visual
~~~

## 原 CRAFT-2 入口补充回归

ui.json、human.json 和 craft-visual/result.json 均为本候选 Corner.html 重新运行，三个脚本全部 complete=true。默认木材、清漆、刨光及还原通过，拖移松手的独立射线误差 0 米。按 W 平移时继续拖绘，提交与撤销通过。非匀速连续两笔先从 7 到 15 再到 16 件，两次普通撤销依次恢复到 15 和 7 件，六组几何缓冲哈希一致。未将第二笔之后的无效起点当作有效越界拖拽验证。

原 23 帧玻璃及程序纹理 × 宏观光阶脚本单独复跑通过。日、暮、夜贡献掩模为 14383、14384、14384 像素，诊断模式复原三组均为 0，2×2 恢复同样为 0。与前一轮 CRAFT-2 留存的 23 帧对比，只有中性晴日街景和 factor-00 两帧各有一个像素变化 1 级，见 craft-comparison.json。该脚本将共享天空中性晴日命名为 street-day，对应本次三轮独立验收的 street-clear。没有把两个实验混为同一组。
