# CREATIVE-SAVE-1

独立候选。主程序只接入 B33-WIRE 的 0001、0002。0005 只取实际 B31 fixture 和其中与保存相关的十二项原测。未引入倒角、其他前置、第二份账本或运行时 Node 依赖。未改产品 main，未推送。

## 试玩

本机用 Chromium 打开 Corner.html。右上「街区与存档」可选择「保存作品」下载 JSON。重新打开 HTML 后选择「打开作品」并选取文件，确认框会说明替换原作品并清空历史。确认成功后可以继续编辑和撤销新操作。保存只取已提交的真实记录，未提交预览、旧撤销栈、相机视角和临时工具状态不进文件。请保留旧作品文件。

格式为 schemaVersion 2，保留每条记录的 id、sourceId、generation、version、part，街区真实名称 tokyo-city、种子和光照，以及有选中项时的 ID。兼容省略街区字段的 v2 文件，沿用当前街区。空记录可用，拒绝不支持的版本、非本街区类型和跨宿主文件。实际五材质原件使用 probe 宿主，测试按该宿主加载。玩家 HTML 为 corner 宿主，不绕过身份检查。

读取先验文件大小与严格 UTF-8，再检查对象层级、字段、矩形和编辑尺寸、材质、构法及子件预算。8 MiB 上限。解析和检查之后先完整烘焙，确认前不更换来源数据。候选街区先独立构建，账本在单一 ManualPartTransactionPort 上替换，发布失败恢复旧账本和旧场景。读取期间作品修订或街区改变会拒绝覆盖。当前作品仍在运行时内存里，未实现自动保存或云端备份。

## 源码和回归

BASE、TREE、replay.log、changes.log、forward.patch、reverse.patch、inputs.sha256 和 SHA256SUMS 均在本目录。原仓库部分对象未重建，独立索引以 git write-tree --missing-ok 核验正、逆、再正。first 检查点和最终产物的 HTML 字节相同，最终新增一份回归测试文件。

regression.log 为 521/521，含原 475 项、世界锚 14 项、H7 20 项及 B33 存档原测 12 项。save-tests.log 另有独立 8 正 13 反和联合 6 正 10 反，共 37/37。覆盖无 Buffer 环境、中文、倾角、五材质 1,596 三角形六组 SHA、旧 v2、空场、继续编辑、撤销与异常回滚。r2-supplement 仅供缺两个测试的原重建目录补齐，H7 仅在包外测试，不是运行时组件。

在新复制的 6362 原树根目录执行。浏览器复跑先复制资料，避免覆盖证据。
~~~bash
set -eu
R=/workspace/scratch/47c84ac6d5b2/vw-astra-save-1258/receipt
(cd "$R" && sha256sum -c SHA256SUMS)
test "$(git write-tree --missing-ok)" = "$(cat "$R/BASE")"
git apply "$R/forward.patch"
git apply --cached "$R/forward.patch"
test "$(git write-tree --missing-ok)" = "$(cat "$R/TREE")"
cp -n "$R"/r2-supplement/*.mjs tools/creative_corner/
node --import "$R/three-hook.mjs" --test tools/creative_corner/*.test.mjs "$R/world.test.mjs" "$R"/H7/*.test.mjs
D=$(mktemp -d)
cp -a "$R/." "$D/"
node --experimental-vm-modules "$R/pack.mjs" "$D/Corner.html"
cmp "$D/Corner.html" "$R/Corner.html"
python3 -u "$D/save.py"
python3 -u "$D/read-fault.py"
git apply "$R/reverse.patch"
git apply --cached "$R/reverse.patch"
test "$(git write-tree --missing-ok)" = "$(cat "$R/BASE")"
~~~

原生 GPU、真机用户、跨浏览器和生产发布均为 WAIT。

## 实际文件往返

Chromium 158.0.8127.0，ANGLE SwiftShader 软件 WebGL2，本机 file 页面，页面无 Buffer。脚本使用本机已有 Playwright 和 ascii-desktop-threejs-evidence/shell/chromium。A1 鼠标移动原件后连绘，切换至种子 23、暮景，回到初始机位，实际下载 actual.json。关闭浏览器再启动，B 为 7 件、种子 11、白天。取消导入和尝试错误构法各一次，B 的记录、历史深度、选中、六组几何 SHA 及画布 PNG 均保持。确认导入后 A2 恢复 8 件、修订 9、种子 23 和暮景。与 A1 的源记录、六组几何 SHA、选中 ID、相机及画布 PNG 完全相同。PNG 为应用 WebGL 画布直接采集，未叠加网页菜单。复原时历史深度 9 → 0，撤销禁用。后续画一笔至 9 件，Ctrl+Z 后回到 8 件，源记录和几何再次吻合。browser.json 的六个采样点均为 GL 0，程序全部链接成功，未记录页面异常或外部请求。

read-fault.py 在文件接口注入读取异常，核验修订 7、历史头、记录引用和几何引用均未变。随后恢复真实接口，打开旧格式空记录 v2，成功清空记录、索引、历史与选择，未记录 GL 或页面错误、外部请求。这是模拟的读取故障，未测试真实磁盘损坏。未重跑独立的 WASD 鼠标全场景脚本。仅当前 Chromium 软件环境验证，未做跨设备承诺。

BASE 6362b1f97723a99bd49b27b1a6cd4b782876c7af
TREE 6419907613e2f81000c983add5cc6e52c00d6728
正逆再正见 replay.log。原件摘要在 inputs.sha256，包内文件摘要在 SHA256SUMS。
