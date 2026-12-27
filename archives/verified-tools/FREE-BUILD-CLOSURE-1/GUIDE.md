# FREE-BUILD-CLOSURE-1 使用与复验

本工具供虚构游戏的离线静态构件编辑和显示数据准备使用。运行需要 Node 24、仓内 Three r180 和原 loader。无需安装依赖。真实浏览器、GPU、玩家输入与生产接入均为 WAIT_INPUT。

## 在全新、可丢弃的基线副本上验证

先在交付目录运行下列命令。BASE 指向含指定提交的本地 Git 仓库。保留原仓库和其他工作树。

```sh
set -eu
P=$PWD
sha256sum -c SHA256SUMS
D=$(mktemp -d)
git clone -q --no-checkout --no-hardlinks "$BASE" "$D/replay"
cd "$D/replay"
git checkout -q --detach c24d267347167d932f0bc8b84139ff7ddfd53852
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
test -z "$(git status --porcelain)"
git apply --check --index "$P/forward.patch"
git apply --index "$P/forward.patch"
git diff --cached --check
git write-tree  # 核对 REPORT 中的候选树
node --no-warnings --loader ./tools/vw138_three_loader.mjs --test research/vw_633_635_r5/test*.mjs research/vw_636/test*.mjs research/vw_657/test*.mjs tests/profile-opening/test*.mjs
node --no-warnings --loader ./tools/vw138_three_loader.mjs --input-type=module < "$P/example.mjs"
git apply --check --index "$P/reverse.patch"
git apply --index "$P/reverse.patch"
test "$(git write-tree)" = 031f1e56c44b5c59385326641c1f3e8a7841e388
test -z "$(git status --porcelain)"
```

两补丁都从实际树生成，已包含全部前置。不要在已叠加前置的树上重复应用。反向补丁直接正向应用。需要保留工具时，另用副本只执行到示例。单独复验新增测试可将测试路径换为 research/vw_657/test_free_build_closure.mjs。

## 636 的同一集合

从 research/vw_636/manualPartTransaction.mjs 导入 ManualPartTransactionPort。构造器参数是作用域，ID 使用“作用域/名称”。board.get(id) 返回不可变记录，包含 id、sourceId、generation、version、part。board.list() 按 generation 排序。board.bake() 烘焙整件集合，调用者用 geometry.dispose() 释放。开口层的组合结果取自会话 current.sector。

用户命令在选取时保存 board.revision，提交时调用 board.dispatchAt(savedRevision, command)。缺失或过期会拒绝。不要在执行旧命令时重新读取 revision 冒充当初的选择。command 可附 hostScope，涉及已有实例的命令可加 expectedVersion。也可用 dispatch({...command, expectedRevision})。

| op | 其余字段 | 成功结果 |
| --- | --- | --- |
| add | spec 含 id、widthM、height、depthM，可传 origin、yawRad、role 等 | 新记录 |
| copy | id、newId、可选 offset 为世界 XZ 二元数组 | 新 generation，继承 sourceId |
| move | id、可选 dxM、dzM、dyM | 同 ID 记录 |
| resize | id、axis 为 x/y/z、deltaM、anchor 为 min 或 center | 同 ID 记录 |
| remove | id | 原记录，ID 退休 |
| undo | 无 | 实际历史条目，空栈返回 null |

原有即时 create(spec, opts)、copy(id, newId, offset, opts)、move/resize(id, change, opts)、remove(id, opts)、undo(opts) 和 dispatch 保留。无 opts 表示立即对当前状态操作，不适合排队。opts 可传 expectedRevision，对已有对象可传 expectedVersion。撤销恢复原记录及旧 version，但全局 revision 继续增加。对恢复记录只传 version 会拒绝，对从未变化的邻件仍兼容旧校验。historyDepth 是原栈长度，historyHead 是本集合进程内的栈顶身份，可用于 undo({expectedRevision, expectedHead})，不能持久化或跨集合复用。

## 659 可用的受控入口

调用 previewControlledEdit(id, {op, expectedRevision, expectedVersion, transform})。transform 接收冻结的单个 part，同步返回同 ID 的完整合法静态 part。使用已有验证器检查矩形、方向、合法角色、数值和真实烘焙。专属输入与业务约束由调用方在提交前验证。草稿提供 op、id、sourceId、generation、baseVersion、revision、part、cancel()、commit()。提交一次返回 ledger 的新记录。取消、重复提交或全局 revision 改变后提交会拒绝。applyControlledEdit 使用相同参数并直接提交。previewMove 与 previewResize 也返回这种草稿。

仅支持可信、同步、无外部副作用的纯变换。命令数据用普通对象和数组。同集合重入写入、提交、取消和撤销会被拦截，内部捕获该错误也无法提交外层。此接口没有外部插件执行、异步隔离或跨集合回滚能力。示例只用已有移动函数验证接口。659 专用换材和厚度消费者尚未实现。

## 657 的墙体会话

从 research/vw_657/manualWallOpeningAdapter.mjs 导入 ManualWallOpeningSession。传入同一个 board、hostId、openings、inner、outer、可选 core，并可附 expectedRevision 和 expectedVersion。构造后读取 current，调用 applyResize(change, opts) 与 undo(opts)。结果含 frame、openings、source、wall、sector 和 memberMetaById。会话在成功切换时释放上一帧，结束调用 session.dispose()。独立 bakeManualWallWithOpenings 的结果由调用者 dispose()。

只支持未倾斜、局部正交的矩形墙，可有城市 yaw。u 自左边起，v 自底边起。面板原点以局部 xCenter 和实际 z[0] 经 yaw 旋转后平移。min 固定低端，center 各端分摊变化。固定中心 fixed_center 保持墙切向与竖直世界坐标，固定边 fixed_edge 取 edge 为 left 或 right，保持相应边距与底距。proportional 仅在 allowProportional 为 true 时显式启用。开口越界、重叠、退化、层厚预算不足会拒绝。原分片保留内部共享面。

会话开口只存在于会话显示数据中。扩缩和撤销都须通过同一会话执行。若邻件随后被编辑，会话保留旧快照并拒绝误撤。先显式撤销邻件，使原历史条目重新成为栈顶，再用原会话撤销墙。若直接撤销或替换宿主导致会话过期，请以实际记录和对应开口重建会话。旧 ManualParts 路径无栈顶凭证，外部写入后保守拒绝旧会话撤销。
