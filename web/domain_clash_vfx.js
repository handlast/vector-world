import * as THREE from "three";
import { makeVoidLens } from "./unlimited_void_lens.js";
import { attachShrineFormation, makeShrineFog, advanceShrineFormation } from "./shrine_formation.js";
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
        float flow = fract((p.y + age*.037) * 23. + floor(p.x*15.)*.618);
        float tracks = pow(1.-abs(sin(p.x*47.)),10.);
        float data = tracks * smoothstep(.80,.94,flow) * (1.-smoothstep(.95,1.,flow));
        vec3 col=mix(vec3(.003,.004,.013),vec3(.019,.025,.059),clamp(dir.y+.12,0.,1.));
        vec3 field = dir * 6. + vec3(.014*age,0.,0.);
        float cloud = sin(field.x + sin(field.z*1.9)) + .55*sin(field.y*2.3+field.z);
        float veil = exp(-3.8*abs(dir.y + .32*dir.x - .19 + .075*cloud));
        col += veil * (.55+.30*cloud) * vec3(.069,.040,.126);
        col += vec3(.08,.27,.40) * data * veil * max(0.,front);
        vec3 cell = floor(dir * 185.);
        float seed = fract(dot(fract(cell*.1031), fract(cell.yzx*.1137) + 19.19));
        float star = 1.-smoothstep(.08,.36,length(fract(dir*185.)-.5));
        col += step(.93,seed)*star*vec3(.54,.76,1.);
        // Three remote contour shelves slide at different rates as the observer
        // moves relative to the sphere. The contours move slowly to preserve legibility.
        for(int i=0;i<3;i++){
          float n=float(i);
          float y=-.22+n*.09+.065*sin(dir.x*(2.+n)+dir.z*2.+age*(.026+n*.007));
          float shelf=1.-smoothstep(y-.025,y+.004,dir.y);
          col=mix(col,vec3(.026+n*.013,.045+n*.012,.091+n*.024),shelf*.6);
          col+=vec3(.035,.066,.11)*ink(dir.y-y,.0011)*(.8-n*.16);
        }
        // Distant strata only. The former painted circle and artificial
        // accretion disk now exist as world geometry, not backdrop artwork.
        if(front>0.){
          float arc=p.y+.30-.20*p.x*p.x+.035*sin(p.x*5.+age*.025);
          col+=vec3(.11,.15,.24)*ink(arc,.0016)*smoothstep(.3,.72,abs(p.x));
        }
        float alpha=opened*mix(.36,.96,smoothstep(-.56,-.14,dir.y));
        gl_FragColor=vec4(col,alpha);
        #include <colorspace_fragment>
      }`
  });
  const body = new THREE.Mesh(new THREE.SphereGeometry(1,64,40),mat);
  body.name="void-far-horizon"; body.renderOrder=1;
  const outerMat = new THREE.ShaderMaterial({
    side: THREE.FrontSide, transparent: true, depthWrite: false, toneMapped: false,
    uniforms: {
      age: { value: 0 }, opened: { value: 0 }, pressure: { value: 0 }, clashing: { value: 0 }, interior: { value: 0 },
    },
    vertexShader: `
      varying vec3 vNormal;
      varying vec3 vViewDir;
      varying vec3 vLocal;
      void main() {
        vLocal = position;
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vNormal = normalize(normalMatrix * normal);
        vViewDir = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: `
      varying vec3 vNormal;
      varying vec3 vViewDir;
      varying vec3 vLocal;
      uniform float age, opened, pressure, clashing, interior;
      void main() {
        vec3 n = normalize(vNormal);
        vec3 v = normalize(vViewDir);
        float fresnel = pow(1.0 - max(dot(n, v), 0.0), 2.3);
        vec3 baseCol = mix(vec3(.15,.16,.19), vec3(.49,.53,.59), fresnel);
        vec3 q = normalize(vLocal) * 7.;
        q += .34*sin(q.yzx*1.7 + sin(q.zxy));
        vec3 facets = abs(fract(q)-.5);
        float seam = min(facets.x, min(facets.y,facets.z));
        float fracture = (1.-smoothstep(.014,.014+fwidth(seam),seam))
                       * smoothstep(.25,.85,abs(sin(q.x*.62+q.z+q.y*.43)));
        float stress = clashing*.12 + pressure*.88;
        vec3 ray = refract(-v,n,.72);
        float glint = pow(max(0., dot(ray,normalize(vec3(-.6,.30,-.78)))),16.);
        vec3 col = baseCol*.54 + vec3(.38,.52,.64)*glint
                 + mix(vec3(.28,.62,.92),vec3(1.,.22,.35),pressure)*fracture*stress;
        float thickness = .11 + .26*pow(fresnel,.48) + .33*fresnel;
        float alpha = opened * (1.-interior) * clamp(thickness + glint*.13 + fracture*stress*.6,0.,.86);
        gl_FragColor = vec4(col, alpha);
        #include <colorspace_fragment>
      }`
  });
  const outerShell = new THREE.Mesh(new THREE.SphereGeometry(1.005, 48, 32), outerMat);
  outerShell.name = "void-outer-shell"; outerShell.renderOrder = 3;
  const group=new THREE.Group(); group.name="domain-unlimited-void"; group.add(body); group.add(outerShell);
  const lens=makeVoidLens();group.add(lens);group.userData.lens=lens;
  group.userData.body=body;
  group.userData.outerShell=outerShell;
  return group;
}

// A single open sanctuary, built from architectural geometry. Batch by palette:
// share meshes across rafters, beams, fangs and scattered bones.
function makeShrine(){
  const group=new THREE.Group(), body=new THREE.Group();
  group.name="domain-malevolent-shrine"; body.name="open-shrine-building";
  const palette=[0x292431,0x69332e,0x943f36,0x252a36,0xb38364,0xb9ad99,0xf5b78a,0x110409,0x7d1122];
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
  box(0,3.1,0,3.6,3.5,2.2,7);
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
  // Helper for organic 3D bone tubes (ribs, scattered ox skull horns, jaw arches)
  function bone(points,radii,color){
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

  // Manga-faithful Malevolent Shrine: NO ox skull mounted on the shrine facade!
  // Instead, terrifying gaping fanged demonic mouths face ALL directions (N/S/E/W + corners)
  // around the sanctuary interior, with a dark crimson tongue/throat inside.
  function addDemonicMaw(cx, cy, cz, yaw, width, height){
    const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
    const localToWorld = (lx, ly, lz) => [
      cx + lx * cosY + lz * sinY,
      cy + ly,
      cz - lx * sinY + lz * cosY,
    ];
    // Pitch-black gaping throat backing
    shape(new THREE.BoxGeometry(width * 0.92, height * 0.88, 0.45), 7, ...localToWorld(0, 0, -0.35), 0, yaw, 0);
    // Upper & lower visceral crimson gums / lip arches
    const archSegs = 6;
    const upperPts = [], lowerPts = [];
    for (let i = 0; i <= archSegs; i += 1) {
      const u = (i / archSegs) * 2 - 1; // -1..1
      const curve = Math.cos(u * Math.PI * 0.5);
      upperPts.push(localToWorld(u * width * 0.5, height * (0.16 + 0.34 * curve), 0.12 + 0.16 * curve));
      lowerPts.push(localToWorld(u * width * 0.48, -height * (0.14 + 0.32 * curve), 0.14 + 0.18 * curve));
    }
    bone(upperPts, [0.16, 0.22, 0.26, 0.28, 0.26, 0.22, 0.16], 8);
    bone(lowerPts, [0.15, 0.20, 0.24, 0.26, 0.24, 0.20, 0.15], 8);

    // Dense rows of sharp tapered ivory fangs (longer curved canines near corners)
    const fangCount = Math.max(7, Math.round(width * 2.5));
    for (let i = 0; i < fangCount; i += 1) {
      const u = (i / (fangCount - 1)) * 2 - 1;
      const curve = Math.cos(u * Math.PI * 0.5);
      const isCanine = Math.abs(Math.abs(u) - 0.62) < 0.16;
      const uLen = isCanine ? 0.98 : (0.58 + 0.18 * curve);
      const lLen = isCanine ? 0.86 : (0.50 + 0.14 * curve);
      const rad = isCanine ? 0.125 : 0.085;
      const ux = u * width * 0.44;
      const uy = height * (0.14 + 0.32 * curve) - uLen * 0.42;
      const uz = 0.16 + 0.16 * curve;
      shape(new THREE.ConeGeometry(rad, uLen, 5), 5, ...localToWorld(ux, uy, uz), Math.PI, yaw, u * 0.18);

      const ly = -height * (0.12 + 0.30 * curve) + lLen * 0.42;
      shape(new THREE.ConeGeometry(rad * 0.92, lLen, 5), 5, ...localToWorld(ux * 0.96, ly, uz + 0.04), 0, yaw, -u * 0.16);
    }
    // Sinister dark-crimson tongue protruding slightly from the maw
    shape(new THREE.SphereGeometry(width * 0.18, 8, 6), 8, ...localToWorld(0, -height * 0.18, 0.12), 0, yaw, 0);
  }

  // 4 giant cardinal demonic maws (front +Z, back -Z, right +X, left -X)
  addDemonicMaw(0, 3.15, 2.35, 0, 4.4, 3.25);
  addDemonicMaw(0, 3.15, -2.35, Math.PI, 4.4, 3.25);
  addDemonicMaw(3.45, 3.15, 0, Math.PI * 0.5, 3.6, 3.05);
  addDemonicMaw(-3.45, 3.15, 0, -Math.PI * 0.5, 3.6, 3.05);

  // Scattered weathered ox/bull skulls resting on the ground around all four sides of the shrine
  function addGroundOxSkull(gx, gz, yaw, sc = 1.0, tilt = 0.22){
    const cosY = Math.cos(yaw), sinY = Math.sin(yaw);
    // The plinth and the scattered bones share the local support plane.
    const pt = (lx, ly, lz) => [
      gx + (lx * cosY + lz * sinY) * sc,
      .035 + ly * sc,
      gz + (-lx * sinY + lz * cosY) * sc,
    ];
    // Cranium + elongated snout + dark eye sockets
    shape(new THREE.IcosahedronGeometry(sc,1).scale(.52,.31,.48), 5, ...pt(0, 0.28, -0.05), tilt, yaw, 0);
    shape(new THREE.SphereGeometry(sc,9,6).scale(.23,.17,.52), 5, ...pt(0, 0.14, 0.65), tilt + 0.12, yaw, 0);
    for (const s of [-1, 1]) {
      bone([pt(s*.29,.46,.15),pt(s*.50,.42,.23),pt(s*.48,.22,.43),pt(s*.22,.17,.55)],
           [.10*sc,.10*sc,.065*sc,.048*sc],5);
      shape(new THREE.SphereGeometry(sc,7,5).scale(.073,.062,.034),7,...pt(s*.105,.20,1.09),tilt,yaw,0);
      const hPts = [
        pt(s * 0.42, 0.42, -0.18),
        pt(s * 0.88, 0.56, -0.10),
        pt(s * 1.24, 0.88, 0.12),
        pt(s * 1.32, 1.26, 0.36),
      ];
      bone(hPts.slice(0, 3), [0.15 * sc, 0.12 * sc, 0.08 * sc], 5);
      bone(hPts.slice(2), [0.08 * sc, 0.015 * sc], 4);
    }
  }
  const scatteredSkulls = [
    [-5.6, 4.9, 0.52, 1.25, 0.16],
    [5.5, 4.7, -0.58, 1.18, 0.22],
    [-6.8, 1.1, 1.38, 1.12, 0.14],
    [6.9, -0.7, -1.55, 1.28, 0.18],
    [-5.4, -5.0, 2.35, 1.15, 0.24],
    [5.2, -5.4, -2.50, 1.20, 0.18],
    [-2.1, 5.9, 0.22, 1.10, 0.20],
    [2.5, 5.6, -0.28, 1.16, 0.16],
  ];
  for (const [gx, gz, yaw, sc, tilt] of scatteredSkulls) {
    addGroundOxSkull(gx, gz, yaw, sc, tilt);
  }

  // Bowed flank ribs framing the lower sanctuary sides
  for(const side of [-1,1]){
    bone([[side*4.32,1.18,-2.3],[side*4.46,1.24,-.42],[side*4.70,1.12,2.0],[side*4.97,.99,3.41]],
      [.20,.25,.23,.14],5);
    for(let i=0;i<4;i++){
      const z=3.03-i*1.45, h=2.1+(3-i)*.19;
      bone([[side*4.65,1.15,z],[side*5.16,1.63,z+.14],[side*5.40,h+.11,z+.16],
         [side*5.30,h+.81,z+.02],[side*4.96,h+1.21,z-.17],[side*4.72,h+1.23,z-.32]],
         [.20,.21,.158,.12,.070,.015],5);
    }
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
      const light=.76+.24*Math.max(0,normal.getX(v)*-.43+normal.getY(v)*.72+normal.getZ(v)*.53);
      color.set([light,light*.975,light*.955],v*3);
    }
    merged.setAttribute('color',new THREE.BufferAttribute(color,3));
    // Wood, lacquer, enamel and the gums catch a moving highlight at
    // different widths. Rough bone variation is baked once per vertex.
    const gloss = [6,24,42,72,36,20,14,5,88][i];
    const specular = [0x211923,0x773531,0xa55143,0x86748b,0xb59972,0xb3a48d,0x957051,0x200d19,0xdb777c][i];
    const mat=new THREE.MeshPhongMaterial({color:palette[i],specular,shininess:gloss,
      vertexColors:true,side:THREE.DoubleSide});
    if(i===6){mat.emissive.setHex(0xf4974c);mat.emissiveIntensity=.5;}
    const batch=new THREE.Mesh(merged,mat);
    if(i===5)batch.name="shrine-carved-bone";
    if(i===8)batch.name="shrine-four-maws";
    body.add(batch);geos.forEach(g=>g.dispose());
  });
  const fog=makeShrineFog(); attachShrineFormation(body);
  body.visible=false;
  group.add(body,fog);group.userData.body=body;group.userData.fog=fog;return group;
}

function dispose(group){
  const geos=new Set(),mats=new Set();
  group.traverse(o=>{
    if(o.geometry)geos.add(o.geometry);
    if(o.material)for(const m of Array.isArray(o.material)?o.material:[o.material])mats.add(m);
  });
  for(const g of geos)g.dispose();
  for(const m of mats)m.dispose();
}
function seam(){
  const g=new THREE.Group();g.visible=false;g.name="authoritative-clash-seam";
  const wallMat = new THREE.ShaderMaterial({
    side: THREE.DoubleSide, transparent: true, depthWrite: false,
    blending: THREE.AdditiveBlending, toneMapped: false,
    uniforms: {
      uTime: { value: 0 },
      uBalance: { value: 0.5 },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      varying vec2 vUv;
      uniform float uTime, uBalance;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float jag = (uBalance-.5)*.24 + 0.08 * sin(p.y * 16.0 + uTime * 9.0) + 0.04 * sin(p.y * 37.0 - uTime * 14.0);
        float d = abs(p.x - jag);
        float core = exp(-d * 18.0);
        float halo = exp(-d * 4.5);
        float vFade = (1.-smoothstep(.25,1.,abs(p.y))) * (1.-smoothstep(.35,1.,abs(p.x)));
        float split = jag + .16*sin(p.y*8.+uTime*1.8)*cos(p.y*12.);
        float filament = exp(-70.*abs(p.x-split))*smoothstep(.05,.35,abs(p.y));
        vec3 voidCol = vec3(0.28, 0.82, 1.0);
        vec3 shrineCol = vec3(1.0, 0.16, 0.26);
        vec3 sideCol = p.x < jag ? voidCol : shrineCol;
        float pulse = 0.82 + 0.18 * sin(uTime * 11.0 + p.y * 6.0);
        vec3 col = mix(sideCol * 1.15, vec3(1.0, 0.96, 1.0), core) * pulse;
        float alpha = clamp((core * 0.89 + halo * 0.22 + filament*.62) * vFade, 0.0, 0.95);
        gl_FragColor = vec4(col, alpha);
        #include <colorspace_fragment>
      }`
  });
  const wall = new THREE.Mesh(new THREE.PlaneGeometry(18, 28), wallMat);
  wall.position.y = 13.0;
  wall.renderOrder = 6;
  g.add(wall);
  const rings = [];
  for (let i = 0; i < 3; i++) {
    const rMat = new THREE.MeshBasicMaterial({
      color: i % 2 === 0 ? 0x62d8ff : 0xff2b4a,
      transparent: true, opacity: 0.72 - i * 0.16,
      blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
    });
    const ring = new THREE.Mesh(new THREE.TorusGeometry(3.2 + i * 2.6, 0.052, 5, 40, Math.PI*(.57+i*.18)), rMat);
    ring.position.y = 7.5;
    ring.renderOrder = 7;
    g.add(ring);
    rings.push(ring);
  }
  for (let b = 0; b < 5; b++) {
    const pts = [];
    const angle = (b / 5) * Math.PI * 2;
    for (let i = 0; i <= 14; i++) {
      const t = i / 14;
      const r = t * 8.5;
      const jitter = Math.sin(i * 3.7 + b * 2.1) * 0.65 * Math.sin(t * Math.PI);
      pts.push(new THREE.Vector3(Math.cos(angle) * r + jitter, 7.5 + Math.sin(angle) * r * 1.35 + jitter * 0.5, (b - 2) * 0.12));
    }
    const bolt = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({ color: b % 2 === 0 ? 0xa8ecff : 0xff627a, transparent: true, opacity: 0.88 })
    );
    g.add(bolt);
  }
  g.userData.wallMat = wallMat;
  g.userData.rings = rings;
  g.userData.time = 0;
  return g;
}

function makeFallingBlossomAura() {
  const g = new THREE.Group();
  g.name = "falling-blossom-emotion-aura";
  const shellMat = new THREE.ShaderMaterial({
    side: THREE.FrontSide, transparent: true, depthWrite: false,
    blending: THREE.AdditiveBlending, toneMapped: false,
    uniforms: { uTime: { value: 0 } },
    vertexShader: `
      varying vec3 vN; varying vec3 vV;
      void main() {
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vN = normalize(normalMatrix * normal);
        vV = normalize(-mv.xyz);
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: `
      varying vec3 vN; varying vec3 vV; uniform float uTime;
      void main() {
        float fres = pow(1.0 - max(dot(normalize(vN), normalize(vV)), 0.0), 2.1);
        float shimmer = 0.78 + 0.22 * sin(uTime * 18.0 + vN.y * 12.0);
        vec3 col = mix(vec3(0.32, 0.85, 1.0), vec3(0.95, 0.99, 1.0), fres) * shimmer;
        gl_FragColor = vec4(col, clamp(0.14 + fres * 0.78, 0.0, 0.92));
        #include <colorspace_fragment>
      }`
  });
  const shell = new THREE.Mesh(new THREE.SphereGeometry(1.65, 28, 20), shellMat);
  shell.position.y = 1.65;
  shell.renderOrder = 6;
  g.add(shell);

  // Orbiting icy-white counter-slash arcs & blossom sparks
  const blades = [];
  const bladeGeo = new THREE.PlaneGeometry(1.6, 0.14);
  for (let i = 0; i < 14; i++) {
    const bMat = new THREE.MeshBasicMaterial({
      color: i % 2 === 0 ? 0xe0f7ff : 0x4de2ff,
      transparent: true, opacity: 0.88, side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending, depthWrite: false,
    });
    const blade = new THREE.Mesh(bladeGeo, bMat);
    const a = (i / 14) * Math.PI * 2;
    const h = 0.55 + (i % 5) * 0.55;
    blade.position.set(Math.cos(a) * 1.85, h, Math.sin(a) * 1.85);
    blade.rotation.set(0.45 * Math.sin(i * 1.7), -a + Math.PI * 0.5, 0.65 * Math.cos(i * 2.3));
    blade.renderOrder = 7;
    g.add(blade);
    blades.push(blade);
  }
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(1.9, 0.06, 8, 40),
    new THREE.MeshBasicMaterial({ color: 0x7ceeff, transparent: true, opacity: 0.85, blending: THREE.AdditiveBlending, depthWrite: false })
  );
  ring.rotation.x = Math.PI * 0.5;
  ring.position.y = 0.18;
  g.add(ring);

  g.userData = { shellMat, blades, ring, time: 0 };
  return g;
}

export class DomainClashVfx {
  constructor(scene){
    this.root=new THREE.Group();this.root.name="domain-clash-vfx-root";scene.add(this.root);
    this.cuts=new ShrineCutMarks(this.root);
    this.furnace=new ShrineFurnaceBlastFx(this.root);
    this.domains=new Map();this.fbeAuras=new Map();this.clashWallGroup=seam();this.root.add(this.clashWallGroup);
    this.wasClashing=false;this.shrineWeight=0;this.voidWeight=0;this.sky=null;
  }
  sync(items,{authoritative=false,clashPoint=null,events,actors}={}){
    this.cuts.sync(items,{authoritative});
    this.furnace.sync(items,events,actors);
    const live=new Set();let fresh=false,voidDom=null,shrineDom=null;
    for(const item of Array.isArray(items)?items:[]){
      if(![VOID,SHRINE].includes(item?.id)||!finite3(item.center)||!(Number.isFinite(item.radius)&&item.radius>0)||item.remaining<=0)continue;
      const key=item.owner+':'+item.id+':'+(item.opened_at??0);live.add(key);
      let obj=this.domains.get(key);
      if(!obj){
        obj=item.id===VOID?makeVoid():makeShrine();
        const caster=actors?.find(a=>a.id===item.owner);
        obj.userData.age=Math.max(0,item.age??0);obj.userData.yawSet=false;obj.userData.kind=item.id;
        if(item.id===SHRINE&&Number.isFinite(caster?.yaw)){
          obj.rotation.y=caster.yaw;obj.userData.yawSet=true;
        }
        this.root.add(obj);this.domains.set(key,obj);fresh=true;
      }
      if(Number.isFinite(item.age)&&item.age>obj.userData.age+.11) obj.userData.age=item.age;
      obj.userData.radius=item.radius;
      obj.userData.clashing=item.clashing===true;
      obj.userData.pressure=item.max_barrier_hp>0?1-THREE.MathUtils.clamp(item.barrier_hp/item.max_barrier_hp,0,1):0;
      if(item.id===VOID||!obj.userData.anchorSet){obj.position.fromArray(item.center);obj.userData.anchorSet=true;}
      if(item.id===VOID)voidDom=obj;else shrineDom=obj;
    }
    for(const [key,obj] of this.domains)if(!live.has(key)){this.root.remove(obj);dispose(obj);this.domains.delete(key);}
    const clash=Boolean(voidDom?.userData.clashing && shrineDom?.userData.clashing);
    if(clash){
      if(finite3(clashPoint))this.clashWallGroup.position.fromArray(clashPoint);
      else if(!this.wasClashing)this.clashWallGroup.position.copy(voidDom.position).lerp(shrineDom.position,.5);
      const dx = shrineDom.position.x - voidDom.position.x;
      const dz = shrineDom.position.z - voidDom.position.z;
      if (Math.hypot(dx, dz) > 0.05) {
        this.clashWallGroup.rotation.y = Math.atan2(dx, dz) + Math.PI * 0.5;
      }
      const voidItem = (Array.isArray(items) ? items : []).find(d => d?.id === VOID);
      if (this.clashWallGroup.userData.wallMat && Number.isFinite(voidItem?.clash_percent)) {
        this.clashWallGroup.userData.wallMat.uniforms.uBalance.value = THREE.MathUtils.clamp(voidItem.clash_percent / 100, 0, 1);
      }
    }
    this.clashWallGroup.visible=clash;this.wasClashing=clash;
    const liveFbe = new Set();
    for (const actor of Array.isArray(actors) ? actors : []) {
      if (!(actor?.falling_blossom > 0) || !finite3(actor.pos)) continue;
      liveFbe.add(actor.id);
      let aura = this.fbeAuras.get(actor.id);
      if (!aura) {
        aura = makeFallingBlossomAura();
        this.root.add(aura);
        this.fbeAuras.set(actor.id, aura);
      }
      aura.position.set(actor.pos[0], actor.pos[1], actor.pos[2]);
    }
    for (const [id, aura] of this.fbeAuras) {
      if (!liveFbe.has(id)) { this.root.remove(aura); dispose(aura); this.fbeAuras.delete(id); }
    }
    return fresh;
  }
  update(dt,camera,sky,environmentMaterial,groundAt,footingAt){
    const step=Math.min(.16,Math.max(0,Number(dt)||0));
    this.cuts.update(step);
    this.furnace.update(step);
    this.furnace.bindSurface(environmentMaterial);
    let shrine=0,insideVoid=0;
    const pool = environmentMaterial?.uniforms?.uShrinePool?.value;
    if(pool)pool.w=0;
    if(environmentMaterial)this.environmentMaterial=environmentMaterial;
    if(sky)this.sky=sky;
    for(const obj of this.domains.values()){
      const u=obj.userData,body=u.body;
      u.age+=step;
      const open=ease(u.age,0,u.kind===VOID?.66:.62);
      if(camera && !u.yawSet){
        const dx=camera.position.x-obj.position.x,dz=camera.position.z-obj.position.z;
        if(Math.hypot(dx,dz)>.05){
          u.yawSet=true;const yaw=Math.atan2(dx,dz);
          if(u.kind===VOID){
            const f=body.material.uniforms.facing.value.set(-Math.sin(yaw+.132),.38,-Math.cos(yaw+.132)).normalize();
            // Decide world placement once on opening. Never follows the camera.
            u.lens.position.set(f.x*.49, .32, f.z*.49).multiplyScalar(u.radius);
          }
          else obj.rotation.y=yaw;
        }
      }
      const d=camera?camera.position.distanceTo(obj.position):Infinity;
      const local=1-ease(d,u.radius*.86,u.radius);
      if(u.kind===VOID){
        body.scale.setScalar(u.radius);u.lens.visible=open>.02;
        u.lens.scale.setScalar(Math.max(.001, u.radius*.15*open));
        const uni=body.material.uniforms;uni.opened.value=open;uni.age.value=u.age;uni.pressure.value=u.clashing?u.pressure:0;
        if (u.outerShell) {
          u.outerShell.scale.setScalar(u.radius);
          const ou = u.outerShell.material.uniforms;
          ou.opened.value = open; ou.age.value = u.age;
          ou.pressure.value = u.clashing ? u.pressure : 0;
          ou.clashing.value = u.clashing ? 1.0 : 0.0;
          ou.interior.value = 1-ease(d,u.radius*.97,u.radius*1.015);
        }
        insideVoid=Math.max(insideVoid,local*open);
      }else{
        // Fixed at cast orientation on the support plane, never follows the fighter.
        const reach=Math.min(7.6,u.radius*.20);
        if(u.supportY==null&&u.yawSet){
          const footing=footingAt?.(obj.position.toArray(),obj.rotation.y,reach);
          if(footing){
            u.offsetX=footing.x;u.offsetZ=footing.z;u.supportY=footing.y;
          }else{
            body.position.set(0,0,-reach);
            const anchor=body.getWorldPosition(new THREE.Vector3());
            u.supportY=groundAt?.(anchor.x,anchor.z,obj.position.y)??obj.position.y-1.5;
          }
        }
        body.position.set(u.offsetX??0,(u.supportY??obj.position.y-1.5)-obj.position.y,u.offsetZ??-reach);
        u.fog.position.copy(body.position);
        advanceShrineFormation(body,u.fog,u.age);
        if(pool && open>.01){
          const origin=body.getWorldPosition(u.poolOrigin ??= new THREE.Vector3());
          pool.set(origin.x,origin.y,origin.z,open);
          environmentMaterial.uniforms.uShrineAge.value=u.age;
          environmentMaterial.uniforms.uShrineAxis?.value.set(Math.cos(obj.rotation.y), Math.sin(obj.rotation.y));
        }
        // Open-barrier sky has a penumbra at the edge, unlike the closed shell.
        shrine=Math.max(shrine,open*(1-ease(d,u.radius*.82,u.radius*1.18)));
      }
    }
    if (this.clashWallGroup.visible && this.clashWallGroup.userData.wallMat) {
      this.clashWallGroup.userData.time += step;
      const t = this.clashWallGroup.userData.time;
      this.clashWallGroup.userData.wallMat.uniforms.uTime.value = t;
      for (const [idx, ring] of (this.clashWallGroup.userData.rings || []).entries()) {
        const pulse = 1.0 + 0.14 * Math.sin(t * 6.5 + idx * 1.9);
        ring.scale.setScalar(pulse);
        ring.rotation.z = idx*2.1 + t * (idx % 2 === 0 ? 1.4 : -1.8);
      }
    }
    for (const aura of this.fbeAuras.values()) {
      aura.userData.time += step;
      const t = aura.userData.time;
      aura.userData.shellMat.uniforms.uTime.value = t;
      aura.rotation.y = t * 5.2;
      aura.userData.ring.scale.setScalar(1.0 + 0.08 * Math.sin(t * 14.0));
      for (const [idx, blade] of aura.userData.blades.entries()) {
        blade.material.opacity = 0.45 + 0.55 * Math.abs(Math.sin(t * 16.0 + idx * 1.1));
      }
    }
    const factor=1-Math.exp(-step*5);
    this.shrineWeight+=(shrine-this.shrineWeight)*factor;this.voidWeight+=(insideVoid-this.voidWeight)*factor;
    this.environmentMaterial?.uniforms?.uDomainLight?.value.set(this.shrineWeight,this.voidWeight);
    if(!sky)return;
    sky.uniforms.uShrineWeight.value=this.shrineWeight;sky.uniforms.uVoidWeight.value=this.voidWeight;
    sky.uniforms.uTime.value+=step;
  }
  clear(){
    this.cuts.clear();
    this.furnace.clear();
    for(const obj of this.domains.values()){this.root.remove(obj);dispose(obj);}
    this.domains.clear();
    for (const aura of this.fbeAuras.values()) { this.root.remove(aura); dispose(aura); }
    this.fbeAuras.clear();
    this.wasClashing=false;this.clashWallGroup.visible=false;
    this.shrineWeight=this.voidWeight=0;
    this.environmentMaterial?.uniforms?.uDomainLight?.value.set(0,0);
    this.environmentMaterial?.uniforms?.uShrinePool?.value.set(0,0,0,0);
    if(this.sky){this.sky.uniforms.uVoidWeight.value=0;this.sky.uniforms.uShrineWeight.value=0;}
  }
  get size(){return this.domains.size;}
}
