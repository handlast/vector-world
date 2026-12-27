# APPEARANCE-HISTORY-1
VW-561/562：真实静态楼活动构件的线性 RGB 组编辑、撤销、重做。与 A2 单件编辑互斥，共用原桥存储，组内2–32件；每次独立视图64组，撤销/重做不消耗新组，满额仍可回退。不是生产接入。

使用独立干净 c24d267 工作区。先按 LOCAL-EDIT-COMMAND-1 的累计补丁安装 A2，再按 EDITABILITY-ABA-1 的增量安装 A3；每个只应用一次。A3 的索引树必须为 29e35e7258e3f2b3fe878f2bdddf49dfe2ee3078。

下载此包全部文件，设 PACK 为其绝对目录，进入 A3 工作区：
```sh
(cd "$PACK" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = 29e35e7258e3f2b3fe878f2bdddf49dfe2ee3078
git diff --quiet
git apply --index --check "$PACK/forward.incremental.patch"
git apply --index "$PACK/forward.incremental.patch"
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/appearance_history/test.mjs
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/appearance_history/example.mjs 41 all
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/appearance_history/example.mjs 43 detail
```
需要 Node24、仓内 Three r180。API.md 提供实际同楼活动面入口及拒绝码。
仅撤本片：
```sh
git diff --quiet
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
git apply --index --check "$PACK/reverse.incremental.patch"
git apply --index "$PACK/reverse.incremental.patch"
test "$(git write-tree)" = 29e35e7258e3f2b3fe878f2bdddf49dfe2ee3078
```
旧 R3/VW425 源固定限制未改。无实际屏幕、GPU、生产或网络联机证据，组暂存复制整份颜色数组，未证明大场景性能。
