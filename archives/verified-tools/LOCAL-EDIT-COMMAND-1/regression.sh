#!/bin/bash
set -uo pipefail
failures=0
for f in tools/vw_588_height_port/test_vw_588.mjs tools/vw_590_source_tags/test_vw_{590,605}.mjs \
  tests/profile-opening/test_vw_{619,620}*.mjs web/tw-buildings/research/vw-538-interaction/test.mjs \
  tools/host_port_shell/test.mjs research/preview/test{,_display_resource,_member_colors}.mjs \
  research/preview/*/test_vw*.mjs research/preview/vw606_config_publication/test_close.mjs \
  web/tw-buildings/research/vw-{563,564,565,567}/*.test.mjs
do
  echo "RUN $f"
  node --no-warnings --loader ./tools/vw138_three_loader.mjs "$f"
  status=$?
  echo "EXIT $status $f"
  if ((status)); then ((failures++)); fi
done
echo "Failed scripts $failures"
exit "$failures"
