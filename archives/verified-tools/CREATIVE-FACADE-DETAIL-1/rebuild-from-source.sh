#!/usr/bin/env bash
set -euo pipefail
P=$(cd "$(dirname "$0")" && pwd)
sourceRepo=$(realpath "${1:?repository containing exact SOUND base tree}")
D=$(realpath -m "${2:?new verification directory}")
base=$(cat "$P/base.txt"); candidate=$(cat "$P/tree.txt")
mkdir "$D"; cd "$D"
git init -q checkout
echo "$base" | git -C "$sourceRepo" pack-objects --stdout --revs | git -C checkout unpack-objects
cd checkout
git read-tree --reset -u "$base"
test "$(git write-tree)" = "$base"
O="$D" node --experimental-vm-modules "$P/original-pack.mjs"
echo "6e85bc6623a4f79e8f0553c64d447147a09ad98178477c257dfe79dd1a19bc08  $D/Vector-World-Corner.html" | sha256sum -c
for op in forward reverse forward; do
  git apply --check --index "$P/$op.patch"
  git apply --index "$P/$op.patch"
  git diff --exit-code
  if [ "$op" = forward ]; then
    test "$(git write-tree)" = "$candidate"
    O="$D" node --experimental-vm-modules "$P/pack.mjs"
    echo "05d82dedc1bd309768c0071d6d9f2a24b9af9f3ba62e69791107ff0be3ecfee4  $D/Vector-World-Corner-Trim.html" | sha256sum -c
  else
    test "$(git write-tree)" = "$base"
  fi
done
node --experimental-loader ./tools/vw138_three_loader.mjs --test research/vw_art_batch_d/{test_vw655,stockFacade.test}.mjs tools/creative_corner/facade.test.mjs
