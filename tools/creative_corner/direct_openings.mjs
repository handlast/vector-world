import {roundContour} from './window_arch.mjs';
// Direct upright, single-wall rectangular opening authoring. Coordinates are
// actual wall-source local metres, not screen AABB or decorative mesh bounds.
import {wallLocalBasis,validateOpeningsForPart,previewAddOpening} from './wall_openings.mjs';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(finite);
const dot=(a,b)=>a.reduce((v,x,i)=>v+x*b[i],0);
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
export function directOpeningHost(part){
  if(!part||!['wood','tile'].includes(part.role)||!['solid','logWall','runningBond','slats'].includes(part.meta?.construction??'solid')||part.meta?.roof)throw Error('DIRECT_OPENING_UNSUPPORTED_HOST');
  const b=wallLocalBasis(part), {width,height,depth,frame}=b;
  if(b.tilted||width<.65||height<.7||depth>=width*.7)throw Error('DIRECT_OPENING_UPRIGHT_WALL_ONLY');
  if(part.meta?.openings?.some(o=>o.shared))throw Error('DIRECT_OPENING_SHARED_HOST');
  return {id:part.id,width,height,depth,origin:frame.center,axis:frame.axis};
}
export function directOpeningPoint(host,origin,direction,side){
  if(!vec(origin,3)||!vec(direction,3)||![-1,1].includes(side))throw Error('DIRECT_OPENING_BAD_RAY');
  const n=host.axis.z,plane=host.origin.map((x,i)=>x+n[i]*host.depth*.5*side);
  const d=dot(direction,n);if(Math.abs(d)<.05||d*side>=0)throw Error('DIRECT_OPENING_GRAZING_RAY');
  const t=dot(sub(plane,origin),n)/d;
  if(!finite(t)||t<0)throw Error('DIRECT_OPENING_BEHIND_RAY');
  const p=origin.map((x,i)=>x+direction[i]*t),a=sub(p,host.origin);
  return {uv:[dot(a,host.axis.x)+host.width/2,dot(a,host.axis.y)+host.height/2],point:p,distance:Math.hypot(...sub(p,origin))};
}
export function directOpeningCorners(host,op,side,offset=.018){
  const rect=[[op.u0,op.v0],[op.u1,op.v0],[op.u1,op.v1],[op.u0,op.v1],[op.u0,op.v0]],ring=op.shape==='circle'&&op.u1>op.u0&&op.v1>op.v0?roundContour(op).ring:null;
  return (ring?[...ring,ring[0]]:rect).map(([u,v])=>host.origin.map((x,i)=>x+host.axis.x[i]*(u-host.width/2)+host.axis.y[i]*(v-host.height/2)+host.axis.z[i]*(host.depth/2+offset)*side));
}
export function directOpeningRect(kind,a,b,shape='rect'){
  if(!['door','window'].includes(kind)||!vec(a,2)||!vec(b,2))throw Error('DIRECT_OPENING_BAD_RECT');
  if(kind==='window'&&shape==='circle'){const d=Math.min(Math.abs(b[0]-a[0]),Math.abs(b[1]-a[1])),x=a[0]+Math.sign(b[0]-a[0])*d,y=a[1]+Math.sign(b[1]-a[1])*d;return {u0:Math.min(a[0],x),u1:Math.max(a[0],x),v0:Math.min(a[1],y),v1:Math.max(a[1],y),shape:'circle'};}
  return {u0:Math.min(a[0],b[0]),u1:Math.max(a[0],b[0]),v0:kind==='door'?0:Math.min(a[1],b[1]),v1:Math.max(a[1],b[1])};
}
export function planDirectOpening(part,kind,a,b,id,{shape='rect'}={}){
  const h=directOpeningHost(part),r=directOpeningRect(kind,a,b,shape);
  if([a,b].some(([u,v])=>u<0||u>h.width||v<0||v>h.height))throw Error('DIRECT_OPENING_OUTSIDE_HOST');
  if(r.u0<.025||r.u1>h.width-.025||r.v1>h.height-.025||kind==='window'&&r.v0<.025)throw Error('DIRECT_OPENING_EDGE_MARGIN');
  if(r.u1-r.u0<.14||r.v1-r.v0<.14||Math.hypot(a[0]-b[0],a[1]-b[1])<.14)throw Error('DIRECT_OPENING_TOO_SMALL');
  if(!['rect','arch','circle'].includes(shape)||kind==='door'&&shape!=='rect')throw Error('DIRECT_OPENING_INVALID_SHAPE');
  const op={id,kind,...r,frameStyle:'none',...(shape!=='rect'?{shape}: {})};
  return validateOpeningsForPart(part,[...(part.meta.openings??[]),op]).at(-1);
}
export function previewDirectOpening(board,id,kind,a,b,openingId,opts){
  const {shape='rect',...txOpts}=opts??{},part=board.get(id).part,op=planDirectOpening(part,kind,a,b,openingId,{shape});
  return previewAddOpening(board,id,op,txOpts);
}
