# DISTRICT-DATUM-1 / VW-646 · 真实建筑高度与显示附件同步

基线 `review/art-grammar-1` commit `60b086bf24ee2de539083231789032951184d3bb`，tree `9c7ac29492ce8518ccd5242b0c2521561c07c578`。独立静态工具，**不改生产游戏**。实际生成完整街区，再切 count，现有向量构件、实例、发光点和保守显示遮挡盒同用分段Y规则。Stock保持原源不变；住宅低点与上部非零厚度保持。二维光场只依赖XZ，纯高度变换应保持数据不变，局部灯真实高度随宿主变化。仅解决生成和显示层数据同步，不把遮挡盒当结构实体，不假证原生GPU/真实屏幕。

```sh
pkg=/absolute/path/to/DISTRICT-DATUM-1
(cd "$pkg" && sha256sum -c SHA256SUMS)
git checkout --detach 60b086bf24ee2de539083231789032951184d3bb
git apply --check --index "$pkg/forward.patch"
git apply --index "$pkg/forward.patch"
git write-tree # 8f56cf0b55d2e331491e45d41a1b12b26ae02b42
node --experimental-loader ./tools/vw138_three_loader.mjs --test research/vw_art_v2/test_vw646.mjs
# 可选：将 example.mjs 复制为仓库根 .datum-example.mjs；运行后删该副本。
# node --experimental-loader ./tools/vw138_three_loader.mjs .datum-example.mjs
# 逆向前确认没有额外变更
 git apply --check --index "$pkg/reverse.patch"
 git apply --index "$pkg/reverse.patch"
 git write-tree # 9c7ac29492ce8518ccd5242b0c2521561c07c578
```

`research/vw_art_v2/streetDatumHeightRhythmConsumer.mjs` 导出 `planDistrictWithDatumRhythm(seed,count,{art,baseDatumM,snapModM})`，返回源派生的 alignedBuildings、decisions 和 blockStats。`verifyCountInvariance` 仅验证该工具真实产生的同配置输出共用楼摘要，不能作为对任意外部不可信输入或所有额外字段的权威完整证明。外部调用应核实真实源和直接消费 parts/instances/emitters/occluders。当前工具未接入生产 createCity，真实共同调用仍须核对。647灯绑定另行返修，不包含647。
