# MIRROR-1 · 仅静态显示试用
固定 ART 60b086bf24ee2de539083231789032951184d3bb，先应用 [LOOKDEV-1](../LOOKDEV-1/USAGE.md) 的 forward.patch，核树 7d4d30569a7fb7013b6dd93dbc3868e212107feb，再应用 MIRROR-1/forward.patch 得 80d98df95c331ea6ad7919a30607e0873fb71fdc。
独立副本启动原预览：
```sh
python -m http.server 8901 --bind 127.0.0.1 --directory web
```
浏览器打开 /tw-buildings/city/?count=30&seed=11&cam=closeup_office&t=2.5&animate=0&preset=neutral_clear_day&mirror=1，可用「办公近景镜面」开关回退。
```sh
node --test web/tests/tw-city{,-lookdev,-mirror}.test.mjs
git apply --check --index /path/to/MIRROR-1/reverse.patch
git apply --index /path/to/MIRROR-1/reverse.patch
git write-tree # 7d4d30569a7fb7013b6dd93dbc3868e212107feb
```
注意：不是最终任意机位、任意玻璃的通用接口，实际限制和根独验见 ROOT-VERIFY.md。不改产品main，不盲叠加其它包。
