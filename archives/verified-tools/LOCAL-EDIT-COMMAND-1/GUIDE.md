# LOCAL-EDIT-COMMAND-1 使用指南

限 Node 24、仓内 Three r180、虚构建筑当前静态显示单件线性 RGB 覆盖、幂等离线命令和明确原色恢复。`API.md` 是候选源码接口说明，内链接相对于应用后的 `research/preview/local_edit_command/README.md`。不用联网执行工具。

## 安装复验

在精确基线独立干净 Git 副本，下载本目录全文件，将 D 指向工作树之外实际交付目录。已有 A1 的精确树直接使用相对增量，干净 main 用累计；二选一。

```bash
set -eu
D=/absolute/path/to/LOCAL-EDIT-COMMAND-1
(cd "$D" && sha256sum -c SHA256SUMS)
git diff --quiet
test -z "$(git ls-files --others --exclude-standard)"
start=$(git write-tree)
case "$start" in
  031f1e56c44b5c59385326641c1f3e8a7841e388)
    test "$(git rev-parse HEAD)" = c24d267347167d932f0bc8b84139ff7ddfd53852
    suffix='' ;;
  2f3891cb807c142bbf6e3f28dbca3c50e3dbba2d) suffix=.incremental ;;
  *) echo '基线不符或重复应用' >&2; exit 1 ;;
esac
git apply --index --check "$D/forward$suffix.patch"
git apply --index "$D/forward$suffix.patch"
test "$(git write-tree)" = "$(cat "$D/TREE")"
A=research/preview/local_edit_command
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/example.mjs" 11 all
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/example.mjs" 31 detail
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/test.mjs"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/semantic_source/test.mjs
bash "$D/regression.sh"
```

示例写一件24个顶点，7数组实际读回；色变后重试 REPLAY，恢复 APPLIED，最后 rev=3、colorVersion=2，七缓冲复原。此处无实际屏幕证据。固定源门禁 VW425 仍拒绝 grammar.mjs 漂移。累计已含 [A1 SEMANTIC-SOURCE-1](../SEMANTIC-SOURCE-1/GUIDE.md) 与其所有前置，禁止重复叠加。

## 回退

安装后无其他改动时，在同一 shell 中按对应路径执行：

```bash
git diff --quiet
test "$(git write-tree)" = "$(cat "$D/TREE")"
git apply --index --check "$D/reverse$suffix.patch"
git apply --index "$D/reverse$suffix.patch"
test "$(git write-tree)" = "$start"
git diff --quiet
```

实际接口 `bridge.localEdits(id,host.current)`，仅真实 A1 当前成员，一个可恢复均匀 RGB 单件。旧活键及旧会话不跨代，失败/重试不增加编辑版本；单楼最多256成功ID（恢复也是新命令）。无完整撤销栈、任意材质、任意几何、跨机持久身份或生产/网络能力。
