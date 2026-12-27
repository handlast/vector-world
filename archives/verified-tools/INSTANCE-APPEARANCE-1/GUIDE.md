# INSTANCE-APPEARANCE-1
VW-568：同一当前静态楼记录的两个独立外观视图，在真实 PREVIEW 与 B 历史写口上互不污染。每份独立快照，真实 CPU Three Mesh，**共享底模仍 WAIT**，跨实例共享 0B；不是性能优化或生产、GPU、屏幕验证。涉及真实显示资源释放事件。
Node24、仓内 Three r180。独立 clean c24d267 仓依次各一次应用 LOCAL-EDIT-COMMAND-1 累计、EDITABILITY-ABA-1、APPEARANCE-HISTORY-1、VARIANT-ROLE-1 增量。前置树须为 5eeaca2346a91b9d3747977cb64c4f1995ef6d3c。设 PACK 为此包绝对目录：
```sh
(cd "$PACK" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = 5eeaca2346a91b9d3747977cb64c4f1995ef6d3c
git diff --quiet
git apply --index --check "$PACK/forward.incremental.patch"
git apply --index "$PACK/forward.incremental.patch"
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
node --no-warnings --loader ./tools/vw138_three_loader.mjs --input-type=module < "$PACK/example.mjs"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/instance_appearance/test.mjs
```
example.mjs 为两个实际 Mesh 暖/冷色及恢复演示。API.md 说明调用与资源释放。
回退（未继续改动）：
```sh
git diff --quiet
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
git apply --index --check "$PACK/reverse.incremental.patch"
git apply --index "$PACK/reverse.incremental.patch"
test "$(git write-tree)" = 5eeaca2346a91b9d3747977cb64c4f1995ef6d3c
```
