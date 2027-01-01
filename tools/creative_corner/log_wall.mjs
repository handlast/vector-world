// A log wall remains one authored rectangular wall. Real convex round-stock
// courses and narrow actual centre-depth chinking are independently generated
// and clipped by the original opening rectangles before shared baking.
import {wallLogFaces,wallLogCenterSpan} from '../../web/tw-buildings/city/wall_log_geometry.mjs';import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';import {wallLocalBasis,validateOpeningsForPart,subtractOpeningsFromRect,buildOpeningTrimChildren} from './wall_openings.mjs';
const E=1e-7,clip=(x,a,b)=>Math.max(a,Math.min(b,x));const rand=(id,key)=>stableSubpartSeed(id,key,'log_wall');
function tone(c,s,w){const a=[(c>>>16)&255,(c>>>8)&255,c&255].map((v,i)=>Math.round(clip(v*s+w*[1,.3,-.4][i],0,255)));return (a[0]<<16)|(a[1]<<8)|a[2];}
function clipRect(poly,r){for(const [k,v,plus] of [[0,r.u0,true],[0,r.u1,false],[1,r.v0,true],[1,r.v1,false]]){let out=[];const inside=p=>plus?p[k]>=v-E:p[k]<=v+E;for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],ai=inside(a),bi=inside(b);if(ai)out.push(a);if(ai!==bi){const t=(v-a[k])/(b[k]-a[k]);out.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])]);}}poly=out;}const out=[];for(const p of poly)if(!out.length||Math.hypot(p[0]-out.at(-1)[0],p[1]-out.at(-1)[1])>E)out.push(p);if(out.length>1&&Math.hypot(out[0][0]-out.at(-1)[0],out[0][1]-out.at(-1)[1])<E)out.pop();let again=true;while(again&&out.length>=3){again=false;for(let i=0;i<out.length;i++){const a=out[(i+out.length-1)%out.length],b=out[i],c=out[(i+1)%out.length];if(Math.abs((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))<1e-9){out.splice(i,1);again=true;break;}}}return out;}
const area=q=>q.reduce((s,p,i)=>{const b=q[(i+1)%q.length];return s+p[0]*b[1]-p[1]*b[0];},0)*.5;
export function deriveLogWall(part,{maxChildren=256}={}){
 if(part.role!=='wood'||part.meta?.construction!=='logWall'||part.meta?.roof)throw Error('LOG_WALL_REQUIRES_WOOD');const b=wallLocalBasis(part),{width:W,height:H,depth:D}=b;
 if(![W,H,D].every(Number.isFinite)||W<.35||H<.30||D<.075||D>.65||W>150||H>40)throw Error('LOG_WALL_INVALID_DIMENSIONS');
 const openings=validateOpeningsForPart(part,part.meta?.openings??[]),rows=Math.max(1,Math.round(H/clip(D*1.05,.15,.38))),pitch=H/rows;
 if(!Number.isInteger(maxChildren)||maxChildren<rows*2+1||maxChildren>256)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const out=[],profiles=[],source={poly:part.poly,z:part.z,origin:part.origin,yaw:part.yaw,meta:{widthM:part.meta.widthM}},map=(u,v)=>b.toLocalXY(u,v);
 const add=(id,child,extra)=>{if(out.length>=maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');out.push({sourceId:part.id,childId:id,part:child,...extra});};
 for(let row=0;row<rows;row++){
  const rowId=`${part.id}/derived/logwall/r${row}`,s={seed:rand(part.id,`row${row}`),length:W,center:(row+.5)*pitch,rv:pitch*.5*(.94+.045*rand(part.id,`rv${row}`)),rz:D*.5*(.90+.09*rand(part.id,`rz${row}`)),depth:D};profiles.push(s);
  const r={u0:0,u1:W,v0:row*pitch,v1:(row+1)*pitch,tag:'full'},frags=subtractOpeningsFromRect(r,openings);
  for(const cut of frags){const faces=wallLogFaces(s,cut);if(!faces.length)continue;const id=`${rowId}/${cut.tag}`,p0=map(cut.u0,cut.v0);
   const poly=[p0,map(cut.u1,cut.v0),map(cut.u1,cut.v1),map(cut.u0,cut.v1)];
   const child={...part,id,color:tone(part.color,.91+.15*rand(part.id,`tone${row}`),(rand(part.id,`warm${row}`)-.5)*8),seedVal:s.seed,poly,z:[...part.z],meta:{...part.meta,construction:'rawLog',sourceId:part.id,materialChildId:rowId,isSubpart:true,uvFrameSource:source,grainAxis:'x',widthM:cut.u1-cut.u0,height:cut.v1-cut.v0,depthM:D,baseY:p0[1],wallLog:{profile:s,cut}}};
   add(id,child,{logWallPart:'log',row,cut,profile:s});
  }
 }
 // Narrow, local visible packing material at centre-depth: measured on the
 // real log section at each wall end, with only a small 1.5 mm contact margin.
 const contact=.0015,zMid=(part.z[0]+part.z[1])*.5,zHalf=D*.23;
 for(let k=0;k<=rows;k++){
  const span=u=>[k===0?0:wallLogCenterSpan(profiles[k-1],u)[1]-contact,k===rows?H:wallLogCenterSpan(profiles[k],u)[0]+contact];
  const [lo0,hi0]=span(0),[lo1,hi1]=span(W);const raw=[[0,Math.max(0,lo0)],[W,Math.max(0,lo1)],[W,Math.min(H,hi1)],[0,Math.min(H,hi0)]];
  const rect={u0:0,u1:W,v0:Math.min(raw[0][1],raw[1][1]),v1:Math.max(raw[2][1],raw[3][1]),tag:'seam'};if(rect.v1-rect.v0<1e-5)continue;
  for(const frag of subtractOpeningsFromRect(rect,openings)){const xy=clipRect(raw,frag);if(xy.length<3||area(xy)<1e-5)continue;const id=`${part.id}/derived/logwall/chink${k}/${frag.tag}`,poly=xy.map(p=>map(...p)),loU=Math.min(...xy.map(p=>p[0])),hiU=Math.max(...xy.map(p=>p[0])),loV=Math.min(...xy.map(p=>p[1])),hiV=Math.max(...xy.map(p=>p[1]));
   const child={...part,id,role:'concrete',color:0x8a7358,poly,z:[zMid-zHalf,zMid+zHalf],meta:{...part.meta,construction:'solid',surfaceFinish:defaultSurfaceFinish('concrete'),sourceId:part.id,materialChildId:id,isSubpart:true,uvFrameSource:source,widthM:hiU-loU,height:hiV-loV,depthM:zHalf*2,baseY:Math.min(...poly.map(p=>p[1]))}};
   add(id,child,{logWallPart:'chink',seam:k,rect:frag});
  }
 }
 for(const o of openings){for(const c of buildOpeningTrimChildren(part,o,b,maxChildren-out.length))out.push(c);}
 if(!out.some(c=>c.logWallPart==='log'))throw Error('EMPTY_LOG_WALL');return out;
}
