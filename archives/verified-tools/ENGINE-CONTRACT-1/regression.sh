#!/bin/bash
set -euo pipefail
run() { echo "RUN $1"; node --no-warnings --loader ./tools/vw138_three_loader.mjs "$1"; }
run research/preview/test_display_resource.mjs
run research/preview/test.mjs
for f in research/preview/*/test_vw*.mjs web/tw-buildings/research/vw-565/*.test.mjs; do run "$f"; done
run tools/host_port_shell/test.mjs
node tools/vw_590_source_tags/test_vw_605.mjs
echo 'Regression completed'
