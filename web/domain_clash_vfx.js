import { presentationKind, instanceKey, clashPair } from "./domain_presentation.js";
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

// Generic closed territory: one reusable surface per opening. Its centre,
// radius and base tint come from the active instance, not from a cast cue.
function makeClosedShell(item){
  const rgb=item.tint_rgb;
  const color=Array.isArray(rgb)&&rgb.length===3&&rgb.every(n=>Number.isInteger(n)&&n>=0&&n<=255)
    ? new THREE.Color(rgb[0]/255,rgb[1]/255,rgb[2]/255).convertSRGBToLinear() : new THREE.Color(0x302636);
  const group=new THREE.Group();
  const body=new THREE.Mesh(new THREE.SphereGeometry(1,40,24),new THREE.MeshBasicMaterial({
    color,side:THREE.DoubleSide,transparent:true,opacity:0,depthWrite:false,toneMapped:false,
  }));
  body.material.forceSinglePass=true;
  body.name="closed-domain-shell";
  // Render the shell before transparent combat accents, including the domain's swords.
  body.renderOrder=-1;
  group.add(body);group.userData.body=body;return group;
}
export class DomainClashVfx {
  constructor(scene){
    this.root=new THREE.Group();this.root.name="domain-clash-vfx-root";scene.add(this.root);
    this.cuts=new ShrineCutMarks(this.root);
    this.furnace=new ShrineFurnaceBlastFx(this.root);
    this.breaks=new DomainBreakFx(dispose);this.domainSeq=null;this.liveEvents=[];
    this.domains=new Map();this.fbeAuras=new Map();this.clashWallGroup=seam();this.root.add(this.clashWallGroup);
    this.wasClashing=false;this.shrineWeight=0;this.voidWeight=0;this.sky=null;
  }
  sync(items,{authoritative=false,clashPoint=null,events,actors,domainTime}={}){
    const delta=liveDomainEvents(events,this.domainSeq,domainTime);
    this.liveEvents=delta.fresh;
    const joined=this.domainSeq===null;
    this.domainSeq=delta.seq;
    this.cuts.sync(items,{authoritative});
    this.furnace.sync(items,events,actors,domainTime);
    const live=new Set();let fresh=false;
    for(const item of Array.isArray(items)?items:[]){
      const profile=presentationKind(item);
      if(!profile||!finite3(item.center)||!(Number.isFinite(item.radius)&&item.radius>0)||!(item.remaining>0))continue;
      const key=instanceKey(item);live.add(key);
      let obj=this.domains.get(key);
      if(!obj){
        obj=profile==="void"?makeVoid():profile==="shrine"?makeShrine():makeClosedShell(item);
        obj.userData.profile=profile;
        const caster=actors?.find(a=>a.id===item.owner);
        obj.userData.age=Math.max(0,item.age??0);obj.userData.yawSet=false;obj.userData.kind=item.id;
        if(item.id===SHRINE&&Number.isFinite(caster?.yaw)){
          obj.rotation.y=caster.yaw;obj.userData.yawSet=true;
        }
        if(item.id===VOID&&Number.isFinite(caster?.yaw)){
          // +Z is actor forward at yaw zero. Lock to the opening, never
          // reorient the core when either camera or caster turns afterwards.
          const a=caster.yaw+.132;
          obj.userData.body.material.uniforms.facing.value.set(Math.sin(a),.38,Math.cos(a)).normalize();
          obj.userData.yawSet=true;
        }
        obj.userData.owner=item.owner;obj.userData.openedAt=item.opened_at??0;
        this.breaks.removePrevious(item.owner,item.id);
        this.root.add(obj);this.domains.set(key,obj);
        fresh ||= !authoritative || (!joined && obj.userData.age<.45);
      }
      if(Number.isFinite(item.age)&&item.age>obj.userData.age+.11) obj.userData.age=item.age;
      obj.userData.radius=item.radius;
      obj.userData.clashing=item.clashing===true;
      const [hp,max]=item.id===SHRINE ? [item.maintain_hp,item.max_maintain_hp] : [item.barrier_hp,item.max_barrier_hp];
      obj.userData.pressure=max>0&&Number.isFinite(hp)?1-THREE.MathUtils.clamp(hp/max,0,1):0;
      if(profile!=="shrine"||!obj.userData.anchorSet){obj.position.fromArray(item.center);obj.userData.anchorSet=true;}

    }
    const retired=[];
    for(const [key,obj] of this.domains)if(!live.has(key)){
      const u=obj.userData;
      const replaced=[...this.domains].some(([k,o])=>live.has(k)&&o.userData.kind===u.kind&&o.userData.owner===u.owner);
      const end=!replaced && this.liveEvents.find(e=>e.kind==="collapse"&&e.owner===u.owner&&(!e.shell_id||e.shell_id===u.kind)&&e.at+1e-6>=u.openedAt
        && (e.shell_opened_at==null || e.shell_opened_at===u.openedAt));
      retired.push(u);
      this.breaks.retire(obj,end);
      this.domains.delete(key);
    }
    // A live observer can receive a break after an entire short-lived field
    // fell between snapshots. Rebuild only from the terminal server geometry.
    if(authoritative)for(const e of this.liveEvents){
      if(e.kind!=="collapse" || !e.shell_id)continue;
      // A stale event from an earlier opening must not resurrect a shell when
      // the newer observed opening disappears without an authenticated break.
      if(retired.some(u=>u.owner===e.owner && u.kind===e.shell_id &&
          (e.shell_opened_at==null || e.shell_opened_at<=u.openedAt)))continue;
      if(![...this.domains.values()].some(o=>o.userData.kind===e.shell_id&&o.userData.owner===e.owner))
        this.breaks.shatterShell(this.root,e);
    }
    const [left,right]=clashPair(items);
    const leftObj=left&&this.domains.get(instanceKey(left)),rightObj=right&&this.domains.get(instanceKey(right));
    const clash=Boolean(leftObj&&rightObj);
    if(clash){
      // No fabricated sphere around the open sanctuary. Use the server's
      // overlap point when it still belongs to these specific openings.
      const va=leftObj.userData, sa=rightObj.userData;
      const event=Array.isArray(events)&&events.findLast(e=>e?.kind==="clash_start" && e.at+1e-6>=Math.max(va.openedAt,sa.openedAt)
        && ((e.owner===va.owner&&e.target===sa.owner)||(e.owner===sa.owner&&e.target===va.owner)));
      const point=authoritative ? event?.point : clashPoint;
      const seam=this.clashWallGroup;
      const d=leftObj.position.distanceTo(rightObj.position);
      const along=(Math.max(0,d-sa.radius)+Math.min(d,va.radius))/2;
      seam.position.copy(leftObj.position).lerp(rightObj.position,d>0?along/d:0);
      if(finite3(point)){
        const p=new THREE.Vector3().fromArray(point);
        if(p.distanceTo(leftObj.position)<=va.radius+.01&&p.distanceTo(rightObj.position)<=sa.radius+.01) seam.position.copy(p);
      }
      if(!this.wasClashing||seam.userData.a!==leftObj||seam.userData.b!==rightObj){
        seam.userData.wallMat.uniforms.uBalance.value=.5;
        seam.userData.time=0;
        seam.userData.a=leftObj;seam.userData.b=rightObj;
      }

      if (this.clashWallGroup.userData.wallMat && Number.isFinite(left.clash_percent)) {
        this.clashWallGroup.userData.wallMat.uniforms.uBalance.value = THREE.MathUtils.clamp(left.clash_percent / 100, 0, 1);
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
    let shrine=0,insideVoid=0;
    const pool = environmentMaterial?.uniforms?.uShrinePool?.value;
    if(pool)pool.w=0;
    if(environmentMaterial)this.environmentMaterial=environmentMaterial;
    if(sky)this.sky=sky;
    for(const obj of this.domains.values()){
      const u=obj.userData,body=u.body;
      u.age+=step;
      const open=ease(u.age,0,u.kind===VOID?.66:.62);
      if(u.profile==="shell"){
        body.scale.setScalar(u.radius);body.material.opacity=.96*open;
        continue;
      }
      if(camera && !u.yawSet){
        const dx=camera.position.x-obj.position.x,dz=camera.position.z-obj.position.z;
        if(u.kind===VOID){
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
      if(u.kind===VOID){
        body.scale.setScalar(u.radius);u.lens.visible=open>.02;
        const f=body.material.uniforms.facing.value;
        u.lens.position.set(f.x*.50,.32,f.z*.50).multiplyScalar(u.radius);
        u.lens.scale.setScalar(Math.max(.001,u.radius*.173*open));
        u.lens.userData.time.value=u.age;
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
    this.shrineWeight+=(shrine-this.shrineWeight)*factor;this.voidWeight+=(insideVoid-this.voidWeight)*factor;
    this.environmentMaterial?.uniforms?.uDomainLight?.value.set(this.shrineWeight,this.voidWeight);
    if(!sky)return;
    sky.uniforms.uShrineWeight.value=this.shrineWeight;sky.uniforms.uVoidWeight.value=this.voidWeight;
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
    this.shrineWeight=this.voidWeight=0;
    this.environmentMaterial?.uniforms?.uDomainLight?.value.set(0,0);
    this.environmentMaterial?.uniforms?.uShrinePool?.value.set(0,0,0,0);
    if(this.sky){this.sky.uniforms.uVoidWeight.value=0;this.sky.uniforms.uShrineWeight.value=0;}
  }
  get size(){return this.domains.size;}
}
