// Re-cut stepped garments and deliberately faceted, swept locks. Units are
// authoring points: hips at 42, chin at 72, silhouette at 84. +Z looks forward.
export function createAdult(T,kind){
  if(!['gojo','sukuna'].includes(kind))throw Error('unknown adult '+kind);
  const s=kind==='sukuna',h=s?1.87:1.9,U=h/84;
  const root=new T.Group(); root.name=kind+'_atelier';
  root.userData.characterProfile={kind:'humanoid',height:h,heads:7,clearance:0,heightExclusions:[]};
  const joints=[],bones={},pts=[],norm=[],col=[],ids=[],wts=[],index=[];
  const J=(p,k,x,y,z)=>{const b=new T.Bone();b.name=k;b.position.set(x*U,y*U,z*U);(p||root).add(b);bones[k]=b;joints.push(b);return b;};
  const base=J(null,'Root',0,0,0),fit=J(base,'Stature',0,0,0),frame=J(fit,'Adult',0,0,0);
  const hip=J(frame,'Hips',0,42,0),ch=J(hip,'Torso',0,8,0),head=J(ch,'Head',0,22,0);
  function socket(b,k,x,y,z){let o=new T.Object3D();o.name=k;o.position.set(x*U,y*U,z*U);b.add(o);}
  socket(head,'Socket_Head',0,6,0);
  // One face per colour facet; no face-indexed textures, no emissive cards.
  function poly(b,c,arr){
    const a=arr.map(p=>new T.Vector3(...p)),v=a[1].clone().sub(a[0]).cross(a[2].clone().sub(a[0])).normalize();
    if(v.lengthSq()<.01)return;
    const n=pts.length/3,cl=new T.Color(c),bi=joints.indexOf(b);
    for(const p of a){pts.push(p.x*U,p.y*U,p.z*U);norm.push(...v.toArray());col.push(...cl.toArray());ids.push(bi,0,0,0);wts.push(1,0,0,0);}
    for(let i=1;i<a.length-1;i++)index.push(n,n+i,n+i+1);
  }
  // Cells live on each joint separately: adjoining sleeves remain watertight
  // when the elbows bend. Color stamps paint the foremost cell; no cards.
  const grids=new Map(),step=b=>b===head?.25:.75;
  const key=(x,y,z)=>x+128+y*256+(z+128)*131072;
  function grid(b){if(!grids.has(b))grids.set(b,new Map());return grids.get(b)}
  function tube(b,c,rows,bevel=.30){
    const g=grid(b),q=step(b);
    for(let j=1;j<rows.length;j++){
      const lo=rows[j-1],hi=rows[j];
      for(let y=Math.round(lo[0]/q);y<Math.round(hi[0]/q);y++){
        const f=((y+.5)*q-lo[0])/(hi[0]-lo[0]),lerp=i=>lo[i]+f*(hi[i]-lo[i]);
        const X=lerp(1),Z=lerp(2),w=lerp(3),d=lerp(4);
        for(let x=Math.round((X-w)/q);x<Math.round((X+w)/q);x++)
          for(let z=Math.round((Z-d)/q);z<Math.round((Z+d)/q);z++){
            if(Math.abs(((x+.5)*q-X)/w)+Math.abs(((z+.5)*q-Z)/d)>2-bevel)continue;
            g.set(key(x,y,z),hi[5]??c);
          }
      }
    }
  }
  function stamp(b,c,x,y,z){
    const q=step(b),g=grid(b);let k=Math.floor((z+q)/q);
    for(let i=0;i<Math.ceil(3/q);i++,k--){const p=key(x,y,k);if(g.has(p)){g.set(p,c);return}}
  }
  function rect(b,c,x,y,z,w,h,d){
    const q=step(b);
    if(d>=q)return tube(b,c,[[y-h/2,x,z,w/2,d/2],[y+h/2,x,z,w/2,d/2]],.028);
    for(let i=Math.round((x-w/2)/q);i<Math.max(1+Math.round((x-w/2)/q),Math.round((x+w/2)/q));i++)
      for(let j=Math.round((y-h/2)/q);j<Math.max(1+Math.round((y-h/2)/q),Math.round((y+h/2)/q));j++)stamp(b,c,i,j,z);
  }
  function panel(b,c,points){
    const q=step(b);
    for(let y=Math.floor(Math.min(...points.map(p=>p[1]))/q);y<Math.ceil(Math.max(...points.map(p=>p[1]))/q);y++){
      const row=(y+.5)*q, spans=[];
      points.forEach(([x,y],i)=>{const [X,Y]=points[(i+1)%points.length];if((y>row)!=(Y>row))spans.push(x+(X-x)*(row-y)/(Y-y))});
      for(let x=Math.round(Math.min(...spans)/q);x<Math.round(Math.max(...spans)/q);x++)stamp(b,c,x,y,points[0][2]);
    }
  }
  function stripe(b,c,from,to,width,tail=width){
    const [x,y,z]=from,[X,Y,Z]=to,dx=X-x,dy=Y-y,q=step(b),m=Math.max(1e-4,Math.hypot(dx,dy)),px=-dy/(m*2),py=dx/(m*2);
    const start=Math.max(width,q*.94),end=Math.max(tail,q*.65);
    panel(b,c,[[x+start*px,y+start*py,z],[x-start*px,y-start*py,z],[X-end*px,Y-end*py,Z],[X+end*px,Y+end*py,Z]]);
    for(let i=0;i<=m*2/q;i++){const u=i*q/(m*2);stamp(b,c,Math.floor((x+dx*u)/q),Math.floor((y+dy*u)/q),z+(Z-z)*u)}
  }
  function tuft(b,c,start,tip,width,depth,offset=0){
    const q=step(b),g=grid(b);
    for(let i=0;i<=32;i++){
      const t=i/32,at=j=>(start[j]+t*(tip[j]-start[j]))/q;
      const x=at(0)+Math.sin(Math.PI*t)*offset/q,y=at(1),z=at(2);
      const w=Math.max(.56,width*.48*(1-t)/q), d=Math.max(.6,depth*(1-t*.9)/q);
      for(let a=Math.round(x-w);a<Math.round(x+w);a++)for(let k=Math.round(z-d);k<Math.round(z+d);k++){
        if(Math.abs(a+.5-x)/w+Math.abs(k+.5-z)/d<1.63)g.set(key(a,Math.min(Math.floor(y),84/q-1),k),c);
      }
    }
  }
  // Merge all contiguous same-colour coplanar faces (six axis sweeps).
  function bake(){
    const delta=[1,256,131072];
    for(const [bone,cells] of grids){
      const q=step(bone);
      for(let dim=0;dim<3;dim++)for(const sign of [-1,1]){
        const u=(dim+1)%3,v=(dim+2)%3,du=delta[u],dv=delta[v],dn=delta[dim]*sign;
        const faces=new Map();
        for(const [key,c] of cells)if(!cells.has(key+dn))faces.set(key,c);
        for(const [k,c] of faces){
          let start=k;
          while(faces.get(start-du)===c)start-=du;
          let w=1,h=1;while(faces.get(start+w*du)===c)w++;
          const free=d=>{for(let i=0;i<w;i++)if(faces.get(d+i*du)!==c)return false;return true};
          while(free(start-dv))start-=dv;
          while(free(start+h*dv))h++;
          for(let i=0;i<w;i++)for(let j=0;j<h;j++)faces.delete(start+i*du+j*dv);
          const corner=[(start&255)-128,(start>>8)&511,(start>>17)-128];
          if(sign>0)corner[dim]++;
          const p=(i,j)=>{const a=corner.slice();a[u]+=i;a[v]+=j;return a.map(v=>q*v)};
          const vertices=[p(0,0),p(w,0),p(w,h),p(0,h)];
          poly(bone,c,sign>0?vertices:vertices.reverse());
        }
      }
    }
    grids.clear();
  }
  const skin=s?0xe6a28a:0xf2c3ac,lit=s?0xf2b99c:0xffd4b9,skinD=s?0xb76262:0xbe837a;
  const ink=0x17152a,faceInk=0x331e2c,midt=0x332d42,blue=0x28344f;
  const main=s?0xeadeca:0x212740,light=s?0xfff2da:0x404966,shade=s?0xc4b3a7:0x171c2f;
  const pant=s?0x342838:0x232a41,pantD=s?0x211c2d:0x161c30,pantL=s?0x4d3c4b:0x343f59;
  const belt=s?0x74273d:0x1a1f32;
  tube(hip,pant,[[38,0,0,7.8,4.2],[42,0,0,8.1,4.6],[48,0,0,7.5,4.0]]);
  tube(ch,main,[[46,0,0,7.65,4.65],[50,0,0,7.32,4.28],[54,0,0,7.15,4.18],[60,0,-.18,8.35,4.85],[64,0,-.35,9.3,5.1],[66.4,0,-.3,9.35,4.92],[68.8,0,-.3,6.2,4.05],[69,0,0,3.4,3.1]],.32);
  if(s){
    // Build the nape into a raised crossover collar; tuck the jaw into shadow.
    tube(ch,main,[[67,0,-.42,8.75,4.68],[69,0,-.55,6.44,4.29],[70.71,0,-.92,4.72,3.56],[71.83,0,-1.36,4.12,2.95]],.4);
    tube(ch,skin,[[68,0,.57,3.56,3.77],[70,0,.41,3.05,3.23],[71.21,0,.22,2.71,2.82],[73.18,0,.16,2.67,2.72,skinD]],.4);
    for(const a of [-1,1]) tube(ch,light,[[67.6,a*3.87,2.14,1.69,2.16],[69.7,a*3.82,1.61,1.48,2.39],[71.73,a*3.24,.63,1.15,2.06]],.22);
  }else tube(ch,skinD,[[66,0,0,2.85,2.7],[71,0,0,2.7,2.7,skin],[74,0,0,2.7,2.6,skin]]);
  for(const a of [-1,1]){
    const side=a>0?'L':'R';
    const arm=J(ch,'UpperArm_'+side,a*9.45,15,0),fore=J(arm,'Forearm_'+side,0,-12.3,0),hand=J(fore,'Hand_'+side,0,-11.6,0);
    const thigh=J(hip,'Thigh_'+side,a*4.15,0,0),shin=J(thigh,'Shin_'+side,0,-20,0),foot=J(shin,'Foot_'+side,0,-16,0);
    socket(hand,'Socket_Cast_'+side,-a*.6,-2.8,1.7);
    const ax=a*9.45,ex=a*10.73,wx=a*11.25,darkC=s?0xb9a59c:0x181f32;
    tube(arm,main,[[51.2,ex,0,3.15,3.52],[54.2,ex,0,3.5,3.85],[58,a*10.30,-.1,3.05,3.7],[63,ax,-.18,3.56,4.01],[65.6,ax*.97,-.2,3.48,3.72],[67.2,ax*.94,-.4,2.10,2.45]],.43);
    tube(arm,darkC,[[51,ex,0,3.38,3.63],[52.45,ex,0,3.58,3.88]]);
    stripe(arm,light,[a*9.4,64,3.93],[a*11.32,60,3.92],.94,.05);
    stripe(arm,shade,[a*9.65,54.21,3.91],[a*11.9,55.85,3.82],.84,.03);
    tube(fore,s?skin:main,[[40.35,wx,.87,2.16,2.15],[45.2,wx,.53,2.44,2.73],[49.8,ex,.05,2.78,3.17],[53.2,ex,0,2.72,3.10]],.45);
    if(s){
      for(const k of [0,1])tube(fore,faceInk,[[42.4+k*1.57,wx,.70,2.47,2.67],[43.31+k*1.57,wx,.65,2.57,2.75]]);
      stripe(fore,faceInk,[a*11.12,47.2,3.36],[a*10.8,51.16,3.35],1.09,.2);
    }else{
      tube(fore,shade,[[40.1,wx,.84,2.4,2.47],[41.9,wx,.84,2.67,2.62]]);
      stripe(fore,light,[a*10.13,45,3.35],[a*12,48.5,3.36],.43,.08);
      stripe(fore,blue,[a*11.45,42.0,3.57],[a*10,43.6,3.46],.52,.02);
    }
    tube(hand,skin,[[34.6,wx,1.19,1.56,1.75],[36.1,wx,1.23,1.88,2.22],[39.2,wx,1.16,1.99,2.33],[41.2,wx,.93,1.7,1.75]],.40);
    tube(hand,lit,[[36.85,wx-a*1.39,3.09,.65,.56],[38.55,wx-a*1.31,3.36,.87,.63],[39.54,wx-a*.8,2.96,.67,.66]]);
    for(let i=0;i<3;i++)rect(hand,skinD,wx+a*1.83,35.8,1.98-i*1.1,.19,1.84,.13);
    if(s)rect(hand,faceInk,wx+a*.11,38.0,3.55,1.26,.95,.23);
    const x=4.21*a;
    tube(thigh,pant,[[20.8,x+a*1.1,.15,3.31,3.71],[25.8,x+a*.87,.12,3.74,4.05],[33.4,x+a*.3,-.13,4.24,4.47],[39.6,x,-.1,4.15,4.59],[44,x,0,3.89,4.31]],.32);
    stripe(thigh,pantL,[x-a*1.25,39.9,4.7],[x+a*1.93,31.1,4.48],.86,.11);
    stripe(thigh,pantD,[x+a*1.73,31.5,4.5],[x+a*.48,24.8,4.27],.89,.05);
    tube(shin,pant,[[5.95,a*5.9,-.42,2.86,3.12],[9.38,a*5.89,-.46,3.46,3.94],[15.5,a*5.6,-.41,3.65,4.02],[19.2,a*5.48,-.05,3.21,3.39],[23,a*5.21,.15,3.42,3.8]],.31);
    stripe(shin,pantD,[a*4.43,10.68,3.63],[a*7.63,14.12,3.69],.94,.07);
    stripe(shin,pantL,[a*6,7.32,3.53],[a*4.07,9.0,3.82],.8,.08);
    const ox=a*5.9;
    tube(foot,0x131424,[[0,ox,1.66,3.16,5.84],[.65,ox,1.64,3.21,5.88],[1.16,ox,1.57,3.19,5.78,0x42405a],[2.5,ox,1.40,3.04,5.46,ink],[3.6,ox,.46,2.83,4.06],[5.3,ox,-.36,2.71,3.43],[7.3,ox,-.29,2.91,3.35]],.45);
    for(let i=0;i<3;i++)rect(foot,s?0x8c454c:0x39405b,ox,3.47+i*.61,4.39-i*.51,4.25,.35,.26);
    tube(head,skinD,[[74.64,a*3.94,-.07,.52,.87],[75.9,a*4.06,.05,.63,1.14,skin],[77.0,a*3.93,-.12,.47,1.14]]);
  }
  // Garments: crossing ivory kimono and offset obijime; high wrap collar on navy.
  if(s){
    for(const a of [-1,1]){
      panel(ch,skin,[[0,58.8,5.20],[a*3.55,67.86,4.8],[0,69.03,4.76]]);

      stripe(ch,skinD,[a*2.93,68.36,4.8],[a*.47,67.57,4.8],.5,.1);
      stripe(ch,shade,[a*5.43,61.7,4.95],[a*6.08,56.7,4.51],1.37,.15);
      stripe(ch,shade,[a*6.5,54,4.4],[a*2.86,52.1,4.58],.95,.1);
    }
    // Thick inner folds support the crossed front flaps even in profile.
    for(const a of [-1,1]){
      const x=a*3.78;
      tube(ch,shade,[[59,a*.24,4.65,1.03,.52],[63,a*1.79,4.53,1.19,.6],[67,a*3.19,4.29,1.24,.75],[68.66,x,4.14,1.16,.83]],.19);
    }
    for(const a of [-1,1]){
      stripe(ch,shade,[a*3.04,71.28,3.4],[a*1.2,65.34,5.24],2.05,2.92);
      stripe(ch,light,[a*3.59,70.67,3.76],[a*1.6,65.34,5.23],1.32,1.74);
    }
    stripe(ch,shade,[-3.33,69.28,5.19],[.13,61.3,5.34],2.8,2.34);
    stripe(ch,light,[-3.1,69.04,5.22],[.33,61.84,5.38],1.35,1.49);
    stripe(ch,shade,[3.04,69.43,5.26],[-4.18,49.5,5.49],3.6,2.2);
    stripe(ch,light,[2.66,69.46,5.38],[-4.45,49.57,5.6],1.89,1.52);
    stripe(ch,0x7a5c60,[1.73,69.03,5.43],[-5.09,49.3,5.68],.4,.32);
    for(const a of [-1,1]){
      tube(hip,main,[[34.1,a*4.86,-.01,4.71,5.42],[42,a*4.38,0,4.66,5.02],[48.6,a*4.02,.16,4.21,4.67]],.24);
      stripe(hip,shade,[a*3.8,42.8,5.27],[a*5.2,34.18,5.62],.3,.86);
    }
    tube(hip,belt,[[44.0,0,0,8.64,5.4],[47.6,0,0,8.52,5.25],[49.7,0,0,8.12,5.2]]);
    stripe(hip,0xa74148,[-6.32,46.65,5.45],[6.4,47.55,5.45],1.45,.92);
    rect(hip,0x942d3c,-1.13,46.15,5.85,3.59,2.72,1.52);
    for(const a of [-1,1])stripe(hip,0x632039,[-1.4,46.27,6.56],[a*1.74-1.05,37.18+(a+1)*1.89,6.13],1.87,1.72);
  }else{
    tube(ch,shade,[[44.9,0,0,8.44,5.13],[46.63,0,0,8.44,5.09],[48.6,0,0,7.86,4.84]],.21);
    stripe(ch,light,[-2.7,66.29,4.99],[.34,57.2,4.83],.41,.18);
    stripe(ch,shade,[.34,57.2,4.83],[.86,46.76,5.22],.46,.54);
    stripe(ch,light,[5.68,63.18,4.86],[2.32,59.54,4.84],.42,.03);
    stripe(ch,shade,[-5.02,56.35,4.77],[3.97,51.26,4.8],1.07,.09);
    for(let i=0;i<3;i++)rect(ch,0x868fb4,-2.02+.91*i,64.6-3.61*i,5.12,.48,.56,.25);
    tube(ch,0x191d32,[[66.17,0,-.05,5.25,4.67],[68.96,0,-.23,5.63,4.94],[71.82,0,-.65,5.96,5.31],[72.39,0,-.87,6.01,5.19,0x41485f]],.32);
    stripe(ch,0x343f5c,[-3.82,71.7,4.9],[3.29,67.13,4.85],1.78,.99);
    stripe(ch,0x4d5976,[-3.78,72.06,4.89],[3.63,69.18,4.92],.4,.2);
    for(const a of [-1,1])stripe(ch,light,[a*5,50.7,4.53],[a*2.3,48.41,5.05],.56,.05);
  }
  tube(head,skin,[[72,0,1.31,1.89,2.12],[72.57,0,.89,2.59,2.76],[73.54,0,.54,3.36,3.23],[74.87,0,.19,3.86,3.64],[77.3,0,-.05,4.0,3.82],[79.41,0,-.33,3.75,3.76],[80.41,0,-.57,2.85,3.22]],.31);
  const hair=s?0xe5767e:0xf2f6ff,hairMid=s?0xc74d66:0xc6d7f2,hairLow=s?0x782e4b:0x8797bf,hairHighlights=s?0xff9a8b:0xffffff;
  tube(head,hairLow,[[73.95,0,-2.99,3.77,1.8],[76.38,0,-2.75,4.21,2.41],[78.8,0,-1.75,4.4,3.68,hairMid],[80.58,0,-.97,4.06,4.18,hair],[81.45,0,-.56,2.81,2.18,hairMid]],.4);
  tube(head,hair,[[78.54,0,-.08,3.75,3.4],[79.55,0,-.34,4.19,3.96],[81.08,0,-.57,3.74,3.79],[81.36,0,-1.16,2.38,2.21]],.35);
  // Raised 3D nose, ink side only.
  tube(head,skin,[[74.78,0,3.75,.44,.43],[75.29,0,3.75,.38,.63],[76.11,0,3.64,.22,.21]]);
  // Facial planes, mouth and separate recessed eyes.
  panel(head,skinD,[[-.26,76,3.81],[.31,76,3.81],[.5,74.7,4.18],[-.36,74.64,4.12]]);
  panel(head,lit,[[.08,76.15,3.89],[.5,74.7,4.2],[.05,74.69,4.28]]);
  stripe(head,s?0x582735:0x97535b,[-1.44,73.72,3.79],[.89,73.55,3.79],.21,.15);
  stripe(head,s?faceInk:skinD,[.89,73.55,3.79],[1.44,73.91,3.78],.15,.05);
  if(!s) {
    tube(head,0x111426,[[75.42,0,-.27,4.14,4.39],[76.93,0,-.29,4.34,4.67],[78.01,0,-.31,4.21,4.50,0x202740]],.24);
    stripe(head,0x303755,[-3.54,77.58,4.45],[2.88,77.22,4.45],.22,.03);
    stripe(head,0x434864,[-3.23,76.83,4.47],[-1.12,77.09,4.45],.26,.01);
    stripe(head,0x242941,[3.31,75.94,4.47],[.47,76.69,4.5],.48,.07);
  }else{
    for (const a of [-1,1]){
      const line=(c,x,y,X,Y,wd,we=wd,z=3.9)=>stripe(head,c,[a*x,y,z],[a*X,Y,z],wd,we);
      line(faceInk,.55,76.83,2.9,77.54,.37,.19);
      line(0xfff5dc,.73,76.23,2.86,76.76,.51,.54,3.86);
      line(faceInk,.67,76.47,3.16,77.25,.24,.13,3.91);
      rect(head,0xad182b,a*1.67,76.48,3.99,.47,.61,.18);
      rect(head,faceInk,a*1.57,76.50,4.13,.18,.41,.09);
      line(faceInk,1.01,75.68,2.85,76.04,.21,.31,3.86);
      line(faceInk,2.7,75.58,1.79,74.67,.42,.29,3.87);
      line(faceInk,1.79,74.67,2,73.64,.29,.16,3.84);
      line(0x411b2d,.14,77.68,1.29,78.45,.34,.05,3.84);
    }
    stripe(head,faceInk,[0,78.76,3.83],[0,77.19,3.9],.53,.15);
    stripe(head,faceInk,[-.73,72.99,3.75],[.71,72.99,3.75],.23,.23);
  }
  // Distinctive swept crown, temple locks and graduated nape.
  for(const a of [-1,1]){
    for(let i=0;i<6;i++){
      const v=i/5, x=a*(2.54+v*1.24),y=79.53-v*.62,z=2.15-v*5.74;
      tuft(head,i%2?hairMid:hair,[x,y,z],[a*(5.0+Math.sin(i*2.1)*.78),y+(s?2.68:3.43)-v*2.92,z-(s?2.56:1.95)],2.55,1.33,a*.3);
    }
    tuft(head,hairMid,[a*3.38,79.05,2.01],[a*4.53,76.03,1.7],1.85,1.36);
    tuft(head,hairLow,[a*3.6,78.76,-2.28],[a*4.55,74.42,-3.65],1.93,1.35);
    for(let k=0;k<3;k++)tuft(head,k===1?hair:hairMid,[a*(.75+1.17*k),79.35,-3.21],[a*(1.33+1.29*k),77.24-.82*k,-5.92],2.73,1.29);
    for(let k=0;k<4;k++){
      const x=a*(.59+k*.89),z=(s?3.99:3.27)-.17*k,up=(s?4.44:4.27)-.30*k-.34*(a>0?1:0);
      tuft(head,k%3?hair:hairHighlights,[x,79.45,z],[x+a*(1.25+k*.25),79.45+up,z-(s?1.62:.9)],2.45,1.03,a*.21);
    }
    if(!s){
      tuft(head,hairMid,[a*3.53,80.2,3.09],[a*4.05,77.24,4.13],2.39,.63);
      tuft(head,hair,[a*2.44,80.77,3.74],[a*1.66,77.08+(a>0?.62:0),4.49],1.76,.68);
    }
  }
  for(const a of [-1,1]){
    for(let k=0;k<4;k++){
      const x=a*(.44+k*.84),z=1.53-.37*k;
      tuft(head,k%2===1?hairMid:hair,[x,80.48,z],[x+a*(.31+.40*k),83.86-.19*k-.29*(a>0?1:0),z-2.68],2.05,1.2,a*.22);
      tuft(head,k%2===0?hair:hairHighlights,[x,80.45,z-2.2],[x+a*(.16+.43*k),83.59-.22*k-.49*(a<0?1:0),z-5.37],2.38,1.2,a*.17);
    }
  }
  tuft(head,hairHighlights,[-.42,80.94,.46],[-.84,84,s?-2.49:.43],2.95,2.15,.24);
  tuft(head,hair,[-1.36,81.01,-1.44],[.36,83.49,-3.87],3.79,1.98,-.36);
  tuft(head,hairMid,[1.44,80.62,-2.84],[3.69,82.21,-5.23],2.82,1.67);
  tuft(head,hair,[.36,80.32,2.8],[s?1.11:-.21,s?78.3:77.47,4.53],1.68,1.02);
  bake();
  const geo=new T.BufferGeometry();
  for(const [k,v] of Object.entries({position:pts,normal:norm,color:col}))geo.setAttribute(k,new T.Float32BufferAttribute(v,3));
  geo.setAttribute('skinIndex',new T.Uint16BufferAttribute(ids,4));geo.setAttribute('skinWeight',new T.Float32BufferAttribute(wts,4));
  geo.setIndex(index);
  const mat=new T.MeshStandardMaterial({vertexColors:true,roughness:.89,metalness:0,flatShading:true});
  const mesh=new T.SkinnedMesh(geo,mat);mesh.name=kind+'_atelier_skin';mesh.frustumCulled=false;mesh.castShadow=true;root.add(mesh);
  root.updateMatrixWorld(true);const skeleton=new T.Skeleton(joints);mesh.bind(skeleton);
  function update(t,action='idle'){
    const d=Math.sin(t*2.58),p=action==='idle'?0:Math.sin(Math.PI*Math.min(1,Math.max(0,t%1.2/1.2)))**2;
    ch.rotation.set(.013*d+.041*p,(s?.04:-.03)*d-.22*p,0);head.rotation.set(.012*d-.15*p,.048*d+.16*p,0);
    for(const sign of [-1,1]){
      const side=sign>0?'L':'R',cast=sign<0, e=cast?p:.28*p;
      bones['UpperArm_'+side].rotation.set(-.055-.03*d-1.17*e,0,sign*(.031+.16*e));
      bones['Forearm_'+side].rotation.set(-.097-.014*d-(s?.34:.49)*e,0,0);
      bones['Hand_'+side].rotation.set(-.18*e,0,-sign*.23*e);
    }
    root.updateMatrixWorld(true);
  }
  return {root,mesh,bones,update,dispose(){root.removeFromParent();geo.dispose();mat.dispose();skeleton.dispose();}};
}
