// Independent interval oracle. Inputs are axis-aligned solids in the lot frame,
// including real street and source facade. Radius 0.55m, total height 1.80m.
export const R=.55,H=1.8,E=1e-8;
const gap=(a,b,c,d)=>Math.max(0,c-b,a-d);
const dist=(x,z,b)=>Math.hypot(gap(x,x,b[0],b[3]),gap(z,z,b[2],b[5]));
export const volume=b=>(b[3]-b[0])*(b[4]-b[1])*(b[5]-b[2]);
export function verifyLeg(m,leg,rev=false){
  const all=[...m.parts,...m.ground,...m.streetNear],lookup=new Map(all.map(p=>[p.id,p]));
  const supports=leg.sup.map(id=>{if(!lookup.has(id))throw Error(id);return lookup.get(id)}),ids=new Set(leg.sup);
  const A=rev?leg.to:leg.from,B=rev?leg.from:leg.to,point=t=>A.map((v,k)=>v+(B[k]-v)*t);
  const sweep=(P,Q,b)=>Math.hypot(gap(Math.min(P[0],Q[0]),Math.max(P[0],Q[0]),b[0],b[3]),gap(Math.min(P[1],Q[1]),Math.max(P[1],Q[1]),b[2],b[5]));
  const obs=all.filter(p=>!ids.has(p.id)&&sweep(A,B,p.b)<R);
  const phi=(y,d)=>d<=R?y-R+Math.sqrt(Math.max(0,R*R-d*d)):-Infinity;
  const foot=(P,except=null)=>Math.max(-Infinity,...supports.filter(p=>p!==except).map(p=>phi(p.b[4],dist(...P,p.b))));
  const dseg=(P,y,b)=>Math.hypot(dist(...P,b),gap(y+R,y+H-R,b[1],b[4]));
  const D=(B[0]!==A[0])?0:1,K=1-D; if(Math.abs(B[K]-A[K])>E)throw Error('non-axis path');
  // A new isolated high slab must not teleport the body on first/last contact.
  // On each interior support-domain boundary the remaining continuous support
  // envelope must reach its limiting rolling-sphere height (top-radius).
  for(const q of supports){const b=q.b,ax=D*2,k=K*2,dk=gap(A[K],A[K],b[k],b[k+3]);if(dk>R)continue;
    const pad=Math.sqrt(Math.max(0,R*R-dk*dk));for(const v of [b[ax]-pad,b[ax+3]+pad]){
     const t=(v-A[D])/(B[D]-A[D]);if(t>E&&t<1-E){
       const P=point(t); const alternatives=supports.filter(p=>p!==q&&dist(...P,p.b)<R-E);
       if(foot(P,q)<b[4]-R-E||!alternatives.some(p=>phi(p.b[4],dist(...P,p.b))>=b[4]-R-E))
        return {fail:'discontinuous or missing support',q:q.id,t,at:P}
     }
    }}
  let intervals=0;
  function visit(l,h,depth){
    intervals++;const P=point(l),Q=point(h),M=point((l+h)/2);let lo=-Infinity,hi=-Infinity;
    for(const q of supports){const b=q.b;lo=Math.max(lo,phi(b[4],Math.max(dist(...P,b),dist(...Q,b))));hi=Math.max(hi,phi(b[4],sweep(P,Q,b)))}
    const fy=foot(M);if(!Number.isFinite(fy))return {fail:'no load-bearing surface',at:M};
    let uncertain=!Number.isFinite(lo);
    if(Number.isFinite(lo))for(const q of obs){const b=q.b;
      if(Math.hypot(sweep(P,Q,b),gap(lo+R,hi+H-R,b[1],b[4]))>=R-E)continue;
      if(dseg(M,fy,b)<R-E)return {fail:'capsule penetration',q:q.id,at:[M[0],fy,M[1]],metres:R-dseg(M,fy,b)};
      uncertain=true
    }
    if(!uncertain)return null;
    if(depth>=26)return {fail:'uncertified interval',l,h};
    return visit(l,(l+h)/2,depth+1)||visit((l+h)/2,h,depth+1)
  }
  const err=visit(0,1,0);return err||{ok:true,entryY:foot(A),exitY:foot(B),intervals};
}
export function route(m,rev=false){
 if(!m.legs.some(l=>l.name==='F2-room'))return {ok:false,fail:m.unsupported||'no room on F2'};
 const street=m.legs[0].from;
 if(street[1]-R<m.source.spec.d/2-E)return {ok:false,fail:'no outside standing pad between facade and sidewalk edge'};
 const startSurfaces=m.stairLayout==='transverse'?[...m.ground,...m.streetNear.filter(q=>q.role==='asphalt')]:m.ground;
 if(!startSurfaces.some(({b})=>street[0]-R>=b[0]-E&&street[0]+R<=b[3]+E&&street[1]-R>=b[2]-E&&street[1]+R<=b[5]+E))return {ok:false,fail:'start outside full-width source street support'};
 const legs=rev?[...m.legs].reverse():m.legs;let last=null,intervals=0;
 for(const leg of legs){const r=verifyLeg(m,leg,rev);if(!r.ok)return {ok:false,leg:leg.name,...r};if(last!==null&&Math.abs(last-r.entryY)>E)return {ok:false,leg:leg.name,fail:'discontinuous leg join',last,y:r.entryY};last=r.exitY;intervals+=r.intervals}
 return {ok:true,endY:last,intervals}
}
