set -eu
cd checkout
node -v
node --experimental-loader ./tools/vw138_three_loader.mjs --test web/tests/tw*.test.mjs tools/vw138143_city_adapter.test.mjs tools/tests/VW-162-art-acceptance.test.mjs >../evidence/city.log 2>&1
node --import ../three_hook.mjs --test tools/creative_corner/*.test.mjs >../evidence/creative.log 2>&1
node --import ../three_hook.mjs --test research/vw_633_635_r5/test*.mjs research/vw_636/test_vw636.mjs research/vw_659/test_vw659.mjs >../evidence/manual.log 2>&1
for log in city creative manual; do tail -8 "../evidence/$log.log"; done
