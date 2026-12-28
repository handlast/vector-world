#!/usr/bin/env bash
set -euo pipefail
R=$(dirname "$(realpath "$0")")
SRC=$(realpath "${1:?R1 git checkout}")
export CHROME="${CHROME:?set CHROME to a local Chromium executable}" PYTHONDONTWRITEBYTECODE=1
RUN=$(mktemp -d "$PWD/verify-touch-r2.XXXXXXXX")
export RUN
echo "Verification directory $RUN"
cd "$RUN"
mkdir evidence
bash "$R/rebuild.sh" "$SRC" "$RUN" >evidence/rebuild.log 2>&1
bash "$R/node-tests.sh" >evidence/node.log
for stage in A1 B A2; do
 case "$stage" in
 A1) html="$RUN/baseline.html";;
 B) html="$RUN/out/Vector-World-Corner.html";;
 A2) html="$RUN/A2/Vector-World-Corner.html";;
 esac
 echo "$stage direct input"
 python -u "$R/cases.py" "$html" "$stage" >"evidence/$stage-cases.log"
 python -u "$R/matrix.py" "$html" "$stage" >"evidence/$stage-matrix.jsonl"
done
python -u "$R/vw-creative-touch-edge.py" out/Vector-World-Corner.html "$CHROME" >evidence/B-edge.json
python -u "$R/five.py" old >evidence/five-A1.log
python -u "$R/five.py" on >evidence/five-B.log
python "$R/audit.py" "$RUN" | tee evidence/audit.log
