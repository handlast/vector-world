# 街角工坊 · 影格街区联合候选

提交 Dot 独审。DISPLAY_ONLY。默认仍是原版城市。双击 `out/Vector-World-Corner.html`，在支持 WebGL 2 和 import maps 的浏览器打开「街区」，选「街面视角」和「中性晴日」，再从「风格」切换到「影格街区」。换「温暖斜阳」看同机位楼体与摊位。回全景后拖动空白处、滚轮拉远，在地面放墙板并换材料。输入 17 或 23，按「生成」。切风格始终使用已提交的种子。未提交输入留在框里，刷新仍重置，无新增保存。

手动复核用 `COMPARE.html`。左原版、右影格，滑杆仅裁显 PNG。画布与菜单分开记录。手建摊位在街面占据较大前景，原路口边界、简化影图和暗部仍可见。这批只验证原风格能否用于当前编辑器，视觉质量留给独审。

## 指纹与增量

- 原光照档案指向 7908fc68d0804534302db394116681950f7cedca 的 archives/verified-tools/CREATIVE-LOOKDEV-1。实际增量基树为复制工作区的暂存树 `0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4`，请勿直接对 HEAD b5e465af9512bf544644943ecb5bed64e773e918 贴补丁。
- ART-GRAMMAR-1 采用本地 60b086bf24ee2de539083231789032951184d3bb，树 `9c7ac29492ce8518ccd5242b0c2521561c07c578`。未读取远端。候选树 `f83c2e6cec32bd2d48730b8c4691e78e05582627`，11 个文件。无新提交、无生产参数变更、未归档或发布。
- `evidence/conflict.log` 记录七路径原补丁在 grammar:219 和 render:40 的失败。仅在副本对 ART 源逆用原补丁还原共同文件，再以 git merge-file 三方合并 grammar，保留现有高度和标签。art、district、streetscape 取自原 ART，bake、光照、预设、材质、手建事务和独立城市页保持当前版本。原艺术测试只把 createPreviewCity 导入为 createCity，30 栋结果与未改动的原树对照。
- 仅 createPreviewCity 接受显式自有 art。createCity 不读取 art，默认和回退仍走旧逻辑。预览按 planDistrict → generateBuilding → buildStreetscape → bakeSector 生成。影格不混用 stock 的高度、信标规则和标签签发。VW-605 只对真实 stock 原件有效，源码变更导致来源版本随之改变。无旧票据兼容或 R3 固定源声明。
- 街角 UI 新风格与换种子共用预构建和材质检查。新风格先校验再切换，重新借用新城市的静态材质，玻璃保留独立透明材质。旧城市清理异常发生在风格提交后时报告警告，不能据此保证故障时资源释放完整。旧换种子分支的提交顺序未改。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| art.patch（仅作来源核验） |35195|e0845e1a2f5cbe693ec784b78c54fcd85cd42112cc7d2f2445cbd712cccd05c7|
| baseline.html |1481776|b836d641168ffa42a458c20539c16276c9bb0b9c8d5ee4c58f31c1071bbc605e|
| out/forward.patch |46275|983c8c0bd0892cd657a81349b96fab98a5f41bab1f5760e7a9bedab075574eb9|
| out/reverse.patch |46320|0029df5722a67aca6d150590e2227dd30f06338c527f08e56cc1a1904b04b8ee|
| out/Vector-World-Corner.html |1498068|915865bcfeb8442d775608bdb1e0c070446bcb55f841d0a47ee057f64567013f|

## 实测与对照

Node 24.24.0。独立解包正、逆、再正各过 git apply --check --index、树比对与 HTML 重包 cmp。原 33 模块，候选 34 模块，复验 32/32。见 evidence/roundtrip.log。原树艺术测试集 17/17。当前树城市及适配回归 72/72，含原光照 11、艺术 5、预览隔离 4。独立复跑子集不叠加计数。VW-588 和 590 通过，VW-605 52/52，原材料 15/15，手建、倾斜、厚度、建议、事务 26/26。见 art-original、city、ported、test_vw_*、material、regression 和 preview 日志。

| 种子 | 原版源件 → 影格源件 | 原版楼体顶点 → 影格楼体顶点 |
|---:|---:|---:|
|11|3123 → 2661|74952 → 63864|
|17|3819 → 3193|91656 → 76632|
|23|3348 → 2920|80352 → 70080|

evidence/six.json 含每种角色计数、构件 ID 与角色联合哈希、完整城市源、每街块 ranges、五个顶点属性、索引和实际逐三角成员映射。逐三角回查 memberAt。原版与原光照树、影格与原 ART 分别同环境精确。首轮跨环境比对种子 17 原始 JSON 不同，逐字段定位为 treeCanopies[14].pos[0]，Chromium 为 9.262168143898668，Node 为 9.26216814389867。原两棵树及候选均如此。改为浏览器内独立加载对应原版代码逐字节对照，不用公差替代同环境源检验。楼体实际六缓冲仍逐块与 Node 一致。见 compare-source.log 和 browser-source.json。这个数值差不代表已处理 643。

Chromium 158.0.8127.0，ANGLE SwiftShader，WebGL2。桌面 1120×740，模拟触屏 430×900，DPR 1。file:// 单文件打开，限制外部请求并记录错误。画布 PNG 为原场景原机位即时重绘读取，UI PNG 为整页截图。原光照与候选默认全景、街面逐像素相同。街面按键选档，模拟触屏使用 tap 与 Playwright select_option，非真机原生选择器验收。触屏放置草稿跨风格往返，预览与确认结果一致并可撤销。见 lighting.log、desk.log、touch.log、*-events.json。人工路线可从 terrace-menu.png 和 touch-menu.png 查看。

桌面街面 A1 原版、B 影格、页内返回、全新 Chromium A2。种子 11、17、23 原版 A1 与页内返回、A2 各自一致。晴日换风格分别有 171181、169151、168128 个 RGBA 像素改变，分母均为 828800。五块手建在另一机位由鼠标旋转、缩放、射线放置，改风格有 183792 个像素改变。选中玻璃框与另外 11 个非选中源件、手建缓冲、相机、选择、历史头均不随风格改变。影格从晴日切到斜阳，手建命中点 RGB 改变数为木栏 485/485、砖 661/661、预制板 651/651、金属 516/517、玻璃构法 385/385。此处按射线命中分组，透明像素包含背景。没有证明物理传光或互相投影。17 → 23 → 11 换种子回到原暖光帧。另验编辑宽度、旋转草稿、拒绝超限、撤销。详见 build.log 及 manual-*。

## 按功能核验

正反项按行为与独立风险列出，参数循环、重新执行和截图数量均不计作新功能。原套件的负例包括拒绝输入和防止数据或语义回退的实际断言。

**原艺术生成和合并的生成器**　见 art-original.log、ported.log、six.json、preview.log 与 test_vw_605.mjs.log。

- 正向检查完整开间、分组亮窗、实体退台、办公竖肋、商铺木屏与檐口、百货层板与低位招牌、住宅阳台、低层双坡实体、帷幕竖翼、按街块材质键着色、逐三角归属和 LOD 恢复。六类覆盖来自原 30 栋测试，6 栋画面不保证出现全部类型。
- 保护条件包括拒绝原型键、可强转对象、非整数种子、非安全整数、零栋、超限或小数栋数、开间过窄或过宽、非有限宽度、未支持地块艺术值、影格叠加高度覆盖、影格回调发标签、把影格地块送入权威来源、旧件标签冒领新几何。另断言标牌不得越过门楣、无屋顶大屏、构件 ID 不重复、材质语义不得与角色脱节、stock 不摄取继承风格。

**原光照与创作材料**　见 lighting.log、boundary.log、material.log、regression.log 及原测试源码。

- 光照正向检查旧三档、两套共享天空、同场恢复影图、平台太阳方向、半球光、独立实例隔离、冻结向量和清理监听器报错后的新档保留。防护包括未声明键、空选择、可强制转换对象、非完整向量、非有限颜色、零曝光、水平或竖直光向、非单位方向、烘焙抛错、缺纹理、非法 texel、提交栈冻结、旧资源别名及重复关闭。
- 材料正向检查木栏缝隙、错缝砖端块、预制板、空框、玻璃子面、构法与材质独立、局部倾斜、父件拾取、编辑后撤销、旧实体缓冲一致。防护包括未知字段、未知构法、超预算、无效缝距、非法偏移、退化几何、非法厚度、框吞孔、无效单元、直立接口误用倾斜件、过期版本、失效宿主、遮挡、非法角度、无效射线。

**街角预览接线**　见 desk.log、touch.log、build.log、fault.log、preview.log。

- 正向检查初始原版、同种子即时切换、切回原版、新种子继承风格、风格继承光照、影格下换光、带玻璃的手建重绑、触屏虚影保留、旋转草稿跨风格后提交及撤销、上下界安全种子生成。
- 保护条件包括相同选择不重建、原型键及空选择回退、草稿种子不误提交、生成途中抛错不拆旧场景、ShaderMaterial 不兼容或 uniforms 不共享时丢弃候选、提交后清理异常不假回滚、零值或前导零或非安全种子拒绝、关页后事件不再生效、旧 createCity 不读 art getter、手建几何不随城市释放。

**联合入口**　同机位原版恢复、三实际种子换风格、影格晴暖切换、手建五构法与原城市材质联用、手建跨区返回、换光后继续编辑、模拟触屏确认与撤销均有独立场景证据。核验时同时防止风格串入旧入口、机位变化、未选中源漂移、风格污染用户历史、玻璃材质解绑、旧街区残留、失败状态污染、重复关闭释放及外联。真实软件 WebGL 的可见帧与源数据分层对照。

## 复跑和回退

解压后在本地包根执行。用本机 Git、Node 24.24.0、Python 3.12、Playwright、Pillow、NumPy 与已安装 Chromium。没有网络获取步骤。replay.sh 在新目录从两个 Git 对象包恢复源码，先跑原 ART、核实补丁冲突、安装增量、重包 HTML、独立验正逆再正、复跑原回归和六栋对照。浏览器部分软件渲染较慢。原证据保留。可分别查看对应日志。

```bash
sha256sum -c SHA256SUMS
bash replay.sh cpu
CHROME=/path/to/chromium bash replay.sh
```

只复查候选树时，在包根执行下列命令。逆补丁仅用于未做后续改动的候选树。

```bash
set -eu
D=$PWD
T=$(mktemp -d "$D/review.XXXXXXXX")
cd "$T"
git init -q
git unpack-objects -q < "$D/out/base.pack"
git read-tree -u -m 0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4
git update-index --refresh
git apply --check --index "$D/out/forward.patch"
git apply --index "$D/out/forward.patch"
test "$(git write-tree)" = f83c2e6cec32bd2d48730b8c4691e78e05582627
node --test web/tests/tw-city*.test.mjs
git apply --check --index "$D/out/reverse.patch"
git apply --index "$D/out/reverse.patch"
test "$(git write-tree)" = 0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4
```

## 兼容限制

已复现 606。在原版与候选各一次，换种子时若旧街块 geometry 的 dispose 监听器抛异常，旧城市引用仍在但已脱离场景，手建已借用另一材质，提交种子仍为 11。见 fault.log 最后两行。保持既有故障状态，不将这条路径写成通过。没有承诺故障后的资源完全回收，合装 606 时必须重验独立风格分支与换种子分支的提交顺序。

643 的 10 → 30 树位漂移 WAIT。这里的 30 栋是原艺术回归，编辑器固定 6 栋，不能外推世界拓扑不变。ABC 八项返工、新 299/306、431/434/671、HOUSE-ART-2、R3 固定来源、硬件 GPU、手机真机、帧率、物理、实战与生产均未验，继续 WAIT。未来合装需重新核对共享 render、grammar、材质与影图寿命、切换异常及画面对照。无任何外部素材、新模型或远端操作。

## 旧入口与实测限制

1. 原 `browser_check_material_editor.py` 在候选独立文件上桌面及模拟触屏均通过，含 EXTRA 的实点选父件、改构法、撤销、拒绝超预算。原 `browser_check_selected_controls.py` 测试触屏顶棚、三轴尺寸、旋转、倾斜、缩放、改窗口、立柱、桌面墙板和取消。日志分别见 browser_check_material_editor.log 与 selected.log。
2. 历史 `browser_check.py` 未通过。原光照版与候选均在 N02 报 display。原脚本认为 (505,260) 被遮挡不可放置。独立诊断两边都在真实顶棚顶面 2.79 米加出第 8 件，出现动画期间可见 mesh 暂未切到新 baked 几何。保留原脚本与失败记录，见 legacy-baseline.log、legacy-checkout.log 和 diagnose.log。
3. 历史 `browser_check_ghost.py` 要求选材料后虚影消失。当前材料版沿用上次锚点，实际从错缝砖变为空金属框，板数据不变。见 ghost-base.log、browser_check_ghost.log 与 diagnose.log。未修改历史测试或玩家虚影语义。
4. 触屏测试中原生下拉控件用触点打开并用 select_option 设值，change 为自动事件。另试直接用页面坐标点浮层第二行，事件落到下方 seed 输入，未选中。见 touch-select.log、touch-popup-1.png 与 native-events.json。该次未通过，不能据此推断手机系统弹窗的行为。纯触点完成系统选择仍 WAIT。实际触点打开菜单、放置、确认、撤销分别可见 touch-events.json。
5. 补测触点打开风格下拉框，键盘 End 或 Home 加 Enter 在弹窗内确认，影格及切回原版均产生浏览器可信 change 事件，源和缓冲通过。见 touch-key.log 与 tap-key-events.json。此项为模拟触屏加键盘。原选中件控制套件桌面及模拟触屏通过，见 selected/evidence.json。原虚影脚本有一次截图等待超时，重跑后得到上列可复现的断言失败，见 ghost-timeout.log。
6. 上述重放脚本的 CPU 路径已在独立对象包执行，浏览器各脚本在同一份候选 HTML 上分项执行。历史脚本已知失败会在日志标明。可额外单跑 `python touch-select.py` 复查纯坐标点击失败。PNG 对照页已在离线 Chromium 中逐项检查图片解码。打包文件中的 SHA256SUMS 用于校验内容，未包括自身。
