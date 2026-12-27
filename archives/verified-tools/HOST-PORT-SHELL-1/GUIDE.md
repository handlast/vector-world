# HOST-PORT-SHELL-1 使用指南

Node 24，离线虚构游戏建筑预览。依赖已归档的 GENERATOR-HEIGHT-TAGS-1。示例和测试都用仓内 Three。无需安装、联网或启动游戏。

## 从头复验

先下载本目录全部归档文件，运行 `sha256sum -c SHA256SUMS`。在精确基线的独立干净副本按下面步骤运行；累计与增量二选一。原605目录另见 [GENERATOR-HEIGHT-TAGS-1](../GENERATOR-HEIGHT-TAGS-1/GUIDE.md)。

## 单独应用

在独立干净仓库根目录，按当前索引树二选一。不要重复叠加原件。以下在同一 shell 执行，遇错停止。

```bash
set -e
O=/absolute/path/to/HOST-PORT-SHELL-1
git diff --quiet
start=$(git write-tree)
case "$start" in
  031f1e56c44b5c59385326641c1f3e8a7841e388)
    test "$(git rev-parse HEAD)" = c24d267347167d932f0bc8b84139ff7ddfd53852
    suffix='' ;;
  8064656a152d41581a032f381af24a2d52bcbd14) suffix=.incremental ;;
  *) echo '基线不符' >&2; exit 1 ;;
esac
git apply --check --index "$O/forward$suffix.patch"
git apply --index "$O/forward$suffix.patch"
test "$(git write-tree)" = db261d17bf00e2586c19060ae95f1e4494afbc10
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$O/example.mjs"
node --no-warnings --loader ./tools/vw138_three_loader.mjs tools/host_port_shell/test.mjs
node "$O/fault.mjs"
```

## 实际调用

在仓库根目录的 ESM 文件中使用以下入口。与示例一样使用上述 loader。

```js
import {planDistrict} from './web/tw-buildings/city/district.mjs';
import {createHost} from './tools/host_port_shell/host.mjs';

const host = createHost(planDistrict(11,1).lots[0],11,
  {mode:'fixed_floors_floor_h',groundH:8});
const r = host.current;
const p = r.building.parts.find(x => x.id.endsWith('/left/doorTransom'));
const v = host.preview(r,p,'left');
host.validate(v);
const uvn = v.frame.worldToLocal(v.outward.center);
const xyz = v.frame.localToWorld(uvn);
const originalPart = r.building.parts[v.display.sourceIndices[v.display.selectedIndex]];
const restored = host.rollback(v);
```

- 每次建会话只生成一次。地块、种子和编辑输入沿用 605。编辑用 `host.edit(height)`，传 `null` 重生成原始楼体。支持 `fixed_floors_floor_h` 的 groundH 和/或 floorH，或 `{mode:'set_floors',floors:12}`。输入范围见 605。失败保留原代。成功后重新读取 current 并重选成员。即使恢复相同几何，旧引用也已过期。
- `preview(record, member, expectedFace)` 只接受本会话 current 与其 parts 中的实际引用。第三参数可省略。可用名字在当前数组中查找对象，名字本身没有验证权。共同预览限 main 单层单面的静态构件，返回局部坐标、锚点、生成器标签、原 core 引用及显示楼体。标签给的是立面与层，未判定任意成员就是门窗或可穿行开口。跨层、屋面、退台联合壳等返回 WAIT 错误。
- frame 的 u、v、n 分别沿立面横向、竖直向上和向外，零点在成员中心。localBounds 和 localSize 沿建筑局部 xyz。538 的 front/back 是原始挤出面。用 outward 读取与本次立面外法线一致的真实面。左侧示例为 side:3。任一支持的静态构件也可仅调用 `host.anchors(r,p)`，含原 core。消费前检查 `host.validateAnchors(r,anchors)` 或整份 `host.validate(v)`，成功返回 true，失败抛错。勿单独依赖 verified 字段。
- display 是只读静态数据，id 含 preview，parentRev 指向生成对象版本。每个主段楼层派生一个底板和四条外壁，保留退台 core。以 `bakeSector(display.parts,{owner:display.id,keyColors:display.paletteColors})` 烘焙。示例用 Three 的短射线和 memberAt 从实际命中查回所选构件，结束释放资源。sourceIndices 按显示构件顺序映射到真实源下标，null 表示派生件。
- `rollback(v)` 重建并核对原始构件，只撤回该份预览及其锚点。返回 RESTORED_COPY，源记录始终未改。显示副本、逆向副本、JSON、其他会话与单独生成的 605 记录都不能作为本会话的原件。会话限同进程可信模块，无跨进程签名或全局最新代。
- 旧 619/620/538 几何入口返回 UNVERIFIED。旧 editMode 只描述高度字段差异，sourceRev 和自报 sourceVersion 只供诊断。原 538 含 sourceParts 的路径仍可比较几何，不提供来源证明。禁止把显示数据当作真实结构、物理、通行或可见性结果。真实显示、生产与设备，以及旧固定源码门禁均 WAIT。

## 撤回补丁

只在前述同一独立副本尚未另改时执行。增量逆补丁保留 605。

```bash
git diff --quiet
test "$(git write-tree)" = db261d17bf00e2586c19060ae95f1e4494afbc10
git apply --check --index "$O/reverse$suffix.patch"
git apply --index "$O/reverse$suffix.patch"
test "$(git write-tree)" = "$start"
```

原619/620兼容回归、538新UNVERIFIED契约、真实对照命令见 REPORT。旧固定源门禁仍拒，新工具只限静态消费。
