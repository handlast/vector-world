# CREATIVE-STYLE-1 独立审查（Sol）

候选 HTML SHA256 915865bcfeb8442d775608bdb1e0c070446bcb55f841d0a47ee057f64567013f，交付候选 tree f83c2e6cec32bd2d48730b8c4691e78e05582627，增量基树 0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4。独立测试读取原候选和原基线 HTML、不改原文件，不推远端。根代理另行处理正逆树和 Node 测试。真实 Chromium 158 软件 ANGLE/SwiftShader WebGL2，file:// 独立页面，不外联。

## 正常功能（DISPLAY_ONLY）

- 桌面 1120×740：真实浏览器菜单选择街面机位，原光照 HTML vs 新候选 stock 原版 vs 页内 stock→terrace→stock：原版同机位像素完全相同，SHA256（解码 RGBA）bb36c2793b5064a3fa4fc151726c37f3364d42b962093908b575b735b772e71a，影格 04df94e29d8c9035b050b60cb0c103f02e638d338926f9dc9eb19257bca64285。真实切换产生 trusted change；影格真实楼体网格不同，与手上自动生成的手建物源数据/6缓冲/相机/选件/版本/历史/光照/种子无关。
- 桌面经鼠标实际预览＋放置 30 子构件的玻璃墙板，等待生长动画结束，再从影格回原版及影格。源数据，6个缓冲，事务，以及手建玻璃独立透明材质引用和城市同源 opaque ShaderMaterial 均保持。影格回来后的可见像素也严格一致，撤销只撤销新玻璃，6缓冲还原，保留影格。0 GL 错误、0 页面错误、0 外联。
- 430×900 模拟触屏同样经过真实触点打开菜单、键盘 End/Home+Enter 确认原生下拉（五次 trusted change）；真实触点定位及建造按钮生成 30 子构件玻璃板，随后两次风格切换和触点撤销。原版/基线/回退同机位像素 SHA256 e4c26332c869c2b2ee8502032c35c340c4a722662fd757e9e498de70749e2fdb，影格 0585afac3cacf0ac51bf95d022ff13bdcaca0b5b337728af99e712e01f7f6bed。源、6缓冲、历史头、光照、材质借用及玻璃独立材质保持，撤销保持选中的影格。菜单 x217–421/y52.59–376.36，控件全部在屏内。0 GL/页面错误/外联。仅模拟触屏+键盘，不等同于真机触屏打开系统选择器。
- 紧凑模拟触屏 320×568：风格菜单范围 x107–311/y52.59–376.36，风格/光照/种子/生成/声音/街面/全景控件中心实际命中自身，均在屏内；不与其他菜单控件重叠。证据 compact-menu.png、compact.log。不是原生手机系统选择器验收。

## 独立新故障：在新风格入口终止旧动画时发生异常（REVISE）

复现：
1. 实际鼠标在 stock 下创建木墙板；测试 harness 仅暂停 RAF 保留其出现动画处于真实进行中（active=true，revision=8，progress=0，manual.geometry 非 baked.geometry）。
2. 给当前临时手建 geometry 的 dispose 事件挂只抛一次的监听器（模拟资源回收异常）。观察下一候选 Group 分配和首个网格释放事件，不改产品代码。
3. 打开真实风格菜单，键盘 End 选择影格。
4. 结果：菜单显示 terrace，实际城市仍 stock，旧城市仍在场景内，revision 8 不变；动画 active=true 但待运行 RAF 从 1 取消到 0，临时手建几何没有恢复权威网格；状态提示仍“墙板已放置”，新候选15个子对象未入场，首个子对象没有收到 dispose 事件。pageerror 1（Sol injected active animation disposal failure）。
5. 仅解除故障注入和 RAF 暂停，再使用真实键盘 Home 后 End，恢复候选 terrace、权威手建网格及动画结束状态；无需重新放置，revision 8 保持。这不是无法恢复的数据损坏，但异常时 UI 误报且外观停住、临时资源未清理。

代码定位：tools/creative_corner/app.mjs:850–868 新 art change 事件先成功 prepareDistrict，再裸调用 finishAppearance() (860 行)，不在 catch 范围中；finishAppearance():250–256 首先取消 animationFrame，随后临时 manual.geometry.dispose 可抛异常。候选未清理。不是旧 seed 的 606（旧城被移除、材质失配、种子不提交）故障；此处是新风格 UI 已选取、候选已构建，但旧动画终止异常，根本没提交。finishAppearance 本身是老函数，不宣称正常玩家必定遇到。建议候选准备、动画归位、回退选择器、临时资源释放分别有一致的失败语义，异常后渲染对象、场景、状态和可见控件一致。先保证权威手建几何与动画状态，再释放临时几何，并处理释放异常；未提交的 next 释放也需防止二次清理异常掩盖提示。保留故障注入并独立复验。

## 视觉真实评价

影格相较原版，把红色大广告板换成砖色/石色真实立面、分明层间檐口及凹陷蓝灰窗，建筑结构更整洁、更能读出转角，暖斜阳下明暗/色温变化明显。但道路、方块车、街灯、远处树仍很简化，远景空、地面和编辑平台平且同质，阴影边缘噪声、玻璃深度/反射单薄，手建木材仍较呆板；属于街区视觉语法复用的实际进步，不是 Tiny Glade 美术完成，更不是玩法验证。旧 606、643、旧虚影/历史脚本及真实手机/GPU继续 WAIT，不混入本轮新失败。

## 证据

`python -u style-independent-sol/probe.py`；`python -u style-independent-sol/appearance-fault.py`。脚本以真实 UI 输入完成 placement 和切换，JS 仅用于读取、像素抓取及明示故障 harness。原样日志 probe.log、appearance-fault.log、compact.log；各 PNG 与相应的操作命名一致。
