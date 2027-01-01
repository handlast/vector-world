// Contextual suggestions only. They never mutate a board, original spec, or host.
// Source rectangles use the same local x/z extrusion and yaw as bakeSector.
const EPS=1e-7, HALF_PI=Math.PI/2, MAX_ANGLE=Math.PI/12;
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const equal=(x,y)=>finite(x)&&finite(y)&&Math.abs(x-y)<=EPS;
const vec=p=>Array.isArray(p)&&p.length===2&&p.every(finite);
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1];
const local=(point,origin,axes)=>axes.map(axis=>dot([point[0]-origin[0],point[1]-origin[1]],axis));
const world=(p,origin,a)=>[origin[0]+a[0][0]*p[0]+a[1][0]*p[1],origin[1]+a[0][1]*p[0]+a[1][1]*p[1]];
const axes=yaw=>[[Math.cos(yaw),-Math.sin(yaw)],[Math.sin(yaw),Math.cos(yaw)]];
const dims=x=>[x.widthM,x.depthM,x.height].every(v=>finite(v)&&v>0&&v<=500);
const nearY=(a,b)=>Math.abs(a-b)<=Math.max(2e-6,Math.abs(b)*2**-22);
const within=(p,origin,half,a)=>local(p,origin,a).every((v,i)=>Math.abs(v)<=half[i]+EPS);
function sourceRect(rec){
  const p=rec?.part,m=p?.meta;
  if(!p||typeof rec.id!=='string'||rec.id!==p.id||!Number.isInteger(rec.version)||!Number.isInteger(rec.generation)||!m||!dims(m)||!finite(m.baseY)||!vec(m.origin)||!vec(p.origin)||!equal(m.origin[0],p.origin[0])||!equal(m.origin[1],p.origin[1])||!equal(m.yawRad,p.yaw))return null;
  if(!Array.isArray(p.poly)||p.poly.length!==4||!p.poly.every(vec)||!vec(p.z))return null;
  const [x,b]=p.poly[0],w=p.poly[1][0]-x,t=p.poly[2][1],d=p.z[1]-p.z[0];
  const want=[[x,b],[x+w,b],[x+w,t],[x,t]];
  if(!equal(w,m.widthM)||!equal(d,m.depthM)||!equal(b,m.baseY)||!equal(t-b,m.height)||!p.poly.every((v,i)=>v.every((n,k)=>equal(n,want[i][k]))))return null;
  const a=axes(p.yaw),origin=world([x+w/2,p.z[0]+d/2],p.origin,a);
  return {id:rec.id,version:rec.version,generation:rec.generation,origin,half:[w/2,d/2],baseY:b,topY:t,yaw:p.yaw,axes:a};
}
function snapYaw(yaw,ref){
  const delta=ref+Math.round((yaw-ref)/HALF_PI)*HALF_PI-yaw;
  return Math.abs(delta)<=MAX_ANGLE+EPS?yaw+delta:null;
}
/**
 * records: current board.list(); revision and expectedRevision must match.
 * spec: current legal raw placement spec. support: current real ray-derived host.
 * isAnchorLegal(nextSpec, support): caller revalidates the offered anchor through
 * the real current host/ray path. Mandatory, must return true; no synthetic host.
 * Returns at most one optional candidate, or null. Lower score = smaller edit.
 * Does not imply collision checks, support coverage, structural validity or a
 * global aesthetic grammar. Caller retains raw placement until explicit opt-in.
 */
export function suggestPlacement({records,revision,expectedRevision,spec,support,isAnchorLegal}={}){
  if(!Number.isInteger(revision)||revision<0||revision!==expectedRevision||!Array.isArray(records)||!spec||!dims(spec)||!vec(spec.origin)||!finite(spec.baseY)||!finite(spec.yawRad)||!support||typeof isAnchorLegal!=='function'||!finite(support.topY)||!nearY(spec.baseY,support.topY))return null;
  if(!['platform','member'].includes(support.kind)||typeof support.id!=='string'||(support.kind==='platform'&&support.id!=='platform'))return null;
  const rects=records.map(sourceRect).filter(Boolean),seen=new Set();
  for(const r of rects){if(seen.has(r.id))return null;seen.add(r.id);}
  const host=support.kind==='member'?rects.find(r=>r.id===support.id):null;
  if(support.kind==='member'&&(!host||host.version!==support.version||host.generation!==support.generation||!nearY(host.topY,support.topY)||!within(spec.origin,host.origin,host.half,host.axes)))return null;
  // A world-metre proximity limit rather than grid spacing; larger parts remain
  // editable but cannot attract a pointer from the other side of the platform.
  const radius=Math.min(.42,Math.max(.14,Math.min(spec.widthM,spec.depthM)*.18));
  const out=[];
  function push(r,q,yaw,reason,rank){
    const origin=world(q,r.origin,r.axes),distance=Math.hypot(origin[0]-spec.origin[0],origin[1]-spec.origin[1]);
    const turn=Math.abs(yaw-spec.yawRad);
    if(!finite(distance)||distance>radius+EPS||(distance<EPS&&turn<EPS))return;
    if(host&&!within(origin,host.origin,host.half,host.axes))return;
    const score=distance/radius+.25*turn/MAX_ANGLE+rank;
    out.push({spec:{...spec,origin,yawRad:yaw},reason,score,sourceId:r.id,sourceVersion:r.version,sourceGeneration:r.generation,revision,distanceM:distance,angleDeltaRad:yaw-spec.yawRad});
  }
  for(const r of rects){
    const isHost=host?.id===r.id;
    // Only bordering rectangles on the same base plane, plus the actual host
    // underneath an elevated part. Unrelated floors don't attract a suggestion.
    if(!isHost&&!nearY(r.baseY,spec.baseY))continue;
    const yaw=snapYaw(spec.yawRad,r.yaw);
    if(yaw===null)continue; // unrelated arbitrary rotations remain untouched.
    const a=axes(yaw),h=[spec.widthM/2,spec.depthM/2],q=local(spec.origin,r.origin,r.axes);
    const c=r.axes.map(axis=>Math.abs(dot(a[0],axis))*h[0]+Math.abs(dot(a[1],axis))*h[1]);
    if(isHost){
      // Offset the candidate center from the host's real outer edge by its
      // projected half extent. Corner means two simultaneously aligned edges.
      const edges=[[-r.half[0]+c[0],r.half[0]-c[0]],[-r.half[1]+c[1],r.half[1]-c[1]]];
      for(let i=0;i<2;i++)for(const v of edges[i]){
        if(c[i]>r.half[i]+EPS || Math.abs(q[1-i])>r.half[1-i]+EPS)continue;
        const p=q.slice();p[i]=v;push(r,p,yaw,'HOST_EDGE_ALIGNMENT',.08);
      }
      if(c.every((v,i)=>v<=r.half[i]+EPS))for(const x of edges[0])for(const z of edges[1])push(r,[x,z],yaw,'HOST_CORNER_ALIGNMENT',.02);
    }else{
      for(let i=0;i<2;i++){
        const j=1-i,limit=r.half[j]+c[j];
        for(const side of [-1,1]){
          const p=q.slice();p[i]=side*(r.half[i]+c[i]);
          if(Math.abs(q[j])<=limit+EPS)push(r,p,yaw,'NEIGHBOR_EDGE_ALIGNMENT',.12);
          // Flush ends and end-to-end / perpendicular corner contact, derived
          // solely from the two real extents, never a role or named-wall rule.
          for(const t of [0,r.half[j]-c[j],-r.half[j]+c[j],limit,-limit]){
            const at=p.slice();at[j]=t;
            push(r,at,yaw,Math.abs(t)===limit?'NEIGHBOR_CORNER_CONTINUATION':'NEIGHBOR_ENDPOINT_ALIGNMENT',Math.abs(t)===limit?.04:.06);
          }
        }
      }
    }
  }
  out.sort((a,b)=>a.score-b.score||a.sourceId.localeCompare(b.sourceId)||a.reason.localeCompare(b.reason)||a.spec.origin[0]-b.spec.origin[0]||a.spec.origin[1]-b.spec.origin[1]);
  // Keep ray work bounded; no repeated search or synthetic geometry tests.
  for(const item of out.slice(0,4)){
    try{if(isAnchorLegal(item.spec,support)===true)return Object.freeze({...item,spec:Object.freeze({...item.spec,origin:Object.freeze(item.spec.origin)})});}
    catch{return null;}
  }
  return null;
}
