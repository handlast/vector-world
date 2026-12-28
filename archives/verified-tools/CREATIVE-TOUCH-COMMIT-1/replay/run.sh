#!/usr/bin/env bash
# Give a SOUND git checkout as $1 and export CHROME (the Chromium executable).
set -euo pipefail
R=$(dirname "$(realpath "$0")")
SRC=$(realpath "${1:?SOUND checkout}")
export CHROME="${CHROME:?set CHROME to Chromium path}" PYTHONDONTWRITEBYTECODE=1
RUN=$(mktemp -d "$PWD/touch-verification.XXXXXXXX")
export RUN
echo "verification folder $RUN"
cd "$RUN"
mkdir evidence
bash "$R/rebuild.sh" "$SRC" "$RUN" >evidence/rebuild.log 2>&1
bash "$R/node-tests.sh" >evidence/node.log
export CORNER_HTML="$RUN/out/Vector-World-Corner.html" EVIDENCE="$RUN/evidence/tilt"
for stage in A1 B A2;do
 case "$stage" in
 A1) HTML="$RUN/baseline.html";;
 B) HTML="$CORNER_HTML";;
 A2) HTML="$RUN/A2/Vector-World-Corner.html";;
 esac
 echo "Real DOM $stage"
 python -u "$R/vw-creative-touch-edge.py" "$HTML" "$CHROME" >"evidence/$stage-edge.json"
 python -u "$R/matrix.py" "$HTML" "$stage" >"evidence/$stage-matrix.jsonl"
 if [[ "$stage" != A2 ]];then
   python -u "$R/controls.py" "$HTML" "${stage%1}" >"evidence/${stage%1}-controls.log"
 fi
done
python -u "$R/rapid.py" >evidence/rapid.log
python -u "$R/preview_tilt-current.py" >evidence/tilt.log
python -u "$R/five.py" old >evidence/five-A1.log
python -u "$R/five.py" on >evidence/five-B.log
python "$R/audit.py" "$RUN" | tee evidence/audit.log
