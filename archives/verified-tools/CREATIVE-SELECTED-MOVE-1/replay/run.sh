#!/usr/bin/env bash
set -euo pipefail
R=$(dirname "$(realpath "$0")")
SRC=$(realpath "${1:?provide a local R2 git checkout}")
export CHROME=$(realpath "${2:?provide a local Chromium executable}")
export RUN=$(mktemp -d "$PWD/verify-move.XXXXXX")
echo "$RUN"
export CORNER_HTML="$RUN/out/Vector-World-Corner.html" PYTHONDONTWRITEBYTECODE=1
cd "$RUN"
mkdir evidence
E=$RUN/evidence
bash "$R/rebuild.sh" "$SRC" "$RUN" > "$E/rebuild.log" 2>&1
(
 cd checkout
 test "$(git hash-object web/tw-buildings/city/editor/plane_drag_metric.mjs)" = e1b0b29f490b8d740012e41c98d6f02f2f41c4b9
 test "$(git hash-object research/vw_636/manualPartMove.mjs)" = 45a271eef78b8616dd4b3505aeb7795e4da46706
 node --import "$R/three_hook.mjs" --test tools/tests/vw59{3,6,7,8}_*.mjs research/vw_636/test_vw636.mjs > "$E/core.log"
 node --import "$R/three_hook.mjs" "$R/roundoff.mjs" > "$E/roundoff.log"
)
for name in A1 B A2; do
 case "$name" in
 A1) file="$RUN/baseline.html";;
 B) file="$CORNER_HTML";;
 A2) file="$RUN/A2/Vector-World-Corner.html";;
 esac
 python -u "$R/vw-creative-move-access.py" "$file" "$CHROME" > "$E/$name-access.json"
 if [[ "$name" = B ]]; then
  bash "$R/regress.sh"
  EVIDENCE="$E/selected" python -u "$R/selected-controls.py" > "$E/selected.log"
  python -u "$R/initial-narrow-hit.py" "$file" "$CHROME" > "$E/initial-narrow-hit.log"
  for mode in originals families; do python -u "$R/move.py" "$mode" > "$E/$mode.log"; done
  python -u "$R/raised.py" > "$E/raised.log"
  for mode in desktop touch; do python -u "$R/negative.py" "$mode" > "$E/$mode.log"; done
  for mode in old on; do python -u "$R/five.py" "$mode" > "$E/five-$mode.log"; done
 else
  python -u "$R/matrix.py" "$file" "$name" > "$E/$name-matrix.jsonl"
 fi
done
python "$R/audit.py" "$E" |tee "$E/audit.log"
