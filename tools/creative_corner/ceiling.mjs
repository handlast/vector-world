// A separate true suspended interior ceiling. A horizontal sheet is fixed below
// four concealed real ledgers, each connected through two shoes fitted to the actual
// inward-facing wall triangles. Not a floor, not a roof, not structural rating.
import {detectClosedWallLoops} from './roof_generator.mjs';
import {extractPartFootprint,yawAxesXZ,intersectConvexPolygons2D,polygonArea2D} from './connection_advisor.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {compileWalkWorld} from './walk_collision.mjs';
import {defaultSurfaceFinish,stableSubpartSeed} from '../../web/tw-buildings/city/material_local.mjs';
const EPS=2e-5,THICK=.06,DROP=.20,RAIL_H=.05,RAIL_W=.08,INSET=.035,CORNER=.12;
const finite=Number.isFinite,close=(a,b)=>Math.abs(a-b)<2e-6,dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),sub=(a,b)=>a.map((v,i)=>v-b[i]),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],norm=v=>{const l=Math.hypot(...v);return l>1e-10?v.map(x=>x/l):null};
const point=(p,n)=>Array.isArray(p)&&p.length===n&&p.every(v=>finite(v)&&Math.abs(v)<100);
const signed=p=>p.reduce((a,q,i)=>a+q[0]*p[(i+1)%p.length][1]-q[1]*p[(i+1)%p.length][0],0)/2;
const rect=(a,b,c,d)=>[[a,c],[b,c],[b,d],[a,d]];
const tint=(c,k)=>[16,8,0].reduce((n,s)=>n|(Math.max(0,Math.min(255,Math.round(((c>>s)&255)*k)))<<s),0);
function frame(center,yaw){const [u,v]=yawAxesXZ(yaw);return {local:p=>[dot([p[0]-center[0],p[2]-center[1]],u),p[1],dot([p[0]-center[0],p[2]-center[1]],v)],local2:p=>[dot(sub(p,center),u),dot(sub(p,center),v)],world:p=>[center[0]+u[0]*p[0]+v[0]*p[2],p[1],center[1]+u[1]*p[0]+v[1]*p[2]]};}
function worldBounds(v){return {lo:[0,1,2].map(i=>Math.min(...v.map(p=>p[i]))),hi:[0,1,2].map(i=>Math.max(...v.map(p=>p[i])))};}
function mkSolid(id,tri){const vertices=[...new Map(tri.flat().map(p=>[p.join(','),p])).values()],faces=[],edges=[];for(const t of tri){faces.push(norm(cross(sub(t[1],t[0]),sub(t[2],t[0]))));for(let i=0;i<3;i++){const e=norm(sub(t[(i+1)%3],t[i]));if(e)edges.push(e)}}return {id,vertices,faces:faces.filter(Boolean),edges,box:worldBounds(vertices),convex:true};}
function overlap(a,b){if([0,1,2].some(i=>Math.min(a.box.hi[i],b.box.hi[i])-Math.max(a.box.lo[i],b.box.lo[i])<=EPS))return false;
 if(!a.convex||!b.convex)throw Error('CEILING_COMPLEX_CLEARANCE_WAIT');
 const axes=[...a.faces,...b.faces];for(const u of a.edges)for(const v of b.edges){const n=norm(cross(u,v));if(n)axes.push(n);}
 for(const n of axes){const p=a.vertices.map(v=>dot(v,n)),q=b.vertices.map(v=>dot(v,n));if(Math.min(Math.max(...p),Math.max(...q))-Math.max(Math.min(...p),Math.min(...q))<=EPS)return false;}return true;
}
function convexFaces(a,b){const n=a.length,all=[...a,...b],center=[0,1,2].map(i=>all.reduce((s,p)=>s+p[i],0)/all.length),fs=[];
 const add=(x,y,z)=>{let t=[x,y,z];const normal=cross(sub(y,x),sub(z,x));if(Math.hypot(...normal)<1e-9)throw Error('CEILING_DEGENERATE_SHOE');if(dot(normal,sub(x,center))<0)t=[x,z,y];fs.push(t);};
 for(let i=1;i<n-1;i++){add(a[0],a[i],a[i+1]);add(b[0],b[i+1],b[i]);}
 for(let i=0;i<n;i++){let j=(i+1)%n;add(a[i],b[i],b[j]);add(a[i],b[j],a[j]);}return fs;
}
function cuboid(x0,x1,y0,y1,z0,z1){const r=rect(x0,x1,z0,z1);return convexFaces(r.map(([x,z])=>[x,y0,z]),r.map(([x,z])=>[x,y1,z]));}
function sidePlane(c,axis,sign){return sign*((axis===0?c.widthM:c.depthM)/2-INSET);}
function shoeFaces(c,pad){const plane=sidePlane(c,pad.axis,pad.sign);return convexFaces(pad.points,pad.points.map(q=>q.map((x,i)=>i===pad.axis?plane:x)));}
function wallLayout(records,loop){
 if(loop.footprintKind!=='rectangle'||loop.wallIds.length!==4)throw Error('CEILING_RECTANGLE_ONLY');
 const by=new Map(records.map(r=>[r.id,r]));if(by.size!==records.length)throw Error('CEILING_DUPLICATE_RECORD');
 const walls=loop.wallIds.map(id=>by.get(id));
 if(walls.some(r=>!r||!['solid','logWall','runningBond'].includes(r.part.meta?.construction??'solid')||r.part.role==='glass'))throw Error('CEILING_WALL_UNSUPPORTED');
 const f=frame(loop.center,loop.yaw),axes=yawAxesXZ(loop.yaw),fps=walls.map(extractPartFootprint);
 if(fps.some(q=>!q||Math.abs(q.tiltRad)>1e-7||!close(q.topY,loop.eaveY)||!close(q.baseY,.18)))throw Error('CEILING_WALL_LEVEL');
 if(loop.eaveY-DROP-.18<1.75)throw Error('CEILING_HEADROOM');
 // Actual oriented wall inner planes; no outer envelope/AABB centre support.
 const sides=fps.map((q,i)=>{const lo=f.local2(q.center),dir=q.axes[q.longAxisIdx],u=Math.abs(dot(dir,axes[0])),v=Math.abs(dot(dir,axes[1]));if(Math.min(u,v)>2e-6)throw Error('CEILING_NONORTHOGONAL');
  const axis=u>v?2:0,k=axis===0?0:1,sign=Math.sign(lo[k]),boundary=lo[k]-sign*q.half[q.shortAxisIdx];
  if(!sign||q.half[q.shortAxisIdx]<.04)throw Error('CEILING_THIN_HOST');
  const along=1-k,ends=q.endpoints.map(f.local2).map(p=>p[along]);return {id:q.id,axis,sign,boundary,center:lo[k],lo:Math.min(...ends),hi:Math.max(...ends),record:walls[i]};});
 if(new Set(sides.map(s=>s.axis+':'+s.sign)).size!==4)throw Error('CEILING_BAD_SIDES');
 const at=(a,s)=>sides.find(q=>q.axis===a&&q.sign===s);
 for(const s of sides){const other=s.axis===0?2:0;if(s.lo>at(other,-1).center+.003||s.hi<at(other,1).center-.003)throw Error('CEILING_OPEN_CORNER');}
 const x0=at(0,-1).boundary,x1=at(0,1).boundary,z0=at(2,-1).boundary,z1=at(2,1).boundary,widthM=x1-x0,depthM=z1-z0;
 if(widthM<.9||depthM<.9||widthM>9||depthM>9)throw Error('CEILING_INNER_DIMENSIONS');
 const localCenter=[(x0+x1)/2,(z0+z1)/2],wcenter=f.world([localCenter[0],0,localCenter[1]]),center=[wcenter[0],wcenter[2]],baseY=loop.eaveY-DROP;
 for(const r of walls)if((r.part.meta?.openings??[]).some(o=>r.part.meta.baseY+o.v1>baseY-.012))throw Error('CEILING_OPENING_CLEARANCE');
 return {walls,sides:sides.sort((a,b)=>a.axis-b.axis||a.sign-b.sign),center,yaw:loop.yaw,widthM,depthM,eaveY:loop.eaveY,baseY,f:frame(center,loop.yaw)};
}
function planShoes(layout,records){
 const {walls,sides,f,widthM,depthM,baseY}=layout;
 const b=bakeCreativeParts(walls.map(r=>r.part),{contextParts:records.map(r=>r.part),handcraftA:true});
 try{
 const w=compileWalkWorld(b),pads=[];
 for(const s of sides){const along=s.axis===0?2:0,half=(along===0?widthM:depthM)/2,plane=sidePlane(layout,s.axis,s.sign),solids=w.solids.filter(q=>q.id===s.id||q.id.startsWith(s.id+'/'));
  for(const t of [-.46,.46]){const target=t*half,candidates=[];
   for(const solid of solids)for(const tr of solid.triangles){const tri=tr.v.map(f.local),n=norm(cross(sub(tri[1],tri[0]),sub(tri[2],tri[0])));if(!n||n[s.axis]*s.sign>-.62)continue;
    let projected=tri.map(q=>[q[along],q[1]]);if(signed(projected)<0)projected.reverse();
    for(const offset of [0,-.055,.055,-.11,.11]){const a=target+offset;if(Math.abs(a)+.06>half-CORNER)continue;
     const clip=intersectConvexPolygons2D(projected,rect(a-.055,a+.055,baseY+THICK+.006,baseY+THICK+RAIL_H-.006));
     if(clip.length<3||clip.length>8||polygonArea2D(clip)<.0012)continue;
     const pts=clip.map(([u,y])=>{const v=[];v[along]=u;v[1]=y;v[s.axis]=tri[0][s.axis]-(n[along]*(u-tri[0][along])+n[1]*(y-tri[0][1]))/n[s.axis];return v.map(x=>Math.round(x*1e8)/1e8)});
     if(pts.some(q=>s.sign*(q[s.axis]-plane)<.008||s.sign*(q[s.axis]-plane)>.18))continue;
     const pad={wallId:s.id,axis:s.axis,sign:s.sign,points:pts};
     let solidPad;try{solidPad=mkSolid('shoe',shoeFaces(layout,pad).map(t=>t.map(f.world)));if(w.solids.some(q=>overlap(solidPad,q)))continue;}catch{continue;}
     candidates.push({pad,score:polygonArea2D(clip)-Math.abs(offset)*.02});
    }
   }
   candidates.sort((a,b)=>b.score-a.score||JSON.stringify(a.pad).localeCompare(JSON.stringify(b.pad)));
   if(!candidates.length)throw Error('CEILING_REAL_WALL_CONTACT_MISSING:'+s.id);
   pads.push(candidates[0].pad);
  }
 }
 return pads;
 }finally{b.geometry.dispose();}
}
function legalLayouts(records){return detectClosedWallLoops(records.filter(r=>!r.part?.meta?.ceiling)).filter(l=>l.footprintKind==='rectangle').flatMap(l=>{try{return [wallLayout(records,l)];}catch{return [];}});}
export function ceilingSpecAt(records,p,{id,role='wood',color=0xb98953}={}){
 if(!point(p,2)||!['wood','concrete'].includes(role)||!Number.isInteger(color)||color<0||color>0xffffff)throw Error('CEILING_OPTIONS');
 const hits=legalLayouts(records).filter(l=>{const [x,z]=l.f.local2(p);return Math.abs(x)<l.widthM/2-EPS&&Math.abs(z)<l.depthM/2-EPS;});
 if(hits.length!==1)throw Error('CEILING_NEEDS_ONE_LIVE_INTERIOR');
 const l=hits[0],pads=planShoes(l,records);
 return {id,role,color,origin:l.center,widthM:l.widthM,depthM:l.depthM,height:THICK,baseY:l.baseY,yawRad:l.yaw,construction:'ceiling',grainAxis:'x',uvAnchorMode:'local',ceiling:{wallIds:l.walls.map(r=>r.id).sort(),eaveY:l.eaveY,pads}};
}
export function validateCeilingPart(part){
 const m=part.meta??{},c=m.ceiling;if(m.construction!=='ceiling'&&!c)return part;
 if(m.construction!=='ceiling'||!c||Object.keys(c).some(k=>!['wallIds','eaveY','pads'].includes(k))||m.roof||m.roundFloor||m.stair||m.openings?.length||m.connections?.length||!['wood','concrete'].includes(part.role)||!close(m.height,THICK)||!close(m.baseY,c.eaveY-DROP)||!close(part.poly[0][1],part.poly[1][1])||m.widthM<.9||m.depthM<.9||m.widthM>9||m.depthM>9)throw Error('CEILING_INVALID_PARENT');
 const ids=c.wallIds;if(!Array.isArray(ids)||ids.length!==4||new Set(ids).size!==4||ids.some((id,i)=>typeof id!=='string'||id===part.id||!id.startsWith(part.id.split('/')[0]+'/')||(i&&ids[i-1]>=id)))throw Error('CEILING_BAD_HOST_IDS');
 if(!Array.isArray(c.pads)||c.pads.length!==8||c.pads.some(p=>!p||Object.keys(p).some(k=>!['wallId','axis','sign','points'].includes(k))||!ids.includes(p.wallId)||![0,2].includes(p.axis)||![-1,1].includes(p.sign)||!Array.isArray(p.points)||p.points.length<3||p.points.length>8||!p.points.every(q=>point(q,3)&&q[1]>=m.baseY+THICK-EPS&&q[1]<=m.baseY+THICK+RAIL_H+EPS&&Math.abs(q[0])<=m.widthM/2+.20&&Math.abs(q[2])<=m.depthM/2+.20)))throw Error('CEILING_BAD_CONTACTS');
 if(ids.some(id=>c.pads.filter(p=>p.wallId===id).length!==2))throw Error('CEILING_CONTACT_COUNT');
 return part;
}
export function validateCeilingGroups(records){
 const floors=records.filter(r=>r.part?.meta?.ceiling);if(!floors.length)return;
 const layouts=legalLayouts(records),seen=new Set();
 for(const {part} of floors){validateCeilingPart(part);const c=part.meta.ceiling,key=c.wallIds.join('|');if(seen.has(key))throw Error('CEILING_DUPLICATE_ROOM');seen.add(key);
  const l=layouts.find(l=>l.walls.map(r=>r.id).sort().join('|')===key);
  if(!l||!close(l.center[0],part.origin[0])||!close(l.center[1],part.origin[1])||!close(l.yaw,part.yaw)||!close(l.widthM,part.meta.widthM)||!close(l.depthM,part.meta.depthM)||!close(l.eaveY,c.eaveY))throw Error('CEILING_STALE_HOST');
  if(JSON.stringify(planShoes(l,records))!==JSON.stringify(c.pads))throw Error('CEILING_STALE_CONTACT');
 }
}
export function deriveCeiling(part){
 validateCeilingPart(part);const m=part.meta,c=m.ceiling,hx=m.widthM/2,hz=m.depthM/2,y=m.baseY,out=[];
 const build=(name,faces,role,color)=>{ const id=part.id+'/derived/ceiling/'+name,v=faces.flat(),bb=worldBounds(v),[x0,y0,z0]=bb.lo,[x1,y1,z1]=bb.hi,poly=[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],z=[z0,z1];
  return {sourceId:part.id,childId:id,ceilingPart:name,part:{...part,id,role,color,poly,z,ceilingFaces:faces,seedVal:stableSubpartSeed(part.id,id,'ceiling'),meta:{...part.meta,construction:'ceiling',widthM:x1-x0,height:y1-y0,depthM:z1-z0,baseY:y0,grainAxis:'x',surfaceFinish:role===part.role?(m.surfaceFinish??defaultSurfaceFinish(role)):defaultSurfaceFinish(role),sourceId:part.id,materialChildId:id,isSubpart:true,uvFrameSource:{poly,z,origin:part.origin,yaw:part.yaw,meta:{widthM:x1-x0}}}}};};
 out.push(build('panel',cuboid(-hx,hx,y,y+THICK,-hz,hz),part.role,part.color));
 for(const axis of [0,2])for(const sign of [-1,1]){const p=sidePlane(m,axis,sign),q=p-sign*RAIL_W,lo=Math.min(p,q),hi=Math.max(p,q);out.push(build('rail'+axis+'_'+sign,axis===0?cuboid(lo,hi,y+THICK,y+THICK+RAIL_H,-hz+CORNER,hz-CORNER):cuboid(-hx+CORNER,hx-CORNER,y+THICK,y+THICK+RAIL_H,lo,hi),'wood',tint(part.color,.75)));}
 for(let i=0;i<c.pads.length;i++)out.push(build('shoe'+i,shoeFaces(m,c.pads[i]),'wood',tint(part.color,.72)));
 return out;
}
function onTriangle(p,t){
 const [a,b,c]=t.v,u=sub(b,a),v=sub(c,a),q=sub(p,a),n=norm(cross(u,v));if(!n||Math.abs(dot(q,n))>EPS)return false;
 const uu=dot(u,u),uv=dot(u,v),vv=dot(v,v),uq=dot(u,q),vq=dot(v,q),d=uu*vv-uv*uv;
 if(d<=1e-12)return false;const x=(vv*uq-uv*vq)/d,y=(uu*vq-uv*uq)/d;return x>=-1e-4&&y>=-1e-4&&x+y<=1.0001;
}
function triangleXZ(t){let p=t.v.map(v=>[v[0],v[2]]);if(signed(p)<0)p.reverse();return p;}
export function ceilingContactProof(part,world){
 const m=part.meta,c=m.ceiling,f=frame(part.origin,part.yaw),prefix=part.id+'/derived/ceiling/',panel=world.solids.find(s=>s.id===prefix+'panel');
 if(!panel)throw Error('CEILING_PANEL_MISSING');
 const rails=[],shoes=[],panelTop=panel.triangles.filter(t=>t.n[1]>.999999&&t.v.every(v=>Math.abs(v[1]-m.baseY-THICK)<=EPS));
 for(const axis of [0,2])for(const sign of [-1,1]){const rail=world.solids.find(s=>s.id===prefix+'rail'+axis+'_'+sign);if(!rail)throw Error('CEILING_RAIL_MISSING');
  const lower=rail.triangles.filter(t=>t.n[1]<-.999999&&t.v.every(v=>Math.abs(v[1]-m.baseY-THICK)<=EPS));
  const area=lower.reduce((n,t)=>n+polygonArea2D(triangleXZ(t)),0),contact=lower.reduce((n,t)=>n+panelTop.reduce((q,b)=>q+polygonArea2D(intersectConvexPolygons2D(triangleXZ(t),triangleXZ(b))),0),0);
  if(area<.03||contact<area*.98-EPS)throw Error('CEILING_PANEL_MOUNT_MISSING');rails.push({axis,sign,area,contact});}
 for(let i=0;i<c.pads.length;i++){const p=c.pads[i],shoe=world.solids.find(s=>s.id===prefix+'shoe'+i),rail=world.solids.find(s=>s.id===prefix+'rail'+p.axis+'_'+p.sign);
  const wall=world.solids.filter(s=>s.id===p.wallId||s.id.startsWith(p.wallId+'/')),out=p.points.map(f.world),inside=p.points.map(q=>f.world(q.map((x,j)=>j===p.axis?sidePlane(m,p.axis,p.sign):x)));
  if(!shoe||!wall.length||!rail||!out.every(v=>shoe.vertices.some(q=>Math.hypot(...sub(v,q))<=EPS))||!inside.every(v=>shoe.vertices.some(q=>Math.hypot(...sub(v,q))<=EPS)))throw Error('CEILING_SHOE_GEOMETRY_DRIFT');
  if(!out.every(v=>wall.some(s=>s.triangles.some(t=>onTriangle(v,t))))||!inside.every(v=>rail.triangles.some(t=>onTriangle(v,t))))throw Error('CEILING_REAL_SHOE_CONTACT_MISSING');
  let area=0;for(let j=1;j<out.length-1;j++)area+=Math.hypot(...cross(sub(out[j],out[0]),sub(out[j+1],out[0])))*.5;
  if(area<.0012-EPS)throw Error('CEILING_SHOE_CONTACT_AREA');shoes.push({wall:p.wallId,area});
 }
 return {rails,shoes};
}
export function validateCeilingClearance(records,baked){
 const ids=records.filter(r=>r.part?.meta?.ceiling).map(r=>r.id);if(!ids.length)return;
 const w=compileWalkWorld(baked);
 for(const id of ids){const part=records.find(r=>r.id===id).part;ceilingContactProof(part,w);const parts=w.solids.filter(s=>s.id.startsWith(id+'/derived/ceiling/'));if(parts.length!==13||parts.some(s=>!s.convex))throw Error('CEILING_REAL_GEOMETRY_MISSING');
  for(const a of parts)for(const b of w.query(a.box.lo[0],a.box.lo[2],a.box.hi[0],a.box.hi[2]))if(a.id!==b.id&&overlap(a,b))throw Error('CEILING_REAL_INTERSECTION:'+b.id);
 }
}
export function previewCeiling(board,p,options,opts){
 if(opts.expectedRevision!==board.revision||opts.expectedHead!==board.historyHead)throw Error('CEILING_STALE_PREVIEW');
 return board.previewCreateBatch([ceilingSpecAt(board.list(),p,options)],opts);
}

export function ceilingContainsPoint(part,p){
 if(!part?.meta?.ceiling||!point(p,2))return false;
 const [x,z]=frame(part.origin,part.yaw).local2(p);
 return Math.abs(x)<part.meta.widthM/2-EPS&&Math.abs(z)<part.meta.depthM/2-EPS;
}
