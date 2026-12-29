set -euo pipefail
D=$(dirname "$(dirname "$(realpath "$0")")")
SRC=$(realpath "${1:?R2 git checkout}")
RUN=$(realpath "${2:?empty work directory}")
base=$(cat "$D/BASE")
candidate=$(cat "$D/TREE")
cd "$RUN"
mkdir -p evidence out A2
git init -q checkout
echo "$base" | git -C "$SRC" pack-objects --stdout --revs | git -C checkout unpack-objects
cd checkout
git read-tree --reset -u "$base"
check(){
 git diff --exit-code
 tree=$(git write-tree)
 echo "$1 $tree"
 test "$tree" = "$2"
 git diff --cached --check "$base"
}
pack(){ O="$1" node --experimental-vm-modules "$D/replay/pack.mjs"; sha256sum "$1/Vector-World-Corner.html"; }
check A1 "$base"
pack "$RUN"
mv ../Vector-World-Corner.html ../baseline.html
echo 'd4efe0f8acb9010cab7601bdc980fc8c62fdb4be514621c63b0a6ded1c98a7db  ../baseline.html' | sha256sum -c -
for patch in forward reverse forward; do
 git apply --check --index "$D/$patch.patch"
 git apply --index "$D/$patch.patch"
 if [[ $patch == reverse ]]; then
  check A2 "$base"; pack "$RUN/A2"
  cmp ../baseline.html ../A2/Vector-World-Corner.html
 else
  check B "$candidate"; pack "$RUN/out"
  cmp "$D/Vector-World-Corner.html" ../out/Vector-World-Corner.html
 fi
done
echo 'byte-identical A1 and A2, B matches delivery twice'
