// Creative-only true source tilt. Existing VectorPart contract = XY convex
// polygon extruded on local Z, then world yaw. No display-mesh transform.
import {buildManualPartFromSpec,validateManualPartState} from '../../research/vw_636/manualPartTransaction.mjs';

const TAU=Math.PI*2, EPS=1e-7;
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const same=(a,b)=>Math.abs(a-b)<=EPS*Math.max(1,Math.abs(a),Math.abs(b));
const wrap=a=>((a+Math.PI)%TAU+TAU)%TAU-Math.PI;
const sum=(a,b)=>a.map((v,i)=>v+b[i]);
const mul=(a,s)=>a.map(v=>v*s);
const diff=(a,b)=>a.map((v,i)=>v-b[i]);
const mag=a=>Math.hypot(...a);
const unit=a=>mul(a,1/mag(a));
const midpoint=(a,b)=>mul(sum(a,b),.5);
function world(part,x,y,z){const c=Math.cos(part.yaw),s=Math.sin(part.yaw);return [part.origin[0]+c*x+s*z,y,part.origin[1]-s*x+c*z];}
const validPair=p=>Array.isArray(p)&&p.length===2&&p.every(finite);

/** Exact actual source rectangle, no axis-aligned bounding-box fiction.
 * corners indexed by x/y/z bits (0=poly[0], x=poly[1], y=poly[3], xy=poly[2]).
 * axis.x/y/z are world unit vectors along source rectangle dimensions.
 * base/top are actual extrema; meta.baseY remains polygon corner 0 by contract.
 */
export function manualTiltFrame(part){
  if(!part||!validPair(part.origin)||!finite(part.yaw)||!Array.isArray(part.poly)||part.poly.length!==4||!part.poly.every(validPair)||!validPair(part.z)||!(part.z[1]>part.z[0]))throw Error('INVALID_TILT_SOURCE');
  const [p0,p1,p2,p3]=part.poly,u=diff(p1,p0),v=diff(p3,p0),width=mag(u),height=mag(v),depth=part.z[1]-part.z[0];
  if(!(width>0&&height>0)||!same(p0[0]+u[0]+v[0],p2[0])||!same(p0[1]+u[1]+v[1],p2[1])||Math.abs(u[0]*v[0]+u[1]*v[1])>EPS*width*height||u[0]*v[1]-u[1]*v[0]<=0)throw Error('NON_RECTANGULAR_TILT_SOURCE');
  const corners=Array.from({length:8},(_,i)=>{const p=part.poly[[0,1,3,2][i&3]];return world(part,p[0],p[1],part.z[(i&4)?1:0]);});
  const lowY=Math.min(...corners.map(p=>p[1])),highY=Math.max(...corners.map(p=>p[1]));
  // For exact quarter turns, trigonometric roundoff must not select only one
  // of two coplanar lowest points. Tolerance is small relative to part extent.
  const yTol=Math.max(1e-9,Math.max(width,height)*1e-12);
  const centerAtY=y=>{const points=corners.filter(p=>Math.abs(p[1]-y)<=yTol);return mul(points.reduce(sum,[0,0,0]),1/points.length);};
  const axis={x:unit(diff(corners[1],corners[0])),y:unit(diff(corners[2],corners[0])),z:unit(diff(corners[4],corners[0]))};
  return {angleRad:Math.atan2(u[1],u[0]),corners,axis,dimensions:{widthM:width,height,depthM:depth},lowestY:lowY,topY:highY,lowestCenter:centerAtY(lowY),topCenter:centerAtY(highY),center:midpoint(corners[0],corners[7]),
    // Same handle locations as current UI at zero tilt, but at true source
    // edge/face centers for inclined parts.
    handles:{x:midpoint(corners[5],corners[7]),y:midpoint(corners[6],corners[7]),z:midpoint(corners[4],corners[5])}};
}

/** Prepare source spec + exact canonical part for a future board.create.
 * The center of the actual lowest edge/face is held at the player's raw
 * horizontal pointing location and actual supporting surface topY.
 * Board spec origin/baseY may differ from that contact anchor at nonzero tilt.
 */
export function prepareTiltPlacement(rawSpec,tiltRad=0,hostTopY=rawSpec?.baseY){
  if(!rawSpec||!validPair(rawSpec.origin)||!finite(tiltRad)||!finite(hostTopY))throw Error('INVALID_TILT_PLACEMENT');
  const t=wrap(tiltRad),anchor=[rawSpec.origin[0],hostTopY,rawSpec.origin[1]];
  const spec={...rawSpec,baseY:hostTopY,tiltRad:t};
  let part=buildManualPartFromSpec(spec),frame=manualTiltFrame(part);
  if(t!==0){
    const delta=diff(anchor,frame.lowestCenter);
    spec.origin=[spec.origin[0]+delta[0],spec.origin[1]+delta[2]];
    spec.baseY+=delta[1];
    part=buildManualPartFromSpec(spec);frame=manualTiltFrame(part);
  }
  if(!frame.lowestCenter.every((v,i)=>same(v,anchor[i])))throw Error('TILT_ANCHOR_DRIFT');
  return {spec,part,anchor,lowestY:frame.lowestY,topY:frame.topY};
}

/** Absolute local vertical inclination for existing part. Preserves true
 * world center XZ, and lowest world Y; takes no custom support/physics claim.
 * Pass as previewControlledEdit transform; original remains untouched.
 */
export function tiltExistingPart(part,absoluteTiltRad){
  if(!finite(absoluteTiltRad))throw Error('INVALID_TILT_ANGLE');
  const old=manualTiltFrame(part),t=wrap(absoluteTiltRad),d=wrap(t-old.angleRad);
  if(Math.abs(d)<1e-12)return part;
  const center=midpoint(part.poly[0],part.poly[2]),c=Math.cos(d),s=Math.sin(d);
  let poly=part.poly.map(p=>{const [x,y]=diff(p,center);return [center[0]+c*x-s*y,center[1]+s*x+c*y];});
  const dy=old.lowestY-Math.min(...poly.map(p=>p[1]));
  poly=poly.map(([x,y])=>[x,y+dy]);
  const next={...part,poly,meta:{...part.meta,...old.dimensions,baseY:poly[0][1],yawRad:part.yaw,origin:[...part.origin]}};
  return validateManualPartState(next,{owner:'creative_tilt'});
}
