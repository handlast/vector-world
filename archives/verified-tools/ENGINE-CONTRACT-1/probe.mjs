import {planDistrict} from './web/tw-buildings/city/district.mjs';
import {generateBuilding} from './web/tw-buildings/city/grammar.mjs';
import {bakeSector} from './web/tw-buildings/city/bake.mjs';
import {buildMemberAttributeSpans} from './web/tw-buildings/research/vw-563/member_spans.mjs';
import {createColorSubrangeSession} from './web/tw-buildings/research/vw-564/color_subrange.mjs';
import {createVariantPrecedenceSession} from './web/tw-buildings/research/vw-567/override_precedence.mjs';
for(const seed of [11,17,23]){
 const lot=planDistrict(seed,1).lots[0], b=generateBuilding(lot,seed), make=()=>bakeSector(b.parts,{keyColors:b.paletteColors,owner:lot.id});
 const s=make(), spans=buildMemberAttributeSpans(s); const r=s.ranges.find(x=>x.tier==='detail');
 const vertices=new Set(s.lists[r.tier].slice(r.start,r.end));
 const span=spans.getSpan(r.id), arr=s.geometry.attributes.aCol.array, before=arr.slice();
 const a=createColorSubrangeSession(s).applyColor(r.id,0x123456);
 let wrong=0,right=0; for(let v=0;v<s.geometry.attributes.aCol.count;v++){let i=v*3;if(arr[i]!==before[i]||arr[i+1]!==before[i+1]||arr[i+2]!==before[i+2]){if(vertices.has(v))right++;else wrong++;}}
 const s2=make(), before2=s2.geometry.attributes.aCol.array.slice(), v=createVariantPrecedenceSession({building:b,sector:s2});
 v.setLocalOverride(b.parts[0].id,0x123456);v.clearLocalOverride(b.parts[0].id);
 const rollbackExact=before2.every((x,i)=>x===s2.geometry.attributes.aCol.array[i]);
 console.log(JSON.stringify({seed,building:b.id,detail:r.id,spanWrong:span.vertexStart!==Math.min(...vertices),colorOK:a.ok,wrong,right,expected:vertices.size,rollbackExact}));
}
