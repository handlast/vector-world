import {createQuadruped as q} from './quadrupeds.mjs';
import {createFlier as f} from './fliers.mjs';
import {createCreature as c} from './creatures.mjs';
export const catalog = [
  ['玉犬 · 白',q,'divine_dog_white','run'],
  ['玉犬 · 黑',q,'divine_dog_black','run'],
  ['鵺',f,'nue','attack'],
  ['大蛇',f,'great_serpent','attack'],
  ['虾蟇',c,'toad','attack'],
  ['满象',c,'max_elephant','attack'],
  ['脱兔',c,'rabbit_escape','run'],
  ['圆鹿',q,'round_deer','run'],
  ['贯牛',q,'piercing_ox','attack'],
];
