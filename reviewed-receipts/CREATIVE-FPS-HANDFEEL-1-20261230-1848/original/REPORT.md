# 街角工坊第一人称试玩

用 Chromium 打开 Corner.html。点「第一人称」进入观察。WASD 行走，按住画面拖看。点「锁定鼠标」可请求浏览器指针锁。Tab 或「建造」保留当前镜头，切换到自由指针。选「连绘」，在平台或已有构件水平顶面按住左键拖绘，松手建造，普通撤销整笔。建造时可按住右键暂时观察。保持左键按下、先松右键，画笔会在当前镜头下恢复；如果已松开左键，草稿取消。Esc 可取消，点「鸟瞰」恢复进入前镜头。

触屏使用屏幕方向键移动，观察时拖动画面转头，点「建造」后使用原触摸编辑。两种视角沿用同一 Three.js 相机、场景和手建账本。第一人称眼高 1.62 米，默认步速 3.6 米每秒。移动限于现有 10 米平台的内侧，出入第一人称使用固定站位。相机保持在地面之上。建筑碰撞、地形高度适配、玩家模型、触屏双键观察、原生 GPU 性能和真人手感为 WAIT。连绘使用现有墙和栏杆构法及事务。

## 重建和复跑

从指定产品提交与十段已归档补丁重建。归档尖端为 e63588bf2de28ec08e92719fdf7514cc058b86b4。baseline.log 列出每段精确树。源目录为同级 lane。归档内容只用于取得原补丁、测试依赖和打包脚本。全程使用独立索引和目录。

~~~bash
set -eu
export VW_WORKSPACE=/workspace/scratch/47c84ac6d5b2
R=$VW_WORKSPACE/vw-astra-fps-1823/receipt
(cd "$R" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = "$(cat "$R/BASE")"
for p in forward reverse forward; do
  git apply --index "$R/$p.patch"
  expected=TREE
  if [ "$p" = reverse ]; then expected=BASE; fi
  test "$(git write-tree)" = "$(cat "$R/$expected")"
done
cp -n "$R"/r2-supplement/*.mjs tools/creative_corner/
node --import "$R/three-hook.mjs" --test tools/creative_corner/*.test.mjs "$R/world.test.mjs" "$R"/H7/*.test.mjs
D=$(mktemp -d)
cp -a "$R/." "$D/"
node --experimental-vm-modules "$R/pack.mjs" "$D/Corner.html"
cmp "$D/Corner.html" "$R/Corner.html"
for scenario in desk touch360 touch430 ab lock safety; do python3 -u "$D/fps_browser.py" "$scenario"; done
~~~

运行目录需为精确基线的独立副本。浏览器脚本使用本机现有 Playwright 和 ascii-desktop-threejs-evidence/shell/chromium。A 和 A2 分别由精确基线和候选反向应用后独立生成。


## 最终浏览器和回归

最终树 Node 24 通过 579/579，原回归 558 项，第一人称 8 正 13 反。文件页 Chromium 软件 WebGL2，1280×800 桌面 23 项，夹键及失焦 14 项，360×740 与 430×900 模拟触屏各 14、14 项，指针锁 5 项。各最终采样点 GL 错误、页面异常、外部请求均为 0，程序链接成功。模拟触屏用实际浏览器输入驱动。截图的渲染缓冲区小于 CSS 视口，原生 GPU 性能和真人手感为 WAIT。

- **先松右，再松左**。实际按钮位 1→3→1→0。按右观察时，采样保持 2 点，180 个三角形的可见虚影保持相同的位置和索引 SHA。松右后以当前镜头真实投射，恢复到 3 点，再用 WASD 和鼠标继续。最终可见虚影 780 个三角形。松左修订 7→8、件数 7→11。普通撤销回到原源记录和六组烘焙摘要。
- **先松左，右仍按住**。按钮位 1→3→2→0。Chrome 在 3→2 发出的是 `pointermove`。左键释放时，180 个三角形的最后可见虚影立即清除，修订仍为 7，源数据和六组烘焙摘要一致。右键继续观察，随后松右仍零写。下一笔可以正常建造和撤销。
- **取消与输入切换**。右键单独观察与 Esc 均经过浏览器输入验证。失焦测试为 无头标签页切换未触发可观测 blur，DOM 注入 blur 后核验处理器；原生失焦为 WAIT。捕获取消，W 键在恢复焦点时无残留。锁定时 `canEdit=false`，Tab 后退出锁，镜头方向保留，`canEdit=true`。另有延迟退出锁的单测。无头浏览器的相对鼠标流出现成对重定位位移，原生鼠标锁定转头手感为 WAIT。离线自由拖看已经通过。
- **两视角共用源数据**。第一人称创建可在鸟瞰撤销，鸟瞰创建也可在第一人称撤销。最终树对应的 A1/B鸟瞰/B回鸟瞰/反向 A2 四张画布 PNG 字节一致，B 第一人称画面不同。差异来自镜头。最终树包含指针锁编辑门控与左键先释放后的右键保持。

BASE b80bae64408c29c8adb8d39c101fb9f82d9940c1

TREE 27e92b3a65f5cc31b84a2fb2b2bb34dd2f8935aa

HTML SHA256 964013758123da92354f14d658bcb78722554160f207b60f02361cd7d25de847

正逆再正见 replay.log。补丁与全部工件摘要见 SHA256SUMS。

## 最终浏览器和回归

最终树 Node 24 通过 579/579，原回归 558 项，第一人称 8 正 13 反。文件页 Chromium 软件 WebGL2，1280×800 桌面 23 项，夹键及失焦 14 项，360×740 与 430×900 模拟触屏各 14、14 项，指针锁 5 项。各最终采样点 GL 错误、页面异常、外部请求均为 0，程序链接成功。模拟触屏用实际浏览器输入驱动。截图的渲染缓冲区小于 CSS 视口，原生 GPU 性能和真人手感为 WAIT。

- **先松右，再松左**。实际按钮位 1→3→1→0。按右观察时，采样保持 2 点，180 个三角形的可见虚影保持相同的位置和索引 SHA。松右后以当前镜头真实投射，恢复到 3 点，再用 WASD 和鼠标继续。最终可见虚影 780 个三角形。松左修订 7→8、件数 7→11。普通撤销回到原源记录和六组烘焙摘要。
- **先松左，右仍按住**。按钮位 1→3→2→0。Chrome 在 3→2 发出的是 `pointermove`。左键释放时，180 个三角形的最后可见虚影立即清除，修订仍为 7，源数据和六组烘焙摘要一致。右键继续观察，随后松右仍零写。下一笔可以正常建造和撤销。
- **取消与输入切换**。右键单独观察与 Esc 均经过浏览器输入验证。失焦测试为 无头标签页切换未触发可观测 blur，DOM 注入 blur 后核验处理器；原生失焦为 WAIT。捕获取消，W 键在恢复焦点时无残留。锁定时 `canEdit=false`，Tab 后退出锁，镜头方向保留，`canEdit=true`。另有延迟退出锁的单测。无头浏览器的相对鼠标流出现成对重定位位移，原生鼠标锁定转头手感为 WAIT。离线自由拖看已经通过。
- **两视角共用源数据**。第一人称创建可在鸟瞰撤销，鸟瞰创建也可在第一人称撤销。最终树对应的 A1/B鸟瞰/B回鸟瞰/反向 A2 四张画布 PNG 字节一致，B 第一人称画面不同。差异来自镜头。最终树包含指针锁编辑门控与左键先释放后的右键保持。

BASE b80bae64408c29c8adb8d39c101fb9f82d9940c1

TREE 27e92b3a65f5cc31b84a2fb2b2bb34dd2f8935aa

HTML SHA256 964013758123da92354f14d658bcb78722554160f207b60f02361cd7d25de847

正逆再正见 replay.log。补丁与全部工件摘要见 SHA256SUMS。
