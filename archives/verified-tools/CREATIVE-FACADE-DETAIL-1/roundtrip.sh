set -euo pipefail
P=$(cd "$(dirname "$0")/.." && pwd)
sourceRepo=${1:?provide absolute repository with original tree}
D=${2:?provide absolute fresh verification directory}
base=$(cat "$P/base.txt")
candidate=$(cat "$P/tree.txt")
mkdir "$D"; cd "$D"
mkdir evidence out
cp "$P"/repro/* .
cp "$P"/*.html out/
git init -q checkout
echo "$base" | git -C "$sourceRepo" pack-objects --stdout --revs | git -C checkout unpack-objects
cd checkout
git read-tree --reset -u "$base"
verify(){
 git diff --exit-code
 tree=$(git write-tree)
 echo "$1 $tree"
 test "$tree" = "$2"
}
verify base "$base"
O="$D" node --experimental-vm-modules ../original-pack.mjs
cmp ../Vector-World-Corner.html "$P/Vector-World-Corner.html"
for op in forward reverse forward; do
 git apply --check --index "$P/$op.patch"
 git apply --index "$P/$op.patch"
 if test "$op" = forward; then
  verify "$op" "$candidate"
  git diff --cached --check "$base"
  O="$D" node --experimental-vm-modules ../pack.mjs
  cmp ../Vector-World-Corner-Trim.html "$P/Vector-World-Corner-Trim.html"
 else
  verify "$op" "$base"
  O="$D" node --experimental-vm-modules ../original-pack.mjs
  cmp ../Vector-World-Corner.html "$P/Vector-World-Corner.html"
 fi
done
echo 'Both HTML byte comparisons passed twice'
node --experimental-loader ./tools/vw138_three_loader.mjs --test research/vw_art_batch_d/{test_vw655,stockFacade.test}.mjs tools/creative_corner/facade.test.mjs
