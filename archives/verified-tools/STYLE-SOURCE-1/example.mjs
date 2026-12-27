// node --loader ./tools/vw138_three_loader.mjs research/vw_art_v2/example.mjs
import { bakeSector } from '../../web/tw-buildings/city/bake.mjs';
import { createStyleSource, applyStyle, editStyleSource } from './styleSource.mjs';

const original = createStyleSource({ seed: 11, count: 30, art: 'terrace', lotId: 'nw_02' });
const cool = applyStyle(original, { toneKey: 'cool_slate' });
const night = applyStyle(cool, { preset: 'night' });
const warm = applyStyle(night, { toneKey: 'warm_sand' });
const dusk = applyStyle(warm, { preset: 'dusk' });
const restored = applyStyle(dusk, { toneKey: 'stock', preset: 'day' });
const partId = original.parts.find(p => p.role === 'precast').id;
const edited = editStyleSource(dusk, { expectedSource: original.identity, partId, color: 0x123456 });
const replay = applyStyle(applyStyle(edited, { toneKey: 'warm_sand', preset: 'night' }),
  { toneKey: 'stock', preset: 'day' });

for (const b of [original, cool, night, warm, dusk, restored, edited, replay]) {
  const { geometry } = bakeSector(b.parts, { owner: b.id, keyColors: b.paletteColors });
  try {
    const paint = b.parts.find(p => p.id === partId).color.toString(16).padStart(6, '0');
    const lit = b.parts.find(p => p.emis > 0);
    console.log(b.id, b.identity.revision, b.toneMeta.toneKey, b.nightBandMeta.preset,
      '#' + paint, lit.id, lit.emis, geometry.index.count, b.nightBandMeta.pixelQuantification);
  } finally { geometry.dispose(); }
}
