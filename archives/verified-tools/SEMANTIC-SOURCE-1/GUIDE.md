# SEMANTIC-SOURCE-1 使用指南

限 Node 24、仓内 Three r180、虚构建筑离线 CPU 静态语义选择。无需联网执行工具。`API.md` 与候选源码 README 一致。

## 安装和复验

在精确基线的独立干净 Git 克隆内执行。下载本目录完整文件，将 `D` 指向归档所在的绝对目录（在工作树之外）。已有 RESOURCE-CLOSE-1 树的副本可用增量，干净 main 可用累计，两条路径二选一。

```bash
set -eu
D=/absolute/path/to/SEMANTIC-SOURCE-1
(cd "$D" && sha256sum -c SHA256SUMS)
git diff --quiet
test -z "$(git ls-files --others --exclude-standard)"
start=$(git write-tree)
case "$start" in
  031f1e56c44b5c59385326641c1f3e8a7841e388)
    test "$(git rev-parse HEAD)" = c24d267347167d932f0bc8b84139ff7ddfd53852
    suffix='' ;;
  b3042908ef8816c93415c98ad47976e81ab35191) suffix=.incremental ;;
  *) echo '基线不符或已应用' >&2; exit 1 ;;
esac
git apply --index --check "$D/forward$suffix.patch"
git apply --index "$D/forward$suffix.patch"
test "$(git write-tree)" = "$(cat "$D/TREE")"
A=research/preview/semantic_source
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/example.mjs" 11 all
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/example.mjs" 17 detail
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/test.mjs"
bash "$D/regression.sh"
```

示例 seed 11 all 真实 387 个构件、floor 1/front 20 个匹配，首项活动索引 [504,540)。seed 29 detail 有 221 个活动构件、13 个匹配，实际 anchors 与成员同引用。完整复跑命令与输入范围见 `API.md`，固定源 VW425 门禁仍拒绝源码漂移，不改旧 pin。

累计包已经包含 GENERATOR-HEIGHT-TAGS、HOST、PREVIEW、DISPLAY、ENGINE 和 RESOURCE-CLOSE；不要叠加任何前置补丁。若希望逐层应用，按 [ENGINE-CONTRACT-1](../ENGINE-CONTRACT-1/GUIDE.md) 累计 → [RESOURCE-CLOSE-1](../RESOURCE-CLOSE-1/GUIDE.md) 增量 → 本工具增量，每步核对树，各一次。

## 回退

同一独立工作树内安装后没有其它改动时执行；增量逆回保留 RESOURCE 前置，累计逆回干净 main。

```bash
git diff --quiet
test "$(git write-tree)" = "$(cat "$D/TREE")"
git apply --index --check "$D/reverse$suffix.patch"
git apply --index "$D/reverse$suffix.patch"
test "$(git write-tree)" = "$start"
git diff --quiet
```

来源只限可信同进程静态桥，非跨会话/跨机持久凭据、生产、屏幕/GPU 或真实玩家操作。源缺标签、宽深变更没有可信 HOST、显示派生壳均 WAIT_INPUT。核验报告不把原件历史日志一并公开。
