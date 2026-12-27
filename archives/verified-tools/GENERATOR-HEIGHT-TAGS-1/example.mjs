// Run from the patched repository root with Node 24.
import { pathToFileURL } from 'node:url';
const root = pathToFileURL(process.cwd() + '/');
const { planDistrict } = await import(new URL('web/tw-buildings/city/district.mjs', root));
const { generateTaggedBuilding, validateTagsAgainstBuilding, toSelectorMetadata } =
  await import(new URL('tools/vw_590_source_tags/source_tags.mjs', root));
const lot = planDistrict(11, 1).lots[0];
const { building, tags } = generateTaggedBuilding(lot, 11, { mode: 'fixed_floors_floor_h', groundH: 8 });
validateTagsAgainstBuilding(lot, building, tags, 11);
const front = toSelectorMetadata(tags).filter(m => m.floor === 1 && m.facade === 'front');
if (!front.length) throw new Error('empty selection');
console.log({ owner: building.id, groundH: building.spec.groundH, members: tags.length, selected: front.length, first: front[0] });
