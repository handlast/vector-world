# VARIANT-ROLE-1
VW-566：可在当前楼的真实显示源中预览两种角色配色（暖陶/冷灰），选择 2–32 个不同构件共同改色并撤销/重做。全楼一次原子改色仍 WAIT，不截断、不自动分批。原始权威几何和材质不改。本次只有静态 CPU 编辑结果，非生产。

## 使用
Node 24、仓内 Three r180。独立 clean c24d267 工作区中依序各应用一次 LOCAL-EDIT-COMMAND-1 累计、EDITABILITY-ABA-1 增量、APPEARANCE-HISTORY-1 增量。索引树应为 0799b8bc7948c305b430c7e15830f8384c49e511。下载本包全部文件，设 PACK 为绝对目录：
```sh
(cd "$PACK" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = 0799b8bc7948c305b430c7e15830f8384c49e511
git diff --quiet
git apply --index --check "$PACK/forward.incremental.patch"
git apply --index "$PACK/forward.incremental.patch"
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/variant_role/test.mjs
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/variant_role/example.mjs 11 all warm_terracotta nw_01
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/variant_role/example.mjs 11 all warm_terracotta nw_01 nw_01/core/main nw_01/gf/front/mul0 nw_01/gf/front/frameT0
```
不提供成员只是列出完整计划；提供成员是显式选择后提交一次组，并演示撤销重做。见 API.md。
回退：
```sh
git diff --quiet
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
git apply --index --check "$PACK/reverse.incremental.patch"
git apply --index "$PACK/reverse.incremental.patch"
test "$(git write-tree)" = 0799b8bc7948c305b430c7e15830f8384c49e511
```
