// Translation-only, continuously swept oriented body against genuine convex
// geometry children. Collision never reads the preview, rig, or visual helpers.
// The rig's torso is ~.218m wide and .356m long; nose extends to -.302m,
// rear torso to +.178m. Tail/whiskers deform and are deliberately not blocking.
// Same body for the .208m rat eye and the 1.62m elevated builder lens.
import {FANCY_RAT_SPEC} from '../fancy_rat_step14/fancy_rat_rig.mjs';
export const RAT_WALK_BODY=Object.freeze({halfX:FANCY_RAT_SPEC.bodyWidthM/2+.005,halfZ:.245,centerZ:-.055,height:FANCY_RAT_SPEC.ratModelHeightM,skin:.002,
  maxStepUpM:.185,maxSnapDownM:.21,maxSlopeDeg:42,minTreadRadiusM:.035});
const EPS=1e-8,CELL=.75,LIMIT=512;
const sub=(a,b)=>a.map((x,i)=>x-b[i]),dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],
 cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const norm=v=>{const l=Math.hypot(...v);return l>EPS?v.map(x=>x/l):null};
const bounds=vs=>({lo:[0,1,2].map(i=>Math.min(...vs.map(v=>v[i]))),hi:[0,1,2].map(i=>Math.max(...vs.map(v=>v[i])))});
const cell=n=>Math.floor(n/CELL);
const near=(a,b)=>Math.abs(dot(a,b))>1-1e-7;
function addAxis(arr,n){if(n&&!arr.some(a=>near(a,n)))arr.push(n);}
function compileSolid(id,triangles){
 const uniq=new Map();for(const t of triangles)for(const v of t.v)uniq.set(v.join(','),v);
 const vertices=[...uniq.values()],faces=[],edges=[];
 for(const t of triangles){
  addAxis(faces,t.n);
  for(let i=0;i<3;i++)addAxis(edges,norm(sub(t.v[(i+1)%3],t.v[i])));
 }
 // All authored current children are convex; a future nonconvex child must
 // be partitioned, never silently replaced by a blocking encompassing hull.
 const convex=triangles.every(t=>vertices.every(v=>dot(sub(v,t.v[0]),t.n)<=2e-5));
 const box=bounds(vertices);return {id,vertices,faces,edges,triangles,convex,box};
}
export function compileWalkWorld(baked,{floorY=.18,extent=4.62}={}){
 if(!Number.isFinite(floorY)||!Number.isFinite(extent)||extent<=0)throw Error('INVALID_WALK_WORLD');
 const g=baked?.geometry,solids=[],byId=new Map(),nonWalk=new Set(),restoreFloors=new Map();
 if(g){
  const p=g.attributes.position,ix=g.index;if(!p||!ix)throw Error('WALK_MISSING_GEOMETRY');
  const count=g.drawRange.count===Infinity?ix.count:g.drawRange.count,first=g.drawRange.start;
  for(let k=first;k<first+count;k+=3){
   const c=baked.childAt?.({faceIndex:k/3}),id=c?.childId??baked.memberAt?.({faceIndex:k/3});
   if(typeof id!=='string'||!id)throw Error('WALK_UNKNOWN_GEOMETRY_OWNER');
   if(c?.ceilingPart)nonWalk.add(id);
   // Only actual baked floor derivative metadata is eligible for snapshot
   // support recovery. A wall, roof, ceiling or decorative box is not a floor.
   if(c?.sourceId&&(c.floorBase||c.floorPlank||c.floorTile||c.floorStone||c.roundFloor)&&!c.ceilingPart)restoreFloors.set(id,c.sourceId);
   const v=[0,1,2].map(j=>{const i=ix.getX(k+j);return [p.getX(i),p.getY(i),p.getZ(i)]});
   if(!v.flat().every(Number.isFinite))throw Error('WALK_NONFINITE_GEOMETRY');
   const n=norm(cross(sub(v[1],v[0]),sub(v[2],v[0])));if(!n)continue;
   if(!byId.has(id))byId.set(id,[]);byId.get(id).push({v,n});
  }
 }
 const buckets=new Map(),large=[];
 for(const [id,tri] of byId){
  const compiled=compileSolid(id,tri);if(nonWalk.has(id))compiled.nonWalk=true;if(restoreFloors.has(id))compiled.restoreFloorSource=restoreFloors.get(id);
  // Preserve actual surface topology for nonconvex source: each real triangle
  // is independently swept; closed-solid inside test uses winding parity.
  solids.push(compiled);
  const {lo,hi}=compiled.box,x0=cell(lo[0]),x1=cell(hi[0]),z0=cell(lo[2]),z1=cell(hi[2]);
  if((x1-x0+1)*(z1-z0+1)>256){large.push(compiled);continue;}
  for(let x=x0;x<=x1;x++)for(let z=z0;z<=z1;z++){const key=x+','+z;if(!buckets.has(key))buckets.set(key,[]);buckets.get(key).push(compiled);}
 }
 function query(x0,z0,x1,z1){
  const found=new Set(large);for(let x=cell(x0);x<=cell(x1);x++)for(let z=cell(z0);z<=cell(z1);z++)for(const s of buckets.get(x+','+z)??[])found.add(s);
  return [...found].filter(s=>s.box.hi[0]>=x0&&s.box.lo[0]<=x1&&s.box.hi[2]>=z0&&s.box.lo[2]<=z1);
 }
 return Object.freeze({floorY,extent,solids,query,triangleCount:[...byId.values()].reduce((n,a)=>n+a.length,0)});
}
function basis(yaw){const c=Math.cos(yaw),s=Math.sin(yaw);return [[c,0,-s],[0,1,0],[s,0,c]];}
function boxFor(p,yaw){
 const b=RAT_WALK_BODY,axes=basis(yaw),center=[p.x+axes[2][0]*b.centerZ,p.footY+(b.height+b.skin)/2,p.z+axes[2][2]*b.centerZ];
 return {axes,center,half:[b.halfX+b.skin,(b.height-b.skin)/2,b.halfZ+b.skin]};
}
function sat(box,solid,delta,initial=false){
 const axes=[];box.axes.forEach(n=>addAxis(axes,n));solid.faces.forEach(n=>addAxis(axes,n));
 for(const e of solid.edges)for(const n of box.axes)addAxis(axes,norm(cross(e,n)));
 let enter=-Infinity,exit=Infinity;
 for(const n of axes){
  let lo=Infinity,hi=-Infinity;
  for(const v of solid.vertices){const t=dot(sub(v,box.center),n);lo=Math.min(lo,t);hi=Math.max(hi,t);}
  const radius=box.half.reduce((r,h,i)=>r+h*Math.abs(dot(box.axes[i],n)),0),vel=dot(delta,n);
  if(Math.abs(vel)<EPS){if(lo>=radius-EPS||hi<=-radius+EPS)return null;continue;}
  const a=(lo-radius)/vel,b=(hi+radius)/vel;
  enter=Math.max(enter,Math.min(a,b));exit=Math.min(exit,Math.max(a,b));
  if(enter>=exit-EPS)return null;
 }
 if(initial)return enter<=0&&exit>0?0:null;
 if(exit<=EPS||enter>=1-EPS)return null;
 return Math.max(0,enter);
}
function triangleSolid(t){const v=t.v,e=[];for(let i=0;i<3;i++)addAxis(e,norm(sub(v[(i+1)%3],v[i])));return {vertices:v,faces:[t.n],edges:e};}
function insideNonConvex(s,p){
 let insideVotes=0;
 for(const direction of [[1,.137,.071],[.093,1,.153],[.117,.053,1]]){
  const hits=[];
  for(const t of s.triangles){
   const [a,b,c]=t.v,e=sub(b,a),f=sub(c,a),h=cross(direction,f),den=dot(e,h);
   if(Math.abs(den)<EPS)continue;
   const q=sub(p,a),u=dot(q,h)/den;if(u<-EPS||u>1+EPS)continue;
   const j=cross(q,e),v=dot(direction,j)/den;if(v<-EPS||u+v>1+EPS)continue;
   const dist=dot(f,j)/den;if(dist>EPS&&!hits.some(x=>Math.abs(x-dist)<1e-7))hits.push(dist);
  }
  if(hits.length%2)insideVotes++;
 }
 return insideVotes>=2;
}
function sweep(world,p,yaw,delta,initial=false){
 const box=boxFor(p,yaw),{center,half,axes}=box,halfWorld=[0,1,2].map(j=>axes.reduce((n,a,i)=>n+Math.abs(a[j])*half[i],0));
 const lo=center.map((v,i)=>Math.min(v,v+delta[i])-halfWorld[i]),hi=center.map((v,i)=>Math.max(v,v+delta[i])+halfWorld[i]);
 let t=1,hit=null;
 for(const s of world.query(lo[0],lo[2],hi[0],hi[2])){
   if(s.box.lo[1]>hi[1]||s.box.hi[1]<lo[1])continue;
   const h=s.convex?sat(box,s,delta,initial):initial&&insideNonConvex(s,center)?0:s.triangles.reduce((best,tr)=>Math.min(best,sat(box,triangleSolid(tr),delta,initial)??1),1);
   if(h!==null&&h<t){t=h;hit=s.id;}
 }
 return {t,hit};
}
export function bodyOverlaps(world,p,yaw=p.bodyYaw??0){return sweep(world,p,yaw,[0,0,0],true).hit;}
// General oriented box overlap against the same actual indexed walk solids.
export function walkBoxAgainstWorld(world,box,exclude=()=>false){
 const {center,half,axes}=box,r=[0,1,2].map(j=>axes.reduce((n,a,i)=>n+Math.abs(a[j])*half[i],0));
 for(const s of world.query(center[0]-r[0],center[2]-r[2],center[0]+r[0],center[2]+r[2])){
  if(exclude(s.id)||s.box.lo[1]>center[1]+r[1]||s.box.hi[1]<center[1]-r[1])continue;
  if(s.convex?sat(box,s,[0,0,0],true)!==null:insideNonConvex(s,center)||s.triangles.some(t=>sat(box,triangleSolid(t),[0,0,0],true)!==null))return s.id;
 }
 return null;
}
export function walkBodyMinProjection(player,point,axis){
 const b=boxFor(player,player.bodyYaw??0);
 return dot(sub(b.center,point),axis)-b.half.reduce((n,h,i)=>n+h*Math.abs(dot(b.axes[i],axis)),0);
}
export function walkBoxAgainstBody(box,player){
 const b=boxFor(player,player.bodyYaw??0),vertices=[];
 for(const a of [-1,1])for(const c of [-1,1])for(const d of [-1,1])vertices.push(b.center.map((v,j)=>v+a*b.half[0]*b.axes[0][j]+c*b.half[1]*b.axes[1][j]+d*b.half[2]*b.axes[2][j]));
 return sat(box,{vertices,faces:b.axes,edges:b.axes},[0,0,0],true)!==null;
}
function triangleHeight(t,x,z){
 if(t.n[1]<Math.cos(RAT_WALK_BODY.maxSlopeDeg*Math.PI/180))return null;
 const [a,b,c]=t.v,ux=b[0]-a[0],uz=b[2]-a[2],vx=c[0]-a[0],vz=c[2]-a[2],den=ux*vz-uz*vx;
 if(Math.abs(den)<EPS)return null;
 const u=((x-a[0])*vz-(z-a[2])*vx)/den,v=(ux*(z-a[2])-uz*(x-a[0]))/den;
 if(u< -1e-7||v< -1e-7||u+v>1+1e-7)return null;
 return a[1]+u*(b[1]-a[1])+v*(c[1]-a[1]);
}
function topAt(world,solids,x,z,maxY){
 let y=x>=-5&&x<=5&&z>=-5&&z<=5&&world.floorY<=maxY+EPS?world.floorY:-Infinity;
 for(const s of solids){
  if(s.nonWalk)continue;
  if(x<s.box.lo[0]-EPS||x>s.box.hi[0]+EPS||z<s.box.lo[2]-EPS||z>s.box.hi[2]+EPS)continue;
  for(const t of s.triangles){const h=triangleHeight(t,x,z);if(h!==null&&h<=maxY+EPS&&h>y)y=h;}
 }
 return y;
}
// A genuine walkable patch must support an area, not one isolated centre ray.
// Five small-foot probes on the same local tread/slope exclude thin cap edges.
// Leading/rear feet sample the actual avatar's elongated footprint.
export function supportHeight(world,p,yaw,maxY,look=[0,0]){
 const axis=basis(yaw),solids=world.query(p.x-.40+look[0],p.z-.40+look[1],p.x+.40+look[0],p.z+.40+look[1]);
 let best=-Infinity;
 const r=RAT_WALK_BODY.minTreadRadiusM;
 for(const local of [[0,0],[0,-.295],[0,.17],[-.113,-.09],[.113,-.09],[-.113,-.28],[.113,-.28],[-.113,.15],[.113,.15]]){
  const x=p.x+axis[0][0]*local[0]+axis[2][0]*local[1]+look[0],z=p.z+axis[0][2]*local[0]+axis[2][2]*local[1]+look[1];
  const y=topAt(world,solids,x,z,maxY);
  if(!Number.isFinite(y)||y<=best)continue;
  if([[r,0],[-r,0],[0,r],[0,-r]].every(([dx,dz])=>{
    const h=topAt(world,solids,x+dx,z+dz,maxY+Math.tan(RAT_WALK_BODY.maxSlopeDeg*Math.PI/180)*r+.004);
    return Number.isFinite(h)&&Math.abs(h-y)<=Math.tan(RAT_WALK_BODY.maxSlopeDeg*Math.PI/180)*r+.004;
  })) best=y;
 }
 return best;
}
function legalTurn(world,p,yaw){
 // The camera may turn independently. The body only turns when the whole
 // conservative volume fits; intermediate yaw is swept in small angular steps.
 let a=p.bodyYaw??0;const d=Math.atan2(Math.sin(yaw-a),Math.cos(yaw-a)),n=Math.max(1,Math.ceil(Math.abs(d)/.075));
 for(let i=1;i<=n;i++){const q=a+d*i/n;if(bodyOverlaps(world,p,q))return p.bodyYaw??0;}
 return a+d;
}
function tryMove(world,p,dx,dz){
 const yaw=p.bodyYaw,b=RAT_WALK_BODY,goal={...p,x:p.x+dx,z:p.z+dz};
 const travel=Math.hypot(dx,dz),start=p.footY;
 let target=supportHeight(world,goal,yaw,start+b.maxStepUpM);
 // Probe just beyond the leading footprint only when a riser actually blocks
 // horizontal travel. It is not permissible to climb through a ceiling.
 let plain=sweep(world,p,yaw,[dx,0,dz]);
 if(plain.hit&&travel>EPS&&!(target>start+.001)){
  const look=[dx/travel*.055,dz/travel*.055];
  target=Math.max(target,supportHeight(world,goal,yaw,start+b.maxStepUpM,look));
 }
 if(target>start+.001&&target-start<=b.maxStepUpM+EPS){
  const up=sweep(world,p,yaw,[0,target-start,0]);
  if(!up.hit){
   const raised={...p,footY:target},across=sweep(world,raised,yaw,[dx,0,dz]);
   if(!across.hit)return {...goal,footY:target,stepped:true,blocked:null};
  }
 }
 if(!plain.hit)return {...goal,blocked:null};
 const safe=Math.max(0,plain.t-(travel>EPS?.0003/travel:0));
 return {...p,x:p.x+dx*safe,z:p.z+dz*safe,blocked:plain.hit};
}
export function resolveWalk(world,state,{dx=0,dz=0,yaw=state.bodyYaw??0,seconds=.016}={}){
 if(![state.x,state.z,state.footY,dx,dz,yaw,seconds].every(Number.isFinite)||seconds<0||Math.hypot(dx,dz)>20)throw Error('INVALID_WALK_STATE');
 const b=RAT_WALK_BODY,limit=v=>Math.max(-world.extent,Math.min(world.extent,v));
 const endX=limit(state.x+dx),endZ=limit(state.z+dz),n=Math.max(1,Math.ceil(Math.hypot(endX-state.x,endZ-state.z)/.035));
 if(n>LIMIT)throw Error('WALK_SWEEP_BUDGET');
 let p={x:state.x,z:state.z,footY:state.footY,bodyYaw:state.bodyYaw??yaw,fallVelocity:state.fallVelocity??0,grounded:state.grounded??true,blocked:null};
 if(bodyOverlaps(world,p,p.bodyYaw))return {...p,blocked:'BODY_INSIDE_CONSTRUCT',grounded:false,fallVelocity:0};
 if(Math.abs(dx)+Math.abs(dz)>EPS)p.bodyYaw=legalTurn(world,p,yaw);
 const sx=(endX-state.x)/n,sz=(endZ-state.z)/n,dt=Math.min(.1,seconds)/n;
 for(let i=0;i<n;i++){
  const before=p;
  if(Math.hypot(sx,sz)>EPS){
   const a=tryMove(world,p,sx,sz);
   if(a.blocked&&Math.abs(sx)>EPS&&Math.abs(sz)>EPS){
    const x=tryMove(world,p,sx,0),xz=tryMove(world,x,0,sz),z=tryMove(world,p,0,sz),zx=tryMove(world,z,sx,0);
    const progress=q=>(q.x-p.x)*sx+(q.z-p.z)*sz;
    p=[a,xz,zx].sort((u,v)=>progress(v)-progress(u))[0];
    p.blocked=p.blocked??a.blocked;
   }else p=a;
  }
  const nextSupport=supportHeight(world,p,p.bodyYaw,p.footY+.003);
  if(p.stepped){p.grounded=true;p.fallVelocity=0;delete p.stepped;continue;}
  if(Number.isFinite(nextSupport)&&nextSupport>=p.footY-b.maxSnapDownM){
   const dy=nextSupport-p.footY;
   if(!sweep(world,p,p.bodyYaw,[0,dy,0]).hit){p.footY=nextSupport;p.grounded=true;p.fallVelocity=0;continue;}
  }
  if(!Number.isFinite(nextSupport)){p.x=before.x;p.z=before.z;p.blocked='NO_WALKABLE_SUPPORT';continue;}
  // A taller drop never teleports downward. Gravity continues even after the
  // player releases the movement key. The actual swept collision limits fall.
  p.fallVelocity=Math.max(-6,Math.min(0,p.fallVelocity-9.8*dt));
  const dy=Math.max(nextSupport-p.footY,p.fallVelocity*dt);
  const down=sweep(world,p,p.bodyYaw,[0,dy,0]);
  p.footY+=dy*down.t;
  p.grounded=p.footY<=nextSupport+.002||!!down.hit;
  if(p.grounded)p.fallVelocity=0;
 }
 p.x=limit(p.x);p.z=limit(p.z);return p;
}

// Only at an explicit snapshot replacement: the scene may restore a low,
// fully supporting floor underneath a stationary player who just stood on
// bare ground. This is NOT used for normal movement or editing, never changes
// horizontal position/yaw, and cannot exceed the existing step-up limit.
export function reconcileSnapshotWalk(world,state,{yaw=state.bodyYaw??0}={}){
 const ordinary=resolveWalk(world,state,{yaw,seconds:0});
 if(ordinary.blocked!=='BODY_INSIDE_CONSTRUCT')return {ok:true,corrected:false,state:ordinary};
 const reject=()=>({ok:false,corrected:false,state:ordinary,reason:'SNAPSHOT_PLAYER_BLOCKED'});
 if(![state.x,state.z,state.footY,yaw].every(Number.isFinite)||Math.abs(state.x)>world.extent||Math.abs(state.z)>world.extent)return reject();
 const p={...state,bodyYaw:state.bodyYaw??yaw},b=RAT_WALK_BODY,n=boxFor(p,p.bodyYaw),groups=new Map();
 for(const solid of world.query(p.x-.45,p.z-.45,p.x+.45,p.z+.45)){
  if(!solid.restoreFloorSource||solid.nonWalk)continue;
  if(!groups.has(solid.restoreFloorSource))groups.set(solid.restoreFloorSource,[]);
  groups.get(solid.restoreFloorSource).push(solid);
 }
 const upper=p.footY+b.maxStepUpM,axes=basis(p.bodyYaw);
 for(const solids of groups.values()){
  const ids=new Set(solids.map(s=>s.id));
  // Initial body MUST overlap the real candidate floor, not merely a nearby
  // floor. Any unrelated solid in the vertical correction corridor vetoes it.
  if(!walkBoxAgainstWorld(world,n,id=>!ids.has(id)))continue;
  const floorOnly={...world,query:(...q)=>world.query(...q).filter(s=>ids.has(s.id))};
  const support=supportHeight(floorOnly,p,p.bodyYaw,upper);
  if(!Number.isFinite(support)||support<=p.footY+.001||support>upper+EPS)continue;
  // Normal supportHeight already requires one nine-position genuine tread
  // patch. At restore only, also require a stable central cross on that
  // same source. Tail/nose overhang may extend past the floor just as it
  // can during an ordinary grounded step; lateral/central ledge, tiny
  // slab and isolated ray cannot recover. All body/corridor guards remain.
  const probes=[[0,0],[-.1,0],[.1,0],[0,-.1],[0,.1]];
  if(probes.some(([u,v])=>{const x=p.x+axes[0][0]*u+axes[2][0]*v,z=p.z+axes[0][2]*u+axes[2][2]*v;
      const h=topAt(world,solids,x,z,upper);return !Number.isFinite(h)||h<=p.footY+.001||Math.abs(h-support)>.04;}))continue;
  const dy=support-p.footY,corridor={center:[n.center[0],n.center[1]+dy/2,n.center[2]],half:[n.half[0],n.half[1]+dy/2,n.half[2]],axes:n.axes};
  if(walkBoxAgainstWorld(world,corridor,id=>ids.has(id)))continue;
  const raised={...p,footY:support,fallVelocity:0,grounded:true,blocked:null};
  if(bodyOverlaps(world,raised,raised.bodyYaw))continue;
  const verified=resolveWalk(world,raised,{yaw,seconds:0});
  if(verified.blocked||!verified.grounded||verified.x!==p.x||verified.z!==p.z||verified.footY<=p.footY||verified.footY>upper+EPS)continue;
  return {ok:true,corrected:true,state:verified};
 }
 return reject();
}
