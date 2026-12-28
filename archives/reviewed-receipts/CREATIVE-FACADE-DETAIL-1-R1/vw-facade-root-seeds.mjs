import {planDistrict} from './web/tw-buildings/city/district.mjs';
import {generateStockFacades,stockFacade} from './web/tw-buildings/city/stockFacade.mjs';
import {localToWorld} from './web/tw-buildings/city/grammar.mjs';
import {isDeepStrictEqual} from 'node:util';
const bounds=p=>{const v=p.z.flatMap(z=>p.poly.map(([x,y])=>localToWorld(p.origin,p.yaw,x,y,z)));return [0,1,2].map(i=>[Math.min(...v.map(t=>t[i])),Math.max(...v.map(t=>t[i]))])};
const seeds=[...Array.from({length:50},(_,i)=>i+1),97,128,2026,4294967295,4294967307,Number.MAX_SAFE_INTEGER];
const results=[],fails=[],overlaps=[];
for(const s of seeds){
 try {
  const {stock,buildings}=generateStockFacades(planDistrict(s,6).lots,s);
  const all=buildings.flatMap(b=>b.parts.map(p=>[p,bounds(p)]));
  let added=0,restore=0,visibleSource=0;
  for(let i=0;i<buildings.length;i++){
   const b=buildings[i],a=stock[i],tail=b.parts.slice(a.parts.length);added+=tail.length;
   if(isDeepStrictEqual(stockFacade(b,s,'remove'),a))restore++;
   for(const t of tail){const q=bounds(t),src=a.parts.find(p=>p.id===t.sourceWindowId);
     if(src?.role==='glass')visibleSource++;
     for(const [o,r] of all){if(t!==o&&r.every(([lo,hi],k)=>Math.min(hi,q[k][1])-Math.max(lo,q[k][0])>1e-8)) overlaps.push({s,t:t.id,o:o.id})}
   }
  }
  results.push({s,added,restore,visibleSource});
 }catch(e){fails.push({s,error:String(e)})}
}
console.log(JSON.stringify({results,failCount:fails.length,fails,overlapCount:overlaps.length,overlaps:overlaps.slice(0,50)},null,2))
