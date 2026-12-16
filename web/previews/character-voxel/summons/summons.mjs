// Pixel pass over the project's mahoraga-halo and agito-manga proportions.
// Local axes: +Y vertical, +Z forward. Joint coordinates use the old authoring grid;
// final geometry and bone positions are both converted to metres before binding.
export function createSummon(T, kind) {
  const guardian=kind==='mahoraga';
  if (!guardian && !['merged_beast_agito','agito','etu'].includes(kind)) throw Error('Unknown summon '+kind);
  const root=new T.Group(), bones={}, list=[], pos=[], colors=[], ids=[], weights=[], index=[];
  root.name=guardian?'Mahoraga_Horizontal_Halo':'Agito_Chimera';
  const v=a=>new T.Vector3(...a), tau=2*Math.PI;
  function joint(parent,name,xyz) {
    const b=new T.Bone(); b.name=name; b.position.fromArray(xyz);
    parent.add(b); b.updateWorldMatrix(true,false); bones[name]=b;list.push(b);return b;
  }
  // Rasterize each closed loft on its own joint grid. Signed axial slices
  // keep overlapping feather groups and bent horns separate and solid.
  // Seam faces are intentionally retained between different bones.
  const cells=new Map(), pack=(x,y,z)=>(x+256)+(y+256)*512+(z+256)*262144;
  function collect(b,points,order,c) {
    const pitch=b.name==='Head'?.31:b.name==='AdaptationWheel'?.55:
      /Wing|Tail|Horn|Jaw|Hand|Foot/.test(b.name)?.54:.78;
    if(!cells.has(b))cells.set(b,{pitch,data:new Map()});
    const dst=cells.get(b).data, bins=new Map();
    for(let i=0;i<points.length;i++)points[i]=points[i]/pitch-.5;
    for(let i=0;i<order.length;i+=3){
      const a=3*order[i],bb=3*order[i+1],cc=3*order[i+2];
      const x=points[a],y=points[a+1],z=points[a+2],ux=points[bb]-x,uy=points[bb+1]-y,uz=points[bb+2]-z,
        vx=points[cc]-x,vy=points[cc+1]-y,vz=points[cc+2]-z,det=ux*vy-uy*vx;
      if(Math.abs(det)<1e-8)continue;
      const xmin=Math.ceil(x+Math.min(0,ux,vx)),xmax=Math.floor(x+Math.max(0,ux,vx)),
        ymin=Math.ceil(y+Math.min(0,uy,vy)),ymax=Math.floor(y+Math.max(0,uy,vy));
      for(let yy=ymin;yy<=ymax;yy++)for(let xx=xmin;xx<=xmax;xx++){
        const u=((xx-x)*vy-(yy-y)*vx)/det,v=((yy-y)*ux-(xx-x)*uy)/det;
        if(u< -1e-7||v< -1e-7||u+v>1.0000001)continue;
        const key=pack(xx,yy,0);
        if(!bins.has(key))bins.set(key,[]);
        bins.get(key).push(z+u*uz+v*vz);
      }
    }
    for(const [key,arr] of bins){
      arr.sort((a,b)=>a-b);
      const cuts=arr.filter((z,i)=>!i||z-arr[i-1]>1e-5);
      for(let i=0;i+1<cuts.length;i+=2){
        const lo=Math.ceil(cuts[i]),hi=Math.floor(cuts[i+1]);
        for(let z=lo;z<=hi;z++)dst.set(key+262144*z,c);
      }
    }
  }
  function emit(){
    // Greedy coplanar meshing; one indexed draw and no texture filtering.
    const stride=[1,512,262144],lut=new Map();
    for(const [b,{pitch,data}] of cells){
      const id=list.indexOf(b);
      for(let axis=0;axis<3;axis++)for(const sign of [-1,1]){
        const u=(axis+1)%3,vv=(axis+2)%3,du=stride[u],dv=stride[vv];
        const mask=new Map();
        for(const [key,c] of data)if(!data.has(key+sign*stride[axis])){
          // Coarse baked occlusion keeps the shape readable in flat game lighting.
          const outer=key+sign*stride[axis];
          let blocked=0;
          for(const shift of [-du,du,-dv,dv]) if(data.has(outer+shift))blocked++;
          mask.set(key,c+Math.min(2,blocked)*0x1000000);
        }
        for(const key of [...mask.keys()].sort((a,b)=>a-b)){
          if(!mask.has(key))continue;
          const c=mask.get(key);
          let w=1,h=1;
          while(mask.get(key+w*du)===c)w++;
          rows:while(true){
            for(let x=0;x<w;x++)if(mask.get(key+x*du+h*dv)!==c)break rows;
            h++;
          }
          for(let i=0;i<w;i++)for(let j=0;j<h;j++)mask.delete(key+i*du+j*dv);
          const p=[(key&511)-256,((key>>9)&511)-256,(key>>18)-256];
          if(sign>0)p[axis]++;
          const k=pos.length/3;
          if(!lut.has(c))lut.set(c,new T.Color(c&0xffffff)
            .multiplyScalar([1,.68,.44][c>>>24]).toArray());
          for(const [x,y] of [[0,0],[w,0],[w,h],[0,h]]){
            const r=p.slice();r[u]+=x;r[vv]+=y;
            pos.push(r[0]*pitch,r[1]*pitch,r[2]*pitch);colors.push(...lut.get(c));
            ids.push(id,0,0,0);weights.push(1,0,0,0);
          }
          if(sign>0)index.push(k,k+1,k+2,k,k+2,k+3);
          else index.push(k,k+2,k+1,k,k+3,k+2);
        }
      }
    }
    cells.clear();
  }
  // A loft is a continuous sectional muscle, feather, horn or textile fold.
  // Radius pairs describe the breadth and depth of each cross section.
  function loft(b,points,c,n=8,hint=[1,0,0]) {
    let axis=v(hint), last;
    const pos=[],index=[],p=points.map(t=>v(t.slice(0,3)));
    for(let k=0;k<points.length;k++){
      const dir=p[Math.min(k+1,p.length-1)].clone().sub(p[Math.max(0,k-1)]).normalize();
      if(Math.abs(dir.dot(axis))>.999)axis=Math.abs(dir.y)<.7?v([0,1,0]):v([0,0,1]);
      const perp=dir.clone().cross(axis).normalize();
      axis.copy(perp).cross(dir).normalize();
      let start=pos.length/3;
      for(let j=0;j<n;j++){
        const a=(j+.5)*tau/n,r=points[k][3],d=points[k][4]??r;
        const x=p[k].clone().addScaledVector(axis,Math.cos(a)*r).addScaledVector(perp,Math.sin(a)*d).applyMatrix4(b.matrixWorld);
        pos.push(...x.toArray());
        if(k>0) {const h=(j+1)%n;index.push(last+j,last+h,start+j,last+h,start+h,start+j);}
      }
      if(k===0)for(let i=1;i<n-1;i++)index.push(start,start+i+1,start+i);
      if(k===p.length-1)for(let i=1;i<n-1;i++)index.push(start,start+i,start+i+1);
      last=start;
    }
    collect(b,pos,index,c);
  }
  function oval(b,[x,y,z],w,h,d,c,n=10,tilt=0) {
    loft(b,[-1,-.74,-.28,.28,.74,1].map(f=>{
      const m=Math.sqrt(1-f*f)*.97+.03;return [x+tilt*f,y+h*f,z,w*m,d*m];
    }),c,n);
  }
  const chalk=0xe2e7df,skin=guardian?0xc3cfc9:0xb3b6ce,mid=guardian?0x7c9295:0x77819d,
    slate=guardian?0x516d74:0x565675,ink=0x151328,black=0x0d0b18,silk=0x302e47,fold=0x474764,
    gold=0xce8933,sun=0xffd36b,brass=0x8b4c23,white=0xfff2d8,plum=0x573255;
  const hip=joint(root,'Hips',[0,guardian?17:14,0]), body=joint(hip,'Torso',[0,guardian?5:3,0]);
  const head=joint(body,'Head',guardian?[0,18.4,1]:[0,17,1]);
  const side=s=>s>0?'L':'R';
  if(guardian) {
    loft(hip,[[0,-2,0,6,4],[0,1,0,7.4,4.7],[0,4,0,6,4.4]],ink,12);
    loft(body,[[0,-2,0,5,3.5],[0,3,0,5.45,3.8],[0,7,0,6.9,4.5],[0,12,-.45,10.6,5.3],[0,14.6,-.55,11,4.8],[0,17,-.3,6.1,3.9],[0,20,0,3.3,3.4]],mid,12);
    for (const s of [-1,1]) {
      loft(body,[[s*4.5,9,3.7,3,1.8],[s*4.9,10.8,4,4.18,2.5],[s*4.75,14,3.8,4.24,2.25],[s*4.45,15.5,3,3.2,1.2]],skin,10);
      for(let k=0;k<3;k++)oval(body,[s*2.15,2.6+k*2.52,3.9+k*.33],1.85,1.23,1.42,skin,8,s*.18);
      for(let k=0;k<3;k++)oval(body,[s*(4.57+k*.84),4.24+k*1.95,2.42],1.03,2.33,1.08,skin,8,s*.60);
      oval(body,[s*5.75,11,-3.72],4.02,5.5,2,skin,8,s*1.9);
      loft(body,[[s*2.8,18.5,0,1.44],[s*5.6,16.4,0,2.66],[s*10.8,14.4,0,1.7]],skin,9,[0,0,1]);
    }
    // Indigo hakama and folded double sash, independent from the torso.
    for(let i=0;i<3;i++)loft(hip,[[0,2.3+i*1.24,0,7.26-i*.46,5.04-i*.19],[0,3.72+i*1.24,0,7.18-i*.53,5-i*.19]],i===1?0xa9a388:0xdfd4b6,14);
    oval(hip,[-2.8,4,4.8],1.9,1.7,1.6,0xe6d7b4,7,.57);
    for(let i=0;i<2;i++)loft(hip,[[-2.8,4,5,1.3,.73],[-2.15-i*2,1,5.75,1.25,.72],[-1.22-i*3,-2-i*2,6.11,1,.69],[-1.32-i*3.52,-3.33-i*2,6.13,.32,.48]],i?0xdac8a5:0xb9af94,6);
    loft(head,[[0,0,2,2,2.6],[0,2,1.7,3.35,3.6],[0,5,0,4.36,4.25],[0,8,-.76,4.05,4.42],[0,10,-1,2.35,3.18],[0,10.45,-1,.43,.69]],skin,12);
    oval(head,[0,2.69,5.06],3.48,1.28,.6,ink);
    for(let i=-4;i<=4;i++){
      const x=i*.68,y=2.67+i*i*.027;
      for(const s of [-1,1])loft(head,[[x,y+s*.84,5.52,.24,.49],[x,y+s*.31,5.77,.24,.39],[x+.03,y+s*.11,5.75,.16,.29]],white,5);
    }
    for(const s of [-1,1]){
      loft(head,[[s*3.5,5.65,2.3,.7,.6],[s*1.3,4.85,4.5,.74,.58],[s*.07,4.48,5.07,.17,.2]],chalk,6,[0,1,0]);
      for(let i=0;i<2;i++){
        const wing=joint(head,(i?'HeadWingLower_':'HeadWingUpper_')+side(s),[s*3.21,i?4.83:7.1,1]);
        const dy=i?.13:.66, dz=i?-.69:-.43;
        for(let j=0;j<6;j++){
          const l=(i?8.92:11.32)-j*.72;
          loft(wing,[[0,-.12*j,0,.84,.6],[s*l*.5,dy*l*.33-j*.43,dz*l*.4+j*.14,1.04,.56],[s*l*.82,dy*l*.72-j*.56,dz*l*.8, .67,.34],[s*l,dy*l-j*.55,dz*l,.028,.035]],j%2?0xafc5bf:chalk,6,[0,1,0]);
        }
      }
    }
    let parent=head;for(const [name,origin,points] of [
      ['CranialTail',[0,7,-3],[[0,0,0,3.6],[0,.9,-4.6,3.2],[0,1.1,-9,2.63]]],
      ['CranialTailMid',[0,1.1,-9],[[0,0,.36,2.64],[0,-.18,-4,2.38],[0,-2.5,-7,1.83]]],
      ['CranialTailTip',[0,-2.5,-7],[[0,0,.17,1.91],[0,-3,-2.6,1.31],[0,-6.3,-2.42,.7],[0,-8,-.62,.06]]]
    ]){parent=joint(parent,name,origin);loft(parent,points,skin,10);
      const [x,y,z,r]=points[1];loft(parent,[[x,y,z+.22,r*1.05],[x,y,z-.22,r*1.04]],mid,10);}
    const wheel=joint(body,'AdaptationWheel',[0,36.2,.5]);
    const circ=(r,a,y=0)=>[r*Math.sin(a),y,r*Math.cos(a)];
    for(const [r,y,th,c] of [[9.8,0,.75,gold],[9.84,.44,.37,sun],[8.65,0,.23,brass],[2.64,0,.41,sun]]){
      loft(wheel,Array.from({length:49},(_,i)=>[...circ(r,tau*i/48,y),th]),c,8,[0,1,0]);
    }
    oval(wheel,[0,0,0],1.86,1.4,1.86,brass);oval(wheel,[0,.75,0],1.33,1.38,1.33,sun);
    for(let i=0;i<8;i++) {
      let a=i*tau/8;
      loft(wheel,[[0,0,0,.69],[...circ(5,a),.39],[...circ(9.9,a),.58],[...circ(12.1,a),.32]],gold,8,[0,1,0]);
      oval(wheel,circ(12.33,a),1.36,1.36,1.36,gold);oval(wheel,circ(12.33,a,.85),.81,.64,.81,sun);
    }
  } else {
    oval(hip,[0,1,0],6.34,4.39,4.64,mid);
    loft(body,[[0,-2,0,5.64,4.14],[0,3,-.4,5.04,4.09],[0,8,-.52,6.69,4.72],[0,13,-.41,8.05,5.35],[0,15.5,-.8,7.21,4.81],[0,19,0,3.53,3.52]],skin,12);
    for(const s of [-1,1]){
      oval(body,[s*3.28,10.87,3.27],3.76,3.51,2.21,0xc7cbd9,10,s*.67);
      oval(body,[s*4.1,11.12,-3.8],3.78,5.71,2.41,mid,10,s*1.04);
      loft(body,[[s*1.61,18.47,-1,2.28,2.52],[s*4.38,16.69,-1.47,3.16,3.93],[s*8.63,13.67,-.3,2.31,2.85]],skin,9,[0,1,0]);
      for(let j=0;j<4;j++){
        let w=5.39+.46*j,y=2.04+j*1.94;
        loft(body,[[s*(w-2),y-.73,4.29,.18],[s*(w-.8),y-.11,3.65,.62],[s*w,y+.35,1.47,.79],[s*w,y+.65,-2.42,.72],[s*(w-1.42),y+.99,-4.52,.18]],ink,6,[0,1,0]);
      }
    }
    for(let row=0;row<2;row++)for(let i=0;i<23;i++){
      let a=tau*(i+row*.41)/23,x=Math.sin(a),z=Math.cos(a),d=1.15*Math.sin(i*3.21+row);
      loft(body,[[x*3,17,z*2.4,1.67,1.02],[x*(6+row),16.4-row*.8,z*(5.08+row),1.81,1.43],[x*(8.77+row*1.5),15.74-row*2.08+d,z*(6.35+row*.53),1.12,1.04],[x*(10.22+row*1.7),15.9-row*3.26+d-Math.max(0,z)*3.65,z*(7.07+row*.4),.25,.31]],row?(i%2?0xc8cddd:0xa7adc9):i%3?chalk:0xccd6d7,6,[z,0,-x]);
    }
    oval(head,[0,5.45,-.43],4.36,5.92,4.36,mid,12);
    oval(head,[0,3.24,3.32],3.46,3.25,1.77,black);
    const jaw=joint(head,'Jaw',[0,1.74,2.23]);
    loft(jaw,[[0,.41,-1,2.97,1.56],[0,-.65,2.4,2.56,.91],[0,-.49,3.78,1.83,.63]],skin,8);
    for(let j=-2;j<=2;j++)loft(jaw,[[j*.63,-.28,3.1,.34],[j*.63,.54+.12*Math.abs(j),3.32,.02]],white,5);
    loft(head,[[0,10.65,1.65,1,1],[0,8.1,3.83,2.62,1.64],[0,5.12,6.22,2.16,1.73],[0,3.69,7.25,1.14,1.36],[0,2.31,6.83,.1,.12]],chalk,8);
    for(const s of [-1,1]){
      for(let j=0;j<7;j++)loft(head,[[s*2.42,8-j*.54,-1,.93],[s*4.77,9.35-j*1.02,-1.42,1.63],[s*(5.93+Math.sin(j*.67)*1.81),11-j*1.5,-3.91,.03]],j%2?skin:chalk,7,[0,1,0]);
      const horn=joint(head,'Horn_'+side(s),[s*3.7,9,-2]);
      loft(horn,[[-s*.65,-1,0,1.73],[s*2.27,.61,-1,1.52],[s*4.44,3.83,-1.32,1.14],[s*4.53,6.21,.12,.81],[s*3.19,7.66,1.73,.58],[s*1.12,8.11,2.97,.05]],0x453c58,9,[0,0,1]);
      loft(horn,[[s*3.0,2.55,-1.34,.96],[s*5.56,3.18,-.8,.67],[s*7.33,4.96,1.33,.057]],silk,8);
      for(let i=0;i<3;i++)loft(horn,[[s*(2.54+i*.64),1.04+i*.93,-1.17,1.59-i*.13],[s*(2.77+i*.64),1.33+i*.93,-1.17,1.57-i*.13]],i===0?gold:slate,8,[0,0,1]);
      oval(head,[s*3.27,7,3.76],2.49,2.66,2.14,ink);
      oval(head,[s*3.27,7,4.36],2.21,2.42,2.23,0xffe7ba);
      loft(head,Array.from({length:49},(_,j)=>{
        let a=j*tau/20,r=1.88-j*.036;return [s*(3.27+Math.sin(a)*r),7+Math.cos(a)*r,4.63+Math.sqrt(5-r*r),.204];
      }),ink,5,[0,0,1]);
      oval(head,[s*3.27,7,6.73],.41,.45,.3,black,8);
      loft(head,[[s*.77,8.01,5.77,.15],[s*2.34,8.51,5.94,.67],[s*4.35,9.37,5.36,.71],[s*6.27,10.03,3.78,.06]],skin,7,[0,1,0]);
      loft(head,[[s*1.53,7.54,5.91,.12],[s*3.44,8.54,6.04,.25],[s*5.55,9.34,4.88,.04]],ink,6,[0,1,0]);
      loft(head,[[s*2.45,4,4.25,.39],[s*2.22,2.45,5.32,.05]],white,6);
    }
    // Back-facing root above the pelvis. Rise behind the ribcage before
    // bending around the outer shoulder; never route through the stance.
    const trail=[[0,4.6,-4.1],[-4.6,8,-10.4],[-12,14,-12],[-18.6,20,-10],[-22,26,-5.8],[-20.2,30,-1.43]];
    let p=hip;
    for(let i=0;i<5;i++){
      const start=v(trail[i]),d=v(trail[i+1]).sub(start),r=1.86-.17*i;
      p=joint(p,i===4?'TailHead':'Tail_0'+(i+1),i?start.sub(v(trail[i-1])).toArray():trail[i]);
      oval(p,[0,0,0],r,r,r,silk,10);
      loft(p,[[0,0,0,r],[...d.clone().multiplyScalar(.5).toArray(),r*.93],[...d.toArray(),r*.91]],silk,10);
      for(let k=0;k<3;k++){const t=.12+k*.29;loft(p,[[...d.clone().multiplyScalar(t).toArray(),r*1.03],[...d.clone().multiplyScalar(t+.097).toArray(),r]],slate,10);}
    }
    oval(p,[1.8,4.36,4.56],1.83,1.5,2.57,slate);oval(p,[2.07,4.28,6.54],1.38,.85,1.52,silk);
    const lower=joint(p,'TailJaw',[1.8,3.85,5]);
    oval(lower,[0,-.62,1.35],1.55,.52,2.1,mid);
    for(const s of [-1,1]){oval(p,[1.83+s*1.23,4.92,5.41],.41,.45,.45,sun,8);loft(p,[[1.97+s*.9,4,7,.27],[1.97+s*.9,3.13,7.12,.02]],white,6);}
  }
  for(const s of [-1,1]){
    const a=side(s),g=guardian;
    const upper=joint(body,'UpperArm_'+a,[s*(g?11:8.63),13,0]);
    const w=g?3.84:3.26;
    oval(upper,[s*1,-.82,0],w*1.23,w*1.14,w*1.17,skin,10,-s*.47);
    oval(upper,[s*2.34,-4.94,.11],w*.88,g?5:4,w*.89,mid,10,-s*.69);
    oval(upper,[s*2.53,-4.88,w*.49],w*.69,g?4.02:3.13,w*.61,skin,9,-s*.78);
    const fore=joint(upper,'Forearm_'+a,[s*3,g?-8.9:-7.25,.22]),len=g?7.5:9.65;
    loft(fore,[[0,1,0,w*.69],[s*.63,-1.83,.86,w*1.02],[s*.71,-3.41,1.3,w],[0,-len,2.8,w*.54]],skin,10);
    if(!g){fore.rotation.x=-.26;fore.updateWorldMatrix(true,false);}
    if(!g)for(let j=0;j<5;j++){
      const y=-.74-j*1.57,d=3.54-.229*j;
      loft(fore,[[s*.54,y,-y*.36,d*.8],[s*.53,y-.47,-y*.36,d*1.07],[s*.37,y-1.54,-y*.36+.44,d*.97]],j%2?mid:slate,10);
    }
    if(g && s<0)for(let j=0;j<5;j++){
      const y=-3.12-j*.87,d=4-j*.34;
      loft(fore,[[s*.54,y,-y*.37,d],[s*.37,y-1.01,-y*.37+.44,d-.05]],j%2?0x9c9585:0xd8cbaa,9);
    }
    if(g && s<0){
      // Field socket belongs to the right forearm; keep it in the same skin
      // so severance and the 4/4 wheel repair own the whole connection.
      const edge=joint(fore,'ExorcismBlade',[-3.3,-4.5,2.65]);
      loft(edge,[[0,1,0,2.25,1.65],[0,-1,.68,2.58,1.54],
        [0,-3,1.1,2.1,1.15]],0xb78641,8);
      loft(edge,[[0,-2,1,1.85,.92],[0,-5,2.6,2.58,1.31],
        [0,-14,7.8,2.33,1.17],[0,-18,10.8,1.9,1.02],[0,-20,14.6,.2,.23]],0xfff6ca,8);
      loft(edge,[[0,-2,1,1.11,1],[0,-5,2.5,1.49,1.44],
        [0,-14,7.8,1.15,1.2],[0,-18.9,12.5,.18,.15]],0x92bbdd,8);
    }
    const hand=joint(fore,'Hand_'+a,[0,-len,2.77]);
    oval(hand,[0,-1.32,0],w*.74,2.45,w*.54,mid,9);
    for(let j=-1.5;j<=1.5;j++){
      let x=j*w*.33,l=5.81-.43*Math.abs(j);
      loft(hand,[[x,-1.9,.7,w*.23],[x*1.26,-l+.9,.69,w*.191],[x*1.14,-l,-.26,w*.148],[x*.94,-l+.31,-1.24,.04]],g?skin:ink,6);
    }
    loft(hand,[[-s*w*.45,-.58,1.03,w*.29],[-s*w*.82,-2.54,1.74,w*.24],[-s*w*.73,-3.86,1.19,.12]],g?skin:silk,7);
    const leg=joint(hip,'Thigh_'+a,[s*(g?4.55:3.89),0,0]);
    const shin=joint(leg,'Shin_'+a,[s*1.18,g?-8:-5.6,.36]);
    const foot=joint(shin,'Foot_'+a,[s*.56,g?-6:-6.5,.2]);
    if(g){
      loft(leg,[[0,2,0,3.57,4.3],[s*.47,-2,0,5.19,5.08],[s*1.27,-6.52,.43,4.78,5.47],[s*1.18,-9,.36,3.43,3.82]],ink,12);
      for(let i=-1;i<=1;i++)loft(leg,[[i*2.2,1,4,.25],[i*2.35+s*.83,-4,4.87-i*i*.71,1,.62],[i*2.43+s*1.3,-7.24,5.1-i*i*.73,.26]],silk,5);
      loft(shin,[[0,1,0,3.79,4.06],[s*.6,-2.22,-.36,4.65,4.64],[s*.6,-5.2,0,3.06,3.33],[s*.56,-6.51,.17,2.48,2.7]],silk,10);
      loft(shin,[[s*.58,-5,.04,3.06,3.25],[s*.56,-6.36,.17,2.63,2.73]],fold,9);
    } else {
      oval(leg,[s*.58,-2.47,.13],3.84,5.04,4.21,skin,10,-s*.88);
      loft(shin,[[0,1,.61,2.53],[s*.47,-1.68,-.72,2.78],[s*.56,-4.23,-1.08,2.06],[s*.56,-7,.24,1.98]],slate,9);
      oval(shin,[0,-.48,1.24],1.57,2.04,1.37,silk,9);
      for(let j=0;j<2;j++)loft(leg,[[s*.51,-1.27-j*1.64,4.15,.11],[s*2.73,-1.41-j*1.64,3.39,.53],[s*3.94,-1.72-j*1.64,1.98,.61],[s*4.31,-2.03-j*1.64,-.88,.23]],ink,6,[0,1,0]);
    }
    oval(foot,[0,-1.27,1.04],g?2.95:2.52,g?1.73:1.37,g?4.33:3.97,g?mid:silk);
    for(let j=-1;j<=1;j++)loft(foot,[[j*1.32,-1.67,2.3,g?1.27:.87],[j*1.44,-1.75,4,g?1.04:.64],[j*1.46,-2.22,g?5.8:5.27,g?.62:.052]],g?skin:ink,7);
  }
  emit();
  const wi=list.indexOf(bones.AdaptationWheel);
  let low=Infinity,high=-Infinity;
  for(let i=0;i<pos.length/3;i++)if(ids[i*4]!==wi){low=Math.min(low,pos[3*i+1]);high=Math.max(high,pos[3*i+1]);}
  const height=guardian?3.8:2.46,u=height/(high-low);
  for(let i=0;i<pos.length;i++)pos[i]=(pos[i]-(i%3===1?low:0))*u;
  for(const b of list)b.position.multiplyScalar(u);
  hip.position.y-=low*u;
  const geo=new T.BufferGeometry();
  for(const [key,a,k] of [['position',pos,3],['color',colors,3],['skinWeight',weights,4]])geo.setAttribute(key,new T.Float32BufferAttribute(a,k));
  geo.setAttribute('skinIndex',new T.Uint16BufferAttribute(ids,4));geo.setIndex(index);geo.computeVertexNormals();
  const mat=new T.MeshStandardMaterial({vertexColors:true,flatShading:true,roughness:.78});
  const mesh=new T.SkinnedMesh(geo,mat);mesh.name=root.name+'_Skin';root.add(mesh);root.updateMatrixWorld(true);
  const skel=new T.Skeleton(list);mesh.bind(skel);mesh.frustumCulled=false;
  root.userData={kind,height,up:'+Y',forward:'+Z',heightExclusions:guardian?['AdaptationWheel']:[]};
  function update(t,act='idle'){
    // One complete cycle per baked clip.
    if(act==='attack')t=t*2/1.2;
    const step=Math.sin(t*Math.PI),strike=act==='attack'?Math.sin(Math.PI*((t%2)/2))**4:0;
    body.rotation.y=-.39*strike;
    head.rotation.x=.04*step+.1*strike;head.rotation.y=.21*strike;
    for(const a of ['L','R']){
      const s=a==='L'?1:-1;
      bones['UpperArm_'+a].rotation.x=.041*s*step+(s===-1?-1.39:.5)*strike;
      bones['Forearm_'+a].rotation.x=(guardian?0:-.26)-.062*step-.29*strike;
      if(guardian)for(const k of ['HeadWingUpper_','HeadWingLower_'])bones[k+a].rotation.z=s*(.051*step+.21*strike);
    }
    if(guardian){
      bones.AdaptationWheel.rotation.y=t*Math.PI; bones.CranialTail.rotation.x=.056*step;
      bones.CranialTailTip.rotation.z=.19*step;
    } else {
      bones.Jaw.rotation.x=.045*step+.32*strike;
      for(let i=1;i<5;i++)bones['Tail_0'+i].rotation.set(0,.088*Math.sin(Math.PI*t-.7*i)+.064*strike,0);
      bones.TailHead.rotation.set(0,0,0);
      bones.TailJaw.rotation.x=.08*step+.42*strike;
    }
  }
  return {root,mesh,bones,update,dispose(){geo.dispose();mat.dispose();skel.dispose();}};
}
