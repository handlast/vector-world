# SEAM-PLAN-1 / VW-580
静态、只读建筑接缝对齐规划。不是吸附、焊接、开洞、拓扑写回或生产接入。
精确主线基线 c24d267347167d932f0bc8b84139ff7ddfd53852；从本归档各包依 GUIDE 顺序应用 LOCAL-EDIT-COMMAND-1（累计方式）、EDITABILITY-ABA-1、APPEARANCE-HISTORY-1、VARIANT-ROLE-1、INSTANCE-APPEARANCE-1、LAYOUT-EDIT-1、ORNAMENT-PLAN-1；不要叠装相同前置。前置最终树必须为 a5fce9734d0dcbfbe28141cf295e5a861d74c38d。仅在独立 Git 工作区操作。
假定 BUNDLE 是本目录的绝对路径；Node 24、仓内 Three r180：
```sh
(cd "$BUNDLE" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = a5fce9734d0dcbfbe28141cf295e5a861d74c38d
git diff --quiet
git apply --index "$BUNDLE/forward.incremental.patch"
test "$(git write-tree)" = "$(cat "$BUNDLE/TREE")"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/seam_plan/example.mjs
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/seam_plan/test.mjs
```
无后续改动时在同一副本撤销：
```sh
test "$(git write-tree)" = "$(cat "$BUNDLE/TREE")"
git apply --index "$BUNDLE/reverse.incremental.patch"
test "$(git write-tree)" = a5fce9734d0dcbfbe28141cf295e5a861d74c38d
```
再依相反顺序撤销前置可完整返回基线。见 API 和 REPORT。未验证真实GPU、屏幕、任意形状、持久写入、生产或旧固定快照。
