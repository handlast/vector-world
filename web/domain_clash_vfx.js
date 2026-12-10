import * as THREE from "three";
import { ShrineCutMarks } from "./shrine_cut_marks.js";
import { ShrineFurnaceBlastFx } from "./shrine_furnace_blast_fx.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

// Visuals are consumers of DomainManager snapshots. No casts, timers dealing damage,
// invented radii/owners, or moves to make two domains appear to collide.
const VOID = "unlimited_void", SHRINE = "malevolent_shrine";
const finite3 = v => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);
const ease = THREE.MathUtils.smoothstep;

function makeVoid() {
  // Draw the FAR surface of the actual barrier. Inside the eye can see to
  // infinity, but ordinary depth testing leaves every intervening fighter intact.
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide, transparent:true, depthWrite:false, toneMapped:false,
    uniforms: {
      age:{value:0}, opened:{value:0}, pressure:{value:0},
      facing:{value:new THREE.Vector3(0,.32,-.95).normalize()},
    },
    vertexShader:`
      varying vec3 vLocal;
      void main(){
        vLocal=position;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      varying vec3 vLocal; uniform vec3 facing; uniform float age,opened,pressure;
      float ink(float d,float width){ return 1.-smoothstep(width,width+max(fwidth(d),.001),abs(d)); }
      void main(){
        vec3 dir=normalize(vLocal), f=normalize(facing);
        vec3 right=normalize(cross(f,vec3(0.,1.,0.))), up=cross(right,f);
        float front=dot(dir,f);
        vec2 p=vec2(dot(dir,right), dot(dir,up));
        float r=length(p), a=atan(p.y,p.x);
        vec3 col=mix(vec3(.008,.010,.024),vec3(.033,.038,.087),clamp(dir.y+.12,0.,1.));
        // Three remote contour shelves slide at different rates as the observer
        // moves relative to the sphere. No independent random stars or strobe.
        for(int i=0;i<3;i++){
          float n=float(i);
          float y=-.22+n*.09+.065*sin(dir.x*(2.+n)+dir.z*2.+age*(.026+n*.007));
          float shelf=1.-smoothstep(y-.025,y+.004,dir.y);
          col=mix(col,vec3(.026+n*.013,.045+n*.012,.091+n*.024),shelf*.6);
          col+=vec3(.035,.066,.11)*ink(dir.y-y,.0011)*(.8-n*.16);
        }
        if(front>0.){
          // A dark, off-centre lens. Its thin crescent is torn into an inclined
          // current; neither the bright edge nor the corona fills the screen.
          float rim=.195+.0016*sin(5.*a+.10*age);
          float halo=exp(-abs(r-rim)*15.);
          col+=vec3(.07,.115,.25)*halo;
          float lobe=.5+.5*sin(a+.72);
          float gap=.008+.016*lobe*lobe;
          float edge=ink(r-rim,.0018)+(.14+.49*lobe)*ink(r-rim-gap,.0009);
          col+=vec3(.12,.12,.30)*exp(-abs(r-rim-gap)*65.)*lobe;
          col+=edge*mix(vec3(.18,.33,.68),vec3(.64,.84,1.),.5+.5*sin(a-.7));
          vec2 q=mat2(.976,.218,-.218,.976)*p;
          float curved=.16*exp(-q.x*q.x*15.);
          float bend=.022-.12*q.x+.085*q.x*q.x-curved;
          float luminous=exp(-abs(q.y-bend)*51.);
          col+=vec3(.047,.064,.134)*luminous;
          float gate=smoothstep(.12,.21,r)*(1.-smoothstep(.66,1.,abs(q.x)));
          for(int j=0;j<5;j++){
            float k=float(j); float stripe=(k-2.)*.0071;
            float m=q.y-bend-stripe*(.45+2.7*abs(q.x))+(.008*k-.011)*sin(q.x*5.+k*.43);
            float tail=.2+.8*pow(max(0.,.5+.5*sin(4.*q.x-k*.78+.18)),2.);
            float stroke=ink(m,.0011+.00036*k);
            col+=gate*tail*stroke*mix(vec3(.17,.20,.46),vec3(.46,.59,.74),k*.23);
          }
          // The far arc of the disk is bent up behind the occluding event horizon.
          float folded=length(vec2(q.x*.96,(q.y+.004)*1.27));
          float lip=ink(folded-.246,.0016)+.22*ink(folded-.260,.001);
          col+=vec3(.36,.48,.69)*lip*smoothstep(.016,.12,q.y)*smoothstep(-.21,.12,-q.x);
          float well=1.-smoothstep(rim-.012,rim-.004,r);
          col=mix(col,vec3(.004,.006,.014),well);
          // Sparse long striations shaped by the same lens, not a field of particles.
          for(int j=0;j<4;j++){
            float k=float(j);
            float s=q.y+.29+.044*k-.29*q.x*q.x+.045*sin(q.x*4.+k*.7+.055*age);
            float taper=.25+.75*pow(max(0.,.5+.5*cos(q.x*4.-k)),2.);
            col+=taper*ink(s,.0012)*vec3(.070,.094,.19)*smoothstep(.22,.5,r)*(1.-smoothstep(.78,1.,r));
          }
          col+=pressure*vec3(.21,.045,.08)*ink(r-rim-.030,.0018)*smoothstep(-.12,.15,q.x);
        }
        float alpha=opened*.95*smoothstep(-.48,-.06,dir.y);
        gl_FragColor=vec4(col,alpha);
        #include <colorspace_fragment>
      }`
  });
  const body = new THREE.Mesh(new THREE.SphereGeometry(1,64,40),mat);
  body.name="void-far-horizon"; body.renderOrder=1;
  const group=new THREE.Group(); group.name="domain-unlimited-void"; group.add(body);
  group.userData.body=body;
  return group;
}

// A single open sanctuary, built from architectural geometry. Batch by palette:
// beams, stairs, eaves and lanterns need seven draws, not one draw per rafter.
function makeShrine(){
  const group=new THREE.Group(), body=new THREE.Group();
  group.name="domain-malevolent-shrine"; body.name="open-shrine-building";
  const palette=[0x292431,0x69332e,0x943f36,0x252a36,0xb38364,0xb9ad99,0xf5b78a];
  const buckets=palette.map(()=>[]), tmp=new THREE.Object3D();
  function shape(geo,c,x,y,z,rx=0,ry=0,rz=0){
    tmp.position.set(x,y,z); tmp.rotation.set(rx,ry,rz); tmp.updateMatrix();
    const g=geo.index?geo.toNonIndexed():geo;
    g.applyMatrix4(tmp.matrix); g.deleteAttribute('uv'); buckets[c].push(g);
    if(g!==geo)geo.dispose();
  }
  const box=(x,y,z,w,h,d,c)=>shape(new THREE.BoxGeometry(w,h,d),c,x,y,z);
  box(0,.31,0,10.3,.62,7.6,0);
  box(0,.84,0,9.5,.47,6.9,1);
  for(let i=0;i<3;i++)box(0,.10+i*.16,4.6-i*.39,4.5,.2+i*.16,.65,0);
  for(const x of [-3.68,3.68])for(const z of [-2.5,2.5]){
    shape(new THREE.CylinderGeometry(.26,.33,4.9,8),2,x,3.49,z);
    box(x,1.26,z,.79,.4,.79,4); box(x,5.72,z,.87,.46,.87,1);
  }
  for(const z of [-2.5,2.5]){
    box(0,5.82,z,8.86,.37,.49,2); box(0,5.59,z,8.3,.09,.5,4);
    for(let x=-3.3;x<3.31;x+=1.1)box(x,6.12,z,.32,.46,.58,1);
  }
  box(0,3.1,-1.3,4.5,4.05,.62,0); box(0,4.79,-.85,3.83,.33,.56,4);
  for (const z of [-2.50,2.50]){
    for (const side of [-1,1]){
      box(side*3.65,2.14,z,1.18,.12,.18,4);
      for(let i=0;i<4;i++)box(side*(3.1+i*.31),1.75,z,.055,.75,.08,2);
    }
  }
  for(const x of [-2.05,2.05])box(x,3,-.85,.19,3.35,.55,1);
  for(const side of [-1,1]){
    // Decaying pale brackets frame the unlit sanctuary mouth.
    shape(new THREE.ConeGeometry(.30,.92,5),5,side*1.47,4.27,-.36,0,0,Math.PI+side*.18);
    box(side*3.1,4.67,2.87,.08,1.28,.08,4);
    shape(new THREE.CylinderGeometry(.35,.30,.64,6),6,side*3.1,3.94,2.87);
    box(side*3.1,4.30,2.87,.74,.13,.74,3);
  }
  // Carved ox reliquary. The hollow orbits and split nasal opening are cuts
  // THROUGH a bevelled relief, so the brow casts a rim from oblique views too.
  const skullY=6.65, skullZ=4.15;
  function outline(ctor,points){
    const path=new ctor();path.moveTo(...points[0]);
    for(const p of points.slice(1))path.lineTo(...p);
    path.closePath();return path;
  }
  const face=outline(THREE.Shape,[
    [-.12,1.13],[-.72,1.24],[-1.15,.91],[-1.26,.46],[-1.09,.08],
    [-.84,-.13],[-.64,-.27],[-.38,-.93],[-.32,-1.21],[-.10,-1.28],
    [0,-1.22],[.12,-1.28],[.34,-1.20],[.41,-.91],[.63,-.28],
    [.85,-.12],[1.09,.07],[1.26,.46],[1.16,.91],[.70,1.23],[.14,1.13]
  ]);
  for(const side of [-1,1]){
    face.holes.push(outline(THREE.Path,[[.61,.43],[.94,.61],[1.04,.44],[.90,.20],[.66,.16]].map(([x,y])=>[side*x,y])));
    face.holes.push(outline(THREE.Path,[[.07,-.55],[.25,-.39],[.25,-.71],[.11,-1.04]].map(([x,y])=>[side*x,y])));
  }
  shape(new THREE.ExtrudeGeometry(face,{depth:.58,bevelEnabled:true,bevelSegments:1,
    bevelThickness:.07,bevelSize:.035,curveSegments:4}),5,0,skullY,skullZ);
  function bone(points,radii,color){
    // Low-poly, tapered 3D cross-sections; unlike flat antler decals these
    // retain a horn- or rib-like silhouette after the camera orbits the shrine.
    const rings=[],tri=[],spine=points.map(v=>new THREE.Vector3(...v)),sides=7;
    for(let i=0;i<spine.length;i++){
      const tangent=spine[Math.min(i+1,spine.length-1)].clone().sub(spine[Math.max(0,i-1)]).normalize();
      const helper=Math.abs(tangent.z)>.92?new THREE.Vector3(0,1,0):new THREE.Vector3(0,0,1);
      const u=tangent.clone().cross(helper).normalize(),v=tangent.clone().cross(u).normalize();
      rings.push(Array.from({length:sides},(_,j)=>spine[i].clone()
        .addScaledVector(u,radii[i]*Math.cos(j*Math.PI*2/sides))
        .addScaledVector(v,radii[i]*Math.sin(j*Math.PI*2/sides))));
    }
    for(let i=1;i<rings.length;i++)for(let j=0;j<sides;j++){
      const t=(j+1)%sides, a=rings[i-1][j],b=rings[i-1][t],c=rings[i][t],d=rings[i][j];
      tri.push(...a.toArray(),...b.toArray(),...c.toArray(),...a.toArray(),...c.toArray(),...d.toArray());
    }
    const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(tri,3));
    g.computeVertexNormals();buckets[color].push(g);
  }
  for(const side of [-1,1]){
    const horn=[[.90,.80,.25],[1.32,.80,.28],[1.78,.92,.29],[2.16,1.19,.27],[2.46,1.57,.19],[2.61,1.95,.01],[2.63,2.24,-.14]];
    const path=horn.map(([x,y,z])=>[side*x,skullY+y,skullZ+z]);
    bone(path.slice(0,6),[.29,.31,.26,.205,.15,.078],5);
    bone(path.slice(-2),[.080,.01],4);
    // Highlight the sloped frontal ridges above the dark orbits and the long
    // projecting snout along the centre; they read without painted eye dots.
    bone([[side*.17,skullY+.89,skullZ+.58],[side*.53,skullY+.74,skullZ+.70],
          [side*.93,skullY+.69,skullZ+.65]],[.115,.14,.085],5);
    bone([[side*.36,skullY+.19,skullZ+.57],[side*.24,skullY-.12,skullZ+.78],
          [side*.14,skullY-.43,skullZ+.79],[side*.065,skullY-.67,skullZ+.65]],[.15,.13,.09,.045],5);
    // Each flank has its own receding rack of bowed ribs on a vertebral rail;
    // two splayed floor bones leave the gate/steps visibly open.
    bone([[side*4.32,1.18,-2.3],[side*4.46,1.24,-.42],[side*4.70,1.12,2.0],[side*4.97,.99,3.41]],
      [.20,.25,.23,.14],5);
    for(let i=0;i<4;i++){
      const z=3.03-i*1.45, h=2.1+(3-i)*.19;
      bone([[side*4.65,1.15,z],[side*5.16,1.63,z+.14],[side*5.40,h+.11,z+.16],
         [side*5.30,h+.81,z+.02],[side*4.96,h+1.21,z-.17],[side*4.72,h+1.23,z-.32]],
         [.20,.21,.158,.12,.070,.015],5);
    }
    bone([[side*3.25,.63,4.25],[side*3.55,.57,4.07],[side*4.19,.52,3.85],[side*4.43,.55,3.61]],
      [.19,.12,.11,.19],5);
  }
  function roof(y,w,d,rise){
    // Four continuous sloped faces; a low curved field and turned-up corners,
    // not a stack of flat pyramids. The warm underside traces the eaves.
    for(const [ax,az,bx,bz] of [[-1,1,1,1],[1,1,1,-1],[1,-1,-1,-1],[-1,-1,-1,1]]){
      const verts=[],apron=[];
      for(let i=0;i<16;i++){
        function at(j,k){
          const t=j/16,s=k/5,c=1.-s;
          const ex=ax+(bx-ax)*t,ez=az+(bz-az)*t,corner=Math.pow(Math.abs(2*t-1),3);
          return [ex*(w*c+.29*w*s), y+corner*.73*c*c+rise*Math.pow(s,1.62), ez*(d*c+.15*d*s)];
        }
        for(let k=0;k<5;k++){
          const a=at(i,k),b=at(i+1,k),c=at(i+1,k+1),e=at(i,k+1);
          verts.push(...a,...b,...c,...a,...c,...e);
        }
        const a=at(i,0),b=at(i+1,0),aa=[a[0],a[1]-.16,a[2]],bb=[b[0],b[1]-.16,b[2]];
        apron.push(...aa,...bb,...b,...aa,...b,...a);
      }
      for(const [pts,c] of [[verts,3],[apron,4]]){
        const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(pts,3));g.computeVertexNormals();buckets[c].push(g);
      }
    }
    box(0,y+rise,0,w*.62,.21,d*.34,4);
  }
  roof(6.25,5.72,4.1,2.18);box(0,8.48,0,5.1,1.35,3.25,1);
  for(const z of [-1.635,1.635]){
    box(0,8.53,z,4.85,.64,.07,0);
    for(let i=-6;i<=6;i++)box(i*.342,8.53,z*1.035,.066,.67,.07,4);
  }
  roof(8.98,3.95,2.84,1.76);box(0,10.87,0,3,.26,.58,3);
  for(const side of [-1,1])shape(new THREE.ConeGeometry(.16,1.02,5),4,side*1.43,11.10,0,0,0,-side*.68);
  buckets.forEach((geos,i)=>{
    const merged=mergeGeometries(geos,false);
    const normal=merged.getAttribute('normal'),color=new Float32Array(normal.count*3);
    for(let v=0;v<normal.count;v++){
      const light=.52+.48*Math.max(0,normal.getX(v)*-.43+normal.getY(v)*.72+normal.getZ(v)*.53);
      color.set([light,light*.975,light*.955],v*3);
    }
    merged.setAttribute('color',new THREE.BufferAttribute(color,3));
    const mat=new THREE.MeshBasicMaterial({color:palette[i],vertexColors:true,side:THREE.DoubleSide});
    const batch=new THREE.Mesh(merged,mat);
    if(i===5)batch.name="shrine-carved-bone";
    body.add(batch);geos.forEach(g=>g.dispose());
  });
  group.add(body);group.userData.body=body;return group;
}

function dispose(group){
  group.traverse(o=>{
    o.geometry?.dispose();
    if(o.material){const list=Array.isArray(o.material)?o.material:[o.material];list.forEach(m=>m.dispose());}
  });
}
function seam(){
  const g=new THREE.Group();g.visible=false;g.name="authoritative-clash-seam";
  const p=[];
  for(let i=0;i<=12;i++){const y=i*.46; p.push(new THREE.Vector3(.15*Math.sin(i*2.03)*Math.sin(i/12*Math.PI),y,.035*Math.sin(i*4.1)));}
  g.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(p),new THREE.LineBasicMaterial({color:0xb4a0bc,transparent:true,opacity:.62})));
  return g;
}
export class DomainClashVfx {
  constructor(scene){
    this.root=new THREE.Group();this.root.name="domain-clash-vfx-root";scene.add(this.root);
    this.cuts=new ShrineCutMarks(this.root);
    this.furnace=new ShrineFurnaceBlastFx(this.root);
    this.domains=new Map();this.clashWallGroup=seam();this.root.add(this.clashWallGroup);
    this.wasClashing=false;this.shrineWeight=0;this.voidWeight=0;this.sky=null;
  }
  sync(items,{clashPoint=null,events,actors}={}){
    this.cuts.sync(items);
    this.furnace.sync(items,events,actors);
    const live=new Set();let fresh=false,voidDom=null,shrineDom=null;
    for(const item of Array.isArray(items)?items:[]){
      if(![VOID,SHRINE].includes(item?.id)||!finite3(item.center)||!(Number.isFinite(item.radius)&&item.radius>0)||item.remaining<=0)continue;
      const key=item.owner+':'+item.id;live.add(key);
      let obj=this.domains.get(key);
      if(!obj){obj=item.id===VOID?makeVoid():makeShrine();obj.userData.age=0;obj.userData.yawSet=false;obj.userData.kind=item.id;this.root.add(obj);this.domains.set(key,obj);fresh=true;}
      obj.userData.radius=item.radius;
      obj.userData.clashing=item.clashing===true;
      obj.userData.pressure=item.max_barrier_hp>0?1-THREE.MathUtils.clamp(item.barrier_hp/item.max_barrier_hp,0,1):0;
      obj.position.fromArray(item.center);
      if(item.id===VOID)voidDom=obj;else shrineDom=obj;
    }
    for(const [key,obj] of this.domains)if(!live.has(key)){this.root.remove(obj);dispose(obj);this.domains.delete(key);}
    const clash=Boolean(voidDom?.userData.clashing && shrineDom?.userData.clashing);
    if(clash){
      if(finite3(clashPoint))this.clashWallGroup.position.fromArray(clashPoint);
      else if(!this.wasClashing)this.clashWallGroup.position.copy(voidDom.position).lerp(shrineDom.position,.5);
    }
    this.clashWallGroup.visible=clash;this.wasClashing=clash;return fresh;
  }
  update(dt,camera,sky,environmentMaterial){
    const step=Math.min(.16,Math.max(0,Number(dt)||0));
    this.cuts.update(step);
    this.furnace.update(step);
    this.furnace.bindSurface(environmentMaterial);
    let shrine=0,insideVoid=0;
    if(sky)this.sky=sky;
    for(const obj of this.domains.values()){
      const u=obj.userData,body=u.body;
      u.age+=step;
      const open=ease(u.age,0,.82);
      if(camera && !u.yawSet){
        const dx=camera.position.x-obj.position.x,dz=camera.position.z-obj.position.z;
        if(Math.hypot(dx,dz)>.05){
          u.yawSet=true;const yaw=Math.atan2(dx,dz);
          if(u.kind===VOID)body.material.uniforms.facing.value.set(-Math.sin(yaw+.132),.39,-Math.cos(yaw+.132)).normalize();
          else obj.rotation.y=yaw;
        }
      }
      const d=camera?camera.position.distanceTo(obj.position):Infinity;
      const local=1-ease(d,u.radius*.86,u.radius);
      if(u.kind===VOID){
        body.scale.setScalar(u.radius);
        const uni=body.material.uniforms;uni.opened.value=open;uni.age.value=u.age;uni.pressure.value=u.clashing?u.pressure:0;
        insideVoid=Math.max(insideVoid,local*open);
      }else{
        // The shrine rises slightly behind the caster: no structure encloses
        // the origin, and it does not become an invisible gameplay collider.
        body.position.set(1.15,-1.5-(1-open)*8.5,-Math.min(7.6,u.radius*.20));
        // Open-barrier sky has a penumbra at the edge, unlike the closed shell.
        shrine=Math.max(shrine,open*(1-ease(d,u.radius*.82,u.radius*1.18)));
      }
    }
    if(!sky)return;
    const factor=1-Math.exp(-step*5);
    this.shrineWeight+=(shrine-this.shrineWeight)*factor;this.voidWeight+=(insideVoid-this.voidWeight)*factor;
    sky.uniforms.uShrineWeight.value=this.shrineWeight;sky.uniforms.uVoidWeight.value=this.voidWeight;
    sky.uniforms.uTime.value+=step;
  }
  clear(){
    this.cuts.clear();
    this.furnace.clear();
    for(const obj of this.domains.values()){this.root.remove(obj);dispose(obj);}
    this.domains.clear();this.wasClashing=false;this.clashWallGroup.visible=false;
    this.shrineWeight=this.voidWeight=0;
    if(this.sky){this.sky.uniforms.uVoidWeight.value=0;this.sky.uniforms.uShrineWeight.value=0;}
  }
  get size(){return this.domains.size;}
}
