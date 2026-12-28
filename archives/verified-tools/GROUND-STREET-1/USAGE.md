# GROUND-STREET-1 共源街面切片

在项目根目录用 Node 24.24.0 和仓内 Three.js 即可复跑。先运行
`node --test web/tests/tw-city.test.mjs`，再按需调用以下入口。

```sh
node --no-warnings --experimental-loader ./tools/vw138_three_loader.mjs --input-type=module <<'JS'
import {createStreetSource, bakeGroundStreet} from './web/tw-buildings/city/ground-street.mjs';
const source = createStreetSource({world:'orchard', seed:11, profile:'hills'});
const {line,baked} = bakeGroundStreet([
  {source, from:[8,0], to:[16,0]},
  {source, from:[16,0], to:[24,0]},
]);
try {
  console.log(source.recipe, line.sampledHeights, baked.tris(), baked.ranges);
  // 这里可用原有 geometry、apply、memberAt 或合装预览链 activeBuffers(baked)。
} finally { baked.geometry.dispose(); }
JS
```

- `source.recipe` 是可 JSON 往返的 vw.ground.street.v1 配方。world 为非空世界名，revision 为数据修订 r1、r2 等，默认 r1。profile 取 flat（默认）、hills、valley，单位 m，baseY 默认 0，本地显示范围 ±512。高度查询坐标范围为 [-512,512]²。
- 数值种子支持非负安全整数、uint64 BigInt、规范十进制字符串。文字用 `{world:'orchard', seedMode:'text', seed:'风铃', profile:'hills'}`。保留 660 R3 s1 对 UTF-16 单元的散列及 673 R3 的数值采样。文字在旧街景中带 text: 前缀。散列不能保证任意两种子高度不同，身份始终保留原文、模式、世界、版本、单位、高度参数和边界。
- 持久化只存 recipe，恢复调用 `createStreetSource(JSON.parse(json))`。每段只给 source、from、to。同一模块实例签发且完整配方相同才可连接，共用首个源采样。外部 ID、回调、复制对象或匿名高度都不能授权。单独复核区块时，从同一配方创建两份独立源，调用 `verifyIndependentChunkSeam(a,b,0,0,'east-west',4,32)`。也支持 north-south。整数步长须整除块长，区块由坐标和块长区分，输入两侧由接口自行采样。
- 仅支持东南侧横街，中心线 z=0，x 为 [7,54] 内严格递增的整数米，端点完全相接。原有 planDistrict → buildStreetscape 生成的 street/asphalt/base、street/sidewalk/SE 经 bakeSector 的可选 emitSurface 接口裁切和细分。保留真实构件材质、ID、LOD、UV、法线和索引范围。每格至多 1 m，各三角形分算法线。路面沿 z 从 0 到 5.5，立面下缘等高，顶面保持 0.16 m 台阶至 z=9。输出是开放表面，接缝为相同 Float32 坐标，法线分面故不共享顶点编号。采样点之间按三角形线性插值。
- 这是独立静态切片，勿与整幅平地重叠绘制。默认 buildStreetscape、bakeSector 和 createCity 保留原路径。未处理标线、花岗岩装饰条、其余道路、交口、实例和建筑。完整预览仍需按区域替换原街面、统一其他构件的高程，再做屏幕和设备验证。本接口没有地块变更、碰撞、破坏、联网或生产接入。
