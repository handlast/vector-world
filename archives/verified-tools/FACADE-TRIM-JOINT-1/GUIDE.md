# FACADE-TRIM-JOINT-1 使用说明

适用于 Vector World 的 ART-GRAMMAR-1 独立分支。Node 24 离线静态显示编辑，复用仓内 Three r180 和现有建筑生成器。无需安装依赖。交付中没有网页开关、运行时入口或新楼型。

## 从固定树开始

先把本目录放在仓库外，在一个独立、干净的仓库副本根目录执行 Bash。先将 FACADE_PACKAGE_DIR 设置为归档目录的绝对路径。

```bash
set -eu
dir=${FACADE_PACKAGE_DIR:?set path to FACADE-TRIM-JOINT-1 archive folder}
(cd "$dir" && sha256sum -c SHA256SUMS)
art=9c7ac29492ce8518ccd5242b0c2521561c07c578
candidate=4300e615152c8a123ea1a45777921ca48fdb063d
test "$(git write-tree)" = "$art"
git apply --index --check "$dir/forward.patch"
git apply --index "$dir/forward.patch"
test "$(git write-tree)" = "$candidate"
git diff --cached --check "$art"
node --experimental-loader ./tools/vw138_three_loader.mjs "$dir/example.mjs"
node --experimental-loader ./tools/vw138_three_loader.mjs --test research/vw_art_batch_d/test*.mjs
```

公开基线为 review/art-grammar-1 的 `60b086bf24ee2de539083231789032951184d3bb`。如只有产品 `c24d267347167d932f0bc8b84139ff7ddfd53852`，先在它的干净副本运行以下命令，再执行上段。原 ART 补丁单独提供，勿把两套 653–655 或整包七增量再次叠加。

```bash
base=${ART_PATCH_PATH:?set path to ART-GRAMMAR-1.patch}
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
echo "4b502aecd3b30e678040c54cba66c1440d4a1b71e61780ab4a5d0e3a2f8d5912  $base" | sha256sum -c -
git apply --index --check "$base"
git apply --index "$base"
```

## 直接调用

在仓库根目录的 ESM 脚本中调用以下入口。完整可执行示例在 `example.mjs`，它对两个种子的多栋楼实际执行编辑、烘焙和恢复。

```js
import { planDistrict } from './web/tw-buildings/city/district.mjs';
import { generateBuilding } from './web/tw-buildings/city/grammar.mjs';
import { applyFacadeTrim } from './research/vw_art_batch_d/facadeTrimJoint.mjs';

const seed = 11, count = 30;
const lot = planDistrict(seed,count,'terrace').lots.find(l => l.archetype === 'office');
const source = generateBuilding(lot,seed);
const call = (host,change) => applyFacadeTrim(host,{version:1,seed,count,lotId:lot.id,...change});
const a = call(source,{trim:{faces:['back'],depthM:.08,includeMullion:true}});
const b = call(a,{back:{recipe:'solid_all'}});
const c = call(b,{back:{recipe:'checker'}});
const reset = call(c,{trim:{mode:'remove'}});
```

- 每次传一个真实的 terrace 宿主及同一组参数。version 固定为 1，表示编辑参数版本。seed 为安全整数，count 为 1–30，lotId 是实际地块。入口用生成器复原宿主、配方和自有衍生件并对照输入。首次输入没有 count 元数据，若不同 count 生成完全相同的该楼，无法区分历史 count。活动编辑会保留这组参数。不要删改结果上的追溯字段。
- 只提交需要变更的组。成功返回独立楼对象，未选楼保持原样。校验通过的 cancel:true 或空操作返回原引用。错误抛出异常，无部分提交。可直接保留原对象撤销，或调用 checker 并移除各自的组。
- back 接受 recipe 和可选 locks。配方为 checker、columns、floors、window_all、solid_all。例 `{recipe:'solid_all',locks:[{tier:'main',floor:1,bay:0,kind:'win'}]}`。tier 为 main 或 setback，floor、bay 取实际槽的整数，kind 为 win 或 solid。每次传入背面配方会替换旧锁。仅影响楼上背面实际槽，地面店窗与门、前立面和其它构件保留。
- trim 使用 trimTag 标识整组，默认 std。faces 默认 ['back']，也支持 left、right。depthM 为 (0,0.35]，trimHeightM 为 (0,0.25]，includeMullion 为布尔值。无窗时该组保留参数、输出零件数为零，恢复窗后自动重建。用 `{trimTag:'std',mode:'remove'}` 删除整组意图。需独立控制的侧边请用另一个标签。trimMeta.addedCount 是当前所有窗饰组的总数。
- arc 以 face 和 trimId 标识，默认 front 和 arc。例 `{face:'front',innerRadiusM:1.2,outerRadiusM:1.45,centerY:3.2}`。计量用米，沿面水平坐标 centerX 默认为 0，centerY 为实际世界高度。正向角 startRad 到 endRad 默认 0 到 π，跨度最多一周，角绝对值不超过 10⁶ rad。thicknessM 默认 0.18、上限 1.5。maxChordSagM 默认 0.05。maxSegments 默认 32、每组硬上限 64。拒绝跨退台、越界、退化和超预算。弧饰属于独立装饰，窗饰选择不触及它。
- trim 与 arc 都可用已映射的 role 和 24 位整数 color。组更新按完整参数替换，未填写的字段回到默认值。mode 默认 replace，可指定 idempotent 拒绝异参、reject 拒绝已存在组、remove 移除整个指定组。
- 第三方装饰可追加在完整生成序列之后，须为同楼 ID 前缀、同原点与朝向的有效 detail 构件，避开窗槽及工具所有权路径。外部窗依赖用 sourceWindowId 或窗 ID 子路径标出，变更会使其失去来源时拒绝整次操作。无法推断未声明的附件依赖。旧版仅凭名字或元数据的装饰请从原宿主重新调用，入口不做跨版迁移。

## 撤回补丁

仅在未叠加其它改动的候选副本执行。若从产品树起步且还要撤销 ART，继续执行最后两条注释内命令。

```bash
test "$(git write-tree)" = "$candidate"
git apply --index --check "$dir/reverse.patch"
git apply --index "$dir/reverse.patch"
test "$(git write-tree)" = "$art"
# git apply --index --reverse "$base"
# test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
```
