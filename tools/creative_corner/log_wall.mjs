// A log wall remains one authored rectangular wall. Real convex round-stock
// courses and narrow actual centre-depth chinking are independently generated
// and clipped by the original opening rectangles before shared baking.
import {planLogStocks} from './log_stock_bond.mjs';
import {fitLogProfiles,fitPackingLayout} from './log_joint_fit.mjs';
import {wallLogFaces,wallLogCenterSpan} from '../../web/tw-buildings/city/wall_log_geometry.mjs';import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';import {wallLocalBasis,validateOpeningsForPart,subtractOpeningsFromRect,buildOpeningTrimChildren} from './wall_openings.mjs';
const E=1e-7,clip=(x,a,b)=>Math.max(a,Math.min(b,x));const rand=(id,key)=>stableSubpartSeed(id,key,'log_wall');
function tone(c,s,w){const a=[(c>>>16)&255,(c>>>8)&255,c&255].map((v,i)=>Math.round(clip(v*s+w*[1,.3,-.4][i],0,255)));return (a[0]<<16)|(a[1]<<8)|a[2];}
function clipRect(poly,r){for(const [k,v,plus] of [[0,r.u0,true],[0,r.u1,false],[1,r.v0,true],[1,r.v1,false]]){let out=[];const inside=p=>plus?p[k]>=v-E:p[k]<=v+E;for(let i=0;i<poly.length;i++){const a=poly[i],b=poly[(i+1)%poly.length],ai=inside(a),bi=inside(b);if(ai)out.push(a);if(ai!==bi){const t=(v-a[k])/(b[k]-a[k]);out.push([a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])]);}}poly=out;}const out=[];for(const p of poly)if(!out.length||Math.hypot(p[0]-out.at(-1)[0],p[1]-out.at(-1)[1])>E)out.push(p);if(out.length>1&&Math.hypot(out[0][0]-out.at(-1)[0],out[0][1]-out.at(-1)[1])<E)out.pop();let again=true;while(again&&out.length>=3){again=false;for(let i=0;i<out.length;i++){const a=out[(i+out.length-1)%out.length],b=out[i],c=out[(i+1)%out.length];if(Math.abs((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))<1e-9){out.splice(i,1);again=true;break;}}}return out;}
// Optional natural split-wood packing. This is deliberately a material-only
// first route: the real centre-depth closure/contacts remain byte-identical.
export function validateLogJointPart(part){
 const m=part?.meta??{},joint=m.logJoint;
 if(joint===undefined)return part;
 if(!['natural','fitted','staggered'].includes(joint)||part.role!=='wood'||m.construction!=='logWall'||m.roof||m.floorFit||m.roundFloor||m.ceiling||m.stair)throw Error('INVALID_LOG_JOINT');
 return part;
}
const area=q=>q.reduce((s,p,i)=>{const b=q[(i+1)%q.length];return s+p[0]*b[1]-p[1]*b[0];},0)*.5;
export function deriveLogWall(part,{maxChildren=256}={}){
 validateLogJointPart(part);
 if(part.role!=='wood'||part.meta?.construction!=='logWall'||part.meta?.roof)throw Error('LOG_WALL_REQUIRES_WOOD');const b=wallLocalBasis(part),{width:W,height:H,depth:D}=b;
 if(![W,H,D].every(Number.isFinite)||W<.35||H<.30||D<.075||D>.65||W>150||H>40)throw Error('LOG_WALL_INVALID_DIMENSIONS');
 const openings=validateOpeningsForPart(part,part.meta?.openings??[]),rows=Math.max(1,Math.round(H/clip(D*1.05,.15,.38))),pitch=H/rows;
 if(!Number.isInteger(maxChildren)||maxChildren<rows*2+1||maxChildren>256)throw Error('CREATIVE_PARENT_CHILD_BUDGET');
 const staggered=part.meta.logJoint==='staggered',fitted=part.meta.logJoint==='fitted'||staggered,natural=part.meta.logJoint==='natural'||fitted,derivedMeta={...part.meta};delete derivedMeta.logJoint;
 if(fitted&&(W>12||H>5||H<.6||D<.15||D>.45||b.tilted||openings.some(o=>o.shared)))throw Error('LOG_FIT_DIMENSIONS_WAIT');
 const out=[],source={poly:part.poly,z:part.z,origin:part.origin,yaw:part.yaw,meta:{widthM:part.meta.widthM}},map=(u,v)=>b.toLocalXY(u,v);
 const add=(id,child,extra)=>{if(out.length>=maxChildren)throw Error('CREATIVE_PARENT_CHILD_BUDGET');out.push({sourceId:part.id,childId:id,part:child,...extra});};
 const originals=Array.from({length:rows},(_,row)=>({seed:rand(part.id,`row${row}`),length:W,center:(row+.5)*pitch,rv:pitch*.5*(.94+.045*rand(part.id,`rv${row}`)),rz:D*.5*(.90+.09*rand(part.id,`rz${row}`)),depth:D}));
 const profiles=fitted?fitLogProfiles(originals,pitch):originals;
 const layout=fitted?fitPackingLayout(profiles,pitch,D,H):null;
 for(let row=0;row<rows;row++){
  const rowId=`${part.id}/derived/logwall/r${row}`,s=profiles[row];
  const stocks=staggered?planLogStocks(part.id,W,row):[{u0:0,u1:W}];
  for(const stock of stocks){
   const r={u0:stock.u0,u1:stock.u1,v0:row*pitch,v1:(row+1)*pitch,tag:'full'},frags=subtractOpeningsFromRect(r,openings);
   const stockId=staggered?`${rowId}/stock${stock.stock}`:rowId;
   for(const frag of frags){
    const cut=staggered?{...frag,seamStart:!!stock.seamStart&&Math.abs(frag.u0-stock.u0)<E,seamEnd:!!stock.seamEnd&&Math.abs(frag.u1-stock.u1)<E}:frag;
    const faces=wallLogFaces(s,cut);if(!faces.length)continue;const id=`${stockId}/${cut.tag}`,p0=map(cut.u0,cut.v0);
    const poly=[p0,map(cut.u1,cut.v0),map(cut.u1,cut.v1),map(cut.u0,cut.v1)];
    const key=staggered?`${row}-stock${stock.stock}`:row;
    const child={...part,id,color:tone(part.color,.91+.15*rand(part.id,`tone${key}`),(rand(part.id,`warm${key}`)-.5)*8),seedVal:staggered?rand(part.id,`stockSeed${key}`):s.seed,poly,z:[...part.z],meta:{...derivedMeta,construction:'rawLog',sourceId:part.id,materialChildId:stockId,isSubpart:true,uvFrameSource:source,grainAxis:'x',widthM:cut.u1-cut.u0,height:cut.v1-cut.v0,depthM:D,baseY:p0[1],wallLog:{profile:s,cut}}};
    add(id,child,{logWallPart:'log',row,cut,profile:s,...(staggered?{logStock:stock.stock,stockRange:[stock.u0,stock.u1]}:{})});
   }
  }
 }
 // Narrow, local visible packing material at centre-depth: measured on the
 // real log section at each wall end, with only a small 1.5 mm contact margin.
 const contact=.0015,zMid=(part.z[0]+part.z[1])*.5,zHalf=fitted?layout.half:D*.23;
 for(let k=0;k<=rows;k++){
  const span=u=>[k===0?0:wallLogCenterSpan(profiles[k-1],u)[1]-contact,k===rows?H:wallLogCenterSpan(profiles[k],u)[0]+contact];
  let pieces;
  if(fitted)pieces=layout.rows[k].pieces;
  else{const [lo0,hi0]=span(0),[lo1,hi1]=span(W);pieces=[{t0:0,t1:1,lo0,lo1,hi0,hi1}];}
  for(let piece=0;piece<pieces.length;piece++){
   const {t0,t1,lo0,lo1,hi0,hi1}=pieces[piece],u0=W*t0,u1=W*t1;
   const raw=[[u0,Math.max(0,lo0)],[u1,Math.max(0,lo1)],[u1,Math.min(H,hi1)],[u0,Math.min(H,hi0)]];
   const rect={u0,u1,v0:Math.min(raw[0][1],raw[1][1]),v1:Math.max(raw[2][1],raw[3][1]),tag:'seam'};if(rect.v1-rect.v0<1e-5)continue;
   for(const frag of subtractOpeningsFromRect(rect,openings)){const xy=clipRect(raw,frag);if(xy.length<3||area(xy)<(fitted?1e-9:1e-5))continue;const id=fitted?`${part.id}/derived/logwall/chink${k}/fit${piece}/${frag.tag}`:`${part.id}/derived/logwall/chink${k}/${frag.tag}`,poly=xy.map(p=>map(...p)),loU=Math.min(...xy.map(p=>p[0])),hiU=Math.max(...xy.map(p=>p[0])),loV=Math.min(...xy.map(p=>p[1])),hiV=Math.max(...xy.map(p=>p[1]));
    // Split timber is deliberately slightly darker than its whole-log
    // neighbours, with restrained warm/cool differences tied to seam.
    const role=natural?'wood':'concrete',color=natural?tone(part.color,.76+.10*rand(part.id,'packtone'+k),(rand(part.id,'packwarm'+k)-.5)*5):0x8a7358;
    const child={...part,id,role,color,poly,z:[zMid-zHalf,zMid+zHalf],meta:{...derivedMeta,construction:'solid',surfaceFinish:defaultSurfaceFinish(role),sourceId:part.id,materialChildId:id,isSubpart:true,uvFrameSource:source,widthM:hiU-loU,height:hiV-loV,depthM:zHalf*2,baseY:Math.min(...poly.map(p=>p[1])),...(natural?{grainAxis:'x',uvAnchorMode:'local'}:{})}};
    add(id,child,{logWallPart:'chink',seam:k,rect:frag,...(natural?{naturalPacking:true}:{}),...(fitted?{fittedPacking:true,sectionPiece:piece}:{})});
   }
  }
 }
 for(const o of openings){for(const c of buildOpeningTrimChildren(natural?{...part,meta:derivedMeta}:part,o,b,maxChildren-out.length))out.push(c);}
 if(!out.some(c=>c.logWallPart==='log'))throw Error('EMPTY_LOG_WALL');return out;
}
