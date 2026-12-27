# PREVIEW-CONSUMER-SAVE-1 使用指南

适用 Node 24、Git 和仓内 Three。只在本地独立副本运行。可检验虚构建筑配方能否重生成、选中构件、变色并恢复，以及静态显示构件能否对应回源成员。无游戏运行时、浏览器或硬件依赖。

## 复验

下载本目录归档文件后，运行 `sha256sum -c SHA256SUMS`。以下累计与相对HOST-PORT-SHELL-1增量路径分别精确恢复；已含前置，禁止重复叠加。参见[前置工具](../HOST-PORT-SHELL-1/GUIDE.md)。原始历史收件仅保留于内部，不是复跑本工具所需。

## 保留可用副本

在空闲终端执行，后续命令沿用同一个 shell。累计补丁含整个 host 和 605。若已有独立、无未暂存修改的指定 host 索引树，跳过克隆和 checkout，在其根目录运行从 `git diff --quiet` 开始的命令。不要重复叠加原件。

```bash
set -e
O=/absolute/path/to/PREVIEW-CONSUMER-SAVE-1
B=c24d267347167d932f0bc8b84139ff7ddfd53852
W=$(mktemp -d)
git clone -q --no-hardlinks --no-checkout /absolute/path/to/local/vector-world "$W/repo"
cd "$W/repo"
git checkout -q --detach "$B"
git diff --quiet
start=$(git write-tree)
case "$start" in
  031f1e56c44b5c59385326641c1f3e8a7841e388) test "$(git rev-parse HEAD)" = "$B"; suffix='' ;;
  db261d17bf00e2586c19060ae95f1e4494afbc10) suffix=.incremental ;;
  *) echo '基线不符' >&2; exit 1 ;;
esac
git apply --index --check "$O/forward$suffix.patch"
git apply --index "$O/forward$suffix.patch"
test "$(git write-tree)" = "$(cat "$O/TREE")"
run_preview() { node --no-warnings --loader ./tools/vw138_three_loader.mjs "$1"; }
run_preview "$O/example.mjs"
run_preview research/preview/test.mjs
run_preview "$O/requests.mjs"
run_preview "$O/fault.mjs"
```

## 调用

在仓库根目录创建自己的 ESM 调用文件，用上述 `run_preview` 加载。示例也可直接运行。外来 JSON 必须走 load，勿用 saveRecipe 给旧文件补版本。

```js
import {plannedRecipe,saveRecipe,createPreview,readRoom,ALLOWED_REPO_ROOMS}
  from './research/preview/preview.mjs';

const session=createPreview();
const a=plannedRecipe(11,1,0);
const b=saveRecipe({...a.recipe,paletteOverride:{glass:0}});
if (!b.ok) throw Error(b.code);
const loaded=session.load(b.json,'all');
if (!loaded.ok) throw Error(loaded.code);
const {bridge,recipe:{lotId:id}}=loaded;
const name=bridge.listMembers(id).find(v=>v.endsWith('/left/doorTransom'));
const key=bridge.getMemberKey(id,name);
const {member}=bridge.lookupMemberByKey(key);
const host=bridge.getHost(id);
const view=host.preview(bridge.getRecord(id),member.sourcePart,'left');
const display=bridge.consumeDisplay(view);
const copy=display.readBuffers(view.display.id);
host.rollback(view);
display.dispose();

bridge.setMemberColor(key,[1,0,1]);
const {arrays,partIds}=bridge.readBuffers(id);
const faceIndex=member.start/3;
console.log(bridge.memberAt(id,{faceIndex}),partIds[arrays.triangle_member[faceIndex]]);
console.log(session.requestCapture('B',{camName:'hero',width:1280,height:720}));
bridge.restoreBuildingColors(id);
session.load(a.json);
session.dispose();
console.log(readRoom(ALLOWED_REPO_ROOMS[0]));
```

- `plannedRecipe(seed,districtCount=1,index=0)` 从规划器取得精确宽深和地块 ID。保存返回 `{ok,recipe,json}`，应用可自行写读 UTF-8 字符串。直接 saveRecipe 的 count 默认沿用原接口的 12。seed 为正安全整数，count 为 1–30，lotId 必须在该规划切片。配方的 schema、源码摘要、尺寸、字段、颜色与高度都校验。旧 v1、串改版本、未支持字段及无效值返回错误。版本是实现兼容性检查，内容可编辑，不能作为来源签名。
- 原尺寸在本次 load 建立全新的 host 和 605 生成。高度可传 `height:{mode:'fixed_floors_floor_h',groundH:8}` 或 `height:{mode:'set_floors',floors:12}`，按 588 校验并保存有效编辑字段。宽深单独可改到 [6,40]，保持生成器的数值精度，此时仅 `UNVERIFIED` 静态生成，host、record、tag、sourcePart 为空，拒绝叠加高度。玻璃配方只支持 `paletteOverride:{glass:整数}`，范围 0–0xffffff。改动送入 glass 和 storefront 的显示烘焙。源楼体与标签不改。
- `load(json,lod='all')` 只加载一栋，支持 macro、detail、all。切换 LOD 请重新 load 并重新取键。验证失败保留原代。成功重载、销毁或 host.edit 后，旧桥拒绝访问。host.rollback 只撤回该显示视图。保持原始对象引用，按需 dispose。独立会话互不授信。已取出的数组副本和 JSON 无法撤回，也没有验证权。
- `readBuffers` 按当前显示返回副本。position、normal、color 对应三分量，uv 二分量，aSem 四分量，均为 Float32Array。保留全部顶点，按实际绘制范围截取 Uint32Array 的 index。triangle_member 是每个活动三角对应的 Uint32 构件下标，查询 partIds 得 ID。成员 start/end 以 index 元素为单位，左闭右开。显示壳派生件没有 605 标签。getBuildingProvenance 是烘焙初值，临时选色的实际结果读 readBuffers。restoreBuildingColors 回到当前配方的烘焙初值。
- `requestCapture` 只申请本次载入的单栋静态缓冲，阶段由调用者声明为 A1、B 或 A2。可改 camName、presetKey、width、height。关联数据通过 requests.mjs 复跑生成。entryHtml 仅给出城市机位参考。没有把显示壳、静态房间或编辑结果注入该网页，也没有执行拍摄。readRoom 独立读取固定的三份未测绘游戏数据，不推断房间与生成楼体对应关系。
- `probe.mjs` 为原验收探针的四项子集，使用当前目录模块和新临时文件，并捕获只读属性赋值失败。故障注入只改临时副本。`requests.mjs` 实际写读临时配方文件，输出九份申请。三者均用上述 loader。

## 撤回

只在安装后没有其他改动的同一副本运行。增量撤回保留 host。

```bash
git diff --quiet
test "$(git write-tree)" = "$(cat "$O/TREE")"
git apply --index --check "$O/reverse$suffix.patch"
git apply --index "$O/reverse$suffix.patch"
test "$(git write-tree)" = "$start"
```
