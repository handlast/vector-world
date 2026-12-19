import * as THREE from "three";
import { makeVoidLens } from "./unlimited_void_lens.js";
import { advanceShrineFormation } from "./shrine_formation.js";
import { ShrineCutMarks } from "./shrine_cut_marks.js";
import { makeFallingBlossomAura, syncFallingBlossom, advanceFallingBlossom } from "./falling_blossom_counter_fx.js";
import { ShrineFurnaceBlastFx } from "./shrine_furnace_blast_fx.js";
import { DomainBreakFx, liveDomainEvents } from "./domain_break_fx.js";
import { makeShrine } from "./shrine_model.js";

// Visuals are consumers of DomainManager snapshots. No casts, timers dealing damage,
// invented radii/owners, or moves to make two domains appear to collide.
const VOID = "unlimited_void", SHRINE = "malevolent_shrine", LOVE = "authentic_mutual_love";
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
        vec3 col=mix(vec3(.0004,.0008,.004),vec3(.002,.006,.020),clamp(dir.y+.12,0.,1.));
        vec3 field = dir * 6. + vec3(.014*age,0.,0.);
        float cloud = sin(field.x + sin(field.z*1.9)) + .55*sin(field.y*2.3+field.z);
        float veil = exp(-3.8*abs(dir.y + .32*dir.x - .19 + .075*cloud));
        col += veil * (.55+.30*cloud) * vec3(.022,.012,.058);
        // Bent luminous strata behind the core. This shell is fixed in the
        // world; the much nearer opaque lens has independent parallax.
        float band=dir.y+.27*dir.x-.53+.095*cloud;
        float streaks=.51+.29*sin(180.*band+2.*field.z)+.2*cos(420.*band-3.*age);
        col+=vec3(.012,.065,.152)*exp(-13.*abs(band))*(.28+streaks);
        col+=vec3(.032,.016,.14)*exp(-19.*abs(band-.23))*.35;
        // Offset points independently to avoid latitude/longitude ladders.
        vec3 fieldPos=dir*154., cell=floor(fieldPos);
        vec3 seed=fract(cell*vec3(.1031,.1173,.0973));
        seed+=dot(seed,seed.yzx+33.33);
        seed=fract((seed.xxy+seed.yzz)*seed.zyx);
        float star=1.-smoothstep(.04,.30,length(fract(fieldPos)-.3-.4*seed));
        col+=step(.897,fract(seed.x*16.31))*star*vec3(.54,.76,1.);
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
        // Outside attacks were invisible to both participants: the old fracture
        // pass was front-face only. A second, sparse network now reads inside.
        if (pressure>.07) {
          vec3 q=dir*4.;
          q+=.27*sin(q.yzx*1.7+sin(q.zxy))+.045*sin(q.zxy*12.);
          vec3 f=abs(fract(q)-.5);
          float dist=min(f.x,min(f.y,f.z));
          float tension=smoothstep(.44,1.1,pressure+.37*sin(dot(q,vec3(.72,.32,1.13))));
          float cut=ink(dist,.002+.003*pressure)*tension*smoothstep(-.1,.32,dir.y);
          cut*=.54+.46*abs(sin(2.*q.y+q.z-.6*age));
          col+=mix(vec3(.21,.66,.95),vec3(.92,.10,.13),pressure)*cut*(.16+.42*pressure);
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
        float ndv=clamp(dot(n,v),0.,1.);
        float fresnel=pow(1.-ndv,2.3);
        // Distance travelled through a hollow dielectric. The inner
        // tangency reads as a second edge, leaving the centre transparent.
        float impact=sqrt(max(0.,1.-ndv*ndv));
        float shellPath=ndv-sqrt(max(0.,.915*.915-impact*impact));
        float seamAA=max(.001,fwidth(impact));
        float inner=1.-smoothstep(.001,.004+seamAA,abs(impact-.915));
        float outer=1.-smoothstep(.002,.008+seamAA,1.-impact);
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
        float density=clamp(shellPath*2.6,0.,1.);
        col+=vec3(.23,.26,.30)*density+vec3(.28,.43,.62)*inner+.37*outer;
        float thickness=.096+.43*density*density+.20*inner+.58*outer+.21*fresnel;
        float alpha = opened * (1.-interior) * clamp(thickness + glint*.13 + fracture*stress*.6,0.,.86);
        gl_FragColor = vec4(col, alpha);
        #include <colorspace_fragment>
      }`
  });
  const outerShell = new THREE.Mesh(new THREE.SphereGeometry(1, 80, 56), outerMat);
  outerShell.name = "void-outer-shell"; outerShell.renderOrder = 3;
  const group=new THREE.Group(); group.name="domain-unlimited-void"; group.add(body); group.add(outerShell);
  const lens=makeVoidLens();group.add(lens);group.userData.lens=lens;
  group.userData.body=body;
  group.userData.outerShell=outerShell;
  return group;
}

function makeMutualLove() {
  // Canon-inspired "真贋相愛" (Authentic Mutual Love):
  // - Outer closed barrier (FrontSide): crystalline amethyst-plum shell with rose-gold fresnel & stress cracks.
  // - Inner otherworld dome (BackSide): twilight-dusk horizon, ruined monolithic silhouettes, overhead knotted
  //   ceremonial cords (mizuhiki/bond motif), and drifting cursed-energy motes.
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide, transparent: true, depthWrite: false, toneMapped: false,
    uniforms: {
      age: { value: 0 }, opened: { value: 0 }, pressure: { value: 0 },
      facing: { value: new THREE.Vector3(0, .25, -.96).normalize() },
    },
    vertexShader: `
      varying vec3 vLocal;
      void main() {
        vLocal = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }`,
    fragmentShader: `
      varying vec3 vLocal;
      uniform vec3 facing;
      uniform float age, opened, pressure;
      float ink(float d, float width) { return 1.0 - smoothstep(width, width + max(fwidth(d), 0.001), abs(d)); }
      void main() {
        vec3 dir = normalize(vLocal);
        float h = clamp(dir.y * 0.5 + 0.5, 0.0, 1.0);
        // Twilight plum-indigo zenith -> dusty rose dusk -> warm amber-rose horizon
        vec3 zenith = vec3(0.055, 0.025, 0.095);
        vec3 mid = vec3(0.19, 0.085, 0.175);
        vec3 horizon = vec3(0.42, 0.21, 0.24);
        vec3 col = mix(horizon, mid, smoothstep(0.46, 0.68, h));
        col = mix(col, zenith, smoothstep(0.64, 0.94, h));

        // Soft drifting dusk clouds
        float az = atan(dir.z, dir.x);
        float cloud = sin(az * 3.0 + age * 0.08) * 0.5 + sin(az * 7.0 - dir.y * 9.0 + age * 0.05) * 0.35;
        float veil = exp(-6.0 * abs(dir.y - 0.16 - 0.05 * cloud));
        col += veil * vec3(0.24, 0.11, 0.16) * 0.55;

        // Micro-pixel voxel quantization for inner dome cords & ruined silhouettes
        float qAz = floor(az * 96.0) / 96.0;
        float qY = floor(dir.y * 128.0) / 128.0;

        // Overhead braided shimenawa bond-cord ribbons + knot bosses + stepped voxel shide
        for (int i = 0; i < 3; i++) {
          float fi = float(i);
          float bandY = 0.27 + fi * 0.16 + 0.085 * sin(qAz * (2.0 + fi) + fi * 1.9 + age * 0.05);
          float dy = qY - bandY;
          float thickness = 0.011 - fi * 0.0018;
          float ribbon = 1.0 - step(thickness, abs(dy));
          float weave = 0.58 + 0.42 * step(0.45, fract(qAz * 36.0 + sign(dy) * 0.25 + fi * 0.33));
          float knot = (1.0 - step(0.019, abs(dy))) * step(0.84, fract(qAz * 3.5 + fi * 0.41));
          vec3 cordCol = (i == 1) ? vec3(0.96, 0.78, 0.44) : vec3(0.86, 0.24, 0.42);
          float cordMask = clamp(ribbon + knot * 0.85, 0.0, 1.0) * smoothstep(0.02, 0.16, dir.y);
          col = mix(col, cordCol * mix(weave, 1.15, knot), cordMask * 0.78);
          // Stepped paper shide pendants hanging from the lower cord
          if (i == 0) {
            float cellAz = fract(qAz * 5.0 + 0.15);
            float hang = step(0.44, cellAz) * step(cellAz, 0.56);
            float drop = bandY - qY;
            float zig = step(0.006, drop) * step(drop, 0.072);
            float shideStep = step(0.25, fract(drop * 42.0 + cellAz * 3.0));
            col = mix(col, vec3(0.98, 0.93, 0.84), hang * zig * shideStep * 0.75 * smoothstep(0.02, 0.12, dir.y));
          }
        }

        // Two-tier stepped voxel ruined silhouettes: far monoliths + mid broken archways
        float farCol = floor(qAz * 18.0);
        float farH = (0.032 + 0.075 * fract(sin(farCol * 78.233) * 43758.5453)) * step(0.22, fract(qAz * 18.0)) - 0.015;
        float farMask = (1.0 - step(farH, qY)) * smoothstep(-0.28, -0.05, dir.y);
        col = mix(col, vec3(0.085, 0.042, 0.105), farMask * 0.62);

        float midCol = floor(qAz * 9.0 + 0.5);
        float pillar = step(0.18, fract(qAz * 9.0)) * step(fract(qAz * 9.0), 0.34);
        float lintel = step(0.12, fract(qAz * 9.0)) * step(fract(qAz * 9.0), 0.72) * step(0.048, qY) * (1.0 - step(0.068, qY));
        float midH = (0.045 + 0.055 * abs(sin(midCol * 12.7))) * pillar - 0.02;
        float midMask = clamp((1.0 - step(midH, qY)) * pillar + lintel * step(0.35, fract(sin(midCol * 19.1) * 913.7)), 0.0, 1.0);
        midMask *= smoothstep(-0.28, -0.04, dir.y);
        col = mix(col, vec3(0.038, 0.018, 0.048), midMask * 0.9);
        col += vec3(0.84, 0.54, 0.36) * (1.0 - step(0.008, abs(qY - max(farH, midH)))) * smoothstep(-0.08, 0.06, dir.y) * 0.42;

        // Subtle drifting golden-rose spirit motes
        vec3 cellPos = dir * 96.0 + vec3(0.0, -age * 0.35, 0.0);
        vec3 cell = floor(cellPos);
        vec3 seed = fract(cell * vec3(0.1031, 0.1173, 0.0973));
        seed += dot(seed, seed.yzx + 33.33);
        seed = fract((seed.xxy + seed.yzz) * seed.zyx);
        float mote = 1.0 - smoothstep(0.04, 0.26, length(fract(cellPos) - 0.3 - 0.4 * seed));
        col += step(0.935, fract(seed.x * 19.7)) * mote * vec3(1.0, 0.84, 0.56) * smoothstep(-0.05, 0.4, dir.y);

        // Interior fracture cracks under external shell pressure
        if (pressure > 0.07) {
          vec3 q = dir * 4.5;
          q += 0.25 * sin(q.yzx * 1.8 + sin(q.zxy)) + 0.04 * sin(q.zxy * 11.0);
          vec3 f = abs(fract(q) - 0.5);
          float dist = min(f.x, min(f.y, f.z));
          float tension = smoothstep(0.42, 1.05, pressure + 0.35 * sin(dot(q, vec3(0.7, 0.35, 1.1))));
          float cut = ink(dist, 0.0025 + 0.003 * pressure) * tension * smoothstep(-0.1, 0.3, dir.y);
          col += mix(vec3(0.98, 0.78, 0.42), vec3(0.98, 0.18, 0.34), pressure) * cut * (0.22 + 0.48 * pressure);
        }

        float alpha = opened * mix(0.42, 0.96, smoothstep(-0.48, -0.08, dir.y));
        gl_FragColor = vec4(col, alpha);
        #include <colorspace_fragment>
      }`
  });
  const body = new THREE.Mesh(new THREE.SphereGeometry(1, 64, 40), mat);
  body.name = "love-far-horizon";
  body.renderOrder = 1;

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
        float ndv = clamp(dot(n, v), 0.0, 1.0);
        float fresnel = pow(1.0 - ndv, 2.2);
        float impact = sqrt(max(0.0, 1.0 - ndv * ndv));
        float shellPath = ndv - sqrt(max(0.0, 0.915 * 0.915 - impact * impact));
        float seamAA = max(0.001, fwidth(impact));
        float inner = 1.0 - smoothstep(0.001, 0.004 + seamAA, abs(impact - 0.915));
        float outer = 1.0 - smoothstep(0.002, 0.008 + seamAA, 1.0 - impact);

        // Deep plum-amethyst barrier membrane with rose-gold rim & woven cord sheen
        vec3 baseCol = mix(vec3(0.18, 0.08, 0.22), vec3(0.68, 0.36, 0.56), fresnel);
        vec3 q = normalize(vLocal) * 7.5;
        q += 0.32 * sin(q.yzx * 1.7 + sin(q.zxy));
        vec3 facets = abs(fract(q) - 0.5);
        float seam = min(facets.x, min(facets.y, facets.z));
        float fracture = (1.0 - smoothstep(0.014, 0.014 + fwidth(seam), seam))
                       * smoothstep(0.24, 0.86, abs(sin(q.x * 0.6 + q.z + q.y * 0.45)));
        float stress = clashing * 0.16 + pressure * 0.84;
        vec3 ray = refract(-v, n, 0.74);
        float glint = pow(max(0.0, dot(ray, normalize(vec3(-0.55, 0.35, -0.75)))), 14.0);
        vec3 col = baseCol * 0.62 + vec3(0.95, 0.74, 0.48) * glint * 0.65
                 + mix(vec3(0.96, 0.74, 0.44), vec3(1.0, 0.22, 0.38), pressure) * fracture * stress;
        float density = clamp(shellPath * 2.5, 0.0, 1.0);
        col += vec3(0.24, 0.11, 0.26) * density + vec3(0.86, 0.52, 0.68) * inner * 0.8 + vec3(0.98, 0.82, 0.56) * outer * 0.55;
        float thickness = 0.14 + 0.42 * density * density + 0.22 * inner + 0.56 * outer + 0.24 * fresnel;
        float alpha = opened * (1.0 - interior) * clamp(thickness + glint * 0.14 + fracture * stress * 0.62, 0.0, 0.88);
        gl_FragColor = vec4(col, alpha);
        #include <colorspace_fragment>
      }`
  });
  const outerShell = new THREE.Mesh(new THREE.SphereGeometry(1, 80, 56), outerMat);
  outerShell.name = "love-outer-shell";
  outerShell.renderOrder = 3;

  const group = new THREE.Group();
  group.name = "domain-authentic-mutual-love";
  group.add(body);
  group.add(outerShell);
  group.userData.body = body;
  group.userData.outerShell = outerShell;
  group.userData.lens = null;
  return group;
}


// A single open sanctuary, built from architectural geometry. Batch by palette:
// share meshes across rafters, beams, fangs and scattered bones.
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
      uLeftCol: { value: new THREE.Vector3(0.28, 0.82, 1.0) },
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
      uniform vec3 uLeftCol;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float jag = (uBalance-.5)*.24 + 0.08 * sin(p.y * 16.0 + uTime * 9.0) + 0.04 * sin(p.y * 37.0 - uTime * 14.0);
        float d = abs(p.x - jag);
        float core = exp(-d * 18.0);
        float halo = exp(-d * 4.5);
        float vFade = (1.-smoothstep(.25,1.,abs(p.y))) * (1.-smoothstep(.35,1.,abs(p.x)));
        float split = jag + .16*sin(p.y*8.+uTime*1.8)*cos(p.y*12.);
        float filament = exp(-70.*abs(p.x-split))*smoothstep(.05,.35,abs(p.y));
        vec3 voidCol = uLeftCol;
        vec3 shrineCol = vec3(1.0, 0.16, 0.26);
        vec3 sideCol = p.x < jag ? voidCol : shrineCol;
        float pulse = 0.82 + 0.18 * sin(uTime * 11.0 + p.y * 6.0);
        vec3 col = mix(sideCol * 1.15, vec3(1.0, 0.96, 1.0), core) * pulse;
        float alpha = clamp((core * .76 + halo * .19 + filament*.62) * vFade, 0.0, .87);
        // Open at eye height: the seam must never obscure a centred opponent.
        alpha *= smoothstep(-.90,-.55,p.y);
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

export class DomainClashVfx {
  constructor(scene){
    this.root=new THREE.Group();this.root.name="domain-clash-vfx-root";scene.add(this.root);
    this.cuts=new ShrineCutMarks(this.root);
    this.furnace=new ShrineFurnaceBlastFx(this.root);
    this.breaks=new DomainBreakFx(dispose);this.domainSeq=null;this.liveEvents=[];
    this.domains=new Map();this.fbeAuras=new Map();this.clashWallGroup=seam();this.root.add(this.clashWallGroup);
    this.wasClashing=false;this.shrineWeight=0;this.voidWeight=0;this.loveWeight=0;this.sky=null;
  }
  sync(items,{authoritative=false,clashPoint=null,events,actors,domainTime}={}){
    const delta=liveDomainEvents(events,this.domainSeq,domainTime);
    this.liveEvents=delta.fresh;
    const joined=this.domainSeq===null;
    this.domainSeq=delta.seq;
    this.cuts.sync(items,{authoritative});
    this.furnace.sync(items,events,actors,domainTime);
    const live=new Set();let fresh=false,voidDom=null,loveDom=null,shrineDom=null;
    for(const item of Array.isArray(items)?items:[]){
      if(![VOID,SHRINE,LOVE].includes(item?.id)||!finite3(item.center)||!(Number.isFinite(item.radius)&&item.radius>0)||item.remaining<=0)continue;
      const key=item.owner+':'+item.id+':'+(item.opened_at??0);live.add(key);
      let obj=this.domains.get(key);
      if(!obj){
        obj=item.id===VOID?makeVoid():(item.id===LOVE?makeMutualLove():makeShrine());
        const caster=actors?.find(a=>a.id===item.owner);
        obj.userData.age=Math.max(0,item.age??0);obj.userData.yawSet=false;obj.userData.kind=item.id;
        if(item.id===SHRINE&&Number.isFinite(caster?.yaw)){
          obj.rotation.y=caster.yaw;obj.userData.yawSet=true;
        }
        if((item.id===VOID||item.id===LOVE)&&Number.isFinite(caster?.yaw)){
          // +Z is actor forward at yaw zero. Lock to the opening, never
          // reorient the core when either camera or caster turns afterwards.
          const a=caster.yaw+.132;
          obj.userData.body.material.uniforms.facing.value.set(Math.sin(a),.38,Math.cos(a)).normalize();
          obj.userData.yawSet=true;
        }
        obj.userData.owner=item.owner;obj.userData.openedAt=item.opened_at??0;
        this.breaks.remove(item.id);
        this.root.add(obj);this.domains.set(key,obj);
        fresh ||= !authoritative || (!joined && obj.userData.age<.45);
      }
      if(Number.isFinite(item.age)&&item.age>obj.userData.age+.11) obj.userData.age=item.age;
      obj.userData.radius=item.radius;
      obj.userData.clashing=item.clashing===true;
      const [hp,max]=item.id===SHRINE ? [item.maintain_hp,item.max_maintain_hp] : [item.barrier_hp,item.max_barrier_hp];
      obj.userData.pressure=max>0&&Number.isFinite(hp)?1-THREE.MathUtils.clamp(hp/max,0,1):0;
      if(item.id===VOID||item.id===LOVE||!obj.userData.anchorSet){obj.position.fromArray(item.center);obj.userData.anchorSet=true;}
      if(item.id===VOID)voidDom=obj;else if(item.id===LOVE)loveDom=obj;else shrineDom=obj;
    }
    let retiredVoid=false,retiredLove=false;
    for(const [key,obj] of this.domains)if(!live.has(key)){
      const u=obj.userData;
      retiredVoid ||= u.kind===VOID;
      retiredLove ||= u.kind===LOVE;
      const replaced=u.kind===VOID?voidDom:(u.kind===LOVE?loveDom:shrineDom);
      const end=!replaced && this.liveEvents.find(e=>e.kind==="collapse"&&e.owner===u.owner&&e.at+1e-6>=u.openedAt
        && (e.shell_opened_at==null || e.shell_opened_at===u.openedAt));
      this.breaks.retire(obj,end);
      this.domains.delete(key);
    }
    // A live observer can receive a break after an entire short-lived field
    // fell between snapshots. Rebuild only from the terminal server geometry.
    if(authoritative&&!voidDom&&!retiredVoid){
      const missed=this.liveEvents.findLast(e=>e.kind==="collapse" && e.shell_id===VOID);
      if(missed)this.breaks.shatterShell(this.root,missed);
    }
    if(authoritative&&!loveDom&&!retiredLove){
      const missedLove=this.liveEvents.findLast(e=>e.kind==="collapse" && e.shell_id===LOVE);
      if(missedLove)this.breaks.shatterShell(this.root,missedLove);
    }
    const closedDom=voidDom||loveDom;
    const clash=Boolean(closedDom?.userData.clashing && shrineDom?.userData.clashing);
    if(clash){
      // No fabricated sphere around the open sanctuary. Use the server's
      // overlap point when it still belongs to these specific openings.
      const va=closedDom.userData, sa=shrineDom.userData;
      const event=Array.isArray(events)&&events.findLast(e=>e?.kind==="clash_start" && e.at+1e-6>=Math.max(va.openedAt,sa.openedAt)
        && ((e.owner===va.owner&&e.target===sa.owner)||(e.owner===sa.owner&&e.target===va.owner)));
      const point=authoritative ? event?.point : clashPoint;
      const seam=this.clashWallGroup;
      const d=closedDom.position.distanceTo(shrineDom.position);
      const along=(Math.max(0,d-sa.radius)+Math.min(d,va.radius))/2;
      seam.position.copy(closedDom.position).lerp(shrineDom.position,d>0?along/d:0);
      if(finite3(point)){
        const p=new THREE.Vector3().fromArray(point);
        if(p.distanceTo(closedDom.position)<=va.radius+.01&&p.distanceTo(shrineDom.position)<=sa.radius+.01) seam.position.copy(p);
      }
      if(!this.wasClashing||seam.userData.a!==closedDom||seam.userData.b!==shrineDom){
        seam.userData.wallMat.uniforms.uBalance.value=.5;
        seam.userData.time=0;
        seam.userData.a=closedDom;seam.userData.b=shrineDom;
      }
      const isLove=va.kind===LOVE;
      if(seam.userData.wallMat?.uniforms?.uLeftCol){
        if(isLove) seam.userData.wallMat.uniforms.uLeftCol.value.set(0.92, 0.56, 0.84);
        else seam.userData.wallMat.uniforms.uLeftCol.value.set(0.28, 0.82, 1.0);
      }
      for(const [idx,ring] of (seam.userData.rings||[]).entries()){
        if(idx%2===0) ring.material.color.setHex(isLove?0xf2c278:0x62d8ff);
      }
      const closedItem = (Array.isArray(items) ? items : []).find(d => d?.id === va.kind);
      if (this.clashWallGroup.userData.wallMat && Number.isFinite(closedItem?.clash_percent)) {
        this.clashWallGroup.userData.wallMat.uniforms.uBalance.value = THREE.MathUtils.clamp(closedItem.clash_percent / 100, 0, 1);
      }
    }
    if(!clash)this.clashWallGroup.userData.a=this.clashWallGroup.userData.b=null;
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
      syncFallingBlossom(aura,actor,domainTime);
    }
    for (const [id, aura] of this.fbeAuras) {
      if (!liveFbe.has(id)) { this.root.remove(aura); dispose(aura); this.fbeAuras.delete(id); }
    }
    return fresh;
  }
  update(dt,camera,sky,environmentMaterial,groundAt,footingAt){
    const step=Math.min(.16,Math.max(0,Number(dt)||0));
    this.breaks.update(step);
    this.cuts.update(step);
    this.furnace.update(step);
    this.furnace.bindSurface(environmentMaterial);
    let shrine=0,insideVoid=0,insideLove=0;
    const pool = environmentMaterial?.uniforms?.uShrinePool?.value;
    if(pool)pool.w=0;
    if(environmentMaterial)this.environmentMaterial=environmentMaterial;
    if(sky)this.sky=sky;
    for(const obj of this.domains.values()){
      const u=obj.userData,body=u.body;
      u.age+=step;
      const open=ease(u.age,0,(u.kind===VOID||u.kind===LOVE)?.66:.62);
      if(camera && !u.yawSet){
        const dx=camera.position.x-obj.position.x,dz=camera.position.z-obj.position.z;
        if(u.kind===VOID||u.kind===LOVE){
          // Replay/legacy packets can omit the actor. Even a camera exactly
          // on the centre must get an off-axis lens on its first frame.
          const f=body.material.uniforms.facing.value;
          if(Math.hypot(dx,dz)>.05)f.set(-dx,0,-dz);
          else camera.getWorldDirection?.(f);
          const a=Math.atan2(f.x,f.z)+.132;
          f.set(Math.sin(a),.38,Math.cos(a)).normalize();
          u.yawSet=true;
        }else if(Math.hypot(dx,dz)>.05){
          u.yawSet=true;obj.rotation.y=Math.atan2(dx,dz);
        }
      }
      const d=camera?camera.position.distanceTo(obj.position):Infinity;
      const local=1-ease(d,u.radius*.86,u.radius);
      if(u.kind===VOID||u.kind===LOVE){
        body.scale.setScalar(u.radius);
        if(u.lens){
          u.lens.visible=open>.02;
          const f=body.material.uniforms.facing.value;
          u.lens.position.set(f.x*.50,.32,f.z*.50).multiplyScalar(u.radius);
          u.lens.scale.setScalar(Math.max(.001,u.radius*.173*open));
          u.lens.userData.time.value=u.age;
        }
        const uni=body.material.uniforms;uni.opened.value=open;uni.age.value=u.age;uni.pressure.value=u.clashing?u.pressure:0;
        if (u.outerShell) {
          u.outerShell.scale.setScalar(u.radius);
          const ou = u.outerShell.material.uniforms;
          ou.opened.value = open; ou.age.value = u.age;
          ou.pressure.value = u.clashing ? u.pressure : 0;
          ou.clashing.value = u.clashing ? 1.0 : 0.0;
          ou.interior.value = 1-ease(d,u.radius*.97,u.radius*1.015);
        }
        if(u.kind===VOID) insideVoid=Math.max(insideVoid,local*open);
        else insideLove=Math.max(insideLove,local*open);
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
        body.userData.fracture.value=u.pressure;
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
      // The previous wall was exactly edge-on down the duel axis (both
      // first-person views). Rotate only the filaments, not either live field.
      const seam=this.clashWallGroup;
      if(camera){
        const dx=camera.position.x-seam.position.x,dz=camera.position.z-seam.position.z;
        if(Math.hypot(dx,dz)>.02)seam.rotation.y=Math.atan2(dx,dz);
        seam.scale.setScalar(THREE.MathUtils.clamp(Math.hypot(dx,dz)*.05,.24,1));
      }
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
      advanceFallingBlossom(aura,step);
    }
    const factor=1-Math.exp(-step*5);
    this.shrineWeight+=(shrine-this.shrineWeight)*factor;
    this.voidWeight+=(insideVoid-this.voidWeight)*factor;
    this.loveWeight+=(insideLove-this.loveWeight)*factor;
    this.environmentMaterial?.uniforms?.uDomainLight?.value.set(this.shrineWeight,this.voidWeight);
    if(this.environmentMaterial?.uniforms?.uLoveLight) this.environmentMaterial.uniforms.uLoveLight.value=this.loveWeight;
    if(!sky)return;
    sky.uniforms.uShrineWeight.value=this.shrineWeight;sky.uniforms.uVoidWeight.value=this.voidWeight;
    if(sky.uniforms.uLoveWeight) sky.uniforms.uLoveWeight.value=this.loveWeight;
    sky.uniforms.uTime.value+=step;
  }
  clear(){
    this.domainSeq=null;this.liveEvents=[];
    this.breaks.clear();
    this.clashWallGroup.userData.a=this.clashWallGroup.userData.b=null;
    this.cuts.clear();
    this.furnace.clear();
    for(const obj of this.domains.values()){this.root.remove(obj);dispose(obj);}
    this.domains.clear();
    for (const aura of this.fbeAuras.values()) { this.root.remove(aura); dispose(aura); }
    this.fbeAuras.clear();
    this.wasClashing=false;this.clashWallGroup.visible=false;
    this.shrineWeight=this.voidWeight=this.loveWeight=0;
    this.environmentMaterial?.uniforms?.uDomainLight?.value.set(0,0);
    if(this.environmentMaterial?.uniforms?.uLoveLight) this.environmentMaterial.uniforms.uLoveLight.value=0;
    this.environmentMaterial?.uniforms?.uShrinePool?.value.set(0,0,0,0);
    if(this.sky){
      this.sky.uniforms.uVoidWeight.value=0;this.sky.uniforms.uShrineWeight.value=0;
      if(this.sky.uniforms.uLoveWeight) this.sky.uniforms.uLoveWeight.value=0;
    }
  }
  getDiagnostics(){
    const manifestations=[];
    const instId=(u)=>`${u.owner}:${u.kind}:${Number((u.openedAt??0).toFixed(4))}`;
    for(const obj of this.domains.values()){
      const u=obj.userData;
      const id=instId(u);
      if(u.kind===VOID||u.kind===LOVE){
        const hasShell=Boolean(u.outerShell||u.body);
        const vis=Boolean(obj.visible&&(u.outerShell?.visible||u.body?.visible));
        manifestations.push({
          domain_instance_id:id,
          domain_id:u.kind,
          manifestation_type:"shell",
          present:hasShell,
          visible:vis,
          opened:Number((u.body?.material?.uniforms?.opened?.value??0).toFixed(3)),
          interior:Number((u.outerShell?.material?.uniforms?.interior?.value??0).toFixed(3)),
          requested_instances:1,
          drawn_instances:vis?1:0,
          dropped_instances:0,
          capacity:1,
        });
      }else if(u.kind===SHRINE){
        manifestations.push({
          domain_instance_id:id,
          domain_id:u.kind,
          manifestation_type:"shell",
          present:false,
          visible:false,
          open_barrier:true,
          shrine_body_visible:Boolean(obj.visible&&u.body?.visible),
          requested_instances:0,
          drawn_instances:0,
          dropped_instances:0,
          capacity:0,
        });
      }
    }
    const seam=this.clashWallGroup;
    if(seam?.visible&&seam.userData?.a&&seam.userData?.b){
      const ua=seam.userData.a.userData, ub=seam.userData.b.userData;
      const idA=instId(ua), idB=instId(ub);
      const bal=Number((seam.userData.wallMat?.uniforms?.uBalance?.value??0.5).toFixed(3));
      for(const [id,kind] of [[idA,ua.kind],[idB,ub.kind]]){
        manifestations.push({
          domain_instance_id:id,
          domain_id:kind,
          manifestation_type:"clash_seam",
          present:true,
          visible:true,
          pair:[idA,idB],
          balance:bal,
          requested_instances:1,
          drawn_instances:1,
          dropped_instances:0,
          capacity:1,
        });
      }
    }
    return {
      manifestations,
      weights:{
        shrine:Number(this.shrineWeight.toFixed(3)),
        void:Number(this.voidWeight.toFixed(3)),
        love:Number(this.loveWeight.toFixed(3)),
      },
      active_count:this.domains.size,
      break_tails:[...this.breaks.tails.entries()].map(([k,t])=>({
        domain_id:k, broken:Boolean(t.broken), cause:t.cause||null, age:Number((t.age||0).toFixed(3)),
      })),
    };
  }
  get size(){return this.domains.size;}
}
