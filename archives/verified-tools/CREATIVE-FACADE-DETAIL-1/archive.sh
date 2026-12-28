set -euo pipefail
P=${1:?provide absolute FACADE-TRIM-JOINT-1 forward.patch}
test "$(wc -c < "$P")" = 57317
echo "e3206f260dac538a33dc80c2faf23b5f7a662c76968e5ee09990edb9be9ca8ca  $P" | sha256sum -c -
mkdir archive
(cd archive; git apply --include='research/vw_art_batch_d/secondaryWindowTrimConsumer.mjs' --include='research/vw_art_batch_d/facadeChecks.mjs' --include='research/vw_art_batch_d/test_vw655.mjs' "$P"; ln -s ../checkout/web web)
sha256sum archive/research/vw_art_batch_d/*.mjs
cmp archive/research/vw_art_batch_d/facadeChecks.mjs checkout/research/vw_art_batch_d/facadeChecks.mjs
cmp archive/research/vw_art_batch_d/test_vw655.mjs checkout/research/vw_art_batch_d/test_vw655.mjs
node --import ./three_hook.mjs archive/research/vw_art_batch_d/test_vw655.mjs
node audit.mjs
node stock-extra.mjs
