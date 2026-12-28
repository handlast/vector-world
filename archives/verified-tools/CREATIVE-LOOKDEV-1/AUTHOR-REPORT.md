# 街角工坊 · 城市光照联合候选

仅供 Dot 独立复查。范围为创作编辑器 DISPLAY_ONLY。未改生产 main、远端、权威几何、碰撞、存档、构法、材质源、门窗、屋顶、触控逻辑或玩法。无网络下载、付费素材、归档或发布。环境技能目录无另名“软件工程”的条目，已读本树 AGENTS、vector-world-proof、研发工具索引和游戏设计准则。

## 试玩

双击 `out/Vector-World-Corner.html`，浏览器需支持 WebGL2 与 import maps。打开右上「街区」→「光照」。在默认全景先用下方「墙板」和材料按钮，把几块墙放在空地上，再选中性晴日或温暖斜阳。拖动空白区观察影子，滚轮缩放。街面按钮适合看城市窗格和摊位背板。更换种子保留手建板与光照。刷新仍按原编辑器规则重置，没有新增保存。画面见 evidence/menu.png、build-ui.png、street-A1.png、street-B.png、build-A1.png 和 build-B.png。截图之外有完整脚本、原始 PNG 与每帧 JSON。

## 输入与最小兼容

- 材料版复制后执行 git update-index --refresh，HEAD 是 b5e465af9512bf544644943ecb5bed64e773e918，真实基线是**含暂存修改的树** 920122362fa9f41b30566ab04b8d01d2e365eba9。不要对 HEAD 直接贴补丁。材料版重新打包的 31 模块 1469594 字节与原交付 HTML 用 cmp 一致。
- 原 LOOKDEV 正向 28478 字节 6b54b78e1823af2103e9e879e56102744e761a3759ca9325c2729a2d8daea773，逆向 28490 字节 73729828dd040bcb164425a28ea7f17b752068559c2a1a59676d57ece8d28bdb。单独逆回 9c7ac29492ce8518ccd5242b0c2521561c07c578 再正向回 7d4d30569a7fb7013b6dd93dbc3868e212107feb，原 68/68 通过。没有移植该基线的 ART 生成及 terrace 选项。未重制 Helium 前置。
- 对材料树直接应用原包在 web/tw-buildings/city/app.mjs:6、render.mjs:41 失败，见 evidence/conflict.log。原因是原显示页依赖 checkDistrictArt，原 createCity 参数含 art。保留当前城市页、两参数 planDistrict 和原 createCity 选档/回退。只在共享渲染器增加显式 createPreviewCity 入口，走原 applyPresetAtomic。preview.mjs、preset-tx.mjs、shaders.mjs 与已验 LOOKDEV 逐字节相同，原光照测试仅改导入别名。共享着色器在旧入口 uSharedSky 为 0。其他运行时未接入新选择器。修改共九个文件，包括两份说明和一份测试。
- 最初平台灯位 [5,9,4] 和城市 day 的太阳向量不同。因此「原版」仅恢复完全相同的原灯位、颜色、强度与 day，其他五档（含白天）以预设方向乘原灯距、线性日光颜色和强度 1、半球天色地色和 ambI 驱动既有 Three 灯。先提交城市，再更新平台，不另烘第二张城市影图。白天与原版往返只改平台灯。城市和不透明手建共享同一个 ShaderMaterial 及 uniforms，原天空、雾、亮窗与反射均由原路径处理。共享天空仅新两档启用。
- 玻璃为真实子面片使用旧 MeshStandardMaterial，透明度 0.30，随上述两盏灯变化，不使用城市解析天空反射。没有折射、邻楼镜像、玻璃物理透影或统一色调映射。平台仍用 1024² Three 阴影，编辑器城市为 6 栋 512² 体块影图。方向同步不等于互相投影。手建未写入城市影图，城市不向独立平台投射细节。原版特意保留旧方向差异。新档会使平台偏灰或偏暗，背光木材和细框有时仍暗，远街边界与粗投影仍可见。无新增阴影、光反或表面算法。

## 独立复跑与撤销

```bash
# 包根。使用 Node 24.24、Python 3.12、Playwright、Pillow、NumPy 和现有 Chromium
sha256sum -c SHA256SUMS
bash replay.sh cpu
CHROME=/path/to/chromium bash replay.sh
```

replay.sh 用 out/base.pack、out/look.pack 在新的 check.* 目录还原两棵独立树，无需远端，核原始冲突、逆正树、原测试、HTML、几何及浏览器。cpu 参数停在浏览器之前。可在工作目录分别执行 bash node-tests.sh、bash geometry.sh、bash roundtrip.sh。完整浏览器顺序为 python common.py、python lighting.py、python reflection.py、python joint.py、python pixels.py、python warm-ui.py、bash original-ui.sh。原证据目录保留不覆盖。两套源树已独立存为 Git 对象包，无提交历史或远端配置。包外现成目录 baseline、look-source、checkout 分别为原材料树、原光照树和联合候选，checkout 的暂存差异相对 HEAD 包含原材料版，务必用基树计算增量。

```bash
# 在新空目录执行。P 为交付目录绝对路径
git init -q
git unpack-objects -q < "$P/out/base.pack"
git read-tree -u -m 920122362fa9f41b30566ab04b8d01d2e365eba9
git update-index --refresh
git write-tree
git apply --check --index "$P/out/forward.patch"
git apply --index "$P/out/forward.patch"
git write-tree   # 0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4
node --test web/tests/tw-city-lookdev.test.mjs
git apply --check --index "$P/out/reverse.patch"
git apply --index "$P/out/reverse.patch"
git write-tree   # 920122362fa9f41b30566ab04b8d01d2e365eba9
```

独立副本实跑正、逆、再正向，三次 --check --index 均通过，git diff --cached --check 相对基树无异常，复打 33 模块 HTML 与交付件 cmp 一致，11/11 再通过。见 evidence/roundtrip.log。若放弃，直接弃独立副本或在上述精确候选树逆回，不将逆补丁用于含并行改动的树。

| 交付文件 | 字节 | SHA256 |
|---|---:|---|
| out/forward.patch | 29227 | bfa3b17936dfd1c8aa03cf716c9ae92af759632551c6e9a2d42e371094e6c704 |
| out/reverse.patch | 29236 | 36ab6dea5e369dc31ac6f1e41f41ced9df8c8ce2bb9df4ee931dfde45dbff537 |
| out/Vector-World-Corner.html | 1481776 | b836d641168ffa42a458c20539c16276c9bb0b9c8d5ee4c58f31c1071bbc605e |

## 分层证据

本轮只新增编辑器显示接线。原两个模块按各自真实边界复跑，下面是可查的场景与拒绝条件。参数循环、独立重放和回退复跑不重复计为新增模块，也不将 Node 自测作浏览器证据。

**原光照模块**　evidence/look-original.log 原套件 68/68。evidence/city.log 联合树可用 63/63，差额是只有 ART 基树具备的 tw-city-art.test.mjs 五项。原包与联合树均包含 11 项真实光照契约。正向覆盖三旧两新完整 uniform 和深度影图、A/B/A 原位更新、冻结向量与父预设隔离、提交后旧图监听器抛错仍保留成功切换。拒绝或保护的独立维度包括非自有键、可强制转字符串对象、旧向量写入、零曝光、缺向量、带孔数组、越界线性色、非有限色值、不成单位长度的光向、水平光、光轴与世界上方向平行、烘焙异常、返回空、缺光基向量、非法 texel、提交记录只读、候选纹理失败清理、旧影图别名不可误释放。boundary.mjs 还以两座并存场景检查旧入口保留回退且不串色。

**原材料模块**　evidence/material.log 15/15，evidence/regression.log 26/26。正向覆盖竖栏及间隙射线、错缝及端块、预制板、空金属框、玻璃面片和框、自由角色与构法组合、局部倾斜后尺寸与撤销、旧实体六缓冲、三角形到父件拾取。反例覆盖无效构法名、未知合法标识、单件超预算、零宽单元、非法缝距、越界错缝、退化几何、直立接口误传倾斜、列数为零、分数行数、框吞没内孔、框厚超源、非法角色、填芯零厚、颜色无限值、未知字段，见原三份 *.test.mjs。旧 26 项另含创建、复制、移动和尺寸事务、材质厚度、局部倾斜、建议以及过期和遮挡。没有修改这些测试或事务。

**显示接线**　evidence/lighting.log、boundary.log、reflection.log 和同名脚本。正向包括保留原默认、选择旧白天只同步平台、黄昏灯牌、夜景、晴日、斜阳、晴日往返、全新 Chromium A2、返回原版、关闭重开。保护条件依次核对原型键、空选择、冻结真实提交栈时回滚、失败后平台灯不动、旧纹理释放抛错时不假回滚、原版和白天不重烘、换光不替换几何材质、AO 与光场不误释放、方向向量不换对象、旧入口不接受新档、不重复关闭、关闭后 change 与 seed 事件失效。资源监听统计只说明所观察对象的 dispose，不证明无泄漏。原生平台灯和真实 shadow.camera 方向均在绘制后检查，五档误差阈值分别为 1e-10 与 1e-9。

**真实图像**　Chromium 158.0.8127.0，ANGLE SwiftShader，WebGL2，1120×740，DPR 1。通过 file:// 打开独立 HTML，实际菜单、鼠标、键盘选项和画布输入。PNG 为真实当前场景在原相机上立即再绘一次的 canvas RGBA，菜单与 UI 另由整页截图记录。没有改相机矩阵、材质来源或几何来摆拍。old-home、old-street 来自另打包的原始材料树。默认两机位与旧版、街面五档往返后与旧版，对比 RGBA、相机、板数据、几何和深度均相同。街面 A1 晴→B 暖有 828739/828800 个 RGB 像素改变，平均通道绝对差 42.52/255。A1、页内返回 A、独立浏览器 A2 的 RGBA SHA256 同为 cd2506f625b8b0088c17bfee35ea0b85e571f59ec527a6f1604e304741bea6d2。对应 JSON 含相机、种子、GL、手建、街面和街块缓冲摘要。

**消融**　只在诊断时临时关 uSharedSky，其他值与同档保持一致。街面城市窗格区域 (96,255,58,78) 晴日改变 4523/4524 像素，暖日 4149/4524。手建背板 (527,218,120,82) 两档均改变 9840/9840。上方天空对照 (844,32,145,64) 均为 0/9280，说明此开关在这里影响表面反射，而上半球可见天空仍使用同一预设渐变。两次复开整帧均复原。不是物理反射，也不将原 dusk 亮窗算作新算法。另见 *-sky-off.png、*-sky-back.png。

**独立几何**　evidence/geometry.log、base-geometry.jsonl、look-geometry.jsonl。另用 30 栋、1024 影图核 11/17/23，分别 12641/13311/12798 构件。完整源、四街块的 position、normal、aCol、aUv、aSem、index、triangle_member、ranges 与旧三档深度相等。旧工具另外导出三组 nw_01 七缓冲，diff -qr 无差异。复跑可在新目录生成 captures。此层与编辑器实际 6 栋入口分开。

## 联合验收

- evidence/original-ui.log 为原 browser_check_material_editor.py 未改版，默认 1280×800 桌面和 430×900 模拟触控。两者均以真实放置测五材质。在桌面测试全五材质宽度、水平转角、局部倾斜、逐步撤销。在模拟触控测金属、玻璃同项。另测点击真实子件选中父件、改构法和撤销、超预算拒绝。无外部请求或页面错误。warm-ui.py 在桌面将启动改为先选晴日再选斜阳，沿用上述原断言，1280×800 CSS、0.5 DPR、640×400 绘制缓冲，见 warm-ui.log。此项是交叉回归，单独的 joint.py 负责独立输入与实图。
- joint.py 从真实画布拖动转向，滚轮退至 11 米，用实际墙板按钮和材质选择，在 z≈2.3 的平台上从左至右逐块预览点击。五个新增父件各自派生木条 6、错缝陶砖 36、预制板 6、金属框 24、带玻璃框 30。初始 7 件保留。相同相机下晴日与斜阳 828691/828800 像素变化，每通道平均绝对差 34.54/255。
- 按每 6 像素一道射线，对真实手建网格按首个三角形子件的角色分组。下表为画面取样，含边缘混合，金属也包括玻璃边框。玻璃取样还包含透过面片看到的背景。独立诊断只关 creativeGlass.visible，再原位恢复，晴、暖分别影响 15321、16281 像素，两档有 16784 像素的面片开关差值不同。此诊断也可能包含阴影及透明混合变化，不能推定物理折射。

| 角色 | 晴暖发生变化的采样 / 命中数 | 平均通道绝对差 |
|---|---:|---:|
| 原木 | 485 / 485 | 10.45 |
| 陶砖 | 661 / 661 | 11.73 |
| 水泥 | 651 / 651 | 14.71 |
| 金属 | 516 / 517 | 9.28 |
| 玻璃 | 385 / 385 | 24.04 |

**联合正向路径**　晴日直接建造五材质，已建板原位改斜阳，连续 11→17→23→11 后分别切斜阳、夜景、晴日，玻璃宽 1.8 改 1.89 米，在 25° 水平旋转草稿期间切斜阳再应用，夜景撤销旋转、晴日撤销宽度，撤完五件恢复初始 7 件。各步见 joint.log。
**联合反例**　切光不写 revision 或选中父件，切光不替换手建缓冲，换街区不保留旧组或旧 shader，旧街区释放不得误处置手建、玻璃、平台灯影图，换街区不丢历史栈顶，同种子不重建，前导零与超安全整数拒绝且帧不变，切光不提交或丢失旋转草稿，光照不占撤销步骤，501 米玻璃尝试被原编辑器拒绝且数据不变，撤走最后玻璃后回到单城市材质，重复关闭不重复处置，关闭后菜单及表单不再触发。每一类均有实际浏览器输入或对象监听，不按循环次数累加。

**中间失败**　最初测试探针在重复安装监听时复用了计数器，已改成每轮独立计数。第一次联合整页截图 60 秒超时，见 attempt-ui-timeout.log。延长 Playwright 等待并从头重走，未据此声称渲染性能或帧率。在同机并行跑软件渲染时建议按 replay.sh 顺序串行复测。

## 合装顺序与停止条件

1. 首先由 Dot 在独立空目录核树、补丁、零外联 HTML 和同角度原图。任一默认像素、几何、历史、资源所有权或回退不符，停在本候选。
2. Neon A/B/C 八个返工完成独验后，在另一个合并副本人工合编辑器入口和 UI。重验当前光照与对方的门窗、屋顶、保存、触摸及撤销接口。本次没有移植或修理这些项。
3. Helium 299/306 新件与 431/434/671 质感按各自独验结果分批引入，重新核对影图权属、色彩、反射和材质组。若新件替换现有契约，停止叠加并另建兼容性对照。当前不含这些新件。
4. WAIT 为原生硬件 GPU、真实手机与真人操作、性能与长期资源泄漏、ABC 及后续合装、生产。仅软件 WebGL2，未把此候选归档成 verified。

## 独立对照与离线核查

包根 COMPARE.html 读取随包原图，含 11 组可拖动分界对照及试玩链接。python compare-check.py 实测全部图解码、滑块两端、链接与零外联。独立试玩只需 out/Vector-World-Corner.html 一个文件。python offline.py 核 HTML 地址属性、内联 CSS 和 33 个 data 模块，动态验证由各浏览器脚本监听外部请求并阻断。evidence/pixels.log 中九对预期相同的画面差异皆为 0，八对有意变化的对照均非零。手建晴日首次、页内往返、换种子回 11，以及关闭浏览器再在原版灯光下用鼠标重新建齐五件后切晴日，四帧 RGBA 的 SHA256 同为 0953b8036d45eeb28b5f8559e7e3fd5b19e37264d0e4f4a8ce0cf6000d42b010。该独立重建还实测五件齐全的原版→晴→原版像素相同。

原回归中的角度滑块沿用其脚本的 DOM input 事件，联合流程中的放置与浏览器菜单为 Playwright 浏览器输入。没有把脚本当真人实机结果。evidence/replay-cpu.log 记录对象包冷恢复后的重放。浏览器脚本逐项在独立工作目录生成实测证据，未将整套合并命令再重复跑一遍。交付的 SHA256SUMS 与 manifest.json 可核包内文件，两个对象包仅供离线恢复。请保存原件，将新增复核结果写在另一个目录。

输入溯源为委托给出的 [材料编辑器](https://github.com/handlast/vector-world/tree/1f6f55af08bd5383d5239de9108414d951ac9005/archives/verified-tools/CREATIVE-MATERIAL-EDITOR-1) 和 [LOOKDEV](https://github.com/handlast/vector-world/tree/1955841e5571c3cb7c8833edc9e542f8ad9a0217/archives/verified-tools/LOOKDEV-1)。本次均取指定电脑本地输入。
