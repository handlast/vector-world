// Original storm raptor and river python. +Y up / +Z forward, metres.
// Rigid weights keep the planar plumage and scale plates readable at game scale.
export function createFlier(T, kind) {
  if (!['nue','great_serpent'].includes(kind)) throw new RangeError(kind);
  const root=new T.Group(); root.name=kind;
  const bones={}, joints=[], offsets=[], points=[], colours=[], ids=[], weights=[], faces=[];
  const V=(...a)=>new T.Vector3(...a), mix=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
  function joint(name,pos,parent) {
    const bone=new T.Bone(); bone.name=name;
    bone.position.copy(V(...pos));if(parent)bone.position.sub(offsets[parent.name]);
    offsets[name]=V(...pos);bones[name]=bone; joints.push(bone);
    (parent||root).add(bone);return bone;
  }
  const base=joint('Root',[0,0,0]);
  function polygon(b,p,c) {
    const i=points.length/3, color=new T.Color(c), id=joints.indexOf(b);
    for(const v of p){points.push(...v);colours.push(...color.toArray());ids.push(id,0,0,0);weights.push(1,0,0,0);}
    for(let n=2;n<p.length;n++)faces.push(i,i+n-1,i+n);
  }
  // A chamfered, tapered block between authored endpoints; guide sets width.
  function beam(b,p,q,w,h,c,end=1,guide=[1,0,0],ch=.39) {
    const axis=V(...q).sub(V(...p)).normalize(), a=V(...guide);
    if(Math.abs(a.dot(axis))>.985)a.set(0,0,1);
    const up=axis.clone().cross(a).normalize(),side=up.clone().cross(axis).normalize();
    function ring(o,k) {
      return [[1,ch],[ch,1],[-ch,1],[-1,ch],[-1,-ch],[-ch,-1],[ch,-1],[1,-ch]]
        .map(([x,y])=>V(...o).addScaledVector(side,w*k*x/2).addScaledVector(up,h*k*y/2).toArray());
    }
    const r=ring(p,1),s=ring(q,end);
    polygon(b,r.slice().reverse(),c);polygon(b,s,c);
    for(let i=0;i<8;i++){const j=(i+1)%8;polygon(b,[r[i],r[j],s[j],s[i]],c);}
  }
  const rod=(b,a,z,w,c,k=1)=>beam(b,a,z,w,w,c,k,Math.abs(a[0]-z[0])>.6*w?[0,0,1]:[1,0,0]);
  let animate;
  if(kind==='nue') {
    // A great nocturnal raptor: two heart-shaped facial plates inside a deep mantle.
    const ink=0x1f1826, bark=0x402332, umber=0x622c2b, russet=0x9d3f2a,
      red=0xb75633, bronze=0xc07b47, flax=0xe5ba81, bone=0xffe9c6, ivory=0xfff5e4;
    const body=joint('Breast',[0,1.76,0],base), head=joint('Head',[0,2.03,.533],body);
    const tail=joint('Tail',[0,1.68,-.68],body), wings=[];
    beam(body,[0,1.57,-1.35],[0,1.73,.185],.56,.58,bark,2.58);
    beam(body,[0,1.74,.08],[0,1.77,.89],1.524,1.52,umber,.82);
    beam(body,[0,1.49,.249],[0,1.13,.78],1.27,.98,bark,.52);
    beam(head,[0,2.151,.16],[0,2.18,.94],1.39,1.40,umber,1.20);
    beam(head,[0,2.167,.79],[0,2.123,1.224],1.74,1.758,bark,.897);
    // Curved and blunt-tipped remiges: depth and camber, not a flat fan of spikes.
    function plume(b,a,e,w,h,c,band,guide=[0,0,1],bend=0){
      const at=t=>{const v=mix(a,e,t);v[1]+=Math.sin(Math.PI*t)*bend;return v;};
      const slab=(t,u,wa,wb,color)=>beam(b,at(t),at(u),w*wa,h*wa,color,wb/wa,guide,.6);
      slab(0,.49,.69,1,c);
      slab(.483,.655,.997,.93,band||c);
      slab(.648,.905,.945,.689,c);
      slab(.897,1,.707,.252,c);
    }
    for(let j=-3;j<=3;j++){
      plume(tail,[.066*j,1.66,-.705],[.305*j,1.17+.088*Math.abs(j),-2.414+.139*Math.abs(j)],.382,.14,j%2?bark:ink,bronze,[1,0,0],.166);
    }
    // Hand cut two-layer mask: labelled winding keeps both halves solid from behind.
    function plate(b,poly,back,front,edge,c){
      let shape=poly.slice();
      if(shape.reduce((sum,[x,y],i)=>{let [a,h]=shape[(i+1)%shape.length];return sum+x*h-y*a},0)<0)shape.reverse();
      const backV=shape.map(([x,y])=>[x,y,back]);
      const frontV=shape.map(([x,y])=>[x,y,front-.157*Math.abs(x)]);
      polygon(b,backV.slice().reverse(),edge);
      polygon(b,frontV,c);
      for(let j=0;j<shape.length;j++){const n=(j+1)%shape.length;polygon(b,[backV[j],backV[n],frontV[n],frontV[j]],edge);}
    }
    // Layered plastron and split black bill.
    beam(head,[0,2.296,1.414],[0,1.927,1.578],.124,.248,flax,1.29);
    beam(head,[0,1.983,1.569],[0,1.664,1.564],.184,.217,ink,.16);
    beam(head,[0,1.819,1.376],[0,1.653,1.445],.251,.188,bark,.31);
    for(const s of [-1,1]){
      const side=s>0?'L':'R', P=(x,y,z)=>[s*x,y,z], mask=(poly,q,r,edge,c)=>plate(head,poly.map(([x,y])=>[s*x,y]),q,r,edge,c);
      for(let j=0;j<7;j++){
        const a=.37*j-.774, x=.61*Math.cos(a), y=2.171+.58*Math.sin(a);
        const w=.909+.107*Math.sin(j*2), e=P(w*Math.cos(a),2.108+(w+.113)*Math.sin(a),.544-.051*j);
        beam(head,P(x*.894,y,1.053),e,.389,.368,[umber,russet,red][j%3],.249,[0,1,0]);
      }
      // Silhouette shoulder shroud, tall ear tufts, and temple combs.
      beam(head,P(.409,2.675,.746),P(1.026,3.201,.046),.341,.381,bark,.078);
      beam(head,P(.497,2.654,.857),P(1.043,3.082,.211),.224,.332,red,.112);
      beam(head,P(.647,2.456,.831),P(1.159,2.847,.297),.277,.317,russet,.092);
      mask([[-.013,2.648],[.262,2.804],[.582,2.759],[.829,2.542],[.834,2.207],[.692,1.932],[.321,1.562],[-.014,1.347]],1.027,1.385,ink,bronze);
      mask([[0,2.557],[.268,2.731],[.543,2.702],[.77,2.489],[.775,2.248],[.641,1.965],[.318,1.658],[0,1.411]],1.077,1.420,flax,bone);
      mask([[.031,2.528],[.266,2.687],[.541,2.629],[.679,2.478],[.631,2.415],[.298,2.433],[.079,2.341]],1.202,1.441,bone,ivory);
      mask([[.095,2.253],[.231,2.413],[.457,2.451],[.592,2.353],[.562,2.131],[.372,2.017],[.204,2.082]],1.245,1.454,umber,ink);
      // Recessed pupil, thin amber iris and pin-light stay on the sloping mask.
      const disc=(x,y,r,depth,col)=>mask(Array.from({length:12},(_,i)=>{
        const a=i*Math.PI/6;return [x+r*Math.cos(a),y+r*Math.sin(a)];
      }),depth-.015,depth,ink,col);
      disc(.351,2.237,.137,1.476,0xe47c42);
      disc(.351,2.237,.108,1.497,ivory);
      disc(.351,2.237,.077,1.519,0x110d18);
      disc(.374,2.266,.021,1.542,ivory);
      // Broken mane follows the facial disc rather than the wing skeleton.
      for(let j=0;j<8;j++){
        const a=-1.211+j*.366, x=Math.cos(a), y=Math.sin(a);
        const d=1.131+.103*Math.sin(j*1.9);
        beam(head,P(.715*x,2.176+.721*y,1.094),P(d*x,2.107+d*y,.687+.17*y),
          .231+.073*Math.abs(y),.261,[red,russet,umber,bronze][j%4],.103,[0,0,1]);
      }
      for(let i=0;i<4;i++){
        const x=.084+.111*i;
        beam(head,P(x,1.406+x*.85,1.142),P(x*1.56,1.018+x*.65+.057*Math.sin(i*3),1.018),
          .18,.194,[bronze,red,russet,umber][i],.049);
      }
      mask([[.429,2.031],[.534,2.077],[.269,1.692]],1.228,1.439,flax,umber);
      mask([[.596,2.019],[.701,2.169],[.656,1.983],[.529,1.858]],1.196,1.439,flax,bark);
      mask([[0,2.591],[.082,2.527],[0,2.322]],1.298,1.463,bronze,russet);
      for(let j=0;j<5;j++){
        const x=.106+.153*j;
        beam(body,P(x,1.777-.048*j,.917-.056*j),P(x*1.26,.757+.116*j,.545-.139*j),.299,.319,[bronze,russet,red,umber,bark][j],.109);
        beam(body,P(.487+.113*j,2.045,.772-.052*j),P(.723+.168*j,1.276+.097*j,.074-.137*j),.431,.32,j%2?russet:umber,.087);
      }
      const shoulder=joint('Shoulder_'+side,P(.468,1.913,.001),body);
      const elbow=joint('Elbow_'+side,P(1.682,2.43,.093),shoulder);
      const wrist=joint('WingTip_'+side,P(2.589,2.626,.575),elbow);
      wings.push({s,shoulder,elbow,wrist});
      // Different sweep, rake and termination for every primary.
      const outer=[
        [4.368,3.173,.785],[4.644,3.089,.391],[4.769,2.915,-.078],
        [4.699,2.65,-.452],[4.461,2.381,-.977],[4.21,2.098,-1.344],
        [3.923,1.893,-1.68],[3.523,1.614,-1.946],[3.132,1.514,-2.085]
      ];
      for(let j=0;j<outer.length;j++){
        const a=P(2.268-j*.048,2.573-.078*j,.621-.119*j);
        plume(wrist,a,P(...outer[j]),.673-.014*j,.167,[ink,bark,0x2c1d2a][j%3],j%3?umber:russet,[0,.52,1],.225+.063*Math.cos(j));
      }
      for(let j=0;j<9;j++){
        const x=.399+j*.21,b=x<1.423?shoulder:elbow;
        const a=P(x,1.861+.291*x,.128+.151*x);
        plume(b,a,P(.338+x*1.301,1.052+.156*x+.069*Math.cos(j),-1.298-.378*x),.512,.184,j%2?bark:ink,umber,[1,0,0],.15);
        plume(b,P(x,1.988+.286*x,.34+.14*x),P(x+.871,1.287+.181*x,-.796-.175*x),.443,.237,j%2?russet:umber,j%2?red:bronze,[1,0,0],.061);
      }
      beam(shoulder,P(.313,1.92,.14),P(1.806,2.38,.395),.897,.762,umber,.777,[0,0,1]);
      beam(elbow,P(1.524,2.319,.294),P(2.847,2.728,.695),.746,.583,russet,.536,[0,0,1]);
      beam(wrist,P(2.423,2.548,.535),P(3.586,2.983,.771),.628,.416,bark,.134,[0,0,1]);
      for(let j=0;j<7;j++){
        const x=.746+.304*j,b=x<1.49?shoulder:x<2.241?elbow:wrist;
        plume(b,P(x,2.181+.251*x,.477+.136*x),P(x+.853,1.729+.161*x,-.163-.046*x),.463,.252,[red,russet,umber][j%3],j%3?russet:bronze,[1,0,0],.07);
        beam(b,P(x,1.903+.239*x,.534+.11*x),P(x+.71,1.47+.211*x,.123),.319,.219,j%2?umber:russet,.128,[1,0,0]);
      }
      const leg=joint('Leg_'+side,P(.331,1.322,.034),body);
      beam(leg,P(.341,1.369,.169),P(.491,.798,-.24),.512,.579,umber,.704);
      beam(leg,P(.474,.871,-.179),P(.534,.548,.331),.264,.278,bark,.709);
      beam(leg,P(.529,.57,.267),P(.534,.5,.541),.264,.201,bronze,.946);
      for(let k=-1;k<=1;k++){
        const tip=P(.537+.149*k,.464,.826-.11*Math.abs(k));
        rod(leg,P(.528,.504,.423),tip,.108,bronze,.851);
        rod(leg,tip,P(.536+.155*k,.288,.816-.086*Math.abs(k)),.112,ink,.543);
        rod(leg,P(.536+.155*k,.288,.816-.086*Math.abs(k)),P(.531+.157*k,.263,.698-.079*Math.abs(k)),.072,ink,.067);
      }
    }
    animate=(t,active)=>{
      const phase=t*(active?7.13:3.181);
      body.position.y=1.76+.089*Math.sin(phase-.86);
      body.rotation.x=.051*Math.cos(phase)+(active?.115:0);
      head.rotation.y=.26*Math.sin(t*1.11);head.rotation.x=-.96*body.rotation.x;
      head.rotation.z=.097*Math.sin(t*1.8+.56);
      tail.rotation.x=.113*Math.sin(phase-.81);
      for(const {s,shoulder,elbow,wrist} of wings){
        shoulder.rotation.z=s*(active?.373:.143)*Math.sin(phase);
        elbow.rotation.z=s*(active?.239:.102)*Math.sin(phase-.71);
        wrist.rotation.z=s*(active?.144:.071)*Math.sin(phase-1.29);
      }
    };
  } else {
    const pearl=0xfaf5ed, frost=0xd9e0e2, deep=0x647180,
      jadeBlack=0x191827, flesh=0x73263c, amber=0xd4572e;
    // The same centres drive skin shells and axial joints. The leading coil lies flat.
    const path=[
      [-2.19,.072,-.89],[-1.71,.11,-1.23],[-1.2,.157,-1.07],[-1.42,.222,-.478],
      [-1.71,.266,.13],[-1.552,.289,.729],[-.741,.30,1.087],[.222,.31,1.168],
      [1.187,.315,.912],[1.691,.322,.34],[1.641,.33,-.483],[1.039,.344,-1.163],
      [.05,.35,-1.361],[-.811,.361,-1.016],[-.984,.425,-.282],[-.59,.579,.297],
      [.143,.676,.509],[.749,.871,.198],[.838,1.228,-.303],[.536,1.599,-.555],
      [.046,1.869,-.539],[-.417,2.123,-.382],[-.589,2.536,-.277],[-.531,2.934,-.225],
      [-.243,3.184,-.068],[.018,3.252,.326]
    ];
    const radii=[.025,.079,.139,.197,.246,.271,.289,.301,.309,.321,.326,.331,.347,.35,.349,.347,.344,.341,.337,.329,.321,.302,.294,.285,.278,.272];
    let parent=base;
    const spine=[];
    // Shared ring positions and weights at both ends of every section. Parallel
    // transport keeps the belly stripe coherent going from the coils to the neck.
    for(let j=1;j<path.length;j++){
      parent=joint('Spine_'+String(j).padStart(2,'0'),path[j-1],parent);
      spine.push(parent);
    }
    const curve=new T.CatmullRomCurve3(path.map(p=>V(...p)));
    let dorsal=V(0,1,0),prev,prevId;
    const runs=(path.length-1)*3;
    for(let j=0;j<=runs;j++){
      const u=j/runs,idx=Math.min(path.length-2,Math.floor(j/3)),k=j/3-idx;
      const center=curve.getPoint(u), forward=curve.getTangent(u);
      const side=dorsal.clone().cross(forward).normalize();
      dorsal=forward.clone().cross(side).normalize();
      const r=(radii[idx]+(radii[idx+1]-radii[idx])*k)*(1+.038*Math.sin(u*72));
      if(j<48)center.y=Math.max(center.y,r+.002);
      const ring=Array.from({length:16},(_,i)=>{
        const a=i*Math.PI/8;
        return center.clone().addScaledVector(side,r*Math.cos(a)*1.05)
          .addScaledVector(dorsal,r*Math.sin(a)*.979).toArray();
      });
      const id=joints.indexOf(spine[Math.min(spine.length-1,Math.round(j/3))]);
      if(prev)for(let i=0;i<16;i++){
        const next=(i+1)%16;
        const scales=[0xe1e6e9,0xe5e8ea,0xeef1f1,0xf2f4f7,0xf2f4f7,0xeef1f1,0xe5e8ea,0xe1e6e9];
        const color=i<8 ? (j%6===0&&i>1&&i<6 ? 0xdce1e5:scales[i])
          : (j%2===0?0xe0d6c9:0xf4ede0);
        polygon(spine[idx],[prev[i],prev[next],ring[next],ring[i]],color);
        const off=ids.length-16;
        ids[off]=ids[off+4]=prevId;ids[off+8]=ids[off+12]=id;
      }
      if(j===0)polygon(spine[0],ring.slice().reverse(),pearl);
      if(j===runs)polygon(spine.at(-1),ring,pearl);
      prev=ring;prevId=id;
    }
    const head=joint('Head',path.at(-1),parent),jaw=joint('Jaw',[.012,3.184,.372],head);
    beam(head,[0,3.291,.144],[0,3.259,.766],.588,.501,frost,1.46);
    beam(head,[0,3.258,.708],[0,3.167,1.327],.882,.454,pearl,.721);
    beam(head,[0,3.206,.404],[0,3.063,1.257],.612,.183,jadeBlack,.81);
    beam(head,[0,3.165,.512],[0,3.016,1.254],.547,.139,flesh,.723);
    beam(jaw,[0,3.109,.38],[0,3.089,1.247],.68,.183,frost,.783);
    beam(jaw,[0,3.166,.476],[0,3.158,1.261],.586,.124,flesh,.786);
    beam(jaw,[0,3.172,.964],[0,3.244,1.533],.151,.059,0xea3a60,.39);
    for(const s of [-1,1]){
      const P=(x,y,z)=>[s*x,y,z];
      beam(head,P(.368,3.282,.596),P(.295,3.291,1.037),.233,.211,jadeBlack,.78);
      beam(head,P(.446,3.311,.757),P(.352,3.285,.996),.092,.134,amber,.692);
      beam(head,P(.451,3.372,.835),P(.415,3.235,.875),.045,.052,jadeBlack,.55,[1,0,0]);
      beam(head,P(.423,3.384,.474),P(.252,3.326,1.12),.159,.126,pearl,.681);
      beam(head,P(.271,3.306,.388),P(.475,3.184,.633),.174,.206,deep,.342);
      beam(head,P(.145,3.216,1.336),P(.221,3.243,1.317),.067,.051,jadeBlack,.68,[0,1,0]);
      beam(head,P(.218,3.113,1.128),P(.207,2.899,1.082),.124,.121,0xfffbeb,.58);
      beam(head,P(.207,2.904,1.082),P(.182,2.794,.987),.075,.073,0xfffbeb,.068);
      beam(head,P(.281,3.158,1.261),P(.415,3.168,.623),.072,.079,0xbcb5b1,1.27);
      beam(jaw,P(.275,3.131,1.118),P(.341,3.116,.505),.076,.125,pearl,1.26);
      beam(jaw,P(.016,3.242,1.518),P(.112,3.28,1.763),.048,.039,0xf62956,.064);
      for(let i=0;i<3;i++) {
        beam(head,P(.26+.022*i,3.17,.895-.111*i),P(.245+.014*i,3.014,.862-.11*i),.074,.076,pearl,.086);
        beam(jaw,P(.242,3.164,.985-.137*i),P(.241,3.261,1.012-.137*i),.052,.061,pearl,.065);
      }
    }
    beam(head,[0,3.558,.567],[0,3.373,1.21],.294,.096,pearl,.44);
    animate=(t,active)=>{
      const strike=active?Math.pow(.5+.5*Math.sin(t*4.4),4):0;
      for(let j=16;j<spine.length;j++){
        spine[j].rotation.y=.025*Math.sin(t*1.63-j*.37);
        spine[j].rotation.z=.018*Math.cos(t*1.29-j*.16);
        spine[j].rotation.x=(j<21?.118:-.083)*strike;
      }
      head.rotation.y=.123*Math.sin(2*t);head.rotation.x=.046*Math.sin(t*1.4)-.098*strike;
      jaw.rotation.x=.497+.082*Math.sin(t*1.96)+.412*strike;
    };
  }
  const geo=new T.BufferGeometry();
  geo.setAttribute('position',new T.Float32BufferAttribute(points,3));
  geo.setAttribute('color',new T.Float32BufferAttribute(colours,3));
  geo.setAttribute('skinIndex',new T.Uint16BufferAttribute(ids,4));
  geo.setAttribute('skinWeight',new T.Float32BufferAttribute(weights,4));
  geo.setIndex(faces);geo.computeVertexNormals();
  const material=new T.MeshStandardMaterial({vertexColors:true,roughness:.78,metalness:.028,flatShading:true});
  const mesh=new T.SkinnedMesh(geo,material);mesh.name=kind+'_skin';root.add(mesh);
  root.updateMatrixWorld(true);
  const skeleton=new T.Skeleton(joints);mesh.bind(skeleton);mesh.castShadow=true;mesh.frustumCulled=false;
  function update(t,action='idle'){animate(t,action!=='idle');root.updateMatrixWorld(true);}
  function dispose(){skeleton.dispose();geo.dispose();material.dispose();}
  update(0);
  return {root,mesh,bones,update,dispose};
}

