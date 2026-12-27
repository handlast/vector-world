# ART-GRAMMAR-1 · 站前街的横檐与竖翼

这是独立 city 预览的可选生成规则。把一段街道交给同一规则，得到几种能从侧影辨认的楼型。保留 stock 为默认。地块数据、seed 和楼型来自 planDistrict，预设只表达美术选择。它没有改写自由建造合同，不能用于推断碰撞或真实室内。

## 从基线打开预览

准备 Node 24、Python 3 和 Git，Three r180 随仓。两个补丁放在仓库外。以 Bash 在 handlast/vector-world 仓库根目录执行。

```bash
dir=/absolute/path/to/downloads
git worktree add --detach ../art-try c24d267347167d932f0bc8b84139ff7ddfd53852
cd ../art-try
git apply --check --index "$dir/ART-GRAMMAR-1.patch"
git apply --index "$dir/ART-GRAMMAR-1.patch"
git diff --cached --check
git write-tree
node --test web/tests/tw-city*.test.mjs
python3 -m http.server 8901 --bind 127.0.0.1 --directory web
```

打开 [站前街](http://127.0.0.1:8901/tw-buildings/city/?art=terrace&seed=11&count=30&preset=day&cam=corner&animate=0&t=3)。从原页面选择机位和时段，或在控制台逐条执行下列命令。只比较画面时追加 &capture=1&fixed=960x540。隐藏控件后可用 URL 或控制台切换。

```js
await window.__cityReady
await __city.set({art:'stock'})
await __city.set({art:'terrace'})
await __city.set({cam:'aerial',preset:'night'})
await __city.set({cam:'closeup_shop',preset:'day',seed:17,count:10})
__city.state()
```

## 批量调用

直接在仓库根目录运行。这个例子和网页都经 createCity 进入 planDistrict、generateBuilding、buildStreetscape、bakeSector。各街块共用自身的色彩键。若只需要楼体数据，可使用模块 district.mjs 的 planDistrict(seed, count, 'terrace')，然后将每个 lot 原样传给 grammar.mjs 的 generateBuilding(lot, seed)。请勿直接用 Array.map(generateBuilding)，第二个参数会收到数组序号。

```bash
node --experimental-loader ./tools/vw138_three_loader.mjs --input-type=module <<'JS'
import {createCity} from './web/tw-buildings/city/render.mjs';
import {parseOff} from './web/tw-buildings/city/flags.mjs';
for (const seed of [11,17,23]) for (const art of ['stock','terrace']) {
  const c=createCity({seed,count:30,art,on:parseOff(''),presetKey:'day'});
  try {
    const i=c.info();
    console.log(seed,art,i.buildingsParts,i.tris.buildings_macro+i.tris.buildings_detail,
      c.buildings.filter(b=>b.spec.variant==='house').map(b=>b.id));
  } finally { c.dispose(); }
}
JS
```

## 交给批量生成者的规则

必要的接口约束为原地块身份、同一 seed、有限几何、已映射材质角色和有效的朝向。可选参数 art 为 stock 或 terrace。terrace 的程序接口接受 JS 安全整数种子、1–30 整数楼栋数。URL 的 seed 和 count 先走旧解析器，会回落、舍入或截断，严格校验请用程序接口。仅支持现有真实地块。传入未经绑定的手写对象不能证明来源。

下表是 terrace 的审美偏好，可在未来预设中换掉。核心配置在 art.mjs 的 terraceSpec，立面与屋面几何生成在 grammar.mjs。调整楼型规则后重跑上方命令，按机位看整条街。不要按单个地块 ID 写补丁。

|生成分支|从街面看|从远处看|
|---|---|---|
|mansion 的低层住宅分支 house|暖灰墙、木屏、两开间共用亮暗决定|2–3 层、实体三角山墙和双坡金属檐，无平屋顶机组|
|mansion 其余公寓|暖色阳台深浅错位、暗栏杆|6–9 层、上层退入、设备与水箱按原有空间判断|
|shopfront|克制低位灯箱、遮篷、首开间木屏|窄幅 3–4 层、挑檐压低轮廓|
|office|浅色成对外翼、深窗间带|收进上两层，强调竖向|
|curtain_wall|细分冷色玻璃及银灰翼片|浅退台，仅街角保留冠部信号|
|department|宽雨棚、陶土底色、深浅交替的浅色横檐|上两层退台、去除大媒体板和屋顶广告|

住宅分支按 inner 区或临街宽度小于 10 米选择，地块原类型仍为 mansion。退台宽度不足时取消退台。完整开间按 0.4 米步距选择，余量留给对称端墙，真实地块外边界不取整。住宅按相邻两开间、其他楼型按层决定楼上窗户是否亮灯，窗内纹理仍沿用原着色器。树与树池只在满足临街商铺条件时一起向一侧平移，最大 2.6 米。没有新道路、通行保证、乡间地形、森林或真实门洞。

## 回滚

浏览器切回 stock 即可停用。要撤回全部候选文件，先在终端停止本地服务器，在未继续修改的 art-try 目录直接应用反向文件。

```bash
git apply --check --index "$dir/ART-GRAMMAR-1.rollback.patch"
git apply --index "$dir/ART-GRAMMAR-1.rollback.patch"
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
git status --short
```
