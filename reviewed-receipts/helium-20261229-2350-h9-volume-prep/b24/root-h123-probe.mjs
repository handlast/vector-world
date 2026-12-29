import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts,deriveCreativeParts} from './creative_material_consumer.mjs';
import {stableSubpartSeed as beforeSeed} from '../../web/tw-buildings/city/material_local.mjs';
import {stableSubpartSeed as afterSeed,computeStableSubpartVariation} from './subpart_stable_variation.mjs';
import {buildBeveledSubpartGeometry} from './subpart_bevel_geom.mjs';
import {classifySubpartContactFaces} from './subpart_contact_integrity.mjs';
import crypto from 'node:crypto';
const spec={id:'corner/board',origin:[0,0],baseY:0,widthM:1.6,height:1.2,depthM:.12,role:'tile',color:0x997766,construction:'runningBond',yawRad:0};
const parent=buildManualPartFromSpec(spec),real=bakeCreativeParts([parent]),children=deriveCreativeParts(parent);
const c=children[0];const ids=[c.sourceId,c.childId,c.part.role];const result=[];
for(const src of ['seed/a','seed/b','seed/c']){
 const v=computeStableSubpartVariation({sourceId:src,childId:c.childId,role:'tile',widthM:.24,depthM:.12});
 const g=buildBeveledSubpartGeometry({widthM:.24,height:.06,depthM:.12,bevelM:v.geometryJitter.bevelM});
 const hash=crypto.createHash('sha256').update(Buffer.from(g.geometry.attributes.position.array.buffer)).digest('hex');
 result.push({source:src,offset:v.geometryJitter.exposedFaceOffsetM,bevel:v.geometryJitter.bevelM,luma:v.colorVariation.lumaDelta,geomHash:hash});
}
const zero=buildBeveledSubpartGeometry({widthM:.24,height:.06,depthM:.12,bevelM:0});
const chamfer=buildBeveledSubpartGeometry({widthM:.24,height:.06,depthM:.12,bevelM:.005});
function contacts(yaw){const boxes=[];for(let i=0;i<2;i++){let src=buildManualPartFromSpec({id:'corner/brick'+i,origin:[i*.24*Math.cos(yaw),-i*.24*Math.sin(yaw)],baseY:0,widthM:.24,height:.06,depthM:.12,role:'tile',color:0x987654,construction:'solid',yawRad:yaw});let b=bakeCreativeParts([src]);b.geometry.computeBoundingBox();let {min,max}=b.geometry.boundingBox;boxes.push({id:src.id,min:min.toArray(),max:max.toArray()});}return {yaw,boxes,result:classifySubpartContactFaces(boxes)};}
console.log(JSON.stringify({realChildren:children.length,actualChild:ids,actualSeed:beforeSeed(...ids),newSeed:afterSeed(...ids),bySeed:result,zero:{tri:zero.triangles,delta:zero.triangleDelta},bevel:{tri:chamfer.triangles},actualAttributes:Object.keys(real.geometry.attributes),newAttributes:Object.keys(chamfer.geometry.attributes),contact0:contacts(0),contact47:contacts(.47)},null,2));
