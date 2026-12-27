# EDITOR-GESTURE-1 · VW-613

独立静态编辑预览，限手建矩形挤出件。鼠标在构件表面按下并拖动，移动时只替换预览几何，松开时按最后一个有效真实样本提交一次。无位移、非法最终样本、画布外、Escape、失去捕获、窗口失焦或视图变化会取消。拖空白处转动相机。宽、高、深沿局部正向增大并固定下界，水平平移保留抓取偏移。相机正对拖动轴时先转动视角。

## 干净试用

在 handlast/vector-world 的独立副本中执行。下面使用 Bash、Git、Node 24 和仓内 Three r180。将交付目录设为绝对路径，保留补丁在仓库之外。

```bash
set -eu
dir=/absolute/path/to/EDITOR-GESTURE-1
(cd "$dir" && sha256sum -c SHA256SUMS)
git clone --no-hardlinks . ../vw613-check
cd ../vw613-check
git checkout --detach c24d267347167d932f0bc8b84139ff7ddfd53852
git apply --check --index "$dir/forward.patch"
git apply --index "$dir/forward.patch"
git diff --cached --check
git write-tree
node --experimental-loader ./tools/vw138_three_loader.mjs --test tools/tests/vw59{3,4,5,6,7,8,9}*.mjs tools/tests/edit_input.test.mjs research/vw_659/test*.mjs
node --experimental-loader ./tools/vw138_three_loader.mjs --test tools/tests/editor_gesture.test.mjs
python -B -m http.server 8613 --bind 127.0.0.1
```

访问 http://127.0.0.1:8613/tools/editor_gesture/ 。示例使用两件朝向不同的手建构件。选宽度，向右拖左侧棕色构件，观察米数在松开前变化、版本在松开后增加，再撤销。选高度向上拖右件，选深度向左下拖右件，选平移拖动后按 Esc。结束静态服务用 Ctrl+C。

## 可复用入口

从 [example.mjs](example.mjs) 复用安装方式。传入同一 Three 实例的 PerspectiveCamera、独占画布、已绑定该画布的 OrbitControls、现有 ManualPartTransactionPort 和单一可见材质。默认材质不读取 aCol，示例着色器使用真实烘焙色。不要在外部替换、变换或编辑返回的 mesh 和缓冲。只支持世界坐标、无遮挡的单个烘焙网格，完整视口，无 CSS 边框、旋转、裁切或额外拾取对象。

```js
import { attachEditorGesture } from './tools/editor_gesture/index.mjs';
const editor = attachEditorGesture({
  board, camera, canvas, orbitControls: controls, material,
  getMode: () => mode,           // width | height | depth | move
  viewRevision: () => epoch     // 非负安全整数，外部相机或视口重配时递增
});
scene.add(editor.mesh);
```

- 渲染循环读取 editor.selected、editor.preview、editor.status 和 editor.canUndo。preview 是冻结的候选构件。editor.cancel() 取消当前拖动。editor.undo() 只撤销当前端口栈顶且属于本入口的编辑。
- 空闲时从外部写入同一端口后调用 editor.refresh() 重烘焙。拖动中的外部写入会使会话过期，下一次处理样本时取消。变更视图前可直接 cancel。视图检查在收到样本、预览和提交时执行，两次采样间变更后恢复原值需宿主递增 epoch。
- 拆卸时调用 editor.dispose()，由调用者释放材质、相机控件和渲染器。使用单一主鼠标，关闭自动转动和惯性。触屏编辑、多指、多个编辑器共用同一画布及生产玩法不在本工具范围。
- VW-593–599 负责射线、拾取、米制候选、捕获事务、仲裁和合并。EDIT-INPUT-1 仅新增导出原有的 viewSignatures 和 editRay。手建件高度由 VW-636 支持，未改变地块编辑的高度限制。深度走 VW-659 的 previewThicknessChange。颜色与角色仍由原材质口管理。无自建历史，无生产接线。
- 为拒绝在原地替换或篡改的几何，入口保留六缓冲副本，输入时校验，小场景按帧合并并重烘焙。未验证大场景开销、原生 GPU、真人体验或游戏物理。

## 浏览器复验与回退

可选 QA 使用机器上已有的 Python Playwright 与 Chromium，脚本只在本机临时端口提供当前仓库。浏览器本身不需要 Playwright 来使用示例。

```bash
# CHROME 可以省略以使用已存在的 Playwright 默认 Chromium
export CHROME=/absolute/path/to/chromium
export LD_LIBRARY_PATH="$(dirname "$CHROME")${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export EVIDENCE_DIR="$(mktemp -d)"
python -B tools/editor_gesture/browser_check.py > "$EVIDENCE_DIR/browser.jsonl"
# 确保没有额外改动，停掉本地服务，再逆向累计补丁
git apply --check --index "$dir/reverse.patch"
git apply --index "$dir/reverse.patch"
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
test -z "$(git status --porcelain)"
```

browser_check.py 检查程序化鼠标、点击和键盘、实际 DOM 捕获、先创建的 OrbitControls 事件顺序、视图与版本反例，以及画布截图 A/B/A。pointercancel 和同步重入的 pointerup 由脚本显式派发。不同机器独立比较本次运行的图片，禁止用历史截图替代。
