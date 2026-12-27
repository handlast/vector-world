# EDITABILITY-ABA-1 使用指南

相对 [LOCAL-EDIT-COMMAND-1](../LOCAL-EDIT-COMMAND-1/GUIDE.md) 的增量，Node 24、仓内 Three r180，仅同一可信进程独立会话、单件静态显示色。无需外部采集或网络。

在独立干净产品基线 c24d267347167d932f0bc8b84139ff7ddfd53852 中先按前置指南使用 A2 累计包，取得精确 A2 tree 4e423b2db17ef83df09dbc643a1fa841e654099d。不要重复应用前置。将 D 指向工作树外当前目录。

```bash
set -eu
D=/absolute/path/to/EDITABILITY-ABA-1
(cd "$D" && sha256sum -c SHA256SUMS)
git diff --quiet
test -z "$(git ls-files --others --exclude-standard)"
test "$(git write-tree)" = 4e423b2db17ef83df09dbc643a1fa841e654099d
git apply --index --check "$D/forward.incremental.patch"
git apply --index "$D/forward.incremental.patch"
test "$(git write-tree)" = "$(cat "$D/TREE")"
A=research/preview/editability_aba
run_vw464() { node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/cli.mjs" "$@"; }
pick=$(run_vw464 pick 11 1 0 all 171)
echo "$pick"
run_vw464 run 11 1 0 all "$pick" '[0.1,0.7,0.3]' '[0.9,0.23,0.4]'
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/test.mjs"
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/local_edit_command/test.mjs
node --no-warnings --loader ./tools/vw138_three_loader.mjs research/preview/semantic_source/test.mjs
bash "$D/regression.sh"
```

pick 实际命中 seed11/单地块/all/face171，对应 nw_01/main/f1/front/spB、cladding、macro、[504,540)。run 由真实三次独立加载各单件写 A,B,A，分别24顶点，A1→B只有色差，A1→A2七项差异皆零。另可选 seed37 count2 index1 macro/detail face0，按实际返回 pick 运行。接口详 API.md（候选源码 README）。

撤回本增量保留 A2：

```bash
git diff --quiet
test "$(git write-tree)" = "$(cat "$D/TREE")"
git apply --index --check "$D/reverse.incremental.patch"
git apply --index "$D/reverse.incremental.patch"
test "$(git write-tree)" = 4e423b2db17ef83df09dbc643a1fa841e654099d
git diff --quiet
```

报告只是实际本次 CPU 验证，可复制，并非外部持久凭据。高度/宽深、跨进程证明、实际屏幕、GPU、玩家、生产均 WAIT；旧固定源 VW425 仍拒源码漂移。本包没有累计文件，前置请走A2累计包再叠本增量。
