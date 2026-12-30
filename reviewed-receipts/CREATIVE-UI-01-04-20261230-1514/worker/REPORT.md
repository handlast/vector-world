# CREATIVE-UI-01–04

直接打开 Corner.html。在已选构件旁左右拖动「水平拖转」、上下拖动「倾斜」。拖动期间显示角度，松手提交一次。轻点可微调角度，仍需按「应用旋转」。拖动中按 Esc 或收到系统触摸取消会丢弃预览。通过工具栏撤销，或从「街区与存档」保存作品。

## 来源与范围

基线为 CREATIVE-SAVE-1 的 6419907613e2f81000c983add5cc6e52c00d6728。只接纳 P0-WIRE 0001 和 0002。两份输入的 SHA256 见 inputs.sha256。before/ 是这两份原件未经补修的独立检查点，树 58ea599fb587d67959d0a4593de57ba346702dc7。最终正逆补丁均直接以基线为起点或终点，勿叠加 before/。源改动仅 tools/creative_corner/app.mjs 和 index.html。不含 0003、0004，未动着色器、几何、账本、默认美术和街区生成。无提交、无新分支、无推送。

## 实际问题和修复

桌面复现先在菜单切至暮景再夜景，收起菜单后从当前「水平拖转」按钮中心向右拖 25 CSS 像素。原两补丁在 (358.23,382.92) 的 pointermove 命中按钮，同一坐标的 pointerdown 落在 CANVAS。修订 7 → 7，未开始拖转。菜单开合时投影控件没有立即重排，离开画布触发绘制时控件跳走。见 before/mouse.log。修复后在 details 开合、工具栏尺寸变化时立即排位，非放置状态不因离开画布重新绘制。角度读数预留位置，投影控件按内容确定宽度，避免依赖上一帧屏幕位置反复换行。

360×740 的原始工具栏为 254 CSS 像素高，选中信息中心压在撤销键。保留实际点击区，缩减排版间距，按工具栏实际高度定位提示。窄屏打开检查器时收起背后的投影控件，关闭后恢复。展开菜单、精确编辑、角度滑条、工具栏和手柄均纳入尺寸测量。沿用原有受控预览和提交路径，抬起时读最终坐标。取消、错轴零角度和返回原角度不增加历史。未改变预放置虚影的确认逻辑。直接拖动的旧浏览器断言要求松手后再点应用，与本轮指定的松手提交冲突，保留历史脚本未改，不把该断言计为本轮通过。

## 复跑

使用已有 Node 24、Python Playwright、Chromium 软件 WebGL2。下列命令从精确基线的独立副本运行，勿改根核验目录。本机历史三维依赖和 H7 已有测试仅用于回归。r2-supplement 只补回重建工作目录缺少的原测试。重建目录使用精确索引，未提供的无关对象按原方式允许缺失。
~~~bash
set -eu
export VW_WORKSPACE=/workspace/scratch/47c84ac6d5b2
R=$VW_WORKSPACE/vw-astra-ui-1457/receipt
(cd "$R" && sha256sum -c SHA256SUMS)
test "$(git write-tree --missing-ok)" = "$(cat "$R/BASE")"
D=$(mktemp -d)
cp -a "$R/." "$D/"
for p in forward reverse forward; do
  git apply "$R/$p.patch"
  git apply --cached "$R/$p.patch"
  expected=TREE
  if [ "$p" = reverse ];then expected=BASE;fi
  test "$(git write-tree --missing-ok)" = "$(cat "$R/$expected")"
done
cp -n "$R"/r2-supplement/*.mjs tools/creative_corner/
node --import "$R/three-hook.mjs" --test tools/creative_corner/*.test.mjs "$R/world.test.mjs" "$R"/H7/*.test.mjs
node --experimental-vm-modules "$R/pack.mjs" "$D/Corner.html"
cmp "$D/Corner.html" "$R/Corner.html"
for w in 1280 360 430;do python3 -u "$D/real.py" "$w";done
~~~

在另一份 64199076 基线副本上使用 before/forward.patch，并以相同打包命令生成 "$D/before/Corner.html"，即可执行 python3 "$D/before/reproduce.py" 查看旧鼠标事件。

## 分阶段证据

stage1/ 对应 38e9798b2c12e5fecdd6558c1e6f11bef5706718，含独立 HTML、正逆补丁、输入事件、PNG 和下载的 rotation.json。Chromium 158，ANGLE SwiftShader，1280×800 鼠标在夜景实测 40 项，含独立 8 正 12 反及联合 10 正 8 反、WebGL 链接与页面检查。430×900 触屏模拟 31 项通过。实测三个视口各六种界面状态的控件矩形见 stage1/check.log，坐标为 CSS 像素。桌面和触屏使用缩小的渲染缓冲区，设备像素比见各 real-*.json，截图只证明界面与操作，不用于画质评价。浏览器输入经 Playwright 系统鼠标、键盘、触屏和 Chromium 输入接口发出，未调用内部处理器模拟选中或提交。

桌面角度 25°、倾斜 20° 在松手前仅预览，松手后分别增加一次修订和历史，普通撤销恢复源构件及六组烘焙摘要。快速松手单独用 11° 最后移动、34° 松手验证。实测取消、错轴零角度、移回原点、精调未确认、右键、拖转中按删除、按删除按钮滑出、无效宽度均不写入。保存文件包含实际 25° 柜台与夜景。stage1/wasd.json 为相同候选的原真实脚本结果，移动松手误差 0 米，连绘时 W 键相机位移约 3.0664 米，松手 7 → 9 件，撤销回 7 件。拖转期间保持相机不动。独立复跑可将 wasd.py 复制到 stage1/ 下执行 python3 -u wasd.py wasd。stage1/regression.log 为 558/558。本次没有把缺历史依赖的任意仓库全目录扫描声称为通过。

360×740 的 stage1/real-360.json 先通过拖转、撤销及取消检查，后续额外虚影测试识别出兼容 click 误触。原尺寸按钮收到 pointerdown/up，但随后同一位置出现取消按钮并收到 click，导致精调面板立刻关闭。此轮失败记录保留。最终候选只新增这个跨控件点击保护，差异见 stage1/last-delta.diff。新脚本明确核验输入框可见、面板已打开以及随后独立取消有效。

原生设备、硬件 GPU、其他浏览器、生产发布均 WAIT。前阶段截图不作为最终树截图。未涉及战斗、材质或玩法扩展。
## 最终核验

BASE 6419907613e2f81000c983add5cc6e52c00d6728

TREE b80bae64408c29c8adb8d39c101fb9f82d9940c1

最终树 Node24 原回归通过 558/558，无跳过。360×740 首次启动 90 秒超时，见 startup-timeout.log。延长等待后在相同独立 HTML 上完成真实软件 WebGL2 复跑，共 32 项通过。实测 25° 水平、20° 倾斜、精调、取消、双触点、撤销、工具栏和虚影宽度入口。尺寸面板的宽度输入框确实可见，再按取消返回，没有误建造。各采样点 GL 为 0，链接成功，未记录页面错误或外部请求。原始结果在 real-360.json。

本次最终增量后未重新运行桌面 1280、430 触屏及 WASD 完整浏览器脚本，这些最终树复跑为 WAIT。直接操作的对应实证在 stage1/，不能混称为最终树结果。正逆再正日志见 replay.log。
