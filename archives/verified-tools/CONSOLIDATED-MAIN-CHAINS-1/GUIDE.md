# 两条静态建筑链的一次安装与回退

候选只用于独立 Git 副本。原 26 包继续保留在 handlast/vector-world 的 archive/verified-tools 提交 `152e1a320752155c4c0ef3153c649ed522a3d6a3`。本目录直接替代其中两条主链的安装步骤。无需先装历史包，也不能在旧累计树中叠装此补丁。若已有候选或自己的改动，保留原目录，另开干净副本。

## 安装

Bash、Git、Node 24、仓内 Three r180。把 D 和 SRC 分别改成候选目录及持有指定提交的本地仓库绝对路径。在可新建副本的目录中运行。

```bash
set -eu
D=/absolute/path/to/consolidate-main-chains-1
SRC=/absolute/path/to/vector-world
(cd "$D" && sha256sum -c SHA256SUMS)
base=c24d267347167d932f0bc8b84139ff7ddfd53852
tree=031f1e56c44b5c59385326641c1f3e8a7841e388
git clone --no-hardlinks --no-checkout "$SRC" vw-static-check
cd vw-static-check
git checkout --detach "$base"
test "$(git rev-parse HEAD)" = "$base"
test "$(git write-tree)" = "$tree"
test -z "$(git status --porcelain)"
git apply --index --check "$D/forward.patch"
git apply --index "$D/forward.patch"
git diff --cached --check
git diff --quiet
test "$(git write-tree)" = "$(cat "$D/TREE")"
```

候选树 `926cd4e7fc78a058d4e16bbdd77a4cca14620be9`。补丁写入索引和工作树，HEAD 仍是基线。请用 git write-tree 验证。公共入口及可运行示例见 [API.md](API.md)，与候选内 research/preview/README.md 字节相同。

## 复跑

```bash
N=(node --no-warnings --loader ./tools/vw138_three_loader.mjs)
"${N[@]}" --test research/preview/editability_aba/consumers.test.mjs
"${N[@]}" --test tools/tests/vw59{3,4,5,6,7,8,9}*.mjs tools/tests/{edit_input,editor_gesture}.test.mjs research/vw_659/test*.mjs
"${N[@]}" research/preview/seam_plan/test.mjs
while read -r f; do
  case "$f" in tools/tests/vw59[3-9]*|tools/tests/editor_gesture*|tools/tests/edit_input*|research/vw_659/test*|research/preview/seam_plan/test.mjs) continue;; esac
  "${N[@]}" "$f"
done < "$D/legacy-files.txt"
for d in semantic_source variant_role layout_edit ornament_plan seam_plan; do
  "${N[@]}" "research/preview/$d/example.mjs"
done
"${N[@]}" tools/edit_input/example.mjs
```

## 回退

只在同一副本且无后续改动时运行。如任一条件不符，保留该副本单独处理。

```bash
test "$(git rev-parse HEAD)" = "$base"
git diff --quiet
test -z "$(git ls-files --others --exclude-standard)"
test "$(git write-tree)" = "$(cat "$D/TREE")"
git apply --index --check "$D/reverse.patch"
git apply --index "$D/reverse.patch"
test "$(git write-tree)" = "$tree"
test -z "$(git status --porcelain)"
```

## 分树使用，当前统一入口均 WAIT

以下只列归档中的原安装边界，本轮没有把它们装进候选。每包都用单独的干净副本，从上述归档精确提交的 archives/verified-tools 取得包目录 P。

| 原包 | 起始提交 | 应用后应得到的 Git tree |
|---|---|---|
| EYE-SOURCE-2 | c24d267347167d932f0bc8b84139ff7ddfd53852 | 9c7c2e0a048daffd1ebaefecdbbf5acd5a097634 |
| FACADE-TRIM-JOINT-1 | 60b086bf24ee2de539083231789032951184d3bb | 4300e615152c8a123ea1a45777921ca48fdb063d |
| STYLE-SOURCE-1 | 60b086bf24ee2de539083231789032951184d3bb | 18df90a273de93c3f9812e845d6bdb617b9b12fc |
| DISTRICT-DATUM-1 | 60b086bf24ee2de539083231789032951184d3bb | 8f56cf0b55d2e331491e45d41a1b12b26ae02b42 |
| STREET-FOCUS-1 | 60b086bf24ee2de539083231789032951184d3bb | d8a3e544671963509e07fcd2218f75c0c0b12202 |

固定眼睛依赖 Python 3.12、Node 24 和 VW-425 树对象 `0738805e6b949020a3b9575502c6ccff714609ed`。本次独立仓缺该对象。四个艺术包分别需要 review/art-grammar-1 对应树 `9c7ac29492ce8518ccd5242b0c2521561c07c578`。不在当前树补签，不把四个单独的目标树当作一个艺术总树。在相应独立仓根复查单包时，P 为绝对包路径，C 和 T 分别取该行提交、目标树。

```bash
set -eu
(cd "$P" && sha256sum -c SHA256SUMS)
git checkout --detach "$C"
test -z "$(git status --porcelain)"
case "$(basename "$P")" in
  EYE-SOURCE-2)
    git cat-file -e '0738805e6b949020a3b9575502c6ccff714609ed^{tree}'
    start=031f1e56c44b5c59385326641c1f3e8a7841e388
    f=EYE-SOURCE-2.patch
    r=EYE-SOURCE-2.rollback.patch ;;
  FACADE-TRIM-JOINT-1|STYLE-SOURCE-1|DISTRICT-DATUM-1|STREET-FOCUS-1)
    start=9c7ac29492ce8518ccd5242b0c2521561c07c578
    f=forward.patch
    r=reverse.patch ;;
  *) exit 1 ;;
esac
test "$(git write-tree)" = "$start"
git apply --index --check "$P/$f"
git apply --index "$P/$f"
test "$(git write-tree)" = "$T"
# 在此按各包原 GUIDE 复验，确认没有新增编辑再回退
git diff --quiet
git apply --index --check "$P/$r"
git apply --index "$P/$r"
test "$(git write-tree)" = "$start"
test -z "$(git status --porcelain)"
```
