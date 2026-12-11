import * as THREE from "three";
import { makeVoidLens } from "./unlimited_void_lens.js";
import { ShrineCutMarks } from "./shrine_cut_marks.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

const VOID = "unlimited_void", SHRINE = "malevolent_shrine";
const finite3 = v => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);
const smoothstep = THREE.MathUtils.smoothstep;

const SHELL_VERTEX = /* glsl */ `
  varying vec3 direction;
  varying vec3 worldNormal;
  varying vec3 toEye;
  varying vec3 shellCenter;
  void main() {
    direction = position;
    shellCenter = modelMatrix[3].xyz;
    vec4 world = modelMatrix * vec4(position, 1.);
    worldNormal = normalize(mat3(modelMatrix) * normal);
    toEye = cameraPosition - world.xyz;
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

// The far side is the closed domain's interior horizon, not a fog volume.
// Geometry in front of it (fighters, floors and buildings within the shell)
// remains legible because the sphere receives ordinary scene depth tests.
const INNER_FRAGMENT = /* glsl */ `
  varying vec3 direction;
  varying vec3 shellCenter;
  uniform float opened;
  uniform float radius;
  uniform float uCrackIntensity;
  float hash(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x*p.y);
  }
  void main() {
    float dist = length(cameraPosition - shellCenter);
    float inside = 1.-smoothstep(radius*.97,radius*1.005,dist);
    if(inside<.002) discard;
    vec3 dir=normalize(direction);
    float horizon = exp(-abs(dir.y+.12)*11.);
    vec3 col=vec3(.004,.007,.017)+vec3(.024,.038,.066)*horizon;
    // Fine, coherent horizon strata; no noise clouds or wide luminous bars.
    float el = dir.y+.12-.045*sin(dir.x*2.8+dir.z*1.2);
    float line = 1.-smoothstep(.002,.008,abs(el));
    float distal = 1.-smoothstep(.002,.006,abs(el+.033+.010*sin(dir.x*3.2)));
    col += line*vec3(.047,.079,.126)+distal*vec3(.013,.027,.050);
    // A few stable, distant pinpoints. World anchored; never strobe.
    vec2 cell=vec2(atan(dir.x,dir.z),asin(clamp(dir.y,-1.,1.)))*57.;
    float st=hash(floor(cell));
    float star=(1.-smoothstep(.032,.13,length(fract(cell)-.5)))*step(.977,st)
      *smoothstep(-.08,.28,dir.y);
    col += star*vec3(.22,.32,.50);
    // Domain pressure is visible from within too, but only in clash.
    if(uCrackIntensity>.003){
      float az=atan(dir.x,dir.z);
      float split=az+.046*sin(dir.y*51.)+.026*sin(dir.y*108.);
      float faults=1.-smoothstep(.002,.008,abs(sin(split*2.5)));
      col += faults*vec3(.20,.39,.62)*uCrackIntensity
        * smoothstep(.32,.65,abs(dir.y)+.16*sin(az*8.));
    }
    gl_FragColor=vec4(col, .979*inside*opened);
  }
`;

// Neutral smoke-glass material on a solid boundary, not a volumetric cloud.
const OUTER_FRAGMENT = /* glsl */ `
  varying vec3 direction;
  varying vec3 worldNormal;
  varying vec3 toEye;
  varying vec3 shellCenter;
  uniform float opened;
  uniform float radius;
  uniform vec3 uEdgeColor;
  uniform vec3 uCrackColor;
  uniform float uCrackIntensity;
  float hash(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
  float fault(vec2 p){
    vec2 i=floor(p),f=fract(p);
    float m=8.,m2=8.;
    for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){
      vec2 g=vec2(float(x),float(y));
      vec2 jitter=vec2(hash(i+g),hash(i+g+17.3));
      vec2 r=g+jitter-f;
      float d=dot(r,r);
      if(d<m){m2=m;m=d;}else if(d<m2){m2=d;}
    }
    return sqrt(m2)-sqrt(m);
  }
  void main() {
    float dist=length(cameraPosition-shellCenter);
    float outside=smoothstep(radius*.96,radius*1.005,dist);
    if(outside<.002) discard;
    float facing=abs(dot(normalize(toEye),normalize(worldNormal)));
    float lip=1.-smoothstep(.075,.21,facing);
    float shoulder=(1.-smoothstep(.13,.54,facing))*.17;
    float crack=0.;
    if(uCrackIntensity>.003){
      vec3 p=normalize(direction);
      vec2 uv=vec2(atan(p.x,p.z)*6.4,asin(clamp(p.y,-1.,1.))*7.6);
      crack=(1.-smoothstep(.004,.022,fault(uv)))*uCrackIntensity;
    }
    vec3 col=mix(vec3(.105,.112,.126),uEdgeColor,clamp(lip*.72+shoulder,0.,1.));
    col=mix(col,uCrackColor,clamp(crack,0.,1.));
    float alpha=(.19+lip*.56+shoulder+crack*.73)*outside*opened;
    if(alpha<.008) discard;
    gl_FragColor=vec4(col,min(alpha,.94));
  }
`;

function createVoidSetpiece() {
  const group=new THREE.Group();
  group.name="domain-unlimited-void";
  const geom=new THREE.SphereGeometry(1,64,40);
  const opened={value:0}, radius={value:1}, uCrackIntensity={value:0};
  const innerMat=new THREE.ShaderMaterial({
    vertexShader:SHELL_VERTEX,fragmentShader:INNER_FRAGMENT,
    uniforms:{opened,radius,uCrackIntensity},side:THREE.BackSide,transparent:true,depthTest:true,depthWrite:false,
  });
  const domeMat=new THREE.ShaderMaterial({
    vertexShader:SHELL_VERTEX,fragmentShader:OUTER_FRAGMENT,
    uniforms:{opened,radius,uEdgeColor:{value:new THREE.Color(0xa4abb7)},
      uCrackColor:{value:new THREE.Color(0xe8a5bc)},uCrackIntensity},
    side:THREE.FrontSide,transparent:true,depthTest:true,depthWrite:false,
  });
  const body=new THREE.Mesh(geom,innerMat),rim=new THREE.Mesh(geom,domeMat);
  body.name="void-far-horizon";rim.name="void-closed-shell-rim";
  body.renderOrder=1;rim.renderOrder=2;
  const lens=makeVoidLens();
  group.add(body,rim,lens);
  group.userData={kind:VOID,body,rim,lens,domeMat,opened,radius,spawnAge:0};
  return group;
}

function createShrineSetpiece(){
  const group=new THREE.Group(), body=new THREE.Group();
  group.name="domain-malevolent-shrine"; body.name="open-shrine-building";
  const palette=[0x151016,0x542321,0x9b4e32,0x30333a,0xb57b4f,0xb7a88c,0xffe5bf];
  const buckets=palette.map(()=>[]), tmp=new THREE.Object3D();
  function shape(geo,c,x,y,z,rx=0,ry=0,rz=0){
    tmp.position.set(x,y,z); tmp.rotation.set(rx,ry,rz); tmp.updateMatrix();
    const g=geo.index?geo.toNonIndexed():geo;
    g.applyMatrix4(tmp.matrix); g.deleteAttribute('uv'); buckets[c].push(g);
    if(g!==geo)geo.dispose();
  }
  const box=(x,y,z,w,h,d,c)=>shape(new THREE.BoxGeometry(w,h,d),c,x,y,z);
  // Only the shrine skeleton: a low plinth, four columns and their purlins.
  // No walls behind the mouths, so the open centre can be seen between bones.
  box(0,.20,0,10.3,.40,9.60,0);
  box(0,2.46,0,9.5,.29,8.65,1);
  for(const x of [-3.82,3.82])for(const z of [-3.25,3.25]){
    shape(new THREE.CylinderGeometry(.27,.33,4.78,8),2,x,4.87,z);
    box(x,2.75,z,.77,.42,.77,4);box(x,7.07,z,.80,.40,.80,1);
    // Corner piers hold the beam from below; the central ox head sits under it.
    box(x,1.38,z,.45,1.88,.45,0);
  }
  for(const z of [-3.25,3.25])box(0,7.28,z,8.95,.36,.48,2);
  for(const x of [-3.82,3.82])box(x,7.28,0,.48,.36,7.52,2);

  // Interlocking rafters and bracket blocks create a recognizably timber
  // Japanese eave. Their faces shade in the same seven material batches.
  for (const side of [-1,1]) {
    for (const y of [6.64,6.99,7.43]) {
      const depth=3.17+(y-6.64)*1.13;
      box(0,y,side*depth,7.6+(y-6.64)*2.75,.23,.60,y>7.2?2:1);
      box(side*(depth+.37),y,0,.60,.23,6.9+(y-6.64)*2.62,y>7.2?2:1);
    }
    for(let i=-8;i<=8;i++){
      const f=i*.55;
      box(f,7.54,side*4.30,.24,.27,1.53,4);
      if (Math.abs(i)%2===0) box(side*4.68,7.31,f,1.04,.21,.31,2);
    }
  }

  // One low ox head below the structure, not mounted above the gate.
  const skullY=1.31, skullZ=4.52;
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
    const path=horn.map(([x,y,z])=>[side*x,skullY+y*.54,skullZ+z]);
    bone(path.slice(0,6),[.29,.31,.26,.205,.15,.078],5);
    bone(path.slice(-2),[.080,.01],4);
    bone([[side*.17,skullY+.89,skullZ+.58],[side*.53,skullY+.74,skullZ+.70],
          [side*.93,skullY+.69,skullZ+.65]],[.115,.14,.085],5);
    bone([[side*.36,skullY+.19,skullZ+.57],[side*.24,skullY-.12,skullZ+.78],
          [side*.14,skullY-.43,skullZ+.79],[side*.065,skullY-.67,skullZ+.65]],[.15,.13,.09,.045],5);
  }

  const mouths=[];
  for(const [face,dx,dz] of [["south",0,1],["east",1,0],["north",0,-1],["west",-1,0]]){
    const y=4.58, distance=3.47;
    const point=(x,z,h)=>[x*dz+z*dx,h,-x*dx+z*dz];
    const jawWidth=2.13, reach=distance+.26;
    // This is an aperture in a frame, with the palate recessed beyond
    // the lips. Squared upper teeth and a dark throat read from across the street.
    const throat=point(0,reach-1.51,y);
    shape(new THREE.BoxGeometry(3.68,2.69,.10),0,...throat,0,Math.atan2(dx,dz),0);
    const trace=(top)=>Array.from({length:21},(_,i)=>{
      const t=(i/10)-1, arch=Math.pow(Math.max(0,1-t*t),.34);
      return point(t*jawWidth,reach-.47*Math.abs(t)**3.0,y+(top?1.53:-1.42)*arch);
    });
    const upper=trace(true),lower=trace(false);
    for(const path of [upper,lower]){
      bone(path,path.map((_,i)=>.26+.11*Math.sin(i*Math.PI/20)),1);
      const rim=path.map(([x,h,z])=>[x+dx*.20,h+(path===upper?-.14:.14),z+dz*.20]);
      bone(rim,rim.map((_,i)=>.10+.065*Math.sin(i*Math.PI/20)),2);
    }
    // Distinct enamel teeth on both jaws; the gap remains large from each side.
    for(const top of [false,true]){
      for(const x of [-1.70,-1.26,-.78,-.30,.30,.78,1.26,1.70]){
        const t=x/jawWidth, arch=Math.pow(1-t*t,.34);
        const root=y+(top?1.43:-1.34)*arch;
        const edge=reach-.47*Math.abs(t)**3;
        const fangLength=(top?.52:.36)+.18*Math.abs(Math.sin(x*5.1));
        const [tx,ty,tz]=point(x,edge+.07,root+(top?-.18:.18));
        const tooth=Math.abs(x)>1.45
          ?new THREE.ConeGeometry(.16,fangLength,5):new THREE.BoxGeometry(.29,fangLength,.27);
        shape(tooth,6,tx,ty,tz,top?Math.PI:0,Math.atan2(dx,dz),.045*Math.sin(x*11));
      }
    }
    for(const hinge of [-jawWidth,jawWidth]){
      const [x,h,z]=point(hinge,reach-.47,y);
      shape(new THREE.SphereGeometry(.35,8,6),1,x,h,z);
    }
    const jawTop=point(0,reach-.50,6.09),bracket=point(0,reach-.88,7.12);
    bone([jawTop,bracket],[.19,.23],4);
    mouths.push({face,normal:[dx,0,dz],center:point(0,reach,y)});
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
  roof(7.43,5.51,5.00,2.12);
  // Stylized bone footing, not floating debris. Leave the primary skull
  // face and the open mouths unobstructed.
  for (let i=0;i<36;i++){
    const a=i*2.39996323, r=5.0+.85*(.5+.5*Math.sin(i*3.3));
    const x=Math.cos(a)*r,z=Math.sin(a)*r;
    if (Math.abs(x)<2.78 && z>3.8) continue;
    const h=.52+.62*(.5+.5*Math.sin(i*1.9));
    const s=.38+.19*Math.sin(i*4.7)**2;
    shape(new THREE.DodecahedronGeometry(s,0),i%4===0?4:5,x,h,z,.35,a,.28);
    const tx=.55*Math.cos(a*1.3),tz=.43*Math.sin(a*1.3);
    bone([[x-tx,h-.26,z-tz],[x,h-.07,z],[x+tx,h-.15,z+tz]],[.13,.085,.14],5);
  }
  // Curved roof-end talismans, narrower than the horns on the base skull.
  for(const [dx,dz] of [[0,1],[1,0],[0,-1],[-1,0]])for(const side of [-1,1]){
    const path=[[2.31,7.71,3.31],[2.45,8.52,3.40],[2.68,9.19,3.44],[2.78,9.83,3.34],
                [2.54,10.44,3.24],[2.18,10.66,3.09]]
      .map(([x,y,z])=>[side*x*dz+z*dx,y,-side*x*dx+z*dz]);
    bone(path,[.29,.245,.20,.145,.08,.013],4);
  }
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
  
  body.userData.mouths=mouths;
  body.userData.oxHeadCenter=[0,skullY,skullZ];
  body.userData.recessedThroats=mouths.length;
  group.add(body);
  group.userData = {kind: SHRINE, shrineBody: body, spawnAge: 0};
  return group;

}

// Build a crisp polygonal jagged spatial fracture seam (NO noise smoke wall!)
function createClashSeamGroup() {
  const group = new THREE.Group();
  group.visible = false;

  // 3 stacked crisp geometric zig-zag ribbons (white core + cyan Void edge + crimson Shrine edge)
  const buildSeamRibbon = (width, color, zOffset) => {
    const segs = 18;
    const positions = new Float32Array((segs + 1) * 2 * 3);
    const indices = [];
    for (let i = 0; i < segs; i += 1) {
      const a = i * 2;
      const b = a + 1;
      const c = a + 2;
      const d = a + 3;
      indices.push(a, b, c, b, d, c);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setIndex(indices);
    const mesh = new THREE.Mesh(
      geo,
      new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide }),
    );
    mesh.position.z = zOffset;
    mesh.userData = { segs, width };
    return mesh;
  };

  const seamCyan = buildSeamRibbon(1.35, 0x4ef0ff, -0.14);
  const seamCrimson = buildSeamRibbon(1.35, 0xff2448, 0.14);
  const seamCore = buildSeamRibbon(0.42, 0xffffff, 0.0);
  group.add(seamCyan, seamCrimson, seamCore);

  // 10 sharp 3D branching lightning arcs snapping horizontally across the clash line
  const bolts = [];
  for (let i = 0; i < 10; i += 1) {
    const pts = new Float32Array(10 * 3);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pts, 3));
    const mat = new THREE.LineBasicMaterial({
      color: i % 3 === 0 ? 0xffffff : i % 2 === 0 ? 0x58f2ff : 0xff3055,
    });
    const line = new THREE.Line(geo, mat);
    group.add(line);
    bolts.push({ line, geo, yBase: 1.5 + i * 2.2 });
  }

  // Ground clash line spark strip
  const groundSeam = new THREE.Mesh(
    new THREE.PlaneGeometry(0.65, 28.0),
    new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }),
  );
  groundSeam.rotation.x = -Math.PI * 0.5;
  groundSeam.rotation.z = Math.PI * 0.5;
  groundSeam.position.y = 0.22;
  group.add(groundSeam);

  group.userData = { seamCyan, seamCrimson, seamCore, bolts, groundSeam };
  return group;
}

export class DomainClashVfx {
  constructor(scene) {
    this.scene = scene;
    this.root = new THREE.Group();
    this.root.name = "domain-clash-vfx-root";
    this.scene.add(this.root);

    this.domains = new Map();
    this.cuts = new ShrineCutMarks(this.root);
    this.shards = [];
    this.elapsed = 0;
    this.wasClashing = false;
    this.clashBannerTimer = 0;
    this._lastBoltJitter = 0;
    this.sky = null;

    // Razor-sharp Geometric Spatial Fracture Clash Seam (replaces smoky plasma plane!)
    this.clashWallGroup = createClashSeamGroup();
    this.root.add(this.clashWallGroup);

    this._buildSplitBannerDom();
  }

  _buildSplitBannerDom() {
    if (typeof document === "undefined") return;
    let el = document.getElementById("domain-clash-banner");
    if (!el) {
      el = document.createElement("div");
      el.id = "domain-clash-banner";
      el.className = "domain-clash-banner";
      el.innerHTML = `
        <div class="dc-half dc-void">
          <div class="dc-tag">DOMAIN EXPANSION</div>
          <div class="dc-title">无量空处</div>
          <div class="dc-sub">UNLIMITED VOID</div>
        </div>
        <div class="dc-crack"></div>
        <div class="dc-half dc-shrine">
          <div class="dc-tag">DOMAIN EXPANSION</div>
          <div class="dc-title">伏魔御厨子</div>
          <div class="dc-sub">MALEVOLENT SHRINE</div>
        </div>
      `;
      document.body.appendChild(el);
    }
    this.bannerEl = el;
  }

  _spawnShatterBurst(center, isVoid) {
    // Canon JJK Glass-Dome Barrier Shatter (R78): 96 angular crystalline panes + 0.14s crack freeze + pavement bounce!
    const edgeColor = isVoid ? 0x62f2ff : 0xff284d;
    const darkGlass = isVoid ? 0x07142b : 0x24060e;
    const paneGeo = new THREE.CircleGeometry(1.0, 3);
    const domeR = isVoid ? 21.0 : 14.5;
    for (let i = 0; i < 96; i += 1) {
      const phi = Math.random() * Math.PI * 0.48;
      const theta = Math.random() * Math.PI * 2.0;
      const nx = Math.cos(theta) * Math.cos(phi);
      const ny = Math.sin(phi);
      const nz = Math.sin(theta) * Math.cos(phi);
      const isEdge = i % 3 !== 0;
      const mat = new THREE.MeshBasicMaterial({
        color: isEdge ? edgeColor : darkGlass,
        transparent: true,
        opacity: isEdge ? 0.94 : 0.9,
        side: THREE.DoubleSide,
      });
      const mesh = new THREE.Mesh(paneGeo, mat);
      mesh.position.set(
        center.x + nx * domeR,
        Math.max(1.2, ny * domeR + 1.2),
        center.z + nz * domeR,
      );
      mesh.lookAt(center.x, 4.0, center.z);
      const sx = 1.4 + Math.random() * 2.8;
      const sy = 1.1 + Math.random() * 2.4;
      mesh.scale.set(sx, sy, 1.0);
      this.root.add(mesh);
      const burstSpeed = 14.0 + Math.random() * 22.0;
      this.shards.push({
        mesh,
        vel: new THREE.Vector3(nx * burstSpeed, ny * burstSpeed * 0.65 + 4.0 + Math.random() * 6.0, nz * burstSpeed),
        spin: new THREE.Vector3((Math.random() - 0.5) * 10, (Math.random() - 0.5) * 10, (Math.random() - 0.5) * 10),
        delay: 0.14,
        life: 2.35,
        bounced: false,
      });
    }
    const ringMat = new THREE.MeshBasicMaterial({
      color: edgeColor,
      transparent: true,
      opacity: 0.85,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const ringMesh = new THREE.Mesh(new THREE.RingGeometry(domeR * 0.9, domeR * 1.02, 56), ringMat);
    ringMesh.rotation.x = -Math.PI * 0.5;
    ringMesh.position.set(center.x, 0.35, center.z);
    this.root.add(ringMesh);
    this.shards.push({
      mesh: ringMesh,
      vel: new THREE.Vector3(0, 0, 0),
      spin: new THREE.Vector3(0, 0, 0),
      delay: 0.0,
      life: 0.65,
      isRing: true,
    });
  }

  _updateClashRibbons() {
    const { seamCyan, seamCrimson, seamCore, bolts } = this.clashWallGroup.userData;
    const segs = seamCore.userData.segs;
    const offsetsX = new Float32Array(segs + 1);
    const offsetsZ = new Float32Array(segs + 1);
    for (let i = 0; i <= segs; i += 1) {
      const t = i / segs;
      const env = Math.sin(t * Math.PI);
      offsetsX[i] = (Math.random() - 0.5) * 2.4 * env;
      offsetsZ[i] = (Math.random() - 0.5) * 1.1 * env;
    }
    const fillRibbon = (mesh, shiftX) => {
      const pos = mesh.geometry.attributes.position.array;
      const halfW = mesh.userData.width * 0.5;
      for (let i = 0; i <= segs; i += 1) {
        const y = 0.2 + (i / segs) * 24.5;
        const cx = offsetsX[i] + shiftX;
        const cz = offsetsZ[i];
        const idx = i * 6;
        pos[idx] = cx - halfW;
        pos[idx + 1] = y;
        pos[idx + 2] = cz;
        pos[idx + 3] = cx + halfW;
        pos[idx + 4] = y;
        pos[idx + 5] = cz;
      }
      mesh.geometry.attributes.position.needsUpdate = true;
    };
    fillRibbon(seamCyan, -0.55);
    fillRibbon(seamCrimson, 0.55);
    fillRibbon(seamCore, 0.0);

    for (let b = 0; b < bolts.length; b += 1) {
      const bolt = bolts[b];
      const pos = bolt.geo.attributes.position.array;
      const span = 5.5 + (b % 3) * 2.6;
      for (let i = 0; i < 10; i += 1) {
        const t = i / 9 - 0.5;
        pos[i * 3] = t * span * 2.0;
        pos[i * 3 + 1] = bolt.yBase + (Math.random() - 0.5) * 2.2;
        pos[i * 3 + 2] = (Math.random() - 0.5) * 1.6;
      }
      bolt.geo.attributes.position.needsUpdate = true;
    }
  }

  sync(items, { authoritative = false, clashPoint = null } = {}) {
    const list = (Array.isArray(items) ? items : []).filter(item =>
      [VOID, SHRINE].includes(item?.id) && finite3(item.center)
      && Number.isFinite(item.radius) && item.radius > 0 && !(item.remaining <= 0));
    this.cuts.sync(list);
    const wanted = new Set(list.map((item) => `${item.owner}:${item.id}`));

    for (const [key, obj] of this.domains) {
      if (!wanted.has(key)) {
        if (!authoritative) this._spawnShatterBurst(obj.position, obj.userData.kind === "unlimited_void");
        this.root.remove(obj);
        this._disposeDomain(obj);
        this.domains.delete(key);
      }
    }

    let fresh = false;
    for (const item of list) {
      const key = `${item.owner}:${item.id}`;
      if (!this.domains.has(key)) {
        const obj = item.id === "unlimited_void" ? createVoidSetpiece() : createShrineSetpiece();
        obj.position.set(item.center[0], 0, item.center[2]);
        this.root.add(obj);
        this.domains.set(key, obj);
        fresh = true;
      }
      const dom = this.domains.get(key);
      dom.userData.rawCenter = item.center;
      dom.userData.clashPercent = Number(item.clash_percent ?? 50);
      if (authoritative) dom.position.set(...item.center);
      dom.userData.activeRadius = item.radius;
      if (dom.userData.domeMat) {
        const { body, rim, lens, radius } = dom.userData;
        body.scale.setScalar(item.radius);
        rim.scale.setScalar(item.radius);
        radius.value=item.radius;
        // Anchor the singularity once in the closed space, not to the camera.
        lens.position.set(0, item.radius*.35, -item.radius*.39);
        if (dom.userData.form !== item.form) {
          const inverted = item.form === "inverted";
          dom.userData.domeMat.uniforms.uEdgeColor.value.setHex(inverted ? 0xb5b0ce : 0xa4abb7);
          dom.userData.domeMat.uniforms.uCrackColor.value.setHex(inverted ? 0xff80d2 : 0xe8a5bc);
          dom.userData.form = item.form;
        }
      }
    }

    const voidDom = [...this.domains.values()].find((d) => d.userData.kind === "unlimited_void");
    const shrineDom = [...this.domains.values()].find((d) => d.userData.kind === "malevolent_shrine");
    const explicitClash = list.some(({ clashing }) => typeof clashing === "boolean");
    const isClashing = Boolean(voidDom && shrineDom)
      && (!explicitClash || list.some(({ clashing }) => clashing === true));

    if (isClashing) {
      const vc = voidDom.userData.rawCenter || [-8, 0, 0];
      const sc = shrineDom.userData.rawCenter || [8, 0, 0];
      const midX = (vc[0] + sc[0]) * 0.5;
      const midZ = (vc[2] + sc[2]) * 0.5;
      let dx = sc[0] - vc[0];
      let dz = sc[2] - vc[2];
      const dist = Math.hypot(dx, dz);
      if (dist < 1.0) {
        dx = 1;
        dz = 0;
      } else {
        dx /= dist;
        dz /= dist;
      }

      if (!authoritative) {
        const sep = Math.max(16.0, dist * 0.5 + 9.0);
        voidDom.position.set(midX - dx * sep, 0, midZ - dz * sep);
        shrineDom.position.set(midX + dx * sep, 0, midZ + dz * sep);
      }
      if (!authoritative) shrineDom.rotation.y = Math.atan2(-dx, -dz);

      const voidPct = Math.max(5, Math.min(95, voidDom.userData.clashPercent ?? 50));
      const balance = voidPct / 100.0;
      const slide = (balance - 0.5) * 18.0;
      if (Array.isArray(clashPoint) && clashPoint.length === 3 && clashPoint.every(Number.isFinite)) {
        this.clashWallGroup.position.set(...clashPoint);
      } else {
        this.clashWallGroup.position.set(midX + dx * slide, 0, midZ + dz * slide);
      }
      this.clashWallGroup.rotation.y = Math.atan2(dx, dz) + Math.PI * 0.5;
      this.clashWallGroup.visible = true;

      if (voidDom.userData.domeMat) {
        const pressure = Math.max(0.38, 1.0 - balance * 0.85);
        voidDom.userData.domeMat.uniforms.uCrackIntensity.value = pressure;
      }

      if (!this.wasClashing) {
        this.clashBannerTimer = 0.85;
        if (this.bannerEl) this.bannerEl.classList.add("active");
      }
    } else {
      this.clashWallGroup.visible = false;
      if (voidDom && voidDom.userData.domeMat) {
        voidDom.userData.domeMat.uniforms.uCrackIntensity.value = 0.0;
      }
      if (this.bannerEl) this.bannerEl.classList.remove("active");
    }

    this.wasClashing = isClashing;
    return fresh;
  }

  update(dt) {
    this.elapsed += dt;
    this.cuts.update(dt);
    if (this.clashBannerTimer > 0) {
      this.clashBannerTimer = Math.max(0, this.clashBannerTimer - dt);
      if (this.clashBannerTimer === 0 && this.bannerEl) {
        this.bannerEl.classList.remove("active");
      }
    }

    for (const dom of this.domains.values()) {
      dom.userData.spawnAge = (dom.userData.spawnAge || 0) + dt;
      const u=dom.userData;
      if (u.kind === VOID) {
        u.opened.value=smoothstep(u.spawnAge,0,.55);
        u.lens.visible=u.opened.value>.03;
        u.lens.scale.setScalar(Math.max(.001,u.activeRadius*.18*u.opened.value));
      } else {
        const reveal=smoothstep(u.spawnAge,0,.65);
        u.shrineBody.position.set(0, -1.1-(1-reveal)*7, -Math.min(7.4,u.activeRadius*.20));
      }
    }

    if (this.clashWallGroup.visible && this.elapsed - this._lastBoltJitter > 0.048) {
      this._lastBoltJitter = this.elapsed;
      this._updateClashRibbons();
    }

    for (let i = this.shards.length - 1; i >= 0; i -= 1) {
      const sh = this.shards[i];
      if (sh.delay && sh.delay > 0) {
        sh.delay -= dt;
        sh.mesh.position.x += (Math.random() - 0.5) * 0.08;
        sh.mesh.position.z += (Math.random() - 0.5) * 0.08;
        continue;
      }
      sh.life -= dt;
      if (sh.life <= 0) {
        this.root.remove(sh.mesh);
        sh.mesh.material.dispose();
        this.shards.splice(i, 1);
        continue;
      }
      if (sh.isRing) {
        sh.mesh.scale.addScalar(dt * 1.8);
        sh.mesh.material.opacity = Math.max(0, sh.life / 0.65) * 0.78;
        continue;
      }
      sh.vel.y -= 24.0 * dt;
      sh.mesh.position.addScaledVector(sh.vel, dt);
      if (sh.mesh.position.y < 0.25) {
        sh.mesh.position.y = 0.25;
        if (!sh.bounced) {
          sh.bounced = true;
          sh.vel.y = -sh.vel.y * 0.32;
          sh.vel.x *= 0.62;
          sh.vel.z *= 0.62;
        } else {
          sh.vel.set(0, 0, 0);
        }
      }
      sh.mesh.rotation.x += sh.spin.x * dt;
      sh.mesh.rotation.y += sh.spin.y * dt;
      sh.mesh.rotation.z += sh.spin.z * dt;
      sh.mesh.material.opacity = Math.min(0.94, sh.life * 0.65);
    }
  }

  updateSky(dt, camera, sky) {
    const uniforms=sky?.uniforms;
    if (!uniforms?.uDomainMix || !uniforms?.uDomainTint || !camera) return;
    this.sky=sky;
    let shrine=0, insideVoid=0;
    for (const item of this.domains.values()) {
      const {kind, activeRadius:r, spawnAge}=item.userData;
      const d=camera.position.distanceTo(item.position);
      if (kind===VOID) {
        insideVoid=Math.max(insideVoid,(1-smoothstep(d,r*.94,r))*smoothstep(spawnAge,0,.55));
      } else {
        shrine=Math.max(shrine,(1-smoothstep(d,r*.86,r*1.15))*smoothstep(spawnAge,0,.40));
      }
    }
    const a=1-Math.exp(-Math.max(0,dt)*12);
    uniforms.uDomainMix.value=THREE.MathUtils.lerp(uniforms.uDomainMix.value,
      Math.max(shrine*.85,insideVoid*.75),a);
    if (uniforms.uShrineAtmosphere) uniforms.uShrineAtmosphere.value = THREE.MathUtils.lerp(
      uniforms.uShrineAtmosphere.value, shrine*(1-insideVoid), a);
    if(shrine>.002 || insideVoid>.002) {
      // Let the closed domain's own horizon dominate overlap; sky tint
      // is otherwise a penumbra of the open Shrine, never a billboard.
      const red=shrine/(shrine+insideVoid);
      uniforms.uDomainTint.value.setRGB(
        .008 + .141*red,.014-.011*red,.037-.026*red,
      );
    }
  }

  _disposeDomain(root) {
    const geometries=new Set(), materials=new Set();
    root.traverse(obj=>{
      if(obj.geometry)geometries.add(obj.geometry);
      for(const mat of [].concat(obj.material||[]))materials.add(mat);
    });
    for(const geo of geometries)geo.dispose();
    for(const mat of materials)mat.dispose();
  }

  clear() {
    this.cuts.clear();
    for (const obj of this.domains.values()) {
      this.root.remove(obj);this._disposeDomain(obj);
    }
    if(this.sky?.uniforms?.uDomainMix)this.sky.uniforms.uDomainMix.value=0;
    if(this.sky?.uniforms?.uShrineAtmosphere)this.sky.uniforms.uShrineAtmosphere.value=0;
    this.domains.clear();
    this.clashWallGroup.visible = false;
    this.wasClashing = false;
    if (this.bannerEl) this.bannerEl.classList.remove("active");
  }

  get size() {
    return this.domains.size;
  }
}
