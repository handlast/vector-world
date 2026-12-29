# CREATIVE-MATERIAL-CRAFT-2 · B21 与 B22 联合验收

北京时间 2026-12-29。正式候选只取本目录 compat。源副本在相邻 compat-lane。上层和其他子目录内早期实验、图片、HTML、日志都不属于本候选。没有改动产品 main 或推送。没有合入几何噪声、新的接触阴影、倒角、厚度变化或其他探索。

- BASE 79bb1d5dfa0ee27a29c9c4fd9815f972a6f23017
- TREE 754fd43538a82a850921c900cc053cf67258cbfd
- 正逆再正见 compat-verify.log。另以原始重建目录新复制的 compat-lane，独立应用正向补丁到文件和索引，再生成 verify.html 与 Corner.html 字节一致。仓库为部分重建，缺少无关对象，写树用 --missing-ok。完整仓库可直接 git write-tree。
- 补丁和 HTML 的 SHA256 见 SHA256SUMS。直接用 Chromium 打开 Corner.html。左上精确尺寸内可切换木材工艺，右上街区内可切换光照。玩家风格仍固定暖色手绘。诊断模式不增加玩家入口。
- B21 的夜景与天空、冷暖色阶、选中件按帧合并预览与松手同步刷新均保留。预览异常进入取消路径。B22 仅在木材编码端面，保留清漆 1 与刨光 2。世界锚定按实际木件基向量投影世界坐标，端面以倾角和木纤维方向判定。B21 玻璃保留一条反射带、边缘反射与软高光开关，采用 B22 夜间 0.42 增益下限、0.32 洗色和 0.88 透明度上限。没有叠第二层玻璃。app.mjs 未改，变更清单见 changes.txt。
- 合并前 pre.log 共 475 项，其中 10 项失败，含原木材 4 项合约和两套玻璃实现不一致的 6 项。原测试逐项保留，旧木材断言改为 3 工艺、缺省端面位为假、实木板 8 个端面顶点、非端面编码一致。两套玻璃断言对齐同一实现。compat.log 显示 475 通过，包含 R2 目录预存的两个未跟踪测试文件，共 26 项，复跑用 r2-supplement。原补丁测试中源码规则、数值镜像及固定文字不能代替 GPU 证据。
- world-probe.mjs 实测 B22 单包在 world 模式 X 和 Y 两次都没有标出端面。result-world.json 在 yaw=.59、tilt=-.42 下，X 端面 3 与 5，Y 端面 2 与 4，沿纤维的 U 增量分别为 2.43 与 1.65 米。r2-world.json、b22-world.json 供对照。world.test.mjs 另验每顶点、轴向投影、非木与原 room 不覆盖、真实移动与撤销。厚度在本候选依旧统一。

## 复核

下列命令在新复制的 R2 根目录运行。若使用已应用的 compat-lane，跳过前三条应用与树校验。测试补充文件仅在两个同名文件不存在时复制到隔离目录。

~~~bash
C=/workspace/scratch/47c84ac6d5b2/vw-astra-craft-2245/compat
git apply "$C/forward.patch"
git apply --cached "$C/forward.patch"
test "$(git write-tree --missing-ok)" = "$(cat "$C/TREE")"
cp -n "$C"/r2-supplement/*.mjs tools/creative_corner/
node --import "$C/three-hook.mjs" --test tools/creative_corner/*.test.mjs
node --import "$C/three-hook.mjs" --test "$C/world.test.mjs"
node --import "$C/three-hook.mjs" "$C/world-probe.mjs"
node --experimental-vm-modules "$C/pack.mjs" /tmp/check-corner.html
cmp /tmp/check-corner.html "$C/Corner.html"
(cd "$C" && sha256sum -c SHA256SUMS)
git apply "$C/reverse.patch"
git apply --cached "$C/reverse.patch"
test "$(git write-tree --missing-ok)" = "$(cat "$C/BASE")"
~~~

浏览器脚本用本机已有的 Python Playwright、Pillow、NumPy 和同一工作区的 Chromium + SwiftShader。为保留原报告，请复制整个 compat 后跑 python3 verify_irregular.py human、python3 ui.py、python3 visual.py。verify_closure.py closure 是可选补测脚本。视觉脚本从真实默认街景开始，经光照菜单切换。五材质行由诊断脚本通过应用原始 board.previewCreateBatch 创建，统一底色 0xb08b68，透明部分是前后分离的两片玻璃。相同相机直接读取真实 WebGL2 帧。贡献掩模基于同机位显示玻璃与隐藏玻璃的差异，A/B/A 通过原手绘、诊断写实、恢复手绘比较。真实 2×2 的两个开关为 procTex 与 macroBands，其他参数固定。未做真机、硬件 GPU、相交透明体、生产发布或美术通过认定。

## 验收范围与观察

独立从已应用的 compat-lane 按 tracked-tests.txt 重跑仓库跟踪测试，449/449 通过。补充的 world.test.mjs 为 6 正 8 反，14/14 通过。真实 UI 和 R2 非匀速双笔均 complete=true，逐步记录见 EVIDENCE.md、ui.json、human.json。UI 选中件最后一个 pointermove 为 (521,418)，直接在 (565,426) 松开。提交与按最终坐标单独计算的拖移平面交点一致。W 在拖绘中实测，A、S、D 未逐键实机复跑。闭环、越界和触摸脚本仅作为复跑资料，本正式候选未计该脚本成绩。

图像为 544×340 的 WebGL2 画布直接读取。visual/ 下 street 是默认摊位与街区，row 从左至右为木、砖、水泥、金属与玻璃，detail 为木砖近景。白天实图能辨认木件方向和侧面厚度，材料行的砖与水泥在相同底色下仍接近，部分砖缝偏亮，木纹还显重复，侧面与正面明度差不足。透明玻璃正面较淡。体积感和温馨手绘风美术目标尚未达标。程序纹理 × 宏观光阶为本次实测矩阵，代码内参数 spec 对应 macroBands，uAblate.z 是实际读回的开关，uAblate.w 保持 1。未以其他候选像素填补缺项。没有对照项目美术资产。

## 最终结果

浏览器三项在本目录 Corner.html 上均 complete=true。visual/result.json 共 23 帧，所有已链接程序状态有效，GL、页面错误和外部请求均为零。双层非相交玻璃的日、暮、夜贡献区分别为 14,383、14,384、14,384 像素，其中手绘与诊断写实的可见贡献变化为 10,757、9,160、9,219 像素；受遮挡背景及混合透明度影响，不能把它解读为纯玻璃材质独立色差。三次恢复比较以及 2×2 复原均为 0。两片在实际 onBeforeRender 中按相机空间 z 为 -6.414、-5.995 米的顺序绘制。光照变化期间账本保持修订 8、构件 13。详见 EVIDENCE.md。原生 GPU 和美术目标保持 WAIT。
