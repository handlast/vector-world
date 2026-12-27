# EDIT-INPUT-1 · 宽深编辑输入

用于已明确选定宿主的离线预览。宽、深沿真实地块的局部正 X、正 Z 轴，手柄每移动一米，目标总尺寸改变一米，中心不动。数字是绝对尺寸。未接管原生事件、拾取或生产入口。

## 试用与回滚

在 handlast/vector-world 仓库根目录用 Bash 操作。需 Git、Node 24、随仓 Three r180。把两个补丁放在仓库外，先修改路径。已应用候选直接运行下方两条 Node 命令。

```sh
dir=/absolute/path/to/downloads
set -eu
git worktree add --detach ../edit-try c24d267347167d932f0bc8b84139ff7ddfd53852
cd ../edit-try
git apply --check --index "$dir/EDIT-INPUT-1.patch"
git apply --index "$dir/EDIT-INPUT-1.patch"
git diff --cached --check
git write-tree
node --experimental-loader ./tools/vw138_three_loader.mjs tools/edit_input/example.mjs
node --experimental-loader ./tools/vw138_three_loader.mjs --test tools/tests/edit_input.test.mjs
```

预期 nw_01 宽 16.125 米、ne_01 深 14.5 米，屏幕与数字输出相同。示例用相机投影生成可复现的客户端坐标。示例与实测范围限 count 10 下 seed 11 / lotIndex 0 / nw_01 和 seed 17 / lotIndex 1 / ne_01。FREEDRAW-1 已包含，勿叠加独立补丁。

## 接入自己的预览调用者

在根目录 ESM 脚本使用同一 loader。下例展示拖动和数字分别进入原编辑器。view 由调用者从当前画布和相机读取。from、to 传画布内客户端 CSS 像素 clientX、clientY，另传与采样时一致的 cameraRevision 和 viewportRevision。版本为非负安全整数。按钮字段可省略，传入时按主键拖动处理。完整可执行输入见同目录 example.mjs。

```js
import {createEditInput} from './tools/edit_input/index.mjs';
import {exampleView,measured,selections} from './tools/edit_input/example.mjs';
const input=createEditInput(selections[0]);
const {view,pointer}=exampleView(input,measured[0]);
const from=pointer('width',0), to=pointer('width',16.125-input.host.frontageW);
const drag=input.begin(input.host,'width',view,from);
const r=input.move(drag,view,to);
try {
  console.log(r.frame.baked.tris(),r.delta,r.ground);
  input.commit(r.ticket,view);
} finally { r.frame.baked.geometry.dispose(); }
input.undo(input.host);
const n=input.numeric(input.host,'width','1612.5cm');
try { input.commit(n.ticket); }
finally { n.frame.baked.geometry.dispose(); }
const frame=input.render();
try { console.log(frame.snapshot.params,frame.baked.tris()); }
finally { frame.baked.geometry.dispose(); }
```

- view 为 {camera, cameraRevision, rect}。camera 应为同一份 Three 的普通 PerspectiveCamera。rect 从 canvas.getBoundingClientRect() 取 left、top、width、height，附 dpr 和 revision。布局、DPR、相机对象或矩阵变化时更新对应版本。相机 aspect 与 CSS 矩形须一致。每次调用传当前值。调用端负责版本真实性。
- 仅使用当前 input.host 原对象。begin 后可多次 move，每次由按下时的原值和当前净位移计算，只有最后返回的 ticket 可提交一次。取消用 input.cancel(drag) 或 input.cancel(ticket)。有效拖动更新失败会清除待提交值。过期操作抛错，不覆盖其他会话。commit 或 undo 后重新读取 host。每个返回帧都由调用者单独释放。
- 可选吸附只接受 input.snapPoints(input.host) 返回的当前端点原对象，作为 begin 第五参数。端点取当前 core/main 实际索引和顶点。轴穿过选定端点，仅同轴端点参与，12 px 进入、18 px 保持上限。r.snap 是候选信息，遮挡未知。默认不吸附，轴穿过地块中心基点。r.ground 是原始射线的有界水平面候选，绝不提交平移。
- 宽深 6–40 米。numeric 仅接受显式 m 或 cm 文本，最多毫米精度。屏幕先校验原始目标，再舍入至毫米，仅为端点浮点误差保留 1e-10 米。零位移拒绝。超界、失效视图或非法字段均抛错。无高度、饰面输入、UI 事件调度、拖动拾取、触摸、GPU 或实战承诺。

仅对未继续修改的候选执行以下回滚。反向文件直接应用。

```sh
git apply --check --index "$dir/EDIT-INPUT-1.rollback.patch"
git apply --index "$dir/EDIT-INPUT-1.rollback.patch"
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
git status --short
```
