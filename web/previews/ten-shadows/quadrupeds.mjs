/** Original spirit animals. Y up, +Z forward, meters. One rigid-weight skin per animal.
 * createQuadruped(THREE, 'divine_dog_white'|'divine_dog_black'|'round_deer'|'piercing_ox')
 * update(seconds, 'idle'|'run'|'attack') is absolute, with no cumulative pose drift.
 */
export function createQuadruped(T,kind) {
  const deer=kind==='round_deer', ox=kind==='piercing_ox', white=kind==='divine_dog_white';
  if(!deer&&!ox&&!white&&kind!=='divine_dog_black') throw new RangeError('Unknown quadruped: '+kind);
  const unit=deer?.062:ox?.081:.052, root=new T.Group(), bones={}, rig=[], origins=[];
  root.name=kind; root.userData.voxelPreset=kind;root.userData.characterProfile={kind:'creature',forward:'+Z'};
  const pos=[],nor=[],rgb=[],skin=[],weight=[],indices=[];
  function joint(name,parent,x,y,z){
    const b=new T.Bone(); b.name=name; const p=origins[parent]||[0,0,0];
    b.position.set((x-p[0])*unit,(y-p[1])*unit,(z-p[2])*unit);
    (rig[parent]||root).add(b); bones[name]=b; origins.push([x,y,z]);return rig.push(b)-1;
  }
  const body=joint('Root',-1,0,0,0);
  // Geometry is authored in bind-space. All shell faces belong to their parent joint.
  const boxGeom=new T.BoxGeometry(), v=new T.Vector3(), q=new T.Quaternion(), xyz=new T.Euler(), color=new T.Color();
  function block(b,c,x,y,z,w,h,d,rx=0,ry=0,rz=0,order='XYZ'){
    const n=pos.length/3; color.set(c); q.setFromEuler(xyz.set(rx,ry,rz,order));
    const a=boxGeom.attributes;
    for(let i=0;i<a.position.count;i++){
      v.fromBufferAttribute(a.position,i);v.set(v.x*w,v.y*h,v.z*d).applyQuaternion(q);
      pos.push((v.x+x)*unit,(v.y+y)*unit,(v.z+z)*unit);
      v.fromBufferAttribute(a.normal,i).applyQuaternion(q);nor.push(v.x,v.y,v.z);
      rgb.push(color.r,color.g,color.b);skin.push(b,0,0,0);weight.push(1,0,0,0);
    }
    for(const id of boxGeom.index.array)indices.push(n+id);
  }
  function line(b,c,a,e,w,d=w){
    const [x,y,z]=a,dx=e[0]-x,dy=e[1]-y,dz=e[2]-z;
    const L=Math.hypot(dx,dy,dz), ang=Math.atan2(Math.hypot(dx,dz),dy);
    // Rotate local Y onto the segment. A slight overlap closes seams as joints flex.
    block(b,c,x+dx/2,y+dy/2,z+dz/2,w,L+Math.min(.45,w*.28),d,ang,Math.atan2(dx,dz),0,'YXZ');
  }
  const [coat,light,shadow,cream,ink,accent,glint]=deer?
    [0xbfcad6,0xf4f5ed,0x728095,0xd2e3df,0x141927,0x847358,0xbefbea]:ox?
    [0x392c3a,0x624453,0x231f2b,0xf2cc8e,0x100e19,0xb93632,0xffb12d]:white?
    [0xd7e4ed,0xf8fbff,0x8395ad,0xf8f6e9,0x1d283b,0x364b6c,0x8deaf1]:
    [0x263147,0x405170,0x152035,0x59637b,0x080e1c,0xc8d1ed,0xffc568];
  const H=deer?27:ox?17:15, X=deer?4.1:ox?5.3:3, F=deer?11:ox?9:7;
  const chest=joint('Chest',body,0,H,0);
  const neck=joint('Neck',chest,0,H,F);
  const Y=deer?43:ox?15:19,Z=deer?17:ox?18:14;
  const head=joint('Head',neck,0,Y,Z),tail=joint('Tail',body,0,H+1,-F-4);
  const legs=[];
  const V=(...p)=>new T.Vector3(...p);
  function face(j,c,p){
    const first=pos.length/3;
    const n=p[1].clone().sub(p[0]).cross(p[2].clone().sub(p[0])).normalize();
    color.set(c);
    for(const a of p){
      pos.push(a.x*unit,a.y*unit,a.z*unit);nor.push(n.x,n.y,n.z);rgb.push(color.r,color.g,color.b);
      skin.push(j,0,0,0);weight.push(1,0,0,0);
    }
    for(let i=1;i<p.length-1;i++)indices.push(first,first+i,first+i+1);
  }
  // Samples: [x,y,z,half width,half depth,optional segment colour].
  function sweep(j,c,samples,axis='y'){
    const outline=[[-.57,-1],[.57,-1],[1,-.57],[1,.57],[.57,1],[-.57,1],[-1,.57],[-1,-.57]];
    let last;
    for(const [x,y,z,w,d,tone] of samples){
      const ring=outline.map(([a,b])=>axis==='y'?V(x+a*w,y,z-b*d):V(x+a*w,y+b*d,z));
      if(!last)face(j,c,[...ring].reverse());
      else for(let k=0;k<8;k++){
        const u=(k+1)%8;
        face(j,tone??(axis==='z'&&k<2&&c===coat?shadow:c),[last[k],last[u],ring[u],ring[k]]);
      }
      last=ring;
    }
    face(j,c,last);
  }
  if(!deer){
    // Lift the flank into the waist, then carry most of the volume on the chest.
    sweep(body,coat,ox?[
      [0,17,-16,3,4],[0,17,-13,6.8,6.7],[0,17,-8,7.45,7.4],[0,17.6,-4,7.2,7.3],
      [0,17.35,3,8.6,8.55],[0,17.8,8.1,9.74,9.9],[0,17.65,12.2,8.62,8.42],[0,17,15,5,5]
    ]:[
      [0,15.1,-12.4,2.2,2.6],[0,15,-10.2,4.03,4.49],[0,15.3,-7,4.22,4.18],[0,15.62,-3.1,3.74,3.38],
      [0,14.88,1.2,4.36,4.68],[0,14.69,6.3,4.94,5.19],[0,15.55,9.3,4,4.71],[0,15.5,11.46,2.3,2.83]
    ],'z');
    for(const s of [-1,1])for(const f of [-1,1]){
      const front=f>0,name=(front?'Fore':'Hind')+(s>0?'_L':'_R'), x=s*X,z=f*F;
      const ky=H*.56,kz=z+(front?-.66:2.12),az=z+(front?.45:-1.93);
      const hip=joint(name,body,x,H,z),knee=joint(name+'_Knee',hip,x,ky,kz),ankle=joint(name+'_Ankle',knee,x,3,az);
      legs.push([hip,knee,ankle,s*f]);
      const t=ox?1.77:1.08;
      sweep(hip,coat,[[x,ky-.56,kz,t,1.16*t],[x,ky+2,kz,1.31*t,1.51*t],
        [x,H-.91,z+(front?-.65:0),1.68*t,(front?2.49:3.3)*t],[x*.94,H+2.18,z,1.6*t,2.41*t],[x*.85,H+3.42,z-.6,t,1.3*t]]);
      sweep(knee,shadow,[[x,2.55,az,.78*t,.91*t],[x,5.73,az-.26,t,1.2*t],[x,ky+.29,kz,1.04*t,1.15*t,coat]]);
      sweep(ankle,ox?shadow:cream,[[x,1.11,az+.74,t,1.26*t],[x,2.03,az+.5,t,.94*t],[x,3.53,az,.8*t,.95*t]]);
      if(ox){
        for(const k of [-1,1])sweep(ankle,ink,[[x+k*.99,0,az+.86,.95,2.32],[x+k*.91,1.44,az+.47,.87,2.1],[x+k*.75,2.08,az+.21,.68,1.49]]);
      }else{
        sweep(ankle,cream,[[x,0,az+.95,1.35,1.72],[x,.81,az+.95,1.56,1.85],[x,1.74,az+.56,1.2,1.25]]);
        for(const k of [-1,0,1])block(ankle,white?shadow:ink,x+.91*k,.39,az+2.55-.28*Math.abs(k),.59,.59,.92);
      }
    }
  }

  if(deer){
    // Original healing stag. Clipped planes, sunken eyes, sweeping antlers.
    const slate=0x485265,bone=0xe1e2d4,base=0x828b99;
    sweep(body,coat,[[0,27,-19,2.7,3],[0,27.8,-16.8,5.5,5.4],[0,27.7,-12,6.2,6.5],
      [0,28,-7,5.3,5.1],[0,27.2,-1,5.5,5.6],[0,26.7,6,6.3,6.9],[0,27.1,11,5.6,7.6],[0,27,15.5,3,4.2]],'z');
    sweep(neck,coat,[[0,23.4,11.9,4.2,4.7],[0,26,11.8,5.1,6.1],[0,30,12.2,5.5,6.7],
      [0,34,13.9,4.5,5.4],[0,39,16,3.1,4.1],[0,43,16.8,3,3.5]]);
    sweep(neck,light,[[0,19.1,14.1,.45,.7],[0,25,16.4,3.25,1.65],[0,30.2,17.5,3.7,1.8],[0,35,18.8,2.55,1.4],[0,40,19.25,1.76,1.22]]);
    sweep(head,coat,[[0,42.4,13.7,2.5,3],[0,43,17,4.6,4.25],[0,42.9,20.1,4.1,3.7],
      [0,41.7,22.2,3.15,3.15],[0,39.8,25.5,2.52,2.2],[0,39.7,27.6,2.3,1.8]],'z');
    sweep(head,ink,[[0,40.2,26.7,2.51,1.53],[0,40,28.15,2.29,1.22],[0,39.9,28.5,1.85,.75]],'z');
    sweep(head,light,[[0,37.65,23.9,1.4,1.1],[0,38.45,24.3,2.15,2.85],[0,39.6,23,2.6,2.9]]);
    sweep(head,slate,[[0,42.45,22.8,.15,.32],[0,45.9,19.66,1.8,.8],[0,47.4,17.76,.67,.7]]);
    for(const s of [-1,1]){
      line(head,coat,[s*3,44,16],[s*9.8,46,12],2.15,2.4);
      line(head,slate,[s*4.1,44,17.22],[s*9.92,46.2,13],1.3,1.05);
      line(head,coat,[s*9.2,45.9,12.5],[s*11.48,47,11.1],1.16,1.09);
      block(head,ink,s*3.73,43.15,21,1.56,2.68,5.28,.38,-s*.52,0,'YXZ');
      block(head,glint,s*4.28,43.17,21.78,.46,.34,1.57,.3,-s*.52,0,'YXZ');
      line(head,ink,[s*3.44,43.3,22.05],[s*2.18,40.23,24.83],.74,1.1);
      line(head,light,[s*3.07,44.5,22.73],[s*4.9,45.52,18.2],1.08,1.53);
      for(let i=0;i<4;i++){
        const y=29.4+i*2.16,z=9.82+i*1.48,x=5.33-i*.55;
        sweep(neck,i%2?light:cream,[[s*(x+.33),y-4,z-3.2,.18,.32],[s*x,y-1.9,z-.8,1,2.4],[s*(x-.7),y+2.5,z+1.4,1.32,2.34]]);
      }
      const horn=joint('Antler'+(s>0?'_L':'_R'),head,s*2.5,46,17.5);
      const tine=path=>sweep(horn,bone,path.map(([x,y,z,r,c])=>[x*s,y,z,r,r,c]));
      tine([[2.35,45.5,17,1.98,slate],[3.65,48.5,15.5,2.05,slate],[4.12,49.2,15.2,2.27,base],
        [6.4,51.3,13,1.9,base],[12.1,53.2,9.6,1.67],[17.3,55.5,6.3,1.45],
        [20.9,59,4.3,1.13],[22,63.5,3,.78],[21.2,66,3.2,.45],[19.3,68,4,.09]]);
      tine([[4.9,49.5,14.8,1.3],[6.2,51.8,19.8,1.12],[6.7,54.2,22.5,.77],[5.45,57.4,23.6,.15]]);
      tine([[10,52.05,11,1.39],[10.7,55.6,13.1,1.16],[10.2,60.2,14.2,.91],
        [8.2,63.5,14.6,.6],[7.8,66.2,14.5,.11]]);
      tine([[10.2,57.1,13.7,.92],[13.5,60.3,14.2,.75],[14.7,63.5,14.6,.13]]);
      tine([[16.1,54.5,7,1.24],[16.3,58.5,8.6,.97],[15.7,63.1,8.4,.76],[17.3,66.8,8.9,.14]]);
      tine([[20.3,58.3,4.5,1.09],[24.1,60.3,5.5,.86],[26.7,63.3,7,.48],[26.6,65.6,7.8,.13]]);
    }
    sweep(tail,cream,[[0,22.5,-21,.35,.55],[0,26.1,-20,2.22,2],[0,30.8,-18,2.1,2.1]]);
    for(const s of [-1,1])for(const f of [-1,1]){
      const x=X*s,z=F*f,front=f>0,name=(front?'Fore':'Hind')+(s>0?'_L':'_R');
      const ky=front?14.4:15.2,kz=z+(front?-.45:3.1),az=z+(front?.33:-2.7);
      const hip=joint(name,body,x,H,z),knee=joint(name+'_Knee',hip,x,ky,kz),ankle=joint(name+'_Ankle',knee,x,3,az);
      legs.push([hip,knee,ankle,s*f]);
      sweep(hip,coat,[[x,ky-.8,kz,1.16,1.36],[x,ky+2,kz,1.53,1.49],[x,21.3,z+(front?-.6:1.2),2.14,front?2.5:3.8],
        [x,26,z,2.65,front?3.9:5.1],[x*.93,30,z-.8,2.21,3.1],[x*.91,32.33,z-.6,1.39,1.83]]);
      const hz=front?az-.15:az-.48;
      sweep(knee,shadow,[[x,2.7,az,.78,.87],[x,9.7,hz,.86,1.06],[x,11.1,hz,1.28,1.51],[x,ky+.6,kz,1.18,1.36]]);
      sweep(knee,cream,[[x,6.4,az,.75,.97],[x,10.4,hz,1.06,1.2],[x,ky+.12,kz,1.24,1.4]]);
      line(ankle,slate,[x,3.4,az],[x,1.3,az+.64],1.6,1.77);
      for(const side of [-1,1])block(ankle,ink,x+side*.643,.85,az+.97,1.21,1.7,3.29,0,side*.074);
    }

  }else if(ox){
    // Shoulder-first silhouette, projecting horn tips, cascade of split locks.
    sweep(chest,light,[[0,20,-5.2,4.8,2.9],[0,21.75,.55,6.91,4.98],[0,23.04,6.41,7.88,6.26],
      [0,22.68,10.67,7.56,5.68],[0,19.81,15.8,5.48,4.1]],'z');
    sweep(neck,shadow,[[0,17.34,8,7.14,6.4],[0,17.8,13.5,8.73,9.06],[0,15.94,17.2,7,7.71],[0,16,18,6,6]],'z');
    sweep(head,coat,[[0,16,13.6,5.79,5.4],[0,15.9,17.5,7.7,7.63],[0,15.95,21.42,7,7.04],
      [0,14.11,23.8,5.72,5.4],[0,11.36,27.35,4.33,3.54]],'z');
    sweep(head,shadow,[[0,10.62,23.53,5.1,3.45],[0,10.21,26.61,5.74,3.6],[0,10.12,28.82,4.9,2.75]],'z');
    sweep(head,0x554652,[[0,11.03,27.9,5.3,2.77],[0,11.45,29.21,5.35,2.51],[0,11.14,29.7,4.61,1.82]],'z');
    sweep(head,cream,[[0,13.14,26.74,.24,.39],[0,17.4,24.03,1.12,1.04],[0,20.9,22.74,1.72,1],[0,23,20.5,.51,.8]]);
    for(const s of [-1,1]){
      block(head,ink,s*3.12,11.74,29.76,2.12,1.02,.59,0,s*.13,-s*.41);
      block(head,ink,s*5.27,16.87,23.85,4.11,2.48,1.41,0,s*.51,s*.27,'YXZ');
      block(head,glint,s*5.54,16.9,24.42,2.01,.75,.53,0,s*.51,s*.27,'YXZ');
      block(head,light,s*4.64,19.2,23.68,5.7,2.25,2.13,0,s*.41,s*.33,'YXZ');
      sweep(head,shadow,[[s*10.6,14.1,16.3,.34,.42],[s*9.45,15.7,16.5,2.1,1.35],[s*6.12,17.38,16.85,1.34,1.2]]);
      // Front-running, broad-rooted horns: their points project ahead of the muzzle.
      sweep(head,cream,[[s*5.36,19.45,16.49,2.3,2.29],[s*8.76,20.02,18.6,2.77,2.61,ink],
        [s*11.41,20.06,20.12,2.55,2.26,0x997554],[s*14.51,20.31,22.43,2.01,2.04],
        [s*16.86,20.7,25,1.73,1.62],[s*17.47,21.87,28.41,1.3,1.3],
        [s*16.81,23.14,31.61,.84,.81],[s*15.21,25.79,35.34,.1,.1]],'z');
      for(let k=0;k<5;k++){
        const x=s*(8.66-k*.24),y=15+k*2.22,z=9.43-k*1.5;
        sweep(chest,k%2?coat:light,[[x*1.13,y-3.42,z-4.73,.11,.12],[x*1.04,y-.18,z-.2,1.53,3.63],[x*.74,y+3,z+.21,2,3.17]]);
      }
      for(let k=0;k<3;k++){
        const x=s*(5.3+k*.87),z=18.78-k*2.25;
        sweep(neck,k%2?0x4f3540:shadow,[[x,7.7+k*.88,z-1.62,.14,.16],[x,12.3,z,1.41,1.78],[x,16.8,z,1.59,2.45]]);
      }
      sweep(head,shadow,[[s*1.4,5.86,24.01,.15,.2],[s*2.29,8.65,24.63,1.94,1.92],[s*2.49,10.52,23.71,2,2.41]]);
      line(head,0x8b6859,[s*3.1,13.35,28.9],[s*4.55,13,28.85],.42,.45);
      line(head,accent,[s*2.3,19.75,24.52],[s*5.92,21.48,22.68],.62,.51);
    }
    line(tail,shadow,[0,18,-13.2],[0,7,-18.83],1.18);
    sweep(tail,ink,[[0,3.21,-21.2,.15,.2],[0,6,-19.64,1.42,1.51],[0,8.32,-18.59,.66,.79]]);
  }else{
    // Matched canine skeleton. The light hound is fine-boned and alert; the
    // dark hound has outward ears, a heavier brow and a lower, fuller brush.
    const ivory=white?0xf8f8f1:0x52617b, eyeTrim=white?0x263248:0x0a0e16;
    sweep(neck,coat,[[0,12.31,9,3.34,3.12],[0,15.96,9.03,5.07,5.52],[0,19,11.16,4.83,5.42],[0,21.86,12.86,3.35,3.78]]);
    sweep(neck,cream,[[0,9,10.98,.25,.34],[0,13.34,11.84,3.27,2.59],[0,15.67,13,3.4,2.31],[0,18.88,13.72,2.49,1.72]]);
    sweep(head,coat,[[0,19.25,11.3,2.31,2.77],[0,19.91,14,4.31,4.05],[0,19.76,16.54,4.42,4.07],
      [0,19.43,18.49,3.46,3.23],[0,18.76,20.37,2.29,1.85],[0,18.34,23.42,1.94,1.33]],'z');
    sweep(head,cream,[[0,17.52,16.39,3.71,1.55],[0,17.21,19.39,2.46,1.1],[0,17.23,22.7,1.94,.88]],'z');
    sweep(head,ink,[[0,18.56,22.6,2,1.11],[0,18.48,23.79,1.92,1.02],[0,18.36,24.31,1.42,.71]],'z');
    for(const s of [-1,1]){
      const ear=joint('Ear'+(s>0?'_L':'_R'),head,s*2.9,22,14);
      const tip=white?3.91:5.8;
      sweep(ear,coat,[[s*2.65,21.26,14.7,2.17,2.09],[s*3.27,23.9,14.35,1.86,1.21],[s*tip,white?28.94:27.46,13.83,.13,.12]]);
      sweep(ear,white?0x756a80:0x6d7289,[[s*3.22,23.24,15.86,1.17,.21],[s*3.41,24.13,15.52,1.18,.18],[s*(tip-.21),white?27.73:26.65,14.4,.12,.1]]);
      block(head,eyeTrim,s*3.01,20.27,18.87,2.81,white?1.55:1.37,.87,0,s*.59,s*.26,'YXZ');
      block(head,glint,s*3.21,20.23,19.28,white?1.26:1.55,white?.93:.56,.29,0,s*.59,s*.26,'YXZ');
      block(head,ink,s*3.31,20.24,19.43,.25,.68,.23,0,s*.59,s*.26,'YXZ');
      block(head,light,s*2.88,21.54,18.78,3.88,white?.72:1.26,1.18,0,s*.55,s*.32,'YXZ');
      for(let k=0;k<3;k++){
        const x=s*(4.17-k*.31),y=19-k*1.04;
        sweep(head,k%2?coat:ivory,[[x*1.41,y-2.25,12.23-k,.12,.13],[x,y-.2,15.16-k,1.1,2.29],[x*.78,y+1.61,15.51-k,1.12,1.44]]);
      }
      for(let k=0;k<4;k++){
        const x=s*(4.54-k*.17),y=19.4-1.89*k;
        sweep(neck,k%2?light:coat,[[x*1.33,y-3.24,white?4.35:3.33,.12,.15],[x,y-.67,7.84,1.51,3.1],[x*.73,y+2.13,9.4,1.51,2.89]]);
      }
      // Broken moon over the brow; contrasting carved fur inside the cheek.
      line(head,accent,[s*.34,21.32,19.31],[s*1.27,22.33,18.67],.48,.47);
      line(head,accent,[s*1.27,22.33,18.67],[s*.93,23.34,17.26],.47,.48);
      line(head,white?shadow:ivory,[s*3.45,19.37,18.83],[s*4.44,18.17,16.48],.46,.61);
    }
    const h=white?13:9.6;
    sweep(tail,coat,[[0,h+1.12,-26.73,.14,.14],[0,h,-24.23,1.38,1.28,cream],[0,h,-21.3,2,2.03,ivory],
      [0,h+1.39,-17.48,2.35,2.49],[0,15.58,-13.53,2.18,2.19],[0,16.2,-10.49,1.55,1.46]],'z');
  }

  boxGeom.dispose();
  const g=new T.BufferGeometry();
  for(const [key,data] of [['position',pos],['normal',nor],['color',rgb],['skinWeight',weight]])g.setAttribute(key,new T.Float32BufferAttribute(data,key==='skinWeight'?4:3));
  g.setAttribute('skinIndex',new T.Uint16BufferAttribute(skin,4));g.setIndex(indices);
  const material=new T.MeshStandardMaterial({vertexColors:true,roughness:.88});
  const mesh=new T.SkinnedMesh(g,material);mesh.name=kind+'_voxel';root.add(mesh);
  root.updateMatrixWorld(true);const skeleton=new T.Skeleton(rig);mesh.bind(skeleton);mesh.castShadow=true;mesh.frustumCulled=false;
  function update(t,action='idle'){
    const run=action==='run', attack=action==='attack', a=run?Math.sin(t*10):0, strike=attack?Math.pow(Math.max(0,Math.sin(t*4)),3):0;
    bones.Chest.rotation.x=.017*Math.sin(t*2.4)-.05*strike;
    bones.Neck.rotation.x=.04*Math.cos(t*2.4)+strike*(ox?.32:deer?-.23:.21);
    bones.Head.rotation.y=.075*Math.sin(t*1.71);
    bones.Tail.rotation.y=(ox?.2:.28)*Math.sin(4*t);
    bones.Tail.rotation.x=run?-.2:.035*Math.cos(2*t);
    for(const [hip,knee,ankle,sign] of legs){
      rig[hip].rotation.x=sign*a*.41;
      rig[knee].rotation.x=-.32*Math.max(0,sign*a);
      const up=rig[hip].rotation.x, low=up+rig[knee].rotation.x;
      rig[ankle].rotation.x=-low;
      // Keep rigid soles above the stage even while the hind knee folds.
      const dy=(origins[knee][1]-H)*Math.cos(up)-(origins[knee][2]-origins[hip][2])*Math.sin(up)
         +(3-origins[knee][1])*Math.cos(low)-(origins[ankle][2]-origins[knee][2])*Math.sin(low);
      rig[hip].position.y=Math.max(H,3-dy)*unit;
    }
  }
  return {root,mesh,bones,update,dispose(){root.removeFromParent();g.dispose();material.dispose();skeleton.dispose();}};
}
