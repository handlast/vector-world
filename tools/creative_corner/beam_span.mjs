// Guided placement only: two authenticated real horizontal supports. This
// does not change the ordinary editable beam constructor or imply structural
// engineering/load safety. All geometry is derived from the existing bake.
import {Mesh,MeshBasicMaterial,Raycaster,Vector3,DoubleSide} from 'three';
import {testBoardSurfaceSupport,intersectConvexPolygons2D,polygonArea2D} from './connection_advisor.mjs';
import {manualTiltFrame} from './manual_tilt.mjs';
import {compileWalkWorld} from './walk_collision.mjs';
import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,MAX_BOARD_CHILDREN} from './creative_material_consumer.mjs';
const EPS=2e-5,LEVEL=3e-6,BEARING=.09,MIN_COVER=.70,EXTENT=5.00001;
const finite2=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
const sub=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const norm=v=>{const d=Math.hypot(...v);return d>1e-9?v.map(a=>a/d):null;};
const bounds=points=>({lo:[0,1,2].map(i=>Math.min(...points.map(p=>p[i]))),hi:[0,1,2].map(i=>Math.max(...points.map(p=>p[i])))});
const cache=new WeakMap();
function walk(baked){let w=cache.get(baked);if(!w){w=compileWalkWorld(baked);cache.set(baked,w);}return w;}
function rect(center,u,v,hx,hz){return [[-hx,-hz],[hx,-hz],[hx,hz],[-hx,hz]].map(([a,b])=>[center[0]+u[0]*a+v[0]*b,center[1]+u[1]*a+v[1]*b]);}
function orientedTriangle(t){const p=t.v.map(v=>[v[0],v[2]]),cross=(p[1][0]-p[0][0])*(p[2][1]-p[0][1])-(p[1][1]-p[0][1])*(p[2][0]-p[0][0]);return cross>=0?p:[p[0],p[2],p[1]];}
export function readBeamSupport(board,baked,host,pointXZ,expectedRevision){
 if(!host||host.kind!=='member'||!finite2(pointXZ)||!Number.isFinite(host.topY))throw Error('BEAM_SUPPORT_REQUIRED');
 if(board.revision!==expectedRevision||!board.has(host.id))throw Error('BEAM_STALE_HOST');
 const record=board.get(host.id);
 if(record.version!==host.version||record.generation!==host.generation)throw Error('BEAM_STALE_HOST');
 const part=record.part;
 // Narrow, exact upright rectangular opaque host. Openings, round/curved,
 // independent material children, nonconvex roofs and slopes explicitly wait.
 if(host.childId!==part.id||part.role==='glass'||part.meta?.roof||part.meta?.openings?.length||
    ![undefined,'solid'].includes(part.meta?.construction))throw Error('BEAM_HOST_UNSUPPORTED');
 const f=manualTiltFrame(part);
 if(Math.abs(f.angleRad)>1e-8)throw Error('BEAM_HOST_TILT_WAIT');
 const tested=testBoardSurfaceSupport(board,{hostId:host.id,expectedVersion:host.version,expectedGeneration:host.generation,expectedRevision,pointXZ,y:host.topY});
 if(!tested.hit)throw Error('BEAM_'+tested.reason);
 const solid=walk(baked).solids.find(s=>s.id===host.childId);
 if(!solid||!solid.convex)throw Error('BEAM_REAL_GEOMETRY_REQUIRED');
 // Do not accept a canonical enclosing rectangle as actual proof: raycast the
 // true opaque geometry and confirm exact child and coplanar upward triangle.
 const mesh=new Mesh(baked.geometry,new MeshBasicMaterial({side:DoubleSide}));mesh.updateMatrixWorld(true);
 let hit;try{hit=new Raycaster(new Vector3(pointXZ[0],host.topY+.004,pointXZ[1]),new Vector3(0,-1,0),0,.008).intersectObject(mesh)[0];}
 finally{mesh.material.dispose();}
 if(!hit||baked.childAt(hit)?.childId!==host.childId||hit.face.normal.y<1-1e-6||Math.abs(hit.point.y-host.topY)>EPS)throw Error('BEAM_REAL_TOP_REQUIRED');
 const faces=solid.triangles.filter(t=>t.n[1]>.999999&&t.v.every(v=>Math.abs(v[1]-host.topY)<=EPS));
 if(!faces.length)throw Error('BEAM_REAL_TOP_REQUIRED');
 return {record,solid,faces,pointXZ:[...pointXZ],topY:host.topY};
}
function makeSpec(a,b,settings){
 if(!finite2(a)||!finite2(b))throw Error('BEAM_TWO_POINTS');
 const dx=b[0]-a[0],dz=b[1]-a[1],L=Math.hypot(dx,dz);
 if(!(L>=.40&&L<=9.7))throw Error('BEAM_SPAN_LENGTH');
 const {height,depthM,baseY,role,construction,idPrefix,color,surfaceFinish,grainAxis}=settings;
 if(![height,depthM,baseY].every(Number.isFinite)||height<.05||height>.70||depthM<.06||depthM>.60||
    !['wood','concrete','tile','metal'].includes(role)||construction!=='solid')throw Error('BEAM_SECTION_INVALID');
 const u=[dx/L,dz/L],v=[-dz/L,dx/L],origin=[(a[0]+b[0])/2,(a[1]+b[1])/2],widthM=L+BEARING*2;
 const footprint=rect(origin,u,v,widthM/2,depthM/2);
 if(footprint.some(p=>Math.max(...p.map(Math.abs))>EXTENT))throw Error('BEAM_OUTSIDE_PLATFORM');
 const spec={id:idPrefix+'/1',role,construction,widthM,height,depthM,baseY,origin,yawRad:Math.atan2(-dz,dx)};
 if(color!==undefined)spec.color=color;if(surfaceFinish!==undefined)spec.surfaceFinish=surfaceFinish;if(grainAxis!==undefined)spec.grainAxis=grainAxis;
 return {spec,footprint,u,v};
}
function supportPad(support,u,v,depth){
 const pad=rect(support.pointXZ,u,v,BEARING,depth/2),area=2*BEARING*depth;
 // Actual horizontal top triangles partition the host's true surface without
 // overlapping interiors; sum their clipped pad areas, not an AABB area.
 const covered=support.faces.reduce((n,t)=>n+polygonArea2D(intersectConvexPolygons2D(pad,orientedTriangle(t))),0);
 if(covered<area*MIN_COVER-EPS)throw Error('BEAM_EDGE_BEARING');
 return covered;
}
function overlapSolid(box,solid,axes){
 const other=solid.box;
 if([0,1,2].some(i=>Math.min(box.hi[i],other.hi[i])-Math.max(box.lo[i],other.lo[i])<=EPS))return false;
 if(!solid.convex)throw Error('BEAM_COMPLEX_CLEARANCE_WAIT');
 const candidates=[...axes,...solid.faces];
 for(const a of axes)for(const b of solid.edges){const n=norm(cross(a,b));if(n)candidates.push(n);}
 for(const axis of candidates){
  const a=box.vertices.map(p=>dot(p,axis)),b=solid.vertices.map(p=>dot(p,axis));
  if(Math.min(Math.max(...a),Math.max(...b))-Math.max(Math.min(...a),Math.min(...b))<=EPS)return false;
 }
 return true;
}
export function previewFreeBeam(a,b,settings,baked){
 const {spec}=makeSpec(a,b,settings),part=buildManualPartFromSpec(spec);
 if(baked.totalChildren+1>MAX_BOARD_CHILDREN)throw Error('BEAM_BOARD_BUDGET');
 return {points:[a,b],specs:[spec],newParts:[part],segmentCount:1,newChildren:1,totalChildren:baked.totalChildren+1,triangles:12};
}
export function planBeamSpan(board,baked,first,second,settings,expectedRevision){
 if(!first?.host||!second?.host)throw Error('BEAM_SECOND_SUPPORT_REQUIRED');
 if(board.revision!==expectedRevision||board.list().some(r=>!baked.counts.has(r.id))||baked.counts.size!==board.list().length)throw Error('BEAM_STALE_BAKE');
 for(const r of board.list()){const c=baked.children.find(c=>c.childId===r.id&&c.sourceId===r.id);if(c&&[undefined,'solid'].includes(r.part.meta?.construction)&&!r.part.meta?.openings?.length&&!r.part.meta?.roof&&JSON.stringify(c.part)!==JSON.stringify(r.part))throw Error('BEAM_STALE_BAKE');}
 if(first.host.id===second.host.id)throw Error('BEAM_DISTINCT_SUPPORTS');
 const a=readBeamSupport(board,baked,first.host,first.pointXZ,expectedRevision),b=readBeamSupport(board,baked,second.host,second.pointXZ,expectedRevision);
 if(Math.abs(a.topY-b.topY)>LEVEL)throw Error('BEAM_LEVEL_MISMATCH');
 const {spec,footprint,u,v}=makeSpec(a.pointXZ,b.pointXZ,{...settings,baseY:a.topY});
 if(board.has(spec.id))throw Error('BEAM_DUPLICATE_ID');
 const coverage=[supportPad(a,u,v,spec.depthM),supportPad(b,u,v,spec.depthM)];
 const vertices=[spec.baseY,spec.baseY+spec.height].flatMap(y=>footprint.map(([x,z])=>[x,y,z]));
 const box={...bounds(vertices),vertices};
 const axes=[[u[0],0,u[1]],[0,1,0],[v[0],0,v[1]]];
 for(const solid of walk(baked).query(box.lo[0],box.lo[2],box.hi[0],box.hi[2]))if(overlapSolid(box,solid,axes))throw Error('BEAM_SPAN_INTERSECTION');
 const part=buildManualPartFromSpec(spec),newChildren=deriveCreativeParts(part).length;
 if(newChildren!==1||baked.totalChildren+newChildren>MAX_BOARD_CHILDREN)throw Error('BEAM_BOARD_BUDGET');
 return {points:[a.pointXZ,b.pointXZ],specs:[spec],newParts:[part],segmentCount:1,newChildren,totalChildren:baked.totalChildren+newChildren,triangles:12,coverage,
  supports:[first.host,second.host].map(h=>({id:h.id,childId:h.childId,version:h.version,generation:h.generation,topY:h.topY}))};
}
// Exact indexed triangle-stream comparison against the actual final consumer.
// Indices in the full board may be offset, so compare values, not offsets.
// This guards nonempty scene commits, not just empty-board buffer hashes.
export function assertBeamCommittedGeometry(ghost,baked,parentId){
 const actual=baked.geometry,keys=[...new Set([...Object.keys(ghost.attributes),...Object.keys(actual.attributes)])].sort();
 if(keys.some(k=>(!ghost.attributes[k]||!actual.attributes[k])&&k!=='aLogSurface'))throw Error('BEAM_GHOST_ATTRIBUTE_DRIFT');
 let n=0;
 for(let i=0;i<actual.index.count;i+=3){
  if(baked.childAt({faceIndex:i/3})?.sourceId!==parentId)continue;
  for(let k=0;k<3;k++){
   if(n>=ghost.index.count)throw Error('BEAM_GHOST_INDEX_DRIFT');
   const x=ghost.index.getX(n++),y=actual.index.getX(i+k);
   for(const key of keys){const a=ghost.attributes[key],b=actual.attributes[key],size=a?.itemSize??b?.itemSize;
    if(a&&b&&a.itemSize!==b.itemSize)throw Error('BEAM_GHOST_ATTRIBUTE_DRIFT');
    for(let q=0;q<size;q++)if(!Object.is(a?a.array[x*size+q]:0,b?b.array[y*size+q]:0))throw Error('BEAM_GHOST_BUFFER_DRIFT');
   }
  }
 }
 if(n!==ghost.index.count||n<3)throw Error('BEAM_GHOST_INDEX_DRIFT');
 return {same:true,triangles:n/3};
}
// Verify the actual displayed bottom triangles against the actual host top
// triangles before committing. This includes any existing real bevel mode;
// nominal dimensions alone cannot certify the final visible contact.
export function verifyBeamBearingAgainstGhost(plan,baked,ghost){
 const spec=plan.specs[0],u=[Math.cos(spec.yawRad),-Math.sin(spec.yawRad)],v=[-u[1],u[0]];
 const pos=ghost.attributes.position,normal=ghost.attributes.normal,lower=[];
 for(let i=0;i<ghost.index.count;i+=3){
  const ids=[0,1,2].map(k=>ghost.index.getX(i+k));
  if(ids.every(j=>normal.getY(j)<-.999999&&Math.abs(pos.getY(j)-spec.baseY)<=EPS)){
   lower.push(orientedTriangle({v:ids.map(j=>[pos.getX(j),pos.getY(j),pos.getZ(j)])}));
  }
 }
 if(!lower.length)throw Error('BEAM_GHOST_BEARING_MISSING');
 const result=[];
 for(let i=0;i<2;i++){
  const support=plan.supports[i],solid=walk(baked).solids.find(q=>q.id===support.childId);
  if(!solid)throw Error('BEAM_REAL_GEOMETRY_REQUIRED');
  const tops=solid.triangles.filter(t=>t.n[1]>.999999&&t.v.every(q=>Math.abs(q[1]-spec.baseY)<=EPS)).map(orientedTriangle);
  const pad=rect(plan.points[i],u,v,BEARING,spec.depthM/2);
  let padArea=0,contact=0;
  for(const face of lower){
   const piece=intersectConvexPolygons2D(pad,face);
   if(piece.length<3)continue;
   padArea+=polygonArea2D(piece);
   for(const t of tops)contact+=polygonArea2D(intersectConvexPolygons2D(piece,t));
  }
  if(padArea<.004||contact<padArea*MIN_COVER-EPS||contact<.004)throw Error('BEAM_EDGE_BEARING');
  result.push({contactM2:contact,actualPadM2:padArea,ratio:contact/padArea});
 }
 return result;
}
