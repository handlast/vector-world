# EDIT-INPUT-1 · 有限宽深输入接入报告

**结论**　两个指定的虚构城市宿主上，屏幕单轴位移和显式米制数字均可驱动 FREEDRAW-1 原有编辑器。4 组实测中，两种入口和直接调用原编辑器的提交结果逐字节一致。可用于离线预览。仅本候选自测，VW-613 完整事件链仍 WAIT_INPUT。

## 版本与来源

- handlast/vector-world main 核对点及 detached HEAD 为 c24d267347167d932f0bc8b84139ff7ddfd53852。基线与反向应用后 tree 均为 031f1e56c44b5c59385326641c1f3e8a7841e388，回滚后 git status --short 为空。
- FREEDRAW-1 独立 tree 4209da9da50404c100861f935742416ba09652c1。加五件 R2 后 tree 20d6a38cc5654d0b7536e302cfbb4f4ab866125b。加入薄适配、示例、联合测试、说明和索引后候选 tree **400ad98081aafa410427925793c37716356cdade**。累计 23 路径，2666 行新增。无生产入口改动或推送。
- 私有 Library 原件按原始 UTF-8 字节核对，JSON files 中 14 条均核对 bytes 和 SHA256，仅取以下五件 R2 代码及原测试。参考 [R2 复验范围](https://github.com/handlast/agent-briefs/blob/main/batches/editor-input-r2-20261227-1058.md)。原件 PREP_REVIEWED 仅限各自已验域。未引入另七件。

文件、字节、SHA256 记录如下。报告自身摘要由交接回执另列。

```text
VW-593-604-rework-r2-receipts-review.json  194833 B  5f879fb10942671ad892fef60ca2f79248bdf900fbed65ae6713c0baf8630f1f
FREEDRAW-1.patch  35063 B  43a791209a8756a165953b3fe65a27757aabaebdc44eaae9a1c5d8e7a050f3c1
VW-593-preview-pointer-viewport-ray.patch  12564 B  beadf5b92ad770a9bc54726981391638cba18f9398cfe0ebd09c9a009f8ddfb2
VW-595-preview-axis-drag-metric.patch  13920 B  9bdca95396c5630197c5fe90a33866aea36d5dd51c6deb020d596593dfbadabd
VW-596-preview-plane-drag-metric.patch  12523 B  b128065c4bea2bbb9c05d9c07cbaab7647fcaa9b909d3366e386c82ee65a1e58
VW-600-preview-snap-screen-distance.patch  12705 B  742e57c87f81eac308dbc38718264d04a5ee738595435ee82344858ac68b115a
VW-602-preview-dimension-numeric-input.patch  8058 B  386b44292b3f438b88ce9c7a63c5e31beddc29e6c075bf9c9746cc36ca8a22df
EDIT-INPUT-1.guide.md  4365 B  2652840578d289a8ed02f0cc9653949001b5218216eee89a2d7ca2f033d3c615
EDIT-INPUT-1.patch  119735 B  0ae8585667de6f990abe442f8a633cf3dc363dfa99e8bb7f281481d26f3417c1
EDIT-INPUT-1.rollback.patch  119823 B  78f88163e9da707a3dc5e7b2aee57701ae8a157a5fbd620568462682802f151d
```

五件各自从精确基线应用的 tree 如下。

```text
593 ac30ef59ed4f7414e12f0289b655e78deb17ee4c
595 a00ac09bd53f34ae74a1f5aa56e54857fe203e10
596 bcc7780d2712182caf1bdd00aa42e40147e56de2
600 86dc54a7286844d4e07ff255eca8f3dbc8f64d00
602 d8c35d131fb4e25d7c619d8d851a9c370e32f902
```

与五件加 FREEDRAW-1 的中间树比较，git diff --cached --name-status 20d6a38cc5654d0b7536e302cfbb4f4ab866125b 实测仅下列差异。原来的 18 个实现、测试、示例与说明文件保持原字节。guide 与候选 README 同字节。

```text
M	docs/RESEARCH_TOOL_INDEX.md
A	tools/edit_input/README.md
A	tools/edit_input/example.mjs
A	tools/edit_input/index.mjs
A	tools/tests/edit_input.test.mjs
```

## 真实链路与观察值

显式指定 count=10。seed 11 的 lotIndex 0 为 nw_01，frontYaw +π/2，初始宽深 14.743406224530188 × 16.20259728184901 米。seed 17 的 lotIndex 1 为 ne_01，frontYaw −π/2，初始宽深 14.710394454025664 × 15.805296361015644 米。以原地块轴向和中心为基准，单轴净位移按 1:1 改总尺寸。没有两边各扩展一倍的操作。测量使用 Three r180 实际 PerspectiveCamera，样例独立投影世界坐标生成 CSS 位置，通过 VW-593 求射线，VW-595 解本地单轴米值。数字由 VW-602 检查。二者进入同一 createDimensionEditor.stage，再由原 generateBuilding、bakeSector 生成预览与提交帧。

|seed|轴|实测净位移 m|提交 m|构件 A1 → B|七通道字节 A1 → B|屏幕 CPU µs|数字 CPU µs|
|---|---|---:|---:|---:|---:|---:|---:|
|11|width|1.3815937754697765|16.125|387 → 393|631584 → 641376|74993|28131|
|11|depth|-1.7025972818490414|14.5|387 → 371|631584 → 605472|53927|5501|
|17|width|1.4146055459743114|16.125|923 → 923|1506336 → 1506336|112329|33433|
|17|depth|-1.3052963610159338|14.5|923 → 923|1506336 → 1506336|67232|16564|

CPU 为一次干净重放 process.cpuUsage 的 user + system 增量，屏幕包含投影、begin 和 move，数字为 numeric，均含 stage 预览，不含 commit 和后续比较。工作量不同，不作性能比率、FPS 或 GPU 推断。

每组都对照独立原编辑器的初态和 stage / commit，比较了真实屏幕预览、提交、撤销、厘米预览和提交。另建新编辑器重算 A2，核 A1=A2 以及撤销后恢复。另一宿主在独立实例中前后相同，未编辑维度与 buildingId 保持。B 的位置缓冲确实改变。补查 A1 与 B 的 parts.id 交集数量依表顺序为 387、371、923、923。生成器允许成员增减，未重签 ID，也不推断增减前后所有成员语义一一对应。未验证同城多栋同时联动。

七通道按 position、normal、aCol、aUv、aSem、index、triangle_member 顺序。前五项为实际 Float32，index 为实际 Uint32。第七项是逐激活面取 memberAt 返回 ID、映射到真实 parts 顺序的 Uint32 数组，逐面核对 macro 和 detail 范围及偏移、唯一覆盖和 ID 有效性。它是派生通道。测试直接比较全量字节、成员 ID 序列、参数和宿主 ID，附录摘要仅供复核。

## 拒绝与限制

- 绑定真实生成器 ID、seed、lotIndex 和当前冻结宿主对象，提交或撤销后更新。每次提交仅接受当前预览凭据。测试包含跨宿主、复制宿主、错 ID、过期宿主、错轴、空轴、高度、单位缺失、非有限、超界、过期票据、忙碌、取消后迟交和失败后旧票据。全套测试中的原件自带夹具保持原样，新入口仅允许上列两栋。
- 校验鼠标按下主键、拖动 buttons、画布范围、相机和视口版本、DPR、矩阵和矩形变化。测试覆盖缺失与过期版本、非法坐标及同版本相机变化。调用者必须提供当前采样，适配层无法证明伪造或未更新的外部版本。无拾取授权、原生事件生命周期或防重入承诺。
- VW-596 只返回有界水平面候选，不写位置。VW-600 默认关闭。实测 nw_01 宽轴采用当前 core/main 索引端点，偏离 2 CSS px 吸附，求得 +1 米并提交 15.743 米，拒绝伪造、拷贝及过期端点。初测轴穿中心导致角点位移不准，已改为吸附时轴穿复核后的实际角点。仅同轴候选，遮挡未知。未遍历所有端点。
- 初测精确 6 米的投影受浮点误差影响。现屏幕端点容差 1e-10 米，先限界再取毫米。两栋双轴复测 6、40 接受，5.9999、40.0001 拒绝。数字按 VW-602 浮点精度检查，限定 m/cm 和毫米网格。
- 未接入未通过的 594、597、599、604。未做高度、真实开洞、放置、框选、触摸、生产 UI、碰撞、实战、像素或硬件 GPU 验收。未跑全仓或其他联合包，未实施其它任务。

## 清洁工作树复跑

Git 2.56.1，Node v24.24.0，Python 3.12.16。Bash 在基线仓库运行，补丁位于同级 out。下列为复跑脚本，候选 tree 检查直接展开记录值。浏览器为额外检查，运行前按下节放置脚本和 Chromium。原始五件 16 项，原 FREEDRAW-1 6 项，新增联合 8 项，Node 共 30 项通过，失败、跳过、取消均为 0。Node 对 experimental loader 给出兼容性警告。示例及指南 ESM 片段另行成功执行。

```bash
dir="$(cd ../out && pwd)"
set -eu
git worktree add --detach ../edit-try c24d267347167d932f0bc8b84139ff7ddfd53852
cd ../edit-try
git apply --check --index "$dir/EDIT-INPUT-1.patch"
git apply --index "$dir/EDIT-INPUT-1.patch"
git diff --cached --check
git write-tree
test "$(git write-tree)" = "400ad98081aafa410427925793c37716356cdade"
node --experimental-loader ./tools/vw138_three_loader.mjs tools/edit_input/example.mjs
node --experimental-loader ./tools/vw138_three_loader.mjs --test tools/tests/edit_input.test.mjs
node --experimental-loader ./tools/vw138_three_loader.mjs --input-type=module <<'JS'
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
JS
node --experimental-loader ./tools/vw138_three_loader.mjs --test tools/tests/vw{593,595,596,600,602}_*.test.mjs
node --experimental-loader ./tools/vw138_three_loader.mjs --test web/tw-buildings/research/vw-181/{drag.test,test}.mjs web/tw-buildings/research/vw-459/test.mjs
(cd .. && python3 -B browser.py)
git apply --check --index "$dir/EDIT-INPUT-1.rollback.patch"
git apply --index "$dir/EDIT-INPUT-1.rollback.patch"
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
git status --short
```

### 实际画布复跑

本机默认 Chromium 不可用，Playwright 下载返回 HTTP 403。在隔离目录通过 npm pack --ignore-scripts @sparticuz/chromium@143.0.4 取得 package/bin/chromium.br，Node zlib.brotliDecompressSync 解至 private/chrome 并设执行权限，未向候选添加依赖。下列临时 browser.py 在 edit-try 的上级目录执行，需要 Python Playwright 和对应的可执行文件。模块仅从本地工作树供应。Chromium 143.0.7499.0 无头模式，真实 getBoundingClientRect 与 devicePixelRatio，画布位图分别为 1200×800、1640×1200。输入坐标为程序投影，无硬件鼠标事件。仅对示例两路提交的尺寸、构件数和三角数做浏览器对照，七通道全量对照在 Node 执行。

```python
from playwright.sync_api import sync_playwright
from pathlib import Path
from urllib.parse import urlparse
import json
root=Path('edit-try').resolve()
html='<script type="importmap">{"imports":{"three":"/web/vendor/three/build/three.module.min.js"}}</script><canvas></canvas>'
def local(route):
 u=urlparse(route.request.url)
 if u.netloc!='edit.invalid': return route.abort()
 if u.path=='/': return route.fulfill(body=html,content_type='text/html')
 p=(root/u.path.lstrip('/')).resolve()
 if p.is_relative_to(root) and p.is_file() and p.suffix in ('.mjs','.js'):
  return route.fulfill(body=p.read_bytes(),content_type='text/javascript')
 route.abort()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='./private/chrome',args=['--disable-gpu'],headless=True)
 for i,(l,t,w,h,dpr) in enumerate([(27,51,960,640,1.25),(116,68,820,600,2)]):
  page=b.new_page(viewport={'width':1152,'height':800},device_scale_factor=dpr)
  page.route('**/*',local)
  page.goto('https://edit.invalid/')
  print(b.version,json.dumps(page.evaluate('''async ([i,l,t,w,h])=>{
   const c=document.querySelector('canvas');
   c.style.cssText='position:absolute;left:'+l+'px;top:'+t+'px;width:'+w+'px;height:'+h+'px';
   c.width=w*devicePixelRatio; c.height=h*devicePixelRatio;
   const {width,height,left,top}=c.getBoundingClientRect();
   const {runExample}=await import('/tools/edit_input/example.mjs');
   const rect={width,height,left,top,dpr:devicePixelRatio,revision:1};
   return {rect,result:runExample(i,rect)};
  }''',[i,l,t,w,h])))
  page.close()
 b.close()
```

```text
{"id":"nw_01","axis":"width","start":14.743406224530188,"delta":1.3815937754697765,"screen":{"value":16.125,"parts":393,"triangles":4716},"numeric":{"value":16.125,"parts":393,"triangles":4716}}
{"id":"ne_01","axis":"depth","start":15.805296361015644,"delta":-1.3052963610159338,"screen":{"value":14.5,"parts":923,"triangles":11076},"numeric":{"value":14.5,"parts":923,"triangles":11076}}
✔ nw_01 width screen, numeric, original, restore (1099.238022ms)
✔ nw_01 depth screen, numeric, original, restore (677.97178ms)
✔ ne_01 width screen, numeric, original, restore (939.135218ms)
✔ ne_01 depth screen, numeric, original, restore (912.296914ms)
✔ host, field, metric syntax, bounds and busy state (248.822756ms)
✔ stale view, invalid input, failed preview and cancelled tickets (316.985942ms)
✔ only indexed core endpoint can snap, displayed candidate never writes placement (168.824382ms)
✔ screen limits accept exact 6/40 and reject pre-rounding overruns (809.120685ms)
ℹ tests 8
ℹ suites 0
ℹ pass 8
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 5691.310523
{ frontageW: 16.125, lotDepth: 16.20259728184901, finish: null } 4716
✔ VW-593 positive: offset canvas, different aspects/DPR map same projected world point consistently (66.495971ms)
✔ VW-593 negative: empty rect, NaN pointer, outside canvas, stale revision, aspect mismatch rejected (1.267697ms)
✔ VW-593 tooth check: invalid negative DPR must be caught (0.294174ms)
✔ VW-593 rework: missing/mismatched viewportRevision and rect.revision strictly rejected (0.567078ms)
✔ VW-595 positive: signed metric deltas along yaw-rotated width/depth/height match ground truth (42.535427ms)
✔ VW-595 negative: near-parallel ray, zero axis, camera change mid-drag, out-of-bounds, NaN rejected (0.856163ms)
✔ VW-595 rework: required cameraSignature and finite positive maxDelta strictly enforced (0.545297ms)
✔ VW-596 positive: oblique ground plane & rotated facade plane preserve initial grab offset (9.758944ms)
✔ VW-596 negative: behind camera, near-parallel ray, zero normal, host bounds violation rejected (5.080299ms)
✔ VW-596 rework: non-finite/inverted bounds rejected and bounds snapshot is frozen (1.939854ms)
✔ VW-600 positive: consistent pixel snap threshold & hysteresis hold across two real buildings and distances (112.486398ms)
✔ VW-600 negative: ambiguous tie, behind-camera/off-screen, stale rev, non-finite pointer rejected (0.87032ms)
✔ VW-600 rework: infinite thresholds, missing rev/candidate rev, and duplicate IDs rejected (6.728214ms)
✔ VW-602 positive: valid meters and cm convert accurately without silent rounding; height flags VW-588 WAIT (2.832637ms)
✔ VW-602 negative: empty-as-0, excess decimals, negative, scientific, NaN/Infinity, out-of-bounds, cancel rejected (0.525309ms)
✔ VW-602 rework: invalid field allowlist and invalid maxDecimals/bounds rejected (0.368894ms)
ℹ tests 16
ℹ suites 0
ℹ pass 16
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 1238.920365
✔ real drag, commit, cancel, undo and independent replay nw_01 (371.89512ms)
✔ real drag, commit, cancel, undo and independent replay nw_03 (147.220373ms)
✔ center conflict is independent of traversal and cannot leak a stale commit (245.63141ms)
✔ reject invalid dimensions, unknown parameters and foreign handles after valid input (176.659478ms)
✔ web/tw-buildings/research/vw-181/test.mjs (858.125158ms)
✔ web/tw-buildings/research/vw-459/test.mjs (745.10096ms)
ℹ tests 6
ℹ suites 0
ℹ pass 6
ℹ fail 0
ℹ cancelled 0
ℹ skipped 0
ℹ todo 0
ℹ duration_ms 1747.606876
143.0.7499.0 {"rect": {"width": 960, "height": 640, "left": 27, "top": 51, "dpr": 1.25, "revision": 1}, "result": {"id": "nw_01", "axis": "width", "start": 14.743406224530188, "delta": 1.3815937754697765, "screen": {"value": 16.125, "parts": 393, "triangles": 4716}, "numeric": {"value": 16.125, "parts": 393, "triangles": 4716}}}
143.0.7499.0 {"rect": {"width": 820, "height": 600, "left": 116, "top": 68, "dpr": 2, "revision": 1}, "result": {"id": "ne_01", "axis": "depth", "start": 15.805296361015644, "delta": -1.3052963610159338, "screen": {"value": 14.5, "parts": 923, "triangles": 11076}, "numeric": {"value": 14.5, "parts": 923, "triangles": 11076}}}
```

### 逐组摘要

sha 为上述七项依序的 SHA256，ids 为成员 ID 序列 JSON 的 SHA256。A2 为独立新建实例。

```json
[
  {
    "seed": 11,
    "axis": "width",
    "target": 16.125,
    "delta": 1.3815937754697765,
    "screenUs": 74993,
    "numericUs": 28131,
    "A1": {
      "members": 387,
      "bytes": 631584,
      "sha": [
        "72c2a4664aa303f1c704fe167d9bc90f3ffd3b8cac238c3584ef9c92e266e0fe",
        "c291db5acbe6018e3d7466ad46a59de99b2f82e88bd7dafceac9ef4c08745e3b",
        "c99c7be38e05d056302dc0a3d4f9c899bb58984303c6dd5b32339eef0f132a14",
        "dbfdd07d894abba74c5a5dc80a7e6490a7c0b6b4614826ba47aac75b6426bb07",
        "84e099ceff91415c9d4799fecf38a52c7c1a8d4bfcdf0e31ce1ec137f45cb2be",
        "10a055963f18c390184056e5703701c8e95f7f44c00f86906026ff9c9332dbb8",
        "f19cf1f13ed39cf4fe5328f9fc0f9b8768981852dac946edcfe7ef22be0fc79b"
      ],
      "ids": "0227b485263da35823cbacd15392fc018dbfea3aed26ee6190525819a8a1fb37"
    },
    "B": {
      "members": 393,
      "bytes": 641376,
      "sha": [
        "acf0d42d3d5c815de0917183b38c2ff21bb544f02a847bcb5c10c946ed49bf95",
        "5e2f4f462e1b89dea4c5d72ceed4f44c764b827cd483e5d41be0b820f9f335bc",
        "9011db0ff8011e7173becb2875841fbbef7c39382d703d78d6f54aae9a917f0a",
        "9024d84dcbcbc775c46ffdccafb2edb285d87e5180bfa92646f8b3bbff4c38ff",
        "5bed4de2109c10166ddad793ff7cc61ed6e18b5599f2e51241ec87570dcf7066",
        "028a9a83589c54c62804279a625953f249689a7374c948cff978a08b6a837e4d",
        "a88ee0e086791eaee6e817acbd83225905b177bf14b2e26a3142fabc6334edfe"
      ],
      "ids": "58a1aff6d55925912fd864fa1bf04415fb00b0de864d13bee9aaa3df7e9be452"
    },
    "A2": {
      "members": 387,
      "bytes": 631584,
      "sha": [
        "72c2a4664aa303f1c704fe167d9bc90f3ffd3b8cac238c3584ef9c92e266e0fe",
        "c291db5acbe6018e3d7466ad46a59de99b2f82e88bd7dafceac9ef4c08745e3b",
        "c99c7be38e05d056302dc0a3d4f9c899bb58984303c6dd5b32339eef0f132a14",
        "dbfdd07d894abba74c5a5dc80a7e6490a7c0b6b4614826ba47aac75b6426bb07",
        "84e099ceff91415c9d4799fecf38a52c7c1a8d4bfcdf0e31ce1ec137f45cb2be",
        "10a055963f18c390184056e5703701c8e95f7f44c00f86906026ff9c9332dbb8",
        "f19cf1f13ed39cf4fe5328f9fc0f9b8768981852dac946edcfe7ef22be0fc79b"
      ],
      "ids": "0227b485263da35823cbacd15392fc018dbfea3aed26ee6190525819a8a1fb37"
    }
  },
  {
    "seed": 11,
    "axis": "depth",
    "target": 14.5,
    "delta": -1.7025972818490414,
    "screenUs": 53927,
    "numericUs": 5501,
    "A1": {
      "members": 387,
      "bytes": 631584,
      "sha": [
        "72c2a4664aa303f1c704fe167d9bc90f3ffd3b8cac238c3584ef9c92e266e0fe",
        "c291db5acbe6018e3d7466ad46a59de99b2f82e88bd7dafceac9ef4c08745e3b",
        "c99c7be38e05d056302dc0a3d4f9c899bb58984303c6dd5b32339eef0f132a14",
        "dbfdd07d894abba74c5a5dc80a7e6490a7c0b6b4614826ba47aac75b6426bb07",
        "84e099ceff91415c9d4799fecf38a52c7c1a8d4bfcdf0e31ce1ec137f45cb2be",
        "10a055963f18c390184056e5703701c8e95f7f44c00f86906026ff9c9332dbb8",
        "f19cf1f13ed39cf4fe5328f9fc0f9b8768981852dac946edcfe7ef22be0fc79b"
      ],
      "ids": "0227b485263da35823cbacd15392fc018dbfea3aed26ee6190525819a8a1fb37"
    },
    "B": {
      "members": 371,
      "bytes": 605472,
      "sha": [
        "aed525c92fc0186ae2b3a859d56d2be1134316794cffcdfc222bb971173f97e3",
        "0abce4659718d3d70f6bc38e73f7547e79a9e91a10710ec52f62743d4cb3eed4",
        "3a95e801ffd239937dcae8f1be45cc4ed92a22f67d436aea0d2ad17a6b17476d",
        "81dbc1adfc4a05258166f50fda75d1d3426580c68d5c851b31e49cc9dcc5d7df",
        "515d241de9e91ace1dcf74d84878592adf4761ed395d68b137ac6db262447346",
        "105cf3db04be9726acc515a0e8b94e610bc646a1936b0b6f6a60605879ef8cb1",
        "53d1d765f0a84b09179c03f9dce7476165d951dc1acbd31c81c3fbb21af0dc3d"
      ],
      "ids": "391990694e350a09e1071168be79fc92dba6c452b21af5be0e84214c3e8c931d"
    },
    "A2": {
      "members": 387,
      "bytes": 631584,
      "sha": [
        "72c2a4664aa303f1c704fe167d9bc90f3ffd3b8cac238c3584ef9c92e266e0fe",
        "c291db5acbe6018e3d7466ad46a59de99b2f82e88bd7dafceac9ef4c08745e3b",
        "c99c7be38e05d056302dc0a3d4f9c899bb58984303c6dd5b32339eef0f132a14",
        "dbfdd07d894abba74c5a5dc80a7e6490a7c0b6b4614826ba47aac75b6426bb07",
        "84e099ceff91415c9d4799fecf38a52c7c1a8d4bfcdf0e31ce1ec137f45cb2be",
        "10a055963f18c390184056e5703701c8e95f7f44c00f86906026ff9c9332dbb8",
        "f19cf1f13ed39cf4fe5328f9fc0f9b8768981852dac946edcfe7ef22be0fc79b"
      ],
      "ids": "0227b485263da35823cbacd15392fc018dbfea3aed26ee6190525819a8a1fb37"
    }
  },
  {
    "seed": 17,
    "axis": "width",
    "target": 16.125,
    "delta": 1.4146055459743114,
    "screenUs": 112329,
    "numericUs": 33433,
    "A1": {
      "members": 923,
      "bytes": 1506336,
      "sha": [
        "a65cd56e9d16a199ebe139c871897004f7927d198b580c2e56874f7cff72b0b3",
        "f92a51cbd3d826fb0f415eb68c9b7e84dcc0abad36a123ad4356c9c6c854653e",
        "4e98291175a72729d4857a24eae42352071abb3e45f295f82cb3a0d6cc30190d",
        "26be9033dc6cbc1578eb263efcab7143680b53e75124162c6ed4b0e4f0d35936",
        "e55791fca61d044f17f1d3dad5d4b95ec77429534e4a3d568af523e63de49fb6",
        "ed72752cc747741d6da9ecf4cd61fba413ecb86638e4635dfa0ee5fa3e3d7f4c",
        "8e5608fab12977d4c5bc1067fe28bef4f1b33296b887dbe885510a23e191d486"
      ],
      "ids": "bd650183682443497bdb558363f833dc75968687f8ce2a87b48a0af4cff3d12f"
    },
    "B": {
      "members": 923,
      "bytes": 1506336,
      "sha": [
        "17d6bd44cc689ce10b5bfa47f26edcd4f59b822c7261c0847229a740117b5402",
        "f92a51cbd3d826fb0f415eb68c9b7e84dcc0abad36a123ad4356c9c6c854653e",
        "4e98291175a72729d4857a24eae42352071abb3e45f295f82cb3a0d6cc30190d",
        "010f11b2f3f5d36a73b30a43a64eb77b80b529a046595ecd653f1b1d845b70d1",
        "e55791fca61d044f17f1d3dad5d4b95ec77429534e4a3d568af523e63de49fb6",
        "ed72752cc747741d6da9ecf4cd61fba413ecb86638e4635dfa0ee5fa3e3d7f4c",
        "8e5608fab12977d4c5bc1067fe28bef4f1b33296b887dbe885510a23e191d486"
      ],
      "ids": "bd650183682443497bdb558363f833dc75968687f8ce2a87b48a0af4cff3d12f"
    },
    "A2": {
      "members": 923,
      "bytes": 1506336,
      "sha": [
        "a65cd56e9d16a199ebe139c871897004f7927d198b580c2e56874f7cff72b0b3",
        "f92a51cbd3d826fb0f415eb68c9b7e84dcc0abad36a123ad4356c9c6c854653e",
        "4e98291175a72729d4857a24eae42352071abb3e45f295f82cb3a0d6cc30190d",
        "26be9033dc6cbc1578eb263efcab7143680b53e75124162c6ed4b0e4f0d35936",
        "e55791fca61d044f17f1d3dad5d4b95ec77429534e4a3d568af523e63de49fb6",
        "ed72752cc747741d6da9ecf4cd61fba413ecb86638e4635dfa0ee5fa3e3d7f4c",
        "8e5608fab12977d4c5bc1067fe28bef4f1b33296b887dbe885510a23e191d486"
      ],
      "ids": "bd650183682443497bdb558363f833dc75968687f8ce2a87b48a0af4cff3d12f"
    }
  },
  {
    "seed": 17,
    "axis": "depth",
    "target": 14.5,
    "delta": -1.3052963610159338,
    "screenUs": 67232,
    "numericUs": 16564,
    "A1": {
      "members": 923,
      "bytes": 1506336,
      "sha": [
        "a65cd56e9d16a199ebe139c871897004f7927d198b580c2e56874f7cff72b0b3",
        "f92a51cbd3d826fb0f415eb68c9b7e84dcc0abad36a123ad4356c9c6c854653e",
        "4e98291175a72729d4857a24eae42352071abb3e45f295f82cb3a0d6cc30190d",
        "26be9033dc6cbc1578eb263efcab7143680b53e75124162c6ed4b0e4f0d35936",
        "e55791fca61d044f17f1d3dad5d4b95ec77429534e4a3d568af523e63de49fb6",
        "ed72752cc747741d6da9ecf4cd61fba413ecb86638e4635dfa0ee5fa3e3d7f4c",
        "8e5608fab12977d4c5bc1067fe28bef4f1b33296b887dbe885510a23e191d486"
      ],
      "ids": "bd650183682443497bdb558363f833dc75968687f8ce2a87b48a0af4cff3d12f"
    },
    "B": {
      "members": 923,
      "bytes": 1506336,
      "sha": [
        "6c4c05eb7c56c78148f69158129328401a6512a6d6f642a34e38a6ee74b98199",
        "f92a51cbd3d826fb0f415eb68c9b7e84dcc0abad36a123ad4356c9c6c854653e",
        "4e98291175a72729d4857a24eae42352071abb3e45f295f82cb3a0d6cc30190d",
        "90d9101fc26eca006a404823ae8036ab54066ba99fb1e2f4a57e426dce2010e5",
        "e55791fca61d044f17f1d3dad5d4b95ec77429534e4a3d568af523e63de49fb6",
        "ed72752cc747741d6da9ecf4cd61fba413ecb86638e4635dfa0ee5fa3e3d7f4c",
        "8e5608fab12977d4c5bc1067fe28bef4f1b33296b887dbe885510a23e191d486"
      ],
      "ids": "bd650183682443497bdb558363f833dc75968687f8ce2a87b48a0af4cff3d12f"
    },
    "A2": {
      "members": 923,
      "bytes": 1506336,
      "sha": [
        "a65cd56e9d16a199ebe139c871897004f7927d198b580c2e56874f7cff72b0b3",
        "f92a51cbd3d826fb0f415eb68c9b7e84dcc0abad36a123ad4356c9c6c854653e",
        "4e98291175a72729d4857a24eae42352071abb3e45f295f82cb3a0d6cc30190d",
        "26be9033dc6cbc1578eb263efcab7143680b53e75124162c6ed4b0e4f0d35936",
        "e55791fca61d044f17f1d3dad5d4b95ec77429534e4a3d568af523e63de49fb6",
        "ed72752cc747741d6da9ecf4cd61fba413ecb86638e4635dfa0ee5fa3e3d7f4c",
        "8e5608fab12977d4c5bc1067fe28bef4f1b33296b887dbe885510a23e191d486"
      ],
      "ids": "bd650183682443497bdb558363f833dc75968687f8ce2a87b48a0af4cff3d12f"
    }
  }
]
```
