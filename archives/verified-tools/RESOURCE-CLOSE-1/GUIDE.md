# RESOURCE-CLOSE-1 — VW-606 城市展示资源关闭异常

仅限静态显示工具。前置为 [ENGINE-CONTRACT-1](../ENGINE-CONTRACT-1/GUIDE.md) 的候选树 `943f3d09e1e45a46eebb113e2cfe85c4b5927335`。**本包只有相对增量，不直接应用于 main。** Node 24、仓内 Three。将本目录下载到独立工作区之外，设置 D 为本目录的绝对路径，并按 ENGINE 指南先准备精确候选。

```sh
(cd "$D" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = 943f3d09e1e45a46eebb113e2cfe85c4b5927335
git diff --quiet
git apply --index --check "$D/forward.incremental.patch"
git apply --index "$D/forward.incremental.patch"
test "$(git write-tree)" = b3042908ef8816c93415c98ad47976e81ab35191
for f in research/preview/vw606_config_publication/test_close.mjs research/preview/vw606_config_publication/test_vw606.mjs research/preview/test_display_resource.mjs; do
  node --no-warnings --loader ./tools/vw138_three_loader.mjs "$f" || exit 1
done
```

最短调用在仓根运行：

```js
import { Scene } from 'three';
import { createConfigPublisher } from './research/preview/display_resource.mjs';
const pub = createConfigPublisher({scene:new Scene()});
const cfg={seed:11,count:1,shadowSize:128};
if (!pub.publish(cfg).ok) throw Error('publish failed');
pub.getCity().group.addEventListener('removed',()=>{throw Error('after')});
console.log(pub.dispose(),pub.getCity(),pub.getState());
console.log(pub.publish(cfg).deduplicated); // false
console.log(pub.dispose());
```

移除失败时 `preservedPrevious=true` 表示原城市仍挂在原场景，修复钩子后可重试；false 表示原记录已清空。另查 cleanupError。资源回收异常与外部重挂未验。后撤增量保留 ENGINE：

```sh
git apply --index --check "$D/reverse.incremental.patch"
git apply --index "$D/reverse.incremental.patch"
test "$(git write-tree)" = 943f3d09e1e45a46eebb113e2cfe85c4b5927335
git diff --quiet
```
