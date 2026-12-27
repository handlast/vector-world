# STYLE-SOURCE-1：同一源数据的材质和昼夜显示

适用固定艺术树 `review/art-grammar-1` commit `60b086bf24ee2de539083231789032951184d3bb` / tree `9c7ac29492ce8518ccd5242b0c2521561c07c578`。只用于虚构游戏静态建筑显示工具，非生产游戏入口、非实际像素验收。每次创建以真实 seed/count/art/lotId 生成完整源，返回不可变显示快照。无需全局注册表；独立改色可分叉，原源不受影响。不可拿复制的普通对象冒充已绑定源，交给调用方的身份对象严格按当前实例匹配。没有真实捕获时返回 WAIT_INPUT。

在独立工作区执行（先保证当前 tree 精确等于艺术树，目录变量为实际下载目录）：

```sh
pkg=/absolute/path/to/STYLE-SOURCE-1
(cd "$pkg" && sha256sum -c SHA256SUMS)
git checkout --detach 60b086bf24ee2de539083231789032951184d3bb
git apply --check --index "$pkg/forward.patch"
git apply --index "$pkg/forward.patch"
git write-tree # 18df90a273de93c3f9812e845d6bdb617b9b12fc
node --experimental-loader ./tools/vw138_three_loader.mjs --test research/vw_art_v2/test_vw645.mjs research/vw_art_v2/test_vw648.mjs research/vw_art_v2/test_styleSource.mjs
node --experimental-loader ./tools/vw138_three_loader.mjs --test web/tests/tw-city-art.test.mjs web/tests/tw-city.test.mjs web/tests/tw-city-perf.test.mjs
node --experimental-loader ./tools/vw138_three_loader.mjs research/vw_art_v2/example.mjs
# 可选额外根probe： cp "$pkg/root-probe.mjs" ./.style-root-probe.mjs
# node --experimental-loader ./tools/vw138_three_loader.mjs ./.style-root-probe.mjs
# rm ./.style-root-probe.mjs
# 回退
 git apply --check --index "$pkg/reverse.patch"
 git apply --index "$pkg/reverse.patch"
 git write-tree # 9c7ac29492ce8518ccd5242b0c2521561c07c578
```

实际模块 `research/vw_art_v2/styleSource.mjs` 导出 createStyleSource、applyStyle、editStyleSource；由相同源快照取得色彩、各层发光数据；合法手动选材/发光通过 explicit edit fork，stock/day 恢复该新源，不悄悄把旧源覆盖。已有 645/648 两个命名入口作为封装代理。示例真实 bakeSector 读值。完整日/暮/夜光场、实际截图/玩家生产UI仍WAIT；不改原生成器；不把自动审美强加玩家；不处理646/647附属对象定位。此包不改变真实游戏权威构件数据。
