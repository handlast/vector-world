// RAWLOG08-R2 preview-only resampling in actual editor metres. Authority remains
// ManualPartTransactionPort.previewCreateBatch; this module has no write API.
import {stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {MAX_BOARD_CHILDREN} from './creative_material_consumer.mjs';

const SPACING=.22, MIN_RUN=.12, MAX_ROW=96, PLATFORM=5.00001;
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);

export function planTwigRow(points,{idPrefix,role,construction,height,depthM,color,surfaceFinish,baseY,boardChildren,memberBudget=MAX_ROW,support}={}){
  if(role!=='wood'||construction!=='rawLog')throw Error('TWIG_REQUIRES_RAW_WOOD');
  if(typeof idPrefix!=='string'||!idPrefix.trim()||typeof support!=='function'||!Number.isFinite(baseY))throw Error('INVALID_TWIG_HOST');
  if(!Number.isInteger(memberBudget)||memberBudget<1||memberBudget>MAX_ROW||
     !Number.isInteger(boardChildren)||boardChildren<0||boardChildren>=MAX_BOARD_CHILDREN)throw Error('TWIG_MEMBER_BUDGET');
  if(!Number.isFinite(height)||height<.05||height>5||!Number.isFinite(depthM)||depthM<.025||depthM>.6)throw Error('INVALID_TWIG_DIMS');
  if(!Array.isArray(points)||points.length<2||points.length>4096)throw Error('TWIG_TWO_POINTS');
  const spacing=Math.max(SPACING,depthM*1.30);
  const specs=[];
  function add(point,yaw=0){
    // Check accepted members, not old samples. Sub-spacing reversals never
    // index a skipped member (the R2 backtracking crash) or write overlap.
    if(specs.some(s=>dist(s.origin,point)<spacing*.58))return;
    if(specs.length>=memberBudget||specs.length+boardChildren>=MAX_BOARD_CHILDREN)throw Error('TWIG_MEMBER_BUDGET');
    const id=idPrefix+'-'+(specs.length+1);
    const jitter=tag=>stableSubpartSeed(id,tag,'twig');
    const diameter=depthM*(.70+.45*jitter('diameter'));
    const spec={id,origin:[...point],baseY,widthM:diameter,height:height*(.72+.53*jitter('height')),depthM:diameter*(.88+.11*jitter('crossSection')),
      role,color,construction,grainAxis:'y',surfaceFinish,yawRad:yaw+.62*jitter('yaw'),seedVal:jitter('part')};
    // Each actual post footprint and base stay on a true validated host.
    if(Math.max(Math.abs(point[0]),Math.abs(point[1]))+diameter/2>PLATFORM||!support(spec))throw Error('FLOOR_SUPPORT');
    specs.push(spec);
  }
  for(const p of points){
    if(!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)||p.some(n=>Math.abs(n)>PLATFORM))throw Error('INVALID_TWIG_POINT');
  }
  add(points[0]);
  let length=0, remaining=spacing;
  for(let i=1;i<points.length;i++){
    const a=points[i-1],b=points[i],len=dist(a,b);
    if(len<1e-6)continue;
    length+=len;
    const yaw=Math.atan2(a[1]-b[1],b[0]-a[0]);
    let cursor=0;
    while(cursor+remaining<=len){
      cursor+=remaining;const t=cursor/len;
      add([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t],yaw);
      remaining=spacing;
    }
    remaining-=len-cursor;
  }
  if(length<MIN_RUN)throw Error('TWIG_LENGTH');
  const end=points.at(-1);
  if(dist(specs.at(-1).origin,end)>=spacing*.78)add(end);
  if(specs.length<2)throw Error('TWIG_LENGTH');
  return {specs,newParts:specs.map(buildManualPartFromSpec),newChildren:specs.length,totalChildren:boardChildren+specs.length};
}
