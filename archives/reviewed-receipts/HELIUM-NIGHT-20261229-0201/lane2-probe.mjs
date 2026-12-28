import {bakeSunDepth} from './web/tw-buildings/finish/volumes.mjs';
import {bakeDistrictSunDepth} from './web/tw-buildings/city/volumes.mjs';
import {planDistrict} from './web/tw-buildings/city/district.mjs';
import {generateBuilding} from './web/tw-buildings/city/grammar.mjs';
import {buildStreetscape} from './web/tw-buildings/city/streetscape.mjs';
import {auditSw01PartitionAndColorKey,partitionSidewalkForLot} from './tools/vw_green_surface_676/index.mjs';
import {createHash} from 'node:crypto';
const run=(n,f)=>{try{console.log(n,JSON.stringify(f()))}catch(e){console.log(n,'ERROR',e.message)}};
const digest=a=>createHash('sha256').update(Buffer.from(a.buffer,a.byteOffset,a.byteLength)).digest('hex');
for(const seed of [11,17,23]){
 const boxes=planDistrict(seed,30).lots.flatMap(l=>generateBuilding(l,seed).occluders);
 run('true zenith '+seed,()=>{let r=bakeDistrictSunDepth(boxes,[0,1,0],256);let v={nonzero:r.tex.image.data.filter(x=>x>0).length,bytes:r.bytes,hash:digest(r.tex.image.data),u:r.U.toArray(),l:r.L.toArray()};r.tex.dispose();return v});
}
run('empty actual invalid direction bypass',()=>[[1,0,0],[NaN,1,0],[0,0,0]].map(dir=>{let r=bakeDistrictSunDepth([],dir,256);let v={dir,L:r.L.toArray(),dot:r.U.dot(r.L),S:r.S};r.tex.dispose();return v}));
run('zero texture size and incomplete triangle',()=>[{tris:[0,0,0,1,0,0,0,1,0],size:0},{tris:[0,0,0],size:8}].map(({tris,size})=>{try{const r=bakeSunDepth(tris,[0,1,0],size);const x={S:r.S,texel:r.texelWorld,bytes:r.bytes};r.tex.dispose();return x}catch(e){return {rejected:e.message}}}));
run('extreme surface overflow finite guard',()=>{try{return partitionSidewalkForLot({x0:-1e308,x1:1e308,z0:0,z1:1,y:0.16},{x0:0,x1:1,z0:0,z1:1})}catch(e){return e.message}});
for(let seed of [11,17,23])run('actual green candidate '+seed,()=>{const a=auditSw01PartitionAndColorKey(seed);const st=buildStreetscape(planDistrict(seed,30),seed);return {proposal:a.partition.greenRect.role,actualGreenMembers:st.parts.filter(p=>p.role.includes('green')).length,actualStreetParts:st.parts.length,neighborColorDiff:a.diffVertsWhenDroppingKey,greenArea:a.partition.overlapAreaM2}});
