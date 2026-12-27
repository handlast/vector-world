# LAYOUT-EDIT-1
VW-576/577：在当前真实建筑的主立面参考包络里规划等距开间和左右边距，区分硬可行与可选美术偏好。预览、取消、确认、锁定、撤销/重做。**PLAN_ONLY**，确认不写回墙、门窗或实际生成器，只输出规划坐标与世界导引点和终端比例尺。非生产/GPU/实拍。
Node24、仓内 Three r180。独立 clean c24d267 工作区中依序各一次应用 LOCAL-EDIT-COMMAND-1 累计、EDITABILITY-ABA-1、APPEARANCE-HISTORY-1、VARIANT-ROLE-1、INSTANCE-APPEARANCE-1 增量。前置索引树须为 1c5cb7d9acb1dc7d21d66915d8c6ef119fec450f。设 PACK 为本包绝对目录：
```sh
(cd "$PACK" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = 1c5cb7d9acb1dc7d21d66915d8c6ef119fec450f
git diff --quiet
git apply --index --check "$PACK/forward.incremental.patch"
git apply --index "$PACK/forward.incremental.patch"
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/layout_edit/test.mjs
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/layout_edit/example.mjs 11 5 1.25 0.5
```
示例参数: seed、开间数、左/右边距。API.md 有实际入口。
撤本片：
```sh
git diff --quiet
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
git apply --index --check "$PACK/reverse.incremental.patch"
git apply --index "$PACK/reverse.incremental.patch"
test "$(git write-tree)" = 1c5cb7d9acb1dc7d21d66915d8c6ef119fec450f
```
