// Metres, Y up. Every convex XY profile is extruded along Z, then yawed.
// Stable owner/member IDs refer to architecture; never reusable GPU slots.
const rect=(x,y,w,h)=>[[x,y],[x+w,y],[x+w,y+h],[x,y+h]];
const pal={earth:0x72774c,water:0x73989a,pave:0xb4a99a,stone:0xab9884,base:0x827568,plaster:0xe5d2aa,trim:0xaf8d6b,wood:0x78553e,roof:0xa85942,cap:0xba7052,sill:0xd9bb91,glass:0x718785,shade:0x534e46,shutter:0x6b827a,shutterRail:0x596c65};
function noise(seed,key){let n=(2166136261^seed)>>>0; for(const c of key)n=Math.imul(n^c.charCodeAt(0),16777619);return (n>>>0)/4294967296}
export function compose(src,seed=11){
 if(!Number.isSafeInteger(seed) || !src.layers?.length)throw Error('invalid input');
 const parts=[],openings=[],inferred=[],unbound=[],ids=new Set(), owner=src.id+'@'+seed;let origin=[0,0],yaw=0;
 function add(id,role,poly,z0,z1){
  if(ids.has(id)||!pal[role]||!(z1>z0)||!poly.flat().every(Number.isFinite))throw Error('bad part '+id);
  ids.add(id);parts.push({id:owner+'/'+id,role,color:pal[role],poly,z:[z0,z1],origin:[...origin],yaw});}
 function box(id,role,x,y,z,w,h,d){if(Math.min(w,h,d)<=0)return;add(id,role,rect(x,y,w,h),z,z+d)}
 // Ground only: contiguous like-role strips, no per-cell outline.
 for(let i=0;i<src.land.length;){const [x,z,r]=src.land[i];let j=i+1;while(j<src.land.length&&src.land[j][0]===x&&src.land[j][1]===z+j-i&&src.land[j][2]===r)j++;
  box('ground/'+x+'/'+z,r==='water'?'water':r==='terrain'||r==='terrain_moss'?'earth':'pave',x-.5,.12,z-.5,1,r==='water'?.16:.36,j-i);i=j}
 const used=new Set();
 const depth=.26;
 src.layers.forEach((layer,i)=>{
  const [xl,xr,zf,zb]=layer.bounds, x0=xl-.35,x1=xr+.35,z0=zf-.35,z1=zb+.35;
  const y0=layer.lo-.5,y1=layer.hi+.5,h=y1-y0;
  const [w,d]=[x1-x0,z1-z0], tag='level/'+i;
  origin=[0,0];yaw=0;box(tag+'/floor','base',x0,y0-.12,z0,w,.12,d);
  // Facing outward: local +Z points away from facade; local x follows the street.
  const faces=[['front',(x0+x1)/2,z0,Math.PI,w,'z',zf],['back',(x0+x1)/2,z1,0,w,'z',zb],
   ['left',x0,(z0+z1)/2,-Math.PI/2,d,'x',xl],['right',x1,(z0+z1)/2,Math.PI/2,d,'x',xr]];
  for(const [name,x,z,ang,len,axis,plane] of faces){
   origin=[x,z];yaw=ang;let t=tag+'/'+name;const holes=[];
   for(const o of src.openings){
    const k=axis==='x'?0:2; if(used.has(o.opening_id)||o.kind==='dormer_window'||o.min[k]!==plane||o.min[1]<layer.lo||o.max[1]>layer.hi)continue;
    const cx=(o.min[0]+o.max[0])/2,cz=(o.min[2]+o.max[2])/2,c=Math.cos(ang)*(cx-x)-Math.sin(ang)*(cz-z);
    const door=o.kind==='door', half=door?.61:.58,b=door?y0:Math.max(y0+.65,o.min[1]-.42),top=Math.min(y1-.3,door?b+2.18:o.max[1]+.43);
    if(c-half<=-len/2+.10||c+half>=len/2-.10||top<=b+.36)continue;
    holes.push({l:c-half,r:c+half,b,top,door,id:o.opening_id});
    openings.push({id:o.opening_id,face:t,center:[x+Math.cos(ang)*c,(top+b)/2,z-Math.sin(ang)*c],out:[Math.sin(ang),0,Math.cos(ang)],width:2*half,height:top-b});used.add(o.opening_id);
   }
   // Unspecified side elevations may receive generated openings. Do not call them source openings.
   if(!holes.length && (name==='left'||name==='right') && len>=3.8){
    const count=Math.max(1,Math.floor(len/3.2));
    for(let q=0;q<count;q++){const c=(q+.5)*len/count-len/2,wide=.56,b=y0+1,top=Math.min(y1-.42,b+1.37);
     if(top<=b+.36)continue;const id='inferred-'+name+'-'+q;
     holes.push({l:c-wide,r:c+wide,b,top,door:false,id});inferred.push({level:i,face:name,id});}
   }
   const bounds=[-len/2,...holes.flatMap(q=>[q.l,q.r]),len/2].sort((a,b)=>a-b);
   for(let j=0;j<bounds.length-1;j++){
    let l=bounds[j],r=bounds[j+1],cut=holes.filter(o=>o.l<(l+r)/2&&o.r>(l+r)/2).sort((a,b)=>a.b-b.b),base=y0,k=0;
    for(const q of [...cut,{b:y1,top:y1}]){if(q.b>base)box(t+'/panel/'+j+'/'+k,layer.role==='wall_stone'?'stone':'plaster',l,base,-depth,r-l,q.b-base,depth);base=Math.max(base,q.top+(q.door?.36:0));k++}
   }
   for(const q of holes){
    const {l,r,b,top,door,id}=q;let s=t+'/'+id;
    for(const [side,u] of [['l',l],['r',r-.075]])box(s+'/jamb/'+side,'wood',u,b,-.13,.075,top-b,.17);
    if(!door)box(s+'/lintel','trim',l-.12,top,-.12,r-l+.24,.15,.22);
    if(!door){box(s+'/sill','sill',l-.13,b-.12,-.15,r-l+.26,.12,.38);
     // No filled pane: expose clear air around the actual crossbar.
     box(s+'/mullion','wood',(l+r)/2-.026,b,-.14,.052,top-b,.065);
     box(s+'/transom','wood',l,top-.27,-.14,r-l,.048,.065);
     for(const [side,edge,sign] of [['l',l,-1],['r',r,1]]){
      const old=[...origin],base=yaw,angle=sign*(.40+.48*noise(seed,s+'/'+side)),outer=edge+sign*.035;
      origin=[x+Math.cos(base)*outer+Math.sin(base)*.08,z-Math.sin(base)*outer+Math.cos(base)*.08];yaw=base-angle;
      box(s+'/shutter/'+side,'shutter',sign<0?-.34:0,b+.04,0,.34,top-b-.08,.067);
      for(const [key,dy] of [['low',.22],['high',top-b-.27]])box(s+'/shutter/'+side+'/'+key,'shutterRail',sign<0?-.34:0,b+dy,.066,.34,.054,.027);
      origin=old;yaw=base;}

    }else{const rise=.19;for(let j=0;j<7;j++){let a=j*Math.PI/7,e=(j+1)*Math.PI/7,c=(l+r)/2,rx=(r-l)/2;
     const p=(angle,outer)=>[c+(rx+outer*.13)*Math.cos(angle),top+(rise+outer*.13)*Math.sin(angle)];
     const pa=p(a,0),pe=p(e,0);add(s+'/spandrel/'+j,layer.role==='wall_stone'?'stone':'plaster',[pe,pa,[pa[0],top+.36],[pe[0],top+.36]],-depth,0);add(s+'/arch/'+j,'sill',[p(a,0),p(a,1),p(e,1),p(e,0)],-.02,.15);}}
   }
   for(const q of holes.filter(h=>h.door&&i===0)){
    const c=(q.l+q.r)/2,top=q.top+.50,old=[...origin],base=yaw;
    // Sloping porch and triangular side brackets project into real depth.
    // Orient a prism across the street instead of painting the wedge on the facade.
    origin=[x+Math.cos(base)*(c-.86),z-Math.sin(base)*(c-.86)];yaw=base+Math.PI/2;
    add(t+'/'+q.id+'/hood','roof',[[-.68,top],[-.02,top+.25],[-.02,top+.36],[-.68,top+.11]],0,1.72);
    for(const [k,u] of [['left',.07],['right',1.58]])add(t+'/'+q.id+'/hood-bracket/'+k,'wood',[[-.52,top-.02],[-.02,top-.37],[-.02,top+.13]],u,u+.08);
    origin=old;yaw=base;
   }
   // Corner posts and storey edges correspond to structural joints, not voxel seams.
   for(const side of [-1,1])box(t+'/post/'+side,'trim',side<0?-len/2:len/2-.14,y0,-.065,.14,h,.12);
   box(t+'/band','wood',-len/2,y1-.16,-.04,len,.16,.12);
  }
  origin=[0,0];yaw=0;
  if(i===src.layers.length-1){
   // True pitched roof: a ridge, two oblique slabs, thin closed gable ends.
   const mid=(z0+z1)/2,half=d/2,rise=d*(.34+.095*noise(seed,'pitch')),e=.42;
   const crest=y1+rise,tip=y1-e*rise/half;
   origin=[x0,mid];yaw=Math.PI/2;
   for(const [k,u,v,a,b] of [['front',0,half+e,crest,tip],['back',-half-e,0,tip,crest]]){
    add('roof/'+k,'roof',[[u,a],[v,b],[v,b+.22],[u,a+.22]],-e,w+e);}
   for(const [k,l] of [['left',0],['right',w-.16]]){
    add('gable/'+k,'plaster',[[-half,y1],[half,y1],[0,crest]],l,l+.16);
    box('gable/post/'+k,'wood',-.075,y1,l-.015,.15,rise,.19);}
   box('roof/ridge','cap',-.13,crest+.12,-e-.04,.26,.19,w+2*e+.08);
   origin=[0,0];yaw=0;
   if(src.chimney){const [cx,cz]=src.chimney,base=crest-Math.abs(cz-mid)*rise/half-.25;
    box('chimney/stack','stone',cx-.33,base,cz-.28,.66,1.65,.56);box('chimney/cap','base',cx-.44,base+1.65,cz-.39,.88,.16,.78);}
  }else{// rim around the exposed terrace on a setback (same rule for any upper footprint).
   const n=src.layers[i+1].bounds;if(n[1]<xr){const ex=n[1]+.35;
    box(tag+'/terrace','pave',ex,y1-.1,z0,x1-ex,.1,d);
    for(const [k,zz] of [['front',z0],['back',z1-.08]]){box(tag+'/rail/'+k,'wood',ex,y1+.85,zz,x1-ex,.09,.08);for(let j=0;j<=3;j++)box(tag+'/rail/'+k+'/'+j,'trim',ex+(x1-ex-.10)*j/3,y1,zz,.1,.85,.08);}
   }}
 });
 for(const o of src.openings)if(!used.has(o.opening_id))unbound.push(o.opening_id);
 return {owner,seed,parts,openings,inferred,unbound,collision:'unknown',source:src.source};
}
