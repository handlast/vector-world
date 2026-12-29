set -euo pipefail
R=$(dirname "$(realpath "$0")")
cd "$RUN"
E="$RUN/evidence"
export CORNER_HTML="$RUN/out/Vector-World-Corner.html" PYTHONDONTWRITEBYTECODE=1
bash "$R/node-tests.sh" > "$E/node.log"
python -u "$R/controls.py" "$CORNER_HTML" B > "$E/B-controls.log"
python -u "$R/cases.py" "$CORNER_HTML" B >"$E/B-cases.log"
python -u "$R/matrix.py" "$CORNER_HTML" B >"$E/B-matrix.jsonl"
python -u "$R/vw-creative-touch-edge.py" "$CORNER_HTML" "$CHROME" >"$E/B-edge.json"
EVIDENCE="$E/tilt" python -u "$R/preview_tilt-current.py" >"$E/tilt.log"
