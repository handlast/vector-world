// Generic inward clipping of a convex extruded solid by one local metric
// plane. Used only for decorative child edge facets on explicit request.
const eps=1e-8;
const sub=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const same=(a,b)=>Math.hypot(...sub(a,b))<eps;
function clean(q){
 let p=q.filter((v,i)=>!i||!same(v,q[i-1]));
 if(p.length>1&&same(p[0],p.at(-1)))p.pop();
 let changed=true;
 while(changed&&p.length>=3){changed=false;for(let i=0;i<p.length;i++){if(Math.hypot(...cross(sub(p[i],p[(i+p.length-1)%p.length]),sub(p[(i+1)%p.length],p[i])))<eps){p.splice(i,1);changed=true;break;}}}
 return p;
}
export function clipConvexFaces(faces,plane){
 const n=plane?.n,d=plane?.d;
 if(!Array.isArray(n)||n.length!==3||!n.every(Number.isFinite)||Math.abs(Math.hypot(...n)-1)>1e-7||!Number.isFinite(d))throw Error('INVALID_CRAFT_PLANE');
 const cuts=[],result=[];let outside=false;
 const signed=p=>dot(n,p)-d;
 for(const face of faces){
  const q=[],p=face.points;
  for(let i=0;i<p.length;i++){
   const a=p[i],b=p[(i+1)%p.length],da=signed(a),db=signed(b),ai=da<=eps,bi=db<=eps;
   if(ai)q.push(a);else outside=true;
   if(ai!==bi){const t=Math.max(0,Math.min(1,da/(da-db)));const v=a.map((x,j)=>x+(b[j]-x)*t);q.push(v);if(!cuts.some(c=>same(c,v)))cuts.push(v);}
  }
  const poly=clean(q);if(poly.length>=3)result.push({...face,points:poly});
 }
 if(!outside)return faces;
 if(cuts.length<3||result.length<3)throw Error('CRAFT_CLIP_EMPTY');
 const center=cuts.reduce((s,p)=>s.map((v,i)=>v+p[i]/cuts.length),[0,0,0]);
 const basis=Math.abs(n[1])>.8?[1,0,0]:[0,1,0],u0=cross(basis,n),u=u0.map(v=>v/Math.hypot(...u0)),v=cross(n,u);
 const angle=p=>Math.atan2(dot(sub(p,center),v),dot(sub(p,center),u));
 const cap=clean(cuts.sort((a,b)=>angle(a)-angle(b)));
 if(cap.length<3||dot(cross(sub(cap[1],cap[0]),sub(cap[2],cap[0])),n)<=eps)throw Error('CRAFT_CLIP_CAP');
 result.push({kind:'horiz',points:cap});
 return result;
}
