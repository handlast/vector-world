import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts,MAX_BOARD_CHILDREN,validateCreativeCandidate} from './creative_material_consumer.mjs';

const MIN_SPAN=.05;

// Lay out the selected slab on the two world axes through its true host.
// The ordinary constructor, material consumer and budget remain authoritative.
export function planFloorDrag(points,settings,boardBake,hasSupport) {
  const [a,b]=points;
  if(!a||!b)throw Error('NEED_MIN_TWO_POINTS');
  const x=Math.min(a[0],b[0]),z=Math.min(a[1],b[1]);
  const w=Math.abs(b[0]-a[0]),d=Math.abs(b[1]-a[1]);
  if(w<MIN_SPAN-1e-9||d<MIN_SPAN-1e-9)throw Error('SEGMENT_TOO_SHORT');
  const {idPrefix,role,construction,height,baseY,color,surfaceFinish,grainAxis}=settings;
  const spec={id:idPrefix+'/1',role,construction,widthM:w,depthM:d,height,baseY,
    origin:[x+w/2,z+d/2],yawRad:0};
  if(color!==undefined)spec.color=color;
  if(surfaceFinish!==undefined)spec.surfaceFinish=surfaceFinish;
  if(grainAxis!==undefined)spec.grainAxis=grainAxis;
  if(!hasSupport(spec))throw Error('FLOOR_SUPPORT');
  if(boardBake.counts.has(spec.id))throw Error('INVALID_OR_DUPLICATE_ID');
  const part=buildManualPartFromSpec(spec);
  validateCreativeCandidate(part,boardBake);
  const baked=bakeCreativeParts([part],{owner:'floor_drag_cost'});
  try{
    const newChildren=baked.totalChildren;
    const totalChildren=newChildren+boardBake.totalChildren;
    if(totalChildren>MAX_BOARD_CHILDREN)throw Error('BOARD_BUDGET_EXCEEDED');
    return {points,specs:[spec],newParts:[part],segmentCount:1,newChildren,totalChildren,triangles:baked.geometry.index.count/3};
  }finally{baked.geometry.dispose();}
}
