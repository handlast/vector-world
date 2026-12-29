#!/bin/bash
set -euo pipefail
E="$(cd "$(dirname "$0")" && pwd)"
ROOT=${1:-/tmp/vw-astra-1747}
cd "$ROOT"
B=5dd4c1943d799a302a314c49ae98295d1d745831
C=be877b9b22679d4e270b4ed8cc42518af0345d64
D="$(mktemp -d /tmp/vw-astra-replay.XXXXXX)"
echo "Replay in $D"
export GIT_INDEX_FILE="$D/check.index"
git read-tree "$B"
git apply --cached "$E/06-final/forward.patch"
test "$(git write-tree)" = "$C"
mkdir "$D/src"
git checkout-index --all --prefix="$D/src/"
git apply --cached "$E/06-final/reverse.patch"
test "$(git write-tree)" = "$B"
unset GIT_INDEX_FILE
cd "$D/src"
O="$D" node --experimental-vm-modules "$E/pack.mjs"
cmp "$E/Vector-World-Corner.html" "$D/Vector-World-Corner.html"
node --no-warnings --loader ./tools/vw138_three_loader.mjs --test tools/creative_corner/*.test.mjs research/vw_636/test*.mjs research/vw_657/test*.mjs research/vw_633_635_r5/test*.mjs research/vw_659/test*.mjs >"$D/regression.log"
tail -8 "$D/regression.log"
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$E/core.mjs" > "$D/core.json"
node -e "console.log(require('$D/core.json').summary)"
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$E/ablate-geometry.mjs" > "$D/ablate-geometry.json"
echo "Verified $B -> $C -> $B and standalone HTML"
if [[ ${2:-} == browser ]]; then
 mkdir "$D/browser"
 cp "$E/browser/"{standalone,offline,ablation,check}.py "$D/browser/"
 cd "$D/browser"
 python3 -u offline.py > offline.log
 python3 -u ablation.py > ablation.log
 python3 check.py
fi
