# MANUAL-MATERIAL-1 — 玩家独立选材/厚度静态工具

这是 659 R2 经独立复验的窄范围增量。适用于虚构游戏静态正交/已支持的向量构件，不是生产入口。依赖 [FREE-BUILD-CLOSURE-1](../FREE-BUILD-CLOSURE-1/GUIDE.md) 的已验累计前置，产品 main 基线 c24d267347167d932f0bc8b84139ff7ddfd53852，先准确应用前置累计 forward.patch 并核对 tree eabd017d425408570cd2c011bacb3e9488bb3985；不要同时套 MANUAL/WALL 独立前置。再从独立工作区应用本增量 `forward.patch`，候选树 7e02c24b48376f7598e14915a367cdd7053a0d01。反向补丁仅恢复到前置累计树，不直接恢复原产品基线。Node 24、仓内 Three r180；无新增依赖。

- `createPartWithOptionalDefaults(board, spec, opts)`：仅创建时缺厚度/颜色才给建议值；合法显式厚度覆盖默认。
- `previewMaterialChange` / `applyMaterialChange(board,id,{role,color},opts)`：角色或颜色变化保持几何和总厚度。具体角色默认颜色在没有显式颜色且切换角色时使用；所需颜色应明确传入。其他字段拒绝。
- `previewThicknessChange` / `applyThicknessChange(board,id,{depthM,anchor},opts)`：厚度本身独立；anchor='min'或'center'，保留角色、颜色、ID、源身份和代际；其他字段拒绝。
- opts 应附本次编辑捕获的 `expectedRevision` 和 `expectedVersion`，按实际共同事务接口提交/取消/撤销。不要把旧version当作当前状态许可。合法组合是两次明确操作，不把混合字段塞进一个入口。

示例与独立复验（在已套用两层正确补丁的产品副本根执行，归档目录用环境变量指定）：

```sh
set -eu
D="${MATERIAL_PACKAGE_DIR:?set path to MANUAL-MATERIAL-1}"
(cd "$D" && sha256sum -c SHA256SUMS)
test "$(git write-tree)" = 7e02c24b48376f7598e14915a367cdd7053a0d01
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$D/example.mjs"
node --no-warnings --loader ./tools/vw138_three_loader.mjs --test research/vw_633_635_r5/test*.mjs research/vw_636/test*.mjs research/vw_657/test*.mjs tests/profile-opening/test*.mjs research/vw_659/test*.mjs
git apply --index --check "$D/reverse.patch"
git apply --index "$D/reverse.patch"
test "$(git write-tree)" = eabd017d425408570cd2c011bacb3e9488bb3985
```

真实玩家输入/浏览器/GPU/产品、动态物理行为仍 WAIT_INPUT，不声称支持现实材料用途。此包不修改墙洞、渲染主线、旧工具。对墙体开口与UI的共同完整交互另行独验。
