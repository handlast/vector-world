// Actual individual ceramic roof solids on the canonical faceted loft.
// Sampling follows the exact same eight homothetic latitude bands as
// domeShellFaces, including the actual mitered outer ring.
import {domeHeight} from './roof_dome.mjs';
import {stableSubpartSeed,defaultSurfaceFinish} from '../../web/tw-buildings/city/material_local.mjs';
const EPS=1e-9,TAU=2*Math.PI,clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,k)=>a.map(v=>v*k);
const lerp=(a,b,t)=>add(a,mul(sub(b,a),t)),norm=p=>Math.hypot(...p);
const rand=(id,k)=>stableSubpartSeed(id,k,'dome-ceramic');
export function domeTileSurface(cfg,baseY){
 const ring=cfg.domeRing.outer.map(p=>mul(p,1+cfg.overhangM/norm(p))),h=domeHeight(cfg);
 const cuts=[0];for(let i=0;i<ring.length;i++)cuts.push(cuts.at(-1)+norm(sub(ring[(i+1)%ring.length],ring[i])));
 const perimeter=cuts.at(-1),radius=perimeter/TAU;
 const rows=Array.from({length:9},(_,i)=>[i===8?0:Math.cos(i*Math.PI/16),h*Math.sin(i*Math.PI/16)]);
 const lengths=[0];for(let i=1;i<rows.length;i++)lengths.push(lengths.at(-1)+Math.hypot((rows[i][0]-rows[i-1][0])*radius,rows[i][1]-rows[i-1][1]));
 const length=lengths.at(-1);
 const at=(cuts,v)=>{let i=0;while(i<cuts.length-2&&v>=cuts[i+1])i++;return i;};
 function level(s){s=clamp(s,0,length);const i=s>=length-EPS?7:at(lengths,s);return lerp(rows[i],rows[i+1],(s-lengths[i])/(lengths[i+1]-lengths[i]));}
 function point(u,s,lift=0){const q=((u%perimeter)+perimeter)%perimeter, i=at(cuts,q),p=lerp(ring[i],ring[(i+1)%ring.length],(q-cuts[i])/(cuts[i+1]-cuts[i])),[r,y]=level(s);
  // All lifts are outward from the actual shell. Both components are
  // positive; vertical-only lift would expose backfaces at the eave.
  const direction=[p[0]*r/(radius*radius),y/(h*h),p[1]*r/(radius*radius)],unit=mul(direction,1/norm(direction));
  return add([p[0]*r,baseY+y,p[1]*r],mul(unit,lift));
 }
 function angularCuts(a,b){const c=[a,b];for(let k=-1;k<=2;k++)for(const t of cuts){const v=t+k*perimeter;if(v>a+EPS&&v<b-EPS)c.push(v);}return [...new Set(c)].sort((a,b)=>a-b);}
 return {length,perimeter,radius,lengths,level,point,angularCuts};
}
export function planDomeTiles(surface,budget){
 if(!Number.isInteger(budget)||budget<0||budget>255)throw Error('INVALID_DOME_TILE_BUDGET');
 for(const scale of [1,1.15,1.32,1.5,1.75,2,2.3,2.65,3]){
  const cap=Math.min((surface.length-surface.lengths[7])*.85,surface.length*.20,.17*scale),rings=Math.max(2,Math.ceil((surface.length-cap)/(.29*scale))),exposure=(surface.length-cap)/rings;
  const cols=Array.from({length:rings},(_,i)=>Math.max(5,Math.ceil(surface.perimeter*surface.level((i+.5)*exposure)[0]/(.34*scale))));
  const total=1+cols.reduce((a,b)=>a+b,0);if(total<=budget)return {detail:scale===1?'fine':'coarse',scale,cap,rings,cols,exposure,total};
 }
 return {detail:'budget_plain',total:0};
}
// A doubly bounded solid patch, cut at every shell band and meridian to
// keep top/bottom faces on (or outside) the exact faceted support. No hole
// into the house: the timber shell remains continuous beneath open joints.
function solidPatch(surf,a,b,start,end,lift){
 const us=surf.angularCuts(a,b),ss=[start,...surf.lengths.filter(v=>v>start+EPS&&v<end-EPS),end],faces=[];
 const lower=ss.map(s=>us.map(u=>surf.point(u,s,.002))),upper=ss.map((s,j)=>us.map((u,i)=>surf.point(u,s,lift(u,s,i,j,us.length,ss.length))));
 const quad=(a,b,c,d)=>{faces.push([a,b,c],[a,c,d]);};
 for(let j=0;j<ss.length-1;j++)for(let i=0;i<us.length-1;i++){
  quad(upper[j][i],upper[j+1][i],upper[j+1][i+1],upper[j][i+1]);
  quad(lower[j][i],lower[j][i+1],lower[j+1][i+1],lower[j+1][i]);
 }
 for(let i=0;i<us.length-1;i++){
  quad(lower[0][i],upper[0][i],upper[0][i+1],lower[0][i+1]);
  const j=ss.length-1;quad(lower[j][i+1],upper[j][i+1],upper[j][i],lower[j][i]);
 }
 for(let j=0;j<ss.length-1;j++){
  quad(lower[j+1][0],upper[j+1][0],upper[j][0],lower[j][0]);
  const i=us.length-1;quad(lower[j][i],upper[j][i],upper[j+1][i],lower[j+1][i]);
 }
 return faces;
}
function capSolid(surf,start){
 const us=surf.angularCuts(0,surf.perimeter).slice(0,-1),faces=[];
 const lo=us.map(u=>surf.point(u,start,.002)),hi=us.map(u=>surf.point(u,start,.053));
 const apexLo=surf.point(0,surf.length,.002),apexHi=surf.point(0,surf.length,.068);
 for(let i=0;i<us.length;i++){let k=(i+1)%us.length;faces.push([hi[i],apexHi,hi[k]],[lo[k],apexLo,lo[i]],[lo[i],hi[i],hi[k]],[lo[i],hi[k],lo[k]]);}
 return faces;
}
function color(c,t,w){return [c>>16&255,c>>8&255,c&255].reduce((v,x,i)=>(v<<8)|Math.round(clamp(x*t+w*[1,.32,-.5][i],0,255)),0);}
export function domeCeramicChildren(parent,cfg,budget){
 const surface=domeTileSurface(cfg,parent.meta.baseY),plan=planDomeTiles(surface,budget),children=[];
 if(!plan.total)return {children,detail:plan.detail};
 const make=(id,faces,info,tone)=>{const childId=parent.id+'/roof/'+id;
  const part={...parent,id:childId,color:color(parent.color,tone[0],tone[1]),domeShellFaces:faces,meta:{...parent.meta,isSubpart:true,sourceId:parent.id,materialChildId:childId}};
  children.push({sourceId:parent.id,childId,roofPart:id,part,domeTile:{...info,detail:plan.detail}});
 };
 for(let row=0;row<plan.rings;row++){
  const n=plan.cols[row],step=surface.perimeter/n,origin=(row%2)*step*.5;
  const cut=i=>origin+i*step+(rand(parent.id,'dome/r'+row+'/cut'+((i+n)%n))-.5)*step*.10;
  for(let col=0;col<n;col++){
   const id='dome_tile/r'+row+'/c'+col,seed=rand(parent.id,id),tone=rand(parent.id,id+'/firing'),warm=rand(parent.id,id+'/warm');
   const r=surface.level((row+.5)*plan.exposure)[0],gap=Math.min(step*.045,.006/Math.max(r,.1)),a=cut(col)+gap/2,b=cut(col+1)-gap/2;
   const start=row*plan.exposure+(row===0?.002:.008)+seed*Math.min(.024,plan.exposure*.09);
   const end=(row+1)*plan.exposure-.002;
   const lift=(u,s,i,j,nu,ns)=>{
    const x=(u-a)/(b-a),t=(s-start)/(end-start);
    const taper=(.040+.018*seed)*(1-t)+.018*t;
    // Sparse hand-worked chipped rim: varied edge thickness is actual
    // displaced geometry, not a paint stroke. Keep solid thickness > 12mm.
    const chip=seed>.53&&j===0&&((warm>.5&&i===0)||(warm<=.5&&i===nu-1))?.019:0;
    return Math.max(.016,taper+.010*Math.sin(x*Math.PI)+.008*(seed-.5)-chip);
   };
   const faces=solidPatch(surface,a,b,start,end,lift);
   make(id,faces,{row,col,start,end,a,b,count:n,cap:false,seed},[.87+.25*tone,(warm-.5)*13]);
  }
 }
 const start=surface.length-plan.cap;
 make('dome_cap',capSolid(surface,start),{row:plan.rings,col:0,start,end:surface.length,cap:true},[.82,-3]);
 return {children,detail:plan.detail};
}
export function timberDomeBed(part){return {...part,role:'wood',color:0x745039,meta:{...part.meta,surfaceFinish:defaultSurfaceFinish('wood'),grainAxis:'x'}};}
