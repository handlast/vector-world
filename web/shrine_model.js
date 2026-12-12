import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { attachShrineFormation, makeShrineFog } from "./shrine_formation.js";

// Local origin: centre of the support plane. Model detail stays in nine opaque
// batches; all four faces share the same world-space reveal and footing.
export function makeShrine(){
  const group=new THREE.Group(), body=new THREE.Group();
  group.name="domain-malevolent-shrine"; body.name="open-shrine-building";
  const palette=[0x332531,0x753125,0xaf4835,0x383945,0xc79157,0xe5d2a3,0xf5b78a,0x10030a,0xac3544];
  const buckets=palette.map(()=>[]);
  const [stone,wood,lacquer,tile,bronze,bone,light,black,gum]=palette.map((_,i)=>i);
  const TAU=Math.PI*2;

  function add(geo,material){
    const g=geo.index?geo.toNonIndexed():geo;
    g.deleteAttribute("uv");
    buckets[material].push(g);
    if(g!==geo)geo.dispose();
  }
  function surface(pts,material){
    const g=new THREE.BufferGeometry();
    g.setAttribute("position",new THREE.Float32BufferAttribute(pts,3));
    g.computeVertexNormals();
    add(g,material);
  }
  function panel(dst,a,b,c,d){
    dst.push(...a,...b,...c,...a,...c,...d);
  }
  // Parallel-transport the section along a bent horn or rib. In particular,
  // a change in yaw must not twist the slimmer end of a horn inside out.
  function tube(path,radii,m,sides=6){
    const p=path.map(a=>new THREE.Vector3(...a)), verts=[];
    let prev, u;
    for(let i=0;i<p.length;i++){
      const dir=p[Math.min(p.length-1,i+1)].clone().sub(p[Math.max(0,i-1)]).normalize();
      u ??= Math.abs(dir.y)<.92 ? new THREE.Vector3(0,1,0) : new THREE.Vector3(1,0,0);
      u.addScaledVector(dir,-u.dot(dir)).normalize();
      const v=dir.clone().cross(u);
      const ring=Array.from({length:sides},(_,j)=>p[i].clone()
        .addScaledVector(u,radii[i]*Math.cos(j*TAU/sides))
        .addScaledVector(v,radii[i]*Math.sin(j*TAU/sides)).toArray());
      if(prev) for(let j=0;j<sides;j++){
        const k=(j+1)%sides;
        panel(verts,prev[j],prev[k],ring[k],ring[j]);
      }
      prev=ring;
    }
    surface(verts,m);
  }

  // All dimensions in a face frame: +x along the eave, +z out of the throat.
  function frame(yaw){
    const co=Math.cos(yaw),si=Math.sin(yaw);
    const at=(x,y,z)=>[co*x+si*z,y,co*z-si*x];
    const place=(g,m,x,y,z)=>add(g.rotateY(yaw).translate(...at(x,y,z)),m);
    const box=(x,y,z,w,h,d,m)=>place(new THREE.BoxGeometry(w,h,d),m,x,y,z);
    const arc=(points,radii,m,n)=>tube(points.map(p=>at(...p)),radii,m,n);
    return {at,place,box,arc};
  }
  const base=frame(0);
  base.box(0,.28,0,10,.56,7.4,stone);
  base.box(0,.68,0,9.34,.32,6.9,wood);
  base.box(0,.88,0,9.58,.12,7.14,bronze);
  for(const x of [-3.52,3.52])for(const z of [-2.74,2.74]){
    base.place(new THREE.CylinderGeometry(.29,.36,4.5,10),lacquer,x,3.18,z);
    base.box(x,1.16,z,.93,.45,.93,stone);
    for(const y of [1.44,4.92])base.box(x,y,z,.78,.14,.78,bronze);
    base.box(x,5.23,z,.98,.44,.98,wood);
  }

  // One continuous rolled lip, with receding cheeks and a dark, recessed
  // throat rather than a flat mask. The tongue sits behind the lower teeth.
  function maw({at,place,arc,box},z,w){
    const center=3.06,h=2.09;
    const sq=t=>Math.sign(t)*Math.pow(Math.abs(t),.59);
    function ring(i,scale,depth){
      const a=TAU*i/36, y=sq(Math.sin(a)),x=sq(Math.cos(a));
      return at(w*scale*x*(1+.055*y),center+h*scale*y,z+depth-.29*x*x-.12*y);
    }
    const bands=[[1.09,-.53,stone],[1.07,.08,wood],[1,.33,stone],[.93,.41,gum],
      [.85,.30,gum],[.78,-.14,wood],[.64,-.72,black]];
    for(let k=1;k<bands.length;k++){
      const a=bands[k-1],b=bands[k],verts=[];
      for(let i=0;i<36;i++){
        const p=ring(i,...a),q=ring(i+1,...a),r=ring(i+1,...b);
        panel(verts,p,q,r,ring(i,...b));
      }
      surface(verts,b[2]);
    }
    // Opaque cap slightly inside the last band. No fan of coplanar triangles
    // at the throat: even in the far camera no sky shows through the mouth.
    box(0,center,z-.72,w*1.63,h*1.63,.64,black);
    for(const side of [-1,1])for(let i=-4;i<=4;i++){
      const u=i/4.9, s=Math.abs(u),canine=Math.abs(i)===3;
      const height=(side===1 ? .48 : .37)+(canine ? .25 : 0)-.11*s*s;
      const R=w*(canine ? .099 : .108);
      // Flat incisor faces, narrower tips, longer canines set back in the corners.
      const tooth=new THREE.CylinderGeometry(canine ? .012 : R*.83,R,height,6)
        .scale(1,.99,.73).rotateZ((side===1?Math.PI:0)-side*u*.36);
      place(tooth,bone,u*w,
        center+side*(h*(.92-.42*s**4)-height*.45),z+.245-.32*s*s-.11*side);
    }
    place(new THREE.SphereGeometry(1,16,8).scale(.64*w,.27,.68).rotateX(-.16),
      gum,0,1.67,z-.08);
    arc([[-.49*w,1.65,z+.17],[0,1.78,z+.31],[.49*w,1.65,z+.17]],[.06,.12,.06],gum);
  }

  function brackets({box,place,arc},w,z){
    for(let i=0;i<3;i++){
      const width=w+.36+i*.66, y=5.51+i*.39, d=z+i*.53;
      box(0,y,d,width*2,.26,.45,i===1?lacquer:wood);
      box(0,y+.115,d+.22,width*2,.055,.05,bronze);
      const count=Math.round(width/.88);
      for(let j=-count;j<=count;j++){
        const x=j*width/count;
        box(x,y+.18,d,.31,.25,.99,wood);
        box(x,y+.18,d+.51,.28,.23,.07,i===2?bronze:lacquer);
      }
    }
    {
      const x=w+2.45,d=z+1.96;
      arc([[x,7.36,d],[x,6.25,d]],[.024,.024],bronze,4);
      place(new THREE.IcosahedronGeometry(.16,0),light,x,6.18,d);
      box(x,6.34,d,.32,.08,.32,bronze);
    }
  }

  // Broad single hip roof. Each tile rib follows the same curved slope as
  // the field. A pierced triangular gable and inward hooks break the skyline.
  function roof({at,arc,box},w,d,ridgeW,ridgeD){
    const slope=(x,t)=>[x*THREE.MathUtils.lerp(w,ridgeW,t),
      6.68+.87*Math.abs(x)**4*(1-t)**2+2.15*t**1.65,THREE.MathUtils.lerp(d,ridgeD,t)];
    const verts=[],edge=[];
    for(let i=0;i<24;i++){
      const x=i/12-1,x1=(i+1)/12-1;
      const p=(u,t)=>at(...slope(u,t));
      for(let j=0;j<5;j++)panel(verts,p(x,j/5),p(x1,j/5),p(x1,(j+1)/5),p(x,(j+1)/5));
      const low=u=>{const pt=p(u,0);pt[1]-=.19;return pt;};
      panel(edge,low(x),low(x1),p(x1,0),p(x,0));
      arc([0,.25,.55,1].map(t=>slope(x,t)),[.095,.083,.065,.04],stone,5);
    }
    surface(verts,tile); surface(edge,bronze);
    const gable=d-.33;
    surface([...at(-2.12,6.76,gable),...at(2.12,6.76,gable),...at(0,8.26,gable)],wood);
    for(let j=-4;j<=4;j++){
      const height=.95-Math.abs(j)*.17;
      box(j*.29,6.83+height/2,gable+.04,.14,height,.1,bronze);
    }
    for(const s of [-1,1]){
      arc([[0,8.34,gable],[s*1,7.52,gable+.09],[s*2.25,6.83,gable+.22]],
        [.16,.18,.11],tile);
      for(let i=0;i<2;i++){
        const x=s*w*(.39+i*.26), sign=i===0?-1:1;
        const h=i===0?2.53:1.58;
        const a=[x,6.7,d-1.23],b=[x+s*.31,7.04+h*.44,d-1.1];
        const tip=[x+s*sign*1.24,7.04+h,d-.84];
        arc([a,b,[x+s*(.27+sign*.24),7.04+h*.77,d-.98],tip],[.42,.30,.15,.008],bone,8);
        arc([a,b],[.46,.32],bronze,8);
      }
    }
  }
  for(let i=0;i<4;i++){
    const face=frame(i*Math.PI/2),flank=i%2===1;
    maw(face,flank?3.64:2.88,flank?2.02:2.47);
    brackets(face,flank?2.74:3.52,flank?3.52:2.74);
    if(flank)roof(face,5.38,6.28,.65,1.78);
    else roof(face,6.28,5.38,1.78,.65);
  }
  base.box(0,8.83,0,3.7,.23,1.46,tile);
  base.box(0,9.02,0,4.2,.19,.46,bronze);

  // Oxen are grounded below the four mouths. The paired gaps below each
  // temple and the narrow nasal bridge must still read in three-quarter view.
  function ox(x,z,yaw,size){
    const {at}=frame(yaw);
    const point=([dx,y,dz])=>{
      const p=at(dx*size,y*size,dz*size);p[0]+=x;p[2]+=z;return p;
    };
    const relief=(p,s,c)=>add(new THREE.IcosahedronGeometry(size,c===black?0:1).scale(...s)
      .rotateX(.45).rotateY(yaw).translate(...point(p)),c);
    relief([0,.59,0],[.62,.43,.43],bone);
    relief([0,.39,.52],[.26,.24,.63],bone);
    for(const s of [-1,1]){
      relief([s*.32,.62,.32],[.18,.16,.115],black);
      relief([s*.095,.20,1.055],[.061,.07,.075],black);
      tube([[s*.46,.74,0],[s*.91,.85,.08],[s*1.28,1.22,.17],[s*1.33,1.64,.35]].map(point),
        [.2,.155,.079,.012].map(r=>r*size),bone);
      tube([[s*.30,.82,.2],[s*.56,.69,.23],[s*.47,.36,.52],[s*.17,.25,.74]].map(point),
        [.12,.11,.07,.04].map(r=>r*size),bone);
    }
  }
  for(const s of [-1,1]){
    ox(s*3.42,4.18,-s*.44,1.17);
    ox(-s*3.42,-4.18,Math.PI-s*.44,1.17);
    ox(s*5.36,.51,s*1.41,1.01);
    for(let i=0;i<4;i++){
      const x=s*(5.1+.31*Math.sin(i)),z=2.85-i*1.91;
      base.arc([[x,.22,z],[x+s*.51,.66,z+.13],[x+s*.51,1.06,z],[x+s*.22,1.43,z-.2]],
        [.19,.22,.12,.008],bone);
    }
  }
  // Low stacks of sun-bleached vertebrae and femurs link each cranium to
  // the plinth. Never grow ribs across the mouth or over the approach.
  for(let i=0;i<4;i++){
    const {arc,place}=frame(i*Math.PI/2);
    const flank=i%2===1, d=flank?5.13:3.86;
    for(const s of [-1,1]){
      const x=s*2.28;
      for(let j=0;j<3;j++){
        const y=.27+.22*j, z=d+.11*j, reach=.96-.17*j;
        arc([[x-s*reach,y-.08,z],[x,y,z+.26],[x+s*reach,y+.18,z+.03]],
          [.14,.11,.14],bone);
        for(const end of [-1,1])place(new THREE.IcosahedronGeometry(.24,0)
          .scale(1,.83,1.23),bone,x+s*reach*end,y+.12*end+.075,z+.04);
      }
      for(let j=0;j<4;j++){
        const dx=x+s*(j-1)*.33;
        arc([[dx,.23,d+.36],[dx+.15,.63,d+.31],[dx+.1,.84,d+.12],[dx,.91,d-.24]],
          [.097,.105,.067,.026],bone,5);
      }
    }
  }
  buckets.forEach((geos,i)=>{
    const merged=mergeGeometries(geos,false);
    const normal=merged.getAttribute('normal'),color=new Float32Array(normal.count*3);
    for(let v=0;v<normal.count;v++){
      const shade=.76+.24*Math.max(0,normal.getX(v)*-.43+normal.getY(v)*.72+normal.getZ(v)*.53);
      color.set([shade,shade*.975,shade*.955],v*3);
    }
    merged.setAttribute('color',new THREE.BufferAttribute(color,3));
    // Wood, lacquer, enamel and the gums catch a moving highlight at
    // different widths. Rough bone variation is baked once per vertex.
    const gloss = [6,24,42,72,36,20,14,5,88][i];
    const specular = [0x211923,0x773531,0xa55143,0x655566,0xb59972,0xb3a48d,0x957051,0x030102,0xb24f51][i];
    const mat=new THREE.MeshPhongMaterial({color:palette[i],specular,shininess:gloss,
      vertexColors:true,side:THREE.DoubleSide});
    if(i===bone){mat.emissive.setHex(0x5e4e3a);mat.emissiveIntensity=.65;}
    if(i===light){mat.emissive.setHex(0xf4974c);mat.emissiveIntensity=.5;}
    const batch=new THREE.Mesh(merged,mat);
    if(i===black)batch.name="shrine-recesses";
    if(i===bone)batch.name="shrine-carved-bone";
    if(i===gum)batch.name="shrine-four-maws";
    body.add(batch);geos.forEach(g=>g.dispose());
  });
  const fog=makeShrineFog(); attachShrineFormation(body);
  body.visible=false;
  group.add(body,fog);group.userData.body=body;group.userData.fog=fog;return group;
}
