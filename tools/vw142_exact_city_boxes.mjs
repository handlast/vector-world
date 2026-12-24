// Exact common-frame rectangular prisms ONLY. Reject new shapes/transforms, never silently box them.
import {planDistrict} from '../web/tw-buildings/city/district.mjs';
import {generateBuilding} from '../web/tw-buildings/city/grammar.mjs';
export function sourceBox(p,lot){
  if(p.origin?.[0]!==lot.cx || p.origin?.[1]!==lot.cz || p.yaw!==lot.frontYaw ||
     p.poly?.length!==4 || p.z?.length!==2) throw Error('unsupported source transform or prism');
  const [[x,y],[X,y2],[X2,Y],[x2,Y2]]=p.poly, [z,Z]=p.z;
  if (![x,y,X,y2,X2,Y,x2,Y2,z,Z,lot.baseY].every(Number.isFinite) ||
      !(X>x && Y>y && Z>z && x===x2 && X===X2 && y===y2 && Y===Y2))
    throw Error('unsupported: not exact axis-aligned rectangle in common frame');
  return [p.id,p.role,p.color,x,y-lot.baseY,z,X,Y-lot.baseY,Z];
}
export function source(seed=11,count=30){
  return planDistrict(seed,count).lots.map(lot=>{
    const b=generateBuilding(lot,seed);
    return {schema:'city-common-box-v2',kind:b.archetype,seed:[seed,lot.seed],
      size:[lot.frontageW,lot.lotDepth,b.spec.totalH,b.spec.floors],
      owner:lot.id, pose:[lot.cx,lot.baseY,lot.cz,lot.frontYaw],
      rows:b.parts.map(p=>sourceBox(p,lot))};
  });
}
if(process.argv[1] && import.meta.url===new URL('file://'+process.argv[1]).href)
  process.stdout.write(JSON.stringify(source()));
