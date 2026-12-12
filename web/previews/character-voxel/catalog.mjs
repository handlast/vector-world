import {createAdult} from './adults/adults.mjs';
import {createSummon} from './summons/summons.mjs';
import {createPair as createYutaRika} from './pair/index.mjs';
export const catalog = [
 ['五条悟',createAdult,'gojo','cast'],
 ['宿傩',createAdult,'sukuna','cast'],
 ['乙骨忧太',createYutaRika,'yuta','attack'],
 ['里香',createYutaRika,'rika','attack'],
 ['魔虚罗',createSummon,'mahoraga','attack'],
 ['鄂吐',createSummon,'merged_beast_agito','attack'],
];
