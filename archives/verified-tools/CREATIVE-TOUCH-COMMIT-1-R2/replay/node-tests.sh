set -eu
HOOK="$(dirname "$(realpath "$0")")/three_hook.mjs"
cd checkout
node -v
node --experimental-loader ./tools/vw138_three_loader.mjs --test web/tests/tw*.test.mjs tools/vw138143_city_adapter.test.mjs tools/tests/VW-162-art-acceptance.test.mjs >../evidence/city.log 2>&1
node --import "$HOOK" --test tools/creative_corner/{creative_material_consumer,material_panel_family,framed_panel_family}.test.mjs >../evidence/material.log 2>&1
node --import "$HOOK" --test research/vw_633_635_r5/test*.mjs research/vw_636/test_vw636.mjs research/vw_659/test_vw659.mjs tools/creative_corner/{manual_tilt,placement_suggestion}.test.mjs >../evidence/regression.log 2>&1
for log in city material regression; do tail -8 "../evidence/$log.log"; done
node --test tools/creative_corner/placement_sound.test.mjs > ../evidence/sound.log
node --test tools/tests/vw597_pointer_transaction_events.test.mjs > ../evidence/597.log
for log in sound 597; do tail -8 "../evidence/$log.log"; done
for entry in city:63 material:15 regression:26 sound:3 597:5;do
  grep -Eq "tests +${entry#*:}$" "../evidence/${entry%:*}.log"
done
