# ORNAMENT-PLAN-1
VW-578/579/581：当前活动饰件的锁点投影、规则圆/矩形轮廓候选、分项残差和实际 CPU Three 线框。只支持当前明确选中的规定招牌/饰框正面四角。**PLAN_ONLY**，不能写回墙体、生成器或权威几何。真实GPU/屏幕、580实际接缝尚未验证。
Node24，仓内Three r180。独立 clean c24d267 仓按顺序各应用一次 LOCAL-EDIT-COMMAND-1 累计、EDITABILITY-ABA-1、APPEARANCE-HISTORY-1、VARIANT-ROLE-1、INSTANCE-APPEARANCE-1、LAYOUT-EDIT-1 增量。前置索引树需要 e0772e7d32e22e784743c3cb3f2dce0249c51dbf。设置 PACK 为本包绝对目录：
```sh
(cd "$PACK" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = e0772e7d32e22e784743c3cb3f2dce0249c51dbf
git diff --quiet
git apply --index --check "$PACK/forward.incremental.patch"
git apply --index "$PACK/forward.incremental.patch"
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/ornament_plan/example.mjs
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/ornament_plan/test.mjs
```
回退（没有后续改动的独立工作区）：
```sh
git diff --quiet
test "$(git write-tree)" = "$(cat "$PACK/TREE")"
git apply --index --check "$PACK/reverse.incremental.patch"
git apply --index "$PACK/reverse.incremental.patch"
test "$(git write-tree)" = e0772e7d32e22e784743c3cb3f2dce0249c51dbf
```
API.md 描述真实消费入口及边界。
