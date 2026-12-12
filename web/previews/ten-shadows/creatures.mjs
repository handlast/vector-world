// Original spirit fauna. +Z is forward; authored in local voxel cells, exported in metres.
// One shared vertex-coloured skin per actor, no texture fetch or global clock.
const sides = [-1, 1];
const tag = s => s < 0 ? '_R' : '_L';
function sculpt(T, kind, unit) {
  const root = new T.Group(), bones = Object.create(null), joints = [], cells = [];
  root.name = kind;
  root.userData.characterProfile = {kind:'creature', id:kind, unit};
  const key = (x,y,z) => x + 256*y + 65536*z;
  function joint(name, parent, x,y,z) {
    const b = new T.Bone(), p = bones[parent];
    b.name=name; b.position.set(x,y,z);
    if (p) b.position.sub(p.userData.pin);
    b.userData.pin = new T.Vector3(x,y,z);
    b.position.multiplyScalar(unit);
    b.userData.index = joints.length;
    joints.push(b); bones[name]=b; cells.push(new Map()); (p||root).add(b);
    return name;
  }
  joint('Root',null,0,0,0);
  // Painter-order solids per joint. Hidden faces are culled within (not across) joints.
  function oval(name, c, r, paint) {
    const grid=cells[bones[name].userData.index];
    const [cx,cy,cz]=c,[rx,ry,rz]=r;
    for(let z=Math.floor(cz-rz);z<cz+rz;z++)
      for(let y=Math.max(0,Math.floor(cy-ry));y<cy+ry;y++)
        for(let x=Math.floor(cx-rx);x<cx+rx;x++){
          const a=x+.5-cx, b=y+.5-cy, d=z+.5-cz;
          if(a*a/(rx*rx)+b*b/(ry*ry)+d*d/(rz*rz)>1)continue;
          const color=typeof paint==='function'?paint(a,b,d):paint;
          if(color!=null)grid.set(key(x,y,z),{xyz:[x,y,z],color});
        }
  }
  function taper(name, a, b, r1, r2, color) {
    const n=Math.ceil(Math.hypot(...a.map((x,i)=>b[i]-x))*1.4)||1;
    for(let i=0;i<=n;i++){
      const t=i/n, r=r1+(r2-r1)*t;
      oval(name,a.map((x,k)=>x+(b[k]-x)*t),[r,r,r],color);
    }
  }
  function socket(name,parent,...pos){
    const s=new T.Object3D(); s.name=name;
    s.position.set(...pos).sub(bones[parent].userData.pin).multiplyScalar(unit);
    bones[parent].add(s);
  }
  function bake(animate){
    const pos=[], norm=[], color=[], index=[], ids=[], weights=[];
    const palette=new Map(), vertices=[[0,0],[1,0],[1,1],[0,1]];
    for (const [id,grid] of cells.entries()) {
      for(let axis=0;axis<3;axis++)for(const sign of sides){
        // Merge coplanar rectangles without blending colour seams or skin weights.
        const u=(axis+(sign>0?1:2))%3,v=3-axis-u;
        const step=[1,256,65536], left=new Map();
        for(const [k,c] of grid)if(!grid.has(k+sign*step[axis]))left.set(k,c);
        for(const [k,c] of left){
          const match=(x,y)=>left.get(k+x*step[u]+y*step[v])?.color===c.color;
          let w=1,h=1;
          while(match(w,0))w++;
          extend:while(true){for(let x=0;x<w;x++)if(!match(x,h))break extend;h++;}
          for(let y=0;y<h;y++)for(let x=0;x<w;x++)left.delete(k+x*step[u]+y*step[v]);
          if(!palette.has(c.color))palette.set(c.color,new T.Color(c.color));
          const tint=palette.get(c.color), base=pos.length/3;
          for(const [a,b] of vertices){
            for(let j=0;j<3;j++){
              pos.push(unit*(c.xyz[j]+(j===axis?Number(sign>0):j===u?a*w:b*h)));
              norm.push(j===axis?sign:0);
            }
            color.push(tint.r,tint.g,tint.b); ids.push(id,0,0,0);weights.push(1,0,0,0);
          }
          index.push(base,base+1,base+2,base,base+2,base+3);
        }
      }
    }
    const geo=new T.BufferGeometry();
    for(const [name,arr] of [['position',pos],['normal',norm],['color',color]])
      geo.setAttribute(name,new T.Float32BufferAttribute(arr,3));
    geo.setAttribute('skinIndex',new T.Uint16BufferAttribute(ids,4));
    geo.setAttribute('skinWeight',new T.Float32BufferAttribute(weights,4));
    geo.setIndex(index);geo.computeBoundingBox();geo.computeBoundingSphere();
    const mat=new T.MeshStandardMaterial({vertexColors:true,roughness:.87});
    const mesh=new T.SkinnedMesh(geo,mat); mesh.name=kind+'_skin'; mesh.castShadow=true;
    root.add(mesh);root.updateMatrixWorld(true);
    const skin=new T.Skeleton(joints);mesh.bind(skin);mesh.frustumCulled=false;
    cells.length=0;
    function update(t,action='idle'){
      animate(bones,t,action!=='idle');
      root.updateMatrixWorld(true);skin.update();
    }
    function dispose(){root.removeFromParent();skin.dispose();geo.dispose();mat.dispose();}
    return {root,mesh,bones,update,dispose};
  }
  return {joint,oval,taper,socket,bake};
}

// Low, spring-loaded silhouette; turquoise dorsal scutes, gold slit eyes and four splayed hands.
function toad(T) {
  const {joint:j,oval:o,taper:l,socket,bake} = sculpt(T,'toad',.049);
  const jade=0x456751, ink=0x172732, belly=0xe3d4a7,back=0x243f39,light=0x8fa957;
  const body=j('Body','Root',0,7,-3), head=j('Head',body,0,10,3);
  const jaw=j('Jaw',head,0,8,5), tongue=j('Tongue',jaw,0,8.9,15);
  const tongueTip=j('TongueTip',tongue,0,8.9,18.1);
  // Contour bands follow the back and split into islands over the two thighs.
  o(body,[0,8,-4],[12.6,8.2,13.2],(x,y,z)=>{
    if(y < -2)return belly;
    const band=Math.abs(x)-1.6*Math.cos(z*.48)-.21*z;
    return band<1.8?light:band<4.2?back:band<7.5?jade:band<8.8?light:back;
  });
  o(body,[0,6.5,8],[10.3,6.1,8.6],(x,y,z)=>
    Math.abs(Math.hypot(x*.87,y+1.85)-2.5)<.53 && z>4 ? back : y<-.6?0xba9e73:belly);
  o(jaw,[0,8,10],[13,2.85,8.6],(x,y,z)=>y>.9?ink:y>.2?0xb0916e:belly);
  // Dark central groove reads along the tongue even during the brief extension.
  o(tongue,[0,8.9,16],[1.55,1.05,2.12],(x,y,z)=>Math.abs(x)<.7&&y>0?0x962744:0xe35765);
  o(tongueTip,[0,8.9,18.7],[2.31,1.55,2.73],(x,y,z)=>y<0?0xcc404f:0xf47776);
  o(head,[0,11.6,8.4],[13.35,4.8,10.25],(x,y,z)=>{
    const seam=y+.015*x*x;
    if(seam<-1.22)return ink;
    if(seam<-.35)return 0xb9be76;
    return Math.abs(x)>9&&y<2?back:jade;
  });
  o(head,[0,13,8],[5.5,3.55,6.7],(x,y,z)=>Math.abs(x)<1.6?light:back);
  for(const s of sides) {
    const n=tag(s);
    for(let q=0;q<5;q++){
      o(body,[s*(4.5+q*.52),15.7-q*.77,-1-q*3],[2.3,1.35,2.2],q%2?jade:light);
      o(body,[s*9,12-q*.40,-q*2],[1.4,1.6,1.5],back);
    }
    o(head,[s*8.4,15.3,10.8],[4.95,4.5,5.1],back);
    o(head,[s*8.6,15.9,13.5],[4.4,3.65,3.0],ink);
    o(head,[s*8.7,16,14.1],[3.9,3.15,2.93],(x,y,z)=>
      Math.abs(y)<.75 && Math.abs(x)<3 ? 0x1d151b:y>1.5?0xffe77c:y>-.75?0xe39b3d:0xbb551f);
    o(head,[s*7.5,17.5,16.4],[.95,.95,.99],0xfff8e8);
    l(head,[s*5.4,18,12.75],[s*10.6,19.15,10.2],1.25,1.4,light);
    l(head,[s*12,14.4,10],[s*11.4,12,3.7],1.7,1.55,light);
    o(head,[s*3.3,13.4,17],[1.22,.87,1],ink);
    const arm=j('Arm'+n,body,s*9,9,4), hand=j('Forearm'+n,arm,s*15,6,1);
    l(arm,[s*9,9,4],[s*15,6,1],3.7,3.2,jade);
    l(hand,[s*15,6,1],[s*14,1.7,11],3.25,1.83,light);
    const leg=j('Thigh'+n,body,s*8,8,-8), shin=j('Shin'+n,leg,s*15,6,-3);
    o(leg,[s*12.5,7,-7],[6.15,6.1,8.1],(x,y,z)=>{
      const stripe=Math.abs(z+s*x*.45+y*.58);
      return y<0||stripe<1.4?back:stripe<2.32?light:jade;
    });
    l(shin,[s*16,5,-3],[s*18.7,2,-12],2.7,1.9,back);
    l(shin,[s*18.7,2,-12],[s*20,1.5,-5],1.75,1.52,light);
    for(const [bone,x,z] of [[shin,20,-5],[hand,14,11]])for(const i of [-1.5,-.5,.5,1.5]){
      const end=[s*(x+i*2.9),.85,z+6.2-Math.abs(i)*1.7];
      l(bone,[s*x,1.1,z],end,1.2,.79,light);o(bone,end,[1.34,.85,1.17],0xd1ae5c);
    }
  }
  socket('Socket_Tongue',tongueTip,0,8.9,21.4);
  return bake((b,t,active)=>{
    const strike=active?Math.max(0,Math.sin(t*5.3))**4:0;
    b.Head.rotation.x=-.029*Math.sin(t*3)-strike*.085;
    b.Jaw.rotation.x=.015+.3*strike;
    b.Tongue.rotation.x=-.29*strike;b.Tongue.scale.z=.32+7.8*strike;
    // Cancel the inherited shaft stretch so the rounded catch pad stays compact.
    b.TongueTip.scale.z=(.38+.82*strike)/b.Tongue.scale.z;
    b.Body.scale.y=1+.019*Math.sin(t*3);
    b.Root.position.y=.049*.14*Math.max(0,Math.sin(t*3));
  });
}

// Elephant: weight carried by four pillars, curled segmented trunk, fan ears and crescent ivory.
function elephant(T){
  const {joint:j,oval:o,taper:l,socket,bake}=sculpt(T,'max_elephant',.095);
  const hide=0xa96377, shadow=0x74445e, deep=0x392739, face=0xc98288, edge=0xefaf95,
        bone=0xffeacd, charcoal=0x251927, glint=0xffdc97;
  const body=j('Body','Root',0,23,0),head=j('Head',body,0,28,11),tail=j('Tail',body,0,25,-17);
  o(body,[0,23,-2],[13.5,14.25,19.9],(x,y,z)=>{
    const fold=z+Math.abs(y+2)*.38;
    return y<-6||Math.abs(x)>10&&(Math.abs(fold+9)<.69||Math.abs(fold-6)<.67)?shadow:y>9?face:hide;
  });
  l(tail,[0,26,-19],[0,10,-22],1.22,.93,shadow);
  o(tail,[0,9,-22],[1.65,3.1,1.65],deep);
  o(head,[0,28,14],[11.5,12.5,10.7],(x,y,z)=>y<0?hide:face);
  o(head,[0,34,15],[8.8,7.5,7.8],face);
  for(const s of sides){
    const n=tag(s);
    for(const f of [-1,1]){
      const part=(f>0?'Front':'Rear')+n;
      const x=s*7.4,z=f>0?7.55:-12.2;
      const thigh=j('Leg'+part,body,x,21,z),foot=j('Foot'+part,thigh,x,10,z);
      l(thigh,[x,22,z],[x*1.08,11,z-.7],5.34,4.05,hide);
      l(foot,[x*1.08,11,z-.7],[x*1.09,2,z+1],4.1,4.46,shadow);
      o(foot,[x*1.09,6,z+.3],[4.66,1.93,4.6],deep);
      o(foot,[x*1.09,5.4,z+.3],[4.74,.87,4.86],edge);
      o(foot,[x*1.09,2.2,z+1],[4.9,3.83,5.3],hide);
      for(const k of [-1,0,1])o(foot,[x*1.09+k*2.4,.9,z+5.7-Math.abs(k)*.64],[1.2,1.58,1.1],0xe8bba7);
    }
    const ear=j('Ear'+n,head,s*8,32,13);
    // Faceted ear sheets swept back from the temple, with a single rolled margin.
    for(let i=0;i<=23;i++){
      const v=i/23, a=-1.05+v*2.19, reach=14.8+Math.sin(v*Math.PI)*1.8;
      const x=s*(8+Math.cos(a)*reach*(.58+.48*v)), y=30+Math.sin(a)*reach;
      const z=9.8-3.6*Math.cos(a)+1.6*v;
      l(ear,[s*8,30,13],[x,y,z],2.25,1.44,shadow);
      l(ear,[s*9,30,14.3],[x*.93,30+(y-30)*.9,z+1.29],1.52,1.06,hide);
      o(ear,[x,y,z+.5],[1.4,1.3,1.25],v>.67?face:shadow);
    }
    for(const a of [-.64,.06,.61]){
      const end=[s*(8+Math.cos(a)*10.4),30+Math.sin(a)*11,9.44];
      l(ear,[s*8,30,15],end,1.2,.63,shadow);
    }
    o(head,[s*7.6,25,18.1],[4.2,5.5,4.75],hide);
    o(head,[s*7.3,29.6,21],[2.67,1.95,1.9],charcoal);
    o(head,[s*7.25,29.3,22.17],[1.1,.72,1.19],glint);
    l(head,[s*7,27.75,22.14],[s*10.2,29.1,20.32],.65,.8,shadow);
    l(head,[s*6,26.15,22.24],[s*9.23,27.2,21.7],.69,.54,shadow);
    l(head,[s*4.7,30.8,22],[s*10.2,32.85,19],1.26,1.12,deep);
    l(head,[s*5.35,31.94,22],[s*9,33.37,19.9],.76,.72,edge);
    o(head,[s*6.5,22,21],[3.33,3.61,3.55],deep);
    const ivory=[[s*6.55,22,21.7],[s*9.2,20.2,26.5],[s*12.7,19.95,31.4],[s*14.2,22.8,35.55],[s*14,29.4,38.9]];
    for(let i=0;i<4;i++)l(head,ivory[i],ivory[i+1],2.35-.48*i,1.87-.48*i,bone);
    l(head,[s*6.5,22,21.4],[s*7.03,21.31,23.48],2.95,2.9,edge);
    // Two forked, recessed brows framing a pale central channel.
    l(head,[s*1.4,32.25,24.25],[s*3.4,35.1,22.98],1.16,1.05,deep);
    l(head,[s*3.4,35.1,22.98],[s*7.36,36.9,19.78],1.05,.9,deep);
    l(head,[s*3.4,35.1,22.98],[s*1.37,38.5,21.05],.75,.91,deep);
  }
  o(head,[0,36,22.6],[1.3,2.87,1.19],edge);
  const path=[[0,28,22],[0,23,25.4],[0,18,27.9],[0,13,29.3],[0,8.9,31.7],[0,7.45,36.8],[0,9.55,40.65],[0,13,41.6]];
  let parent=head;
  for(let i=0;i<path.length-1;i++){
    const seg=j('Trunk_'+i,parent,...path[i]),r=4.25-i*.36;
    l(seg,path[i],path[i+1],r,r-.29,i===0?face:hide);
    o(seg,path[i],[r+.18,.88,r+.18],i<5?shadow:hide);
    if(i<3){
      const [x,y,z]=path[i];
      l(seg,[-r*.74,y-1.9,z+r*.93],[r*.74,y-1.9,z+r*.93],.72,.72,shadow);
    }
    parent=seg;
  }
  o(parent,path.at(-1),[2.3,1.44,2.2],edge);
  for(const s of sides)o(parent,[s*.95,14,41.65],[.91,.81,1.13],deep);
  socket('Socket_Trunk',parent,0,14.4,41.6);
  return bake((b,t,active)=>{
    const trumpet=active?.5-.5*Math.cos(t*3.9):0;
    b.Tail.rotation.z=.22*Math.sin(t*2);
    b.Head.rotation.x=.021*Math.sin(t*1.6)-.12*trumpet;
    for(const s of sides)b['Ear'+tag(s)].rotation.y=s*(.08*Math.sin(t*2.6)+.12*trumpet);
    for(let i=0;i<7;i++){
      const seg=b['Trunk_'+i];
      seg.rotation.x=.027*Math.sin(t*1.97-i*.46)-(i<4?.155:-.082)*trumpet;
      seg.rotation.z=.037*Math.sin(t*1.5-i*.47);
    }
  });
}

// A long-backed hare with folded hocks; ears sweep independently while alert.
function rabbit(T){
  // 14 cells at the back, 27 at the tips. Skin, bone origins and hop share one scale.
  const unit=.0129;
  const {joint:j,oval:o,taper:l,socket,bake}=sculpt(T,'rabbit_escape',unit);
  const snow=0xf5f2ea, mist=0xd5d5df, slate=0x9796b5, ink=0x272039, red=0xd23d57, pink=0xd98b94;
  const body=j('Body','Root',0,7,-2),head=j('Head',body,0,11,5);
  o(body,[0,8,-2],[5.35,5.68,10.4],(x,y,z)=>y<-1.32?mist:snow);
  o(body,[0,9,5],[4.8,5.72,4.12],snow);
  const tail=j('Tail',body,0,9,-10);
  o(tail,[0,10.5,-12],[2.77,2.94,3.06],(x,y,z)=>y<0?slate:snow);
  o(head,[0,13.5,8.8],[5.39,5.02,5.75],(x,y,z)=>y<-2.1?mist:snow);
  o(head,[0,12,12.7],[3.43,2.7,3.46],snow);
  o(head,[0,12.8,16.1],[1.08,.61,.87],0x8f4357);
  o(head,[0,11.5,15.8],[1.11,.55,.93],slate);
  for(const s of sides){
    const n=tag(s),haunch=j('Thigh'+n,body,s*3.55,9,-5);
    const hock=j('Hock'+n,haunch,s*4.26,3,-8), arm=j('Arm'+n,body,s*2.9,9,5);
    o(haunch,[s*4,6.85,-5],[3.54,5.89,5.62],(x,y,z)=>y<-1.5?mist:snow);
    l(hock,[s*4.7,3.2,-8],[s*5.2,1.5,-1],1.79,1.69,mist);
    o(hock,[s*5.32,1.32,-.7],[1.85,1.46,4.19],snow);
    l(arm,[s*2.93,8.9,4.43],[s*3.29,1.9,7.4],1.87,1.12,mist);
    o(arm,[s*3.33,1.24,8.9],[1.49,1.36,2.89],snow);
    const ear=j('Ear'+n,head,s*2.5,16,7.25);
    for(let i=0;i<15;i++){
      const v=i/14, x=s*(2.05+2.98*v), y=16.46+9*v, z=7.4-8.4*v;
      const r=1.15+1.01*Math.sin(v*Math.PI);
      o(ear,[x,y,z],[r,1.86,1.83],(a,b,d)=>d<-.6?mist:snow);
      if(i>1&&i<13)o(ear,[x,y,z+1.25],[r*.57,1.12,1.02],i<5?0xd87787:0xf2b3a9);
    }
    // White brows and rounded muzzle pads keep the eyes legible at rabbit scale.
    o(head,[s*1.6,11.7,14.56],[1.8,1.59,1.75],snow);
    o(head,[s*3.86,14.1,12],[1.62,1.66,1.55],ink);
    o(head,[s*4.3,14.15,12.25],[1.11,1.32,1.35],red);
    o(head,[s*4.5,14.5,13.52],[.61,.59,.71],0xfff2ed);
    l(head,[s*3.3,15.54,12.48],[s*4.91,15.42,10.13],.66,.67,snow);
    l(head,[s*4.3,12.3,11.8],[s*5.7,11.7,8.65],.96,.74,mist);
  }
  socket('Socket_Nose',head,0,12,16.6);
  return bake((b,t,active)=>{
    const hop=active?Math.max(0,Math.sin(t*9)):0;
    b.Root.position.y=hop*8.65*unit;
    b.Head.rotation.x=.04*Math.sin(3.3*t)-.13*hop;
    b.Tail.rotation.x=.12*Math.sin(t*5.8);
    for(const s of sides){
      const n=tag(s);
      b['Ear'+n].rotation.x=.079*Math.sin(4.1*t+s*1.6)-.43*hop;
      b['Ear'+n].rotation.z=.077*Math.cos(t*3+s);
      b['Thigh'+n].rotation.x=.42*hop;b['Hock'+n].rotation.x=-.52*hop;
      b['Arm'+n].rotation.x=-.66*hop;
    }
  });
}

export function createCreature(THREE,kind) {
  switch(kind){
    case 'gama': case 'toad':return toad(THREE);
    case 'elephant': case 'max_elephant':return elephant(THREE);
    case 'rabbit': case 'escape_rabbit': case 'rabbit_escape':return rabbit(THREE);
    default: throw new RangeError('Unknown spirit fauna: '+kind);
  }
}

