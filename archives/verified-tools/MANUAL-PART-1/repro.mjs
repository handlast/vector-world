import { createManualVectorPart } from './research/vw_633_635_r5/manualVectorPartPort.mjs';
import { resizeManualMemberAxis as resize } from './research/vw_633_635_r5/manualMemberAxisResize.mjs';
const { part } = createManualVectorPart({id:'canvas_a/col_1',color:0x8f949a,depthM:0.4});
const c=Math.cos(Math.PI/6), s=Math.sin(Math.PI/6);
part.poly=[[0,0],[2,0],[2,3],[0,3]].map(([x,y])=>[x*c-y*s,x*s+y*c]);
const edit={axis:'x',deltaM:0.5,anchor:'center'};
function measure({poly}) {
  const [[x,y],[u,v],[a,b]]=poly;
  const width=Math.hypot(u-x,v-y),height=Math.hypot(a-u,b-v);
  return {poly,width,height,dot:((u-x)*(a-u)+(v-y)*(b-v))/(width*height)};
}
const grown=resize(part,edit);
console.log({before:measure(part),after:measure(grown)});
try { console.log('inverse',measure(resize(grown,{...edit,deltaM:-0.5}))); }
catch(e) { console.log('inverse',e.message); }
