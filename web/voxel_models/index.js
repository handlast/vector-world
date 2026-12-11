import buildGojo from './gojo-seven-flat.js';
import buildSukuna from './sukuna-seven-flat.js';
import buildMahoraga from './mahoraga-halo.js';
import buildAgito from './agito-manga.js';
import buildYuta from './yuta-six-heads.js';
import buildRika from './rika-backtail.js';
import {bindVoxelParts} from './rigid-skin.js';

const builders = new Map([
  ['gojo_satoru', buildGojo],
  ['ryomen_sukuna', buildSukuna],
  ['mahoraga', buildMahoraga],
  ['merged_beast_agito', buildAgito],
  ['yuta_okkotsu', buildYuta],
  ['rika', buildRika],
]);
const aliases = new Map([
  ['rika_orimoto', 'rika'],
  ['orimoto_rika', 'rika'],
]);

export const VOXEL_ACTOR_PRESETS = Object.freeze([...builders.keys()]);

/** Create a fresh +Z-facing, Y-up art rig. The caller applies game scale and animation. */
export function makeVoxelActor(preset) {
  const canonical = aliases.get(preset) ?? preset;
  const build = builders.get(canonical);
  if (!build) return null;
  const actor = bindVoxelParts(build());
  actor.userData.voxelPreset = canonical;
  return actor;
}
