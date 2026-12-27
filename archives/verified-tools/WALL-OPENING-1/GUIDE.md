# WALL-OPENING-1 调用指南

限定于虚构游戏中的静态墙片显示。Node 24 使用仓内 Three r180 和现成 loader。直接从干净的 handlast/vector-world 基线应用正向补丁。两份 R2 原模块与原测已随补丁完整带入，无需另装。先在独立工作区使用，勿在已应用其它候选的目录叠加。

```bash
# 在基线仓库根目录运行。将 PKG 换成解压后的绝对目录。
PKG=/absolute/path/to/WALL-OPENING-1
git rev-parse HEAD HEAD^{tree}
# 期望 c24d267347167d932f0bc8b84139ff7ddfd53852 和 031f1e56c44b5c59385326641c1f3e8a7841e388
git apply --check --index "$PKG/WALL-OPENING-1.patch"
git apply --index "$PKG/WALL-OPENING-1.patch"
git write-tree
node --no-warnings --loader ./tools/vw138_three_loader.mjs --input-type=module < "$PKG/example.mjs"
node --no-warnings --loader ./tools/vw138_three_loader.mjs --test tests/profile-opening/*.mjs
node --test --test-concurrency=1 web/tests/tw-city.test.mjs web/tests/tw-city-perf.test.mjs tools/vw138143_city_adapter.test.mjs
```

## 一次调用

下面例子使用真实生成的墙片。修改厚度或角色时，从同一份源重新调用。一个结果只包含被选墙片的剩余分层。示例结束后释放几何。实际显示使用期间应保留几何。

```js
import { planDistrict } from './web/tw-buildings/city/district.mjs';
import { generateBuilding } from './web/tw-buildings/city/grammar.mjs';
import { bakeLayeredWall } from './web/tw-buildings/city/profile-opening/layeredWallOpening.mjs';

const seed = 11, count = 10, lotId = 'nw_01';
const lot = planDistrict(seed, count).lots.find(l => l.id === lotId);
const hostId = lotId + '/gf/back/wall0';
const member = generateBuilding(lot, seed).parts.find(p => p.id === hostId);
const edit = {
  source: { kind: 'city', seed, count, lotId, member },
  hostId, thickness: 0.02,
  openings: [{ id: 'w', u0: 1.5, u1: 2.5, v0: 1, v1: 2 }],
  inner: { role: 'wood', color: 0xbb895c },
  outer: { role: 'concrete', color: 0xb6b6b2 },
  core: { role: 'wood' },
};
for (const thickness of [0.02, 0.6]) {
  const wall = bakeLayeredWall({ ...edit, thickness });
  console.log(wall.hostId, thickness, wall.parts.length, wall.baked.tris(),
    wall.openingArea, wall.solidVolume, wall.sharedInterfaces.length);
  wall.baked.geometry.dispose();
}
```

如需复现 4 × 3 的 617 局部墙片，可以在同一模块中使用以下输入。

```js
const result = bakeLayeredWall({
  source: { kind: 'panel', hostId: 'probe', width: 4, height: 3, origin: [0,0], yaw: 0, baseY: 0 },
  hostId: 'probe', thickness: 0.4,
  openings: [{ id: 'window', u0: 1.5, u1: 2.5, v0: 1, v1: 2 }],
  inner: { role: 'wood', thickness: 0.05 },
  outer: { role: 'concrete', thickness: 0.05 }
});
console.log(result.solidArea, result.openingArea, result.parts.length); // 11 1 12
result.baked.geometry.dispose();
```

## 输入边界

- `city` 模式限固定版本 `planDistrict(seed,count)` 返回的地块、`generateBuilding(lot,seed)` 产出的原始 `<lot>/gf/back/wallN`。逐字段比对重建源。以原墙内侧中心为局部基准，沿原建筑 −Z 向外增厚，u 沿原建筑 −X。侧面和任意其它构件不接受。其它表面可在已知且确认坐标的情况下按下面的独立墙片合同提供，不自动推定外侧。
- `panel` 是调用方自行声明的 617 墙域，仅核对 hostId、有效输入和浮点表达，不认证城市来源。局部 x = u − width/2，y = baseY + v，z 从 0 到玩家总厚度，origin 为内表面中线的世界 [x,z]，yaw 用弧度。默认 [0,0]、0、baseY=0、lod=macro。无自动中心锚定或原手动墙基准换算。
- 开口必须显式传数组，空数组表示完整分层墙。每个矩形有唯一非空 id，宽高为正，边界位于墙域内。可触边和共边，拒绝重叠、整墙切空和会被 617 合并的不同切线。长度单位为米。仅限有限小批量输入，沿用 617/621 的 1e−7 阈值及 stock bake 的退化面限制。检查烘焙属性、三角方向与开口边界的 Float32 折叠，极端坐标与任意精度未验。
- inner、outer 必填。role 采用 CITY_ROLE_SEM 自身的键。color 可选，为 0 到 0xffffff 的整数。两侧未指定的厚度分别取总厚度的 1/8，与 role 无关。显式厚度原值保留，超预算直接报错。余量大于 1e−7 才能生成一个 core，默认沿用 621 的内层角色与默认芯色，也可指定 core 的 role、color。厚度和按 JS Number 计算，恰好用尽时须省略 core，微小正余量明确拒绝。无独立 core 厚度或 top。颜色默认值与长轴 UV 规则均来自原工具。
- `parts` 是实际烘焙输入。不要再附加原整片、617 原实片或 621 整面层。合批时用 `parts.flatMap(p => p.id === hostId ? wall.parts : [p])` 替换唯一已验证的原成员，再按原方式 bakeSector。整栋其它构件（包括楼体核心）仍存在。撤销时丢弃临时结果，使用未改源重烘焙。工具不写回、不保管历史。
- `baked.geometry` 为 THREE.BufferGeometry，`baked.memberAt(hit)` 用当前索引内的 faceIndex 返回层 ID。按 `parts` 的 id 查回 hostId、pieceId、layer。片 ID 为含来源、墙框架、u/v 边界的确定性 JSON 数组字符串，层 ID 追加 621 后缀。同框架、同矩形改颜色/厚度不改片 ID。partitionIndex 仅供本次查 rects，旧序号可能指向另一块。跨修订持久引用、拆并映射未实现。
- `sharedInterfaces` 按局部相邻棱柱对给出正面积接触，含部分重合的分片边界。每对计一次，实际两侧闭面均保留。该数值不等于重复三角形数。zeroCoincidentFaces=false。未做真实像素、GPU、UI、通行、物理或生产验证，均 WAIT_INPUT。

## 回退补丁

在同一未再编辑的候选工作区执行。若检查报冲突，先保留自己的改动。

```bash
git apply --check --index "$PKG/WALL-OPENING-1.reverse.patch"
git apply --index "$PKG/WALL-OPENING-1.reverse.patch"
git write-tree
git status --short
```

期望返回基线树且工作区干净。
