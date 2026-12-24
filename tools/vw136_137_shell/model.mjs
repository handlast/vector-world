// Standalone, not imported by the game. Canonical metre-space prisms in the lot's
// local XZ frame; Y is already world Y. Never add lot.baseY a second time.
import {generateBuilding,localToWorld} from '../../web/tw-buildings/city/grammar.mjs';
export const bounds=p=>[Math.min(...p.poly.map(v=>v[0])),Math.min(...p.poly.map(v=>v[1])),p.z[0],Math.max(...p.poly.map(v=>v[0])),Math.max(...p.poly.map(v=>v[1])),p.z[1]];
const valid=b=>[0,1,2].every(i=>b[i+3]-b[i]>1e-8);
export function intersect(a,b){const s=[0,1,2].map(i=>Math.max(a[i],b[i])).concat([3,4,5].map(i=>Math.min(a[i],b[i])));return valid(s)?s:null}
export function subtract(a,b){const c=intersect(a,b);if(!c)return [a];const left=[...a],out=[];for(let i=0;i<3;i++){let f=[...left];f[i+3]=c[i];if(valid(f))out.push(f);left[i]=c[i];f=[...left];f[i]=c[i+3];if(valid(f))out.push(f);left[i+3]=c[i+3]}return out}

function localBox(lot,p){
 if(p.yaw!==0||Math.abs(Math.sin(2*lot.frontYaw))>1e-8)throw Error('non-cardinal street frame unsupported');
 const a=bounds(p),t=lot.frontYaw,c=Math.cos(t),s=Math.sin(t),pts=[];
 for(const x of [a[0],a[3]])for(const z of [a[2],a[5]])pts.push([c*(x+p.origin[0]-lot.cx)-s*(z+p.origin[1]-lot.cz),s*(x+p.origin[0]-lot.cx)+c*(z+p.origin[1]-lot.cz)]);
 return [Math.min(...pts.map(q=>q[0])),a[1],Math.min(...pts.map(q=>q[1])),Math.max(...pts.map(q=>q[0])),a[4],Math.max(...pts.map(q=>q[1]))];
}
const mk=(id,b,role,src=id)=>({id,b,role,src});
function validateSource(p,lot){
 const b=bounds(p),points=new Set(p.poly.map(([x,y])=>x+','+y));
 const shoelace=p.poly.reduce((s,[x,y],i)=>{const n=p.poly[(i+1)%p.poly.length];return s+x*n[1]-n[0]*y},0);
 if(!valid(b)||points.size!==4||p.poly.length!==4||Math.abs(Math.abs(shoelace)/2-(b[3]-b[0])*(b[4]-b[1]))>1e-7||
   !p.poly.every(([x,y])=>(x===b[0]||x===b[3])&&(y===b[1]||y===b[4]))||
   p.yaw!==lot.frontYaw||p.origin[0]!==lot.cx||p.origin[1]!==lot.cz)
   throw Error('unsupported non-rectangular/transformed city component '+p.id);
 return mk(p.id,b,p.role)
}
export function make(lot,seed,street,{open=true}={}){
 const g=generateBuilding(lot,seed),sp=g.spec,orig=g.parts.map(p=>validateSource(p,lot)), parts=[],doors=[],corner=[],oldCorner=[],floors=[], flights=[],rooms=[],hd=sp.d/2;
 const at=(f)=>lot.baseY+(f===0?0:sp.groundH+(f-1)*sp.floorH);
 const cores=orig.filter(p=>p.id.includes('/core/')), tiers=cores.map(p=>p.b);
 const next=new Map();
 for(const stile of orig.filter(p=>p.id.endsWith('/doorStile'))){
  const pref=stile.id.slice(0,-'/doorStile'.length),front=pref.endsWith('/front')||pref.endsWith('/back'),u=front?0:2,v=2-u;
  const pane=orig.find(p=>p.id.startsWith(pref+'/glass')&&p.b[u]<=stile.b[u]&&p.b[u+3]>=stile.b[u+3]);
  const pl=orig.find(p=>p.id===pref+'/plinth');if(!pane||!pl)throw Error('source door missing');
  const trans=orig.find(p=>p.id===pref+'/doorTransom'),b=pane.b,mid=(b[u]+b[u+3])/2,h=trans.b[1],width=(b[u+3]-b[u])/2,sgn=(pref.endsWith('/front')||pref.endsWith('/right'))?1:-1,plane=(b[v]+b[v+3])/2;
  const panParts=[],stParts=[];let above=[...b];above[1]=h;panParts.push(mk(pane.id+'/above',above,pane.role,pane.id));
  for(const side of [-1,1]){
    const hinge=mid+side*width;
    let leaf=[...b],bar=[...stile.b];leaf[4]=h;
    leaf[u]=side<0?hinge:mid;leaf[u+3]=side<0?mid:hinge;
    // meeting stile per leaf: split original at its true centre, same pivot as glass.
    const midSt=(bar[u]+bar[u+3])/2;if(side<0)bar[u+3]=midSt;else bar[u]=midSt;
    const turn=q=>{if(!open)return q;const a=[...q],points=[];for(const i of [q[u],q[u+3]])for(const j of [q[v],q[v+3]])points.push([hinge+sgn*side*(j-plane),plane-sgn*side*(i-hinge)]);a[u]=Math.min(...points.map(p=>p[0]));a[u+3]=Math.max(...points.map(p=>p[0]));a[v]=Math.min(...points.map(p=>p[1]));a[v+3]=Math.max(...points.map(p=>p[1]));return a};
    panParts.push(mk(pane.id+'/leaf'+side,turn(leaf),pane.role,pane.id));
    stParts.push(mk(stile.id+'/half'+side,turn(bar),stile.role,stile.id));
  }
  next.set(pane.id,panParts);next.set(stile.id,stParts);
  const cut=[...pl.b];cut[u]=b[u];cut[u+3]=b[u+3];next.set(pl.id,subtract(pl.b,cut).map((q,i)=>mk(pl.id+'/'+i,q,pl.role,pl.id)));
  doors.push({pref,u,v,mid,plane,sgn,face:pref.split('/').at(-1),h,lo:b[u],hi:b[u+3],pane:pane.id,stile:stile.id})
 }
 for(const p of orig){
  if(p.id.includes('/core/'))continue;
  if(/\/corner[LR]$/.test(p.id)){
    oldCorner.push(p);let pieces=[p.b];for(const b of corner)pieces=pieces.flatMap(a=>subtract(a,b.b));
    for(const [i,b] of pieces.entries()){const q=mk(p.id+'/owned'+i,b,p.role,p.id);parts.push(q);corner.push(q)}
  }else parts.push(...(next.get(p.id)||[p]));
 }
 // Ground support already exists as the actual block sidewalk, not a duplicate slab.
 const ground=street.parts.filter(p=>p.id==='street/sidewalk/'+lot.block).map(p=>mk(p.id,localBox(lot,p),'site_surface'));
 const streetNear=street.parts.filter(p=>p.role==='tactile'||p.role==='curb'||p.role==='asphalt'||p.role==='paint').map(p=>mk(p.id,localBox(lot,p),p.role));
 // Two flights to F2; where 0.24m run, landing or upper shell cannot fit, stop explicitly.
 const first=tiers[0];const zi=first[2],za=first[5],len=za-zi;
 const entry=doors.find(d=>d.face==='front');if(!entry)throw Error('missing front door');
 const nmax=Math.max(...[0,1].map(i=>Math.ceil((at(i+1)-at(i))/.20)));
 // Keep the rear U-turn inside the actual envelope; shorten run for narrow lots but never silently below min.
 const endPad=1.65,run=Math.min(nmax*.34,len-2*endPad);
 // Reserve a usable side room in a narrow plan instead of centring the core
 // by habit. Offset is bounded by the source inner right face, not a lot table.
 const off=Math.max(0,Math.min(.65,first[3]-1.90,(6-first[3])*.32));
 const a=zi+endPad,b=a+run,xs=[off-.88,off+.88],half=.78;
 const longitudinal=run/nmax>=.24&&Math.min(-first[0],first[3])>=2.1;
 // Same two-flight geometry turned 90° for shallow plans. Keep front hall,
 // rear clearance, real end landing, and east side room; never enlarge footprint.
 const ta=first[0]+endPad,roomWall=first[3]-1.60,tb=Math.min(ta+nmax*.34,roomWall-1.50);
 const transverse=!longitudinal&&(tb-ta)/nmax>=.24&&zi<=-2.1&&za>=3.0;
 const supported=longitudinal||transverse;
 const sa=transverse?ta:a,sb=transverse?tb:b,lanes=transverse?[-.88,.88]:xs;
 // All new treads and holes share one local geometry; this permutation also
 // determines their collision axes, not a separate rendered stair style.
 const orient=q=>transverse?[q[2],q[1],q[0],q[5],q[4],q[3]]:q;

 if(supported)for(let i=0;i<Math.min(2,sp.floors-1);i++){
   const low=at(i),hi=at(i+1),n=Math.ceil((hi-low)/.20),dz=(sb-sa)/n,sign=i%2===0?-1:1,z0=sign<0?sb:sa;
   const fl={i,x:lanes[i],axis:transverse?'x':'z',start:z0,end:z0+sign*(sb-sa),sign,low,hi,n,steps:[],hole:orient([lanes[i]-half-.14,hi-.18,sa,lanes[i]+half+.14,hi,sb])};
   for(let k=0;k<n;k++){
     const p0=z0+sign*k*dz,p1=z0+sign*(k+1)*dz,top=low+(hi-low)*(k+1)/n;
     // Solid riser/tread depth, not inferred height tags.
     const q=mk(lot.id+'/inside/flight'+i+'/step'+k,orient([lanes[i]-half,low,Math.min(p0,p1),lanes[i]+half,top,Math.max(p0,p1)]),'tread');fl.steps.push(q);parts.push(q)
   }flights.push(fl)
 }
 const terrace=orig.find(q=>q.id.endsWith('/terrace/deck'));
 for(let f=1;f<sp.floors;f++){
    const y=at(f),tier=tiers.find(t=>t[1]<=y+1e-6&&t[4]>y+1e-6);
    if(!tier)throw Error('floor outside source tiers');
    const incoming=flights[f-1],plane=[tier[0],y-.18,tier[2],tier[3],y,tier[5]];
    if(terrace&&Math.abs(terrace.b[4]-.04-y)<1e-6){if(incoming)throw Error('unrepresented terrace arrival');floors[f]=[parts.find(x=>x.id===terrace.id)];continue}
    const cut=incoming?.hole;const slabs=(cut?subtract(plane,cut):[plane]).map((b,i)=>mk(lot.id+'/inside/f'+f+'/floor'+i,b,'interior_slab'));parts.push(...slabs);floors[f]=slabs;
 }
 floors[0]=ground;
 // A real side room and physically cut partition for each traversed upper level.
 for(let f=0;f<Math.min(3,sp.floors);f++){
   const y=at(f),xwall=transverse?roomWall:first[0]+1.35,zc=transverse?lanes[1]:(a+b)/2;
   if(!transverse&&xwall>xs[0]-half-.14-.18)continue;
   const wall=[xwall-.07,y,zi,xwall+.07,at(f+1)-.18,za];
   const cut=[wall[0],y,zc-.76,wall[3],y+2.40,zc+.76];
   // If an authored side entrance opens into this room at ground level, it
   // needs a cross-passage through the partition at the *actual* door bay.
   const cuts=[cut];
   if(transverse&&f===0&&entry.mid>=xwall)cuts.push([wall[0],y,za-1.52,wall[3],y+2.4,za-.08]);
   if(f===0)for(const d of doors.filter(d=>d.face===(transverse?'right':'left')))cuts.push([wall[0],y,d.lo,wall[3],Math.min(d.h,y+2.4),d.hi]);
   let panels=[wall];for(const hole of cuts)panels=panels.flatMap(b=>subtract(b,hole));
   parts.push(...panels.map((b,k)=>mk(lot.id+'/inside/f'+f+'/partition'+k,b,'partition')));
   rooms.push({f,wall,cut,room:transverse?[xwall+.07,zi,first[3],za]:[first[0],zi,xwall-.07,za],hall:transverse?[first[0],zi,xwall-.07,za]:[xwall+.07,zi,first[3],za]});
 }
 // Use one unambiguous primary entrance; other entrances are physically modelled but no assumed street path.
 // Path is a horizontal polyline plus analytic rolling-capsule support on stairs.
 const legs=[];const edge=hd,frontTurn=b+.76,backTurn=a-.78;
 function leg(name,from,to,sup){if(Math.hypot(from[0]-to[0],from[1]-to[1])>1e-7)legs.push({name,from,to,sup:[...sup]})}
 if(supported&&flights.length===2&&ground.length){
   const floor0=ground.map(q=>q.id),f1=floors[1],f2=floors[2],st=(f)=>flights[f].steps.map(q=>q.id);
   const ix=transverse?0:2,beyond=(slabs,f)=>slabs.filter(q=>f.sign<0?q.b[ix+3]<=f.end+1e-7:q.b[ix]>=f.end-1e-7).map(q=>q.id);
   // Clip algorithm can split the plane along X first; landing beyond includes central slab stripes at end.
   const startZ=Math.min(edge+1.5,(ground[0]?.b[5]??-Infinity)-.555);
   if(transverse){
     const corridor=za-.80,left=sa-.78,right=sb+.76;
     const streetStart=Math.max(edge+1.50,ground[0].b[5]+.75);
     const t0=[entry.mid,streetStart],t1=[entry.mid,corridor],t2=[right,corridor],t3=[right,lanes[0]],t4=[left,lanes[0]],t5=[left,lanes[1]],t6=[right,lanes[1]];
     leg('street-entry',t0,t1,[...floor0,...streetNear.map(q=>q.id)]);leg('lobby-turn',t1,t2,floor0);leg('approach-flight',t2,t3,floor0);
     leg('stair-0',t3,t4,[...floor0,...st(0),...beyond(f1,flights[0])]);
     leg('F1-landing',t4,t5,f1.map(q=>q.id));
     leg('stair-1',t5,t6,[...f1.map(q=>q.id),...st(1),...beyond(f2,flights[1])]);
     const room=rooms.find(q=>q.f===2);
     if(room)leg('F2-room',t6,[(room.room[0]+room.room[2])/2,lanes[1]],f2.map(q=>q.id));
   }else{
   const t0=[entry.mid,startZ],t1=[entry.mid,frontTurn],t2=[xs[0],frontTurn],t3=[xs[0],backTurn],t4=[xs[1],backTurn],t5=[xs[1],frontTurn];
   leg('street-entry',t0,t1,floor0);leg('lobby-turn',t1,t2,floor0);
   leg('stair-0',t2,t3,[...floor0,...st(0),...beyond(f1,flights[0])]);
   leg('F1-landing',t3,t4,f1.map(q=>q.id));
   leg('stair-1',t4,t5,[...f1.map(q=>q.id),...st(1),...beyond(f2,flights[1])]);
   const room=rooms.find(q=>q.f===2);
   if(room){const zs=(a+b)/2,outerX=xs[0]-.10;
     leg('F2-landing',t5,[outerX,frontTurn],f2.map(q=>q.id));
     leg('F2-hall',[outerX,frontTurn],[outerX,zs],f2.map(q=>q.id));
     leg('F2-room',[outerX,zs],[(room.room[0]+room.room[2])/2,zs],f2.map(q=>q.id));
   }
   }
 }
 return {lot,seed,open,parts,ground,streetNear,doors,corner,oldCorner,tiers,floors,rooms,flights,legs,source:g,stairLayout:transverse?'transverse':longitudinal?'longitudinal':'none',unsupported:supported?null:'footprint too small for two lanes and minimum tread depth'};
}
export function worldPoint(model,x,y,z){return localToWorld([model.lot.cx,model.lot.cz],model.lot.frontYaw,x,y,z)}
// No secondary render geometry: project exactly the collidable records to the
// existing city's prism representation. Omit off-lot shared site, baked once by district.
export function renderParts(m) {
 const source=new Map(m.source.parts.map(p=>[p.id,p])), pal=m.source.spec.pal;
 return m.parts.map(q=>{const a=source.get(q.src),b=q.b;
  return {...(a||{}),id:q.id,role:a?.role||({tread:'stone',partition:'precast',interior_slab:'concrete'})[q.role],
   color:a?.color??(q.role==='tread'?pal.lobby:pal.wall),origin:[m.lot.cx,m.lot.cz],yaw:m.lot.frontYaw,
   poly:[[b[0],b[1]],[b[3],b[1]],[b[3],b[4]],[b[0],b[4]]],z:[b[2],b[5]],lod:a?.lod||'macro'}
 })
}
