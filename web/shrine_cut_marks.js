import { clashPair, barrierType } from "./domain_presentation.js";
import * as THREE from "three";
import { MicroVoxelPool } from "./micro_voxel_pool.js";

const valid = p => Array.isArray(p) && p.length === 3 && p.every(Number.isFinite);
const LIFE = .26, DUST_LIFE = .72, DURATION = .10;
const SECTORS=8, CUTS_PER_CELL=5, CELLS_PER_LEVEL=SECTORS*CUTS_PER_CELL;
export const SHRINE_SWEEP_LAYERS=Object.freeze({
  street:CELLS_PER_LEVEL,roofline:CELLS_PER_LEVEL,midair:CELLS_PER_LEVEL,upper:CELLS_PER_LEVEL,
});
const ELEVATION=[[.015,.115],[.155,.31],[.33,.53],[.55,.83]];
const PERIODS=[.33,.31,.36,.40], BLADES=ELEVATION.length*CELLS_PER_LEVEL;
const SWEEP_TIME=.142;
// Only the outer two banks need paired hatch marks. Smaller street banks use
// single strokes to avoid a clump of bright dots when viewed from rooftops.
// Independent clocks are cached once, not re-hashed per blade per frame.
function stormBanks(r){
  const radii=r>120 ? [r,r*.63,27,r*.39,44,13] : r>65 ? [r,r*.63,27] : [r];
  const banks=[];
  radii.forEach((radius,row)=>{
    const copies=r>65 && row<2 ? 2 : 1;
    for(let echo=0;echo<copies;echo++){
      const clocks=[];
      for(let i=0;i<BLADES;i++){
        const base=i+row*2*BLADES, period=PERIODS[Math.floor(i/CELLS_PER_LEVEL)];
        const offset=(i%CUTS_PER_CELL+hash(base*61)*.19)*period/CUTS_PER_CELL+row*.037;
        const delay=echo*(.014+.022*hash((base+echo*BLADES)*9));
        const life=SWEEP_TIME*(.88+hash(base*82)*.31);
        clocks.push({offset,period,delay,life});
      }
      banks.push({radius,row,echo,clocks});
    }
  });
  return banks;
}
const ROTATION_RATE=2.45; // radians per visual second; common to wind and blades
const hash = n => { const u = Math.sin(n * 127.1 + 311.7) * 43758.5453; return u - Math.floor(u); };

// Keep each pulse mixed instead of making parallel blades grow by the same
// amount. The ordering rotates every respawn, but not while a cut is alive.
export function shrineBladeLength(index, cycle) {
  const slot=(Math.floor(index/4)*5 + (index%4)*3 + cycle*7)%16;
  const seed=hash(index*59.09+cycle*17.71+12);
  if(slot<7)return .27+.19*seed; // short chips, frequent
  if(slot<13)return .69+.35*seed; // medium cuts
  return 1.28+.51*seed; // silhouette-spanning accents, deliberately scarce
}

// Cross-hatching rides the same azimuthal current but alternates low,
// uphill and downhill cuts; a few secondary strokes lean across the flow.
const HATCH=[[-.54,.10],[.37,.64],[-.21,-.45],[.72,.21],[.12,-.78],[-.76,.38]];
export function shrineBladeHatch(index,cycle){
  return HATCH[(index+Math.floor(index/4)*2+cycle)%HATCH.length];
}
export function shrineBladePower(index){
  return .38+.62*hash(index*41.31+8)**.66;
}

// Blade head advances along the signed straight segment. The bank stores
// an explicit head per instance, never merely the brightness of a whole line.
export function shrineSweepTravel(phase){
  const t=THREE.MathUtils.clamp(phase,0,1);
  return -.035+1.32*t*(.74+.26*t);
}
export const shrineReverseBlade=index=>index%13===6;

// A tapered flat blade. The shader only moves opacity along its straight
// centreline; the blade never stretches into a beam or bends into a crescent.
function bladeMaterial(storm = false) {
  return new THREE.ShaderMaterial({
    transparent: true, side: THREE.DoubleSide, depthTest: true,
    depthWrite: false, forceSinglePass: true, toneMapped: false,
    blending: THREE.NormalBlending,
    polygonOffset: !storm, polygonOffsetFactor: -1,
    uniforms: { age:{value:0}, radius:{value:0}, voidRadius:{value:0},
      voidCenter:{value:new THREE.Vector3()}, enabled:{value:1} },
    defines: storm ? { STORM:1 } : {},
    vertexShader: `
      varying vec2 uvBlade; varying vec3 local; varying float phase, tier, power, tip;
      uniform float age;
      #ifdef STORM
        attribute float bladePhase; attribute float bladeTier; attribute float bladePower;
        attribute float bladeHead; attribute float bladeReverse;
      #endif
      void main(){
        uvBlade=uv; vec4 p=vec4(position,1.); phase=age; tier=0.; power=.78; tip=-.035+1.32*min(1.,age)*(.74+.26*min(1.,age));
        #ifdef STORM
          phase=bladePhase; tier=bladeTier; power=bladePower; tip=bladeHead;
          uvBlade.x=mix(uv.x,1.-uv.x,bladeReverse);
          if(phase>=1.){gl_Position=vec4(2.,2.,2.,1.);return;}
          // Only rotate the narrow cross-section to keep an edge-on cut
          // legible. Endpoints, travel, occlusion depth and clip masks are 3D.
          vec3 axis=instanceMatrix[0].xyz;
          vec3 origin=instanceMatrix[3].xyz;
          vec3 spine=origin+axis*position.x;
          vec3 eye=cameraPosition-modelMatrix[3].xyz-origin;
          vec3 side=cross(axis,eye);
          float cameraDepth=max(0.,-(modelViewMatrix*vec4(origin,1.)).z);
          float span=max(length(instanceMatrix[1].xyz),cameraDepth*.013/projectionMatrix[1][1]);
          vec3 across=dot(side,side)>1e-9?normalize(side):normalize(instanceMatrix[1].xyz);
          p=vec4(spine+across*(position.y*span),1.);
        #endif
        local=p.xyz; gl_Position=projectionMatrix*modelViewMatrix*p;
      }`,
    fragmentShader: `
      varying vec2 uvBlade; varying vec3 local; varying float phase, tier, power, tip;
      uniform float radius,voidRadius,enabled; uniform vec3 voidCenter;
      void main(){
        #ifdef STORM
          if(enabled<.5 || dot(local,local)>radius*radius ||
             (voidRadius>0. && distance(local,voidCenter)<=voidRadius)) discard;
        #endif
        float x=uvBlade.x, y=abs(2.*uvBlade.y-1.);
        float taper=pow(max(0.,sin(x*3.141593)),.62), lag=tip-x;
        // A single pointed white edge enters from the start. Nothing is lit
        // ahead of the head, and the dim red feather trails behind it.
        float leading=smoothstep(-.004,.018,lag);
        float whiteSpan=mix(.105,.176,power);
        float point=leading*(1.-smoothstep(whiteSpan*.56,whiteSpan,lag));
        float knifeWidth=(.18+.82*smoothstep(.012,whiteSpan*.42,lag))*
                         (1.-smoothstep(whiteSpan*.68,whiteSpan,lag));
        float sharp=1.-smoothstep(.045,.16,y/max(.07,knifeWidth*(.38+.62*taper)));
        float sweep=leading*smoothstep(.011,.076,lag)*(1.-smoothstep(.14,.39,lag));
        float penumbra=(1.-smoothstep(.12,.90,y/max(.12,taper)))*sweep;
        float veil=mix(1.,.70,tier/3.);
        float red=penumbra*mix(.30,.67,power)*veil;
        float white=sharp*point*mix(.37,1.,power)*veil;
        #ifdef STORM
          // Perspective still changes the projection, but a blade crossing
          // within inches of the lens cannot turn into a glowing tube.
          float centerPixels=y/max(2.*fwidth(uvBlade.y),.0001);
          // Coverage in pixels avoids a distant blade alternating between
          // invisible and a dotted line. The point is whiter than its wake.
          // Foreshortened, sub-pixel tips fade to a red hairline rather than
          // sparkling like particles at the centre of a distant city shot.
          float tipPixels=whiteSpan/max(fwidth(uvBlade.x),.00001);
          float clarity=smoothstep(1.2,10.,tipPixels);
          float nib=(.16+.84*knifeWidth)*(.55+.45*taper)*mix(.49,.94,power);
          float edge=1.-smoothstep(max(.0,nib-.43),nib+.45,centerPixels);
          white=edge*point*mix(.56,1.,power)*mix(1.,.84,tier/3.)*clarity;
          float feather=1.-smoothstep(.0,mix(1.2,2.65,power),centerPixels);
          red=feather*sweep*mix(.31,.77,power)*veil*(1.-smoothstep(.88,1.,phase))
              *mix(.22,1.,clarity)*(.50+.50*taper);
          float ink=0.;
        #else
          float ink=smoothstep(.06,.17,lag)*(1.-smoothstep(1.6,3.4,phase))*
                    (1.-smoothstep(.10,.81,y/max(.07,taper)))*.54;
          red*=1.-smoothstep(1.1,2.0,phase);
        #endif
        float alpha=max(ink,max(red,white));
        if(alpha<.009)discard;
        // Distinct pigments: a red feather around a neutral, almost white knife edge.
        vec3 glow=mix(vec3(.24,.008,.027),vec3(.91,.065,.091),power);
        vec3 color=mix(glow,vec3(1.,.978,.947),clamp(white/(red*.21+white+.003),0.,1.));
        if(ink>max(red,white))color=mix(vec3(.071,.009,.016),color,clamp((red+white)/ink,0.,1.));
        gl_FragColor=vec4(color,alpha);
        #include <colorspace_fragment>
      }`,
  });
}

function makeStorm(radius, center) {
  const banks=stormBanks(radius), count=BLADES*banks.length;
  const g=new THREE.PlaneGeometry(1,1);
  const phase=new THREE.InstancedBufferAttribute(new Float32Array(count).fill(1),1).setUsage(THREE.DynamicDrawUsage);
  const tiers=Float32Array.from({length:count},(_,i)=>Math.floor((i%BLADES)/CELLS_PER_LEVEL));
  g.setAttribute("bladePhase",phase);
  const heads=new THREE.InstancedBufferAttribute(new Float32Array(count).fill(-.035),1)
    .setUsage(THREE.DynamicDrawUsage);
  g.setAttribute("bladeHead",heads);
  g.setAttribute("bladeReverse",new THREE.InstancedBufferAttribute(
    Float32Array.from({length:count},(_,i)=>Number(shrineReverseBlade(i))),1));
  g.setAttribute("bladeTier",new THREE.InstancedBufferAttribute(tiers,1));
  g.setAttribute("bladePower",new THREE.InstancedBufferAttribute(Float32Array.from({length:count},(_,i)=>shrineBladePower(i)),1));
  const view=new THREE.InstancedMesh(g,bladeMaterial(true),count);
  view.name="shrine-slash-storm";view.renderOrder=5;view.frustumCulled=false;
  view.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  view.position.fromArray(center);view.material.uniforms.radius.value=radius;
  view.userData={phase,heads,age:0,radius,banks,buckets:new Int32Array(count).fill(-1)};
  view.add(makeUndercurrent(view));
  return view;
}
const tangent=new THREE.Vector3(), upright=new THREE.Vector3(), binormal=new THREE.Vector3();
const axes=new THREE.Matrix4();

// A blade is a straight tangent frozen on birth. Consecutive births, not a
// curved blade or a camera-facing translation, carry the visible flow around.
function placeBlade(t,r,index,cycle,birth,row,echo){
  const i=index%BLADES+2*BLADES*row;
  const offset=hash(index*37.31+cycle*5.14)-.5;
  const seed=i*81.19+cycle*13.3+4, length=shrineBladeLength(i,cycle);
  const tier=Math.floor((i%BLADES)/CELLS_PER_LEVEL), k=i%CELLS_PER_LEVEL;
  const sector=Math.floor(k/CUTS_PER_CELL), slot=k%CUTS_PER_CELL;
  const y0=ELEVATION[tier][0], y1=ELEVATION[tier][1];
  const height=y0+(y1-y0)*((slot+hash(seed+3))/CUTS_PER_CELL)+echo*(.011+.018*offset);
  // Cover the whole horizontal disk at each height, not a ring. Moving
  // radius quintiles between births mixes cuts around the caster and outer city.
  const radialBin=(slot+2*cycle+sector+tier)%CUTS_PER_CELL;
  const rad=(radialBin+.27+.46*hash(seed+1))/CUTS_PER_CELL;
  const spread=r*Math.sqrt(1-height*height)*(.085+.90*rad+echo*.055*offset);
  const angle=(sector+.5)*Math.PI*2/SECTORS + (hash(seed+2)-.5)*.10
    +ROTATION_RATE*birth+tier*.18+row*1.73+echo*.064*offset;
  const c=Math.cos(angle), dz=Math.sin(angle);
  t.position.set(c*spread,height*r,dz*spread);
  const [cross,pitch]=shrineBladeHatch(i,cycle), cutAngle=angle+cross+echo*.18*offset;
  tangent.set(-Math.sin(cutAngle),pitch+(hash(seed+9)-.5)*.23,Math.cos(cutAngle)).normalize();
  upright.set(0,1,0).addScaledVector(tangent,-tangent.y).normalize();
  binormal.crossVectors(tangent,upright).normalize();
  // Some blades tilt across the moving wall, but the blade centres all sweep
  // along the same azimuthal direction. Width varies without changing that axis.
  upright.applyAxisAngle(tangent,(hash(seed+6)-.5)*.62);
  binormal.crossVectors(tangent,upright);
  t.quaternion.setFromRotationMatrix(axes.makeBasis(tangent,upright,binormal));
  const power=shrineBladePower(index);
  t.scale.set((echo ? .62+.50*offset : 1)*length*r*([.42,.44,.50,.55][tier]+.16*hash(seed+4)),
    r*([.006,.005,.0048,.0046][tier]+.0020*hash(seed+5))*(.80+.64*power),1);
}

function makeUndercurrent(storm){
  const g=new THREE.PlaneGeometry(2,2);
  g.rotateX(-Math.PI*.5);
  const u=storm.material.uniforms;
  const m=new THREE.ShaderMaterial({
    transparent:true, depthWrite:false, depthTest:true, toneMapped:false, side:THREE.DoubleSide,
    uniforms:{radius:u.radius,voidCenter:u.voidCenter,voidRadius:u.voidRadius,
      age:u.age,rate:{value:ROTATION_RATE}},
    vertexShader:`uniform float radius; varying vec3 worldLocal;
      void main(){
        worldLocal=vec3(position.x*radius,-min(1.64,radius*.043),position.z*radius);
        gl_Position=projectionMatrix*modelViewMatrix*vec4(worldLocal,1.);
      }`,
    fragmentShader:`
      varying vec3 worldLocal; uniform float radius,age,rate,voidRadius; uniform vec3 voidCenter;
      void main(){
        if(voidRadius>0.&&distance(worldLocal,voidCenter)<=voidRadius)discard;
        vec2 p=worldLocal.xz/max(1.,radius);
        float r=length(p), a=atan(p.y,p.x)-age*rate;
        if(r>.99||r<.17)discard;
        float turbulence=sin(a*5.+r*22.)*.9+sin(a*11.-r*31.)*.37;
        float shear=pow(.5+.5*cos(a*4.+r*24.+turbulence),5.);
        float grain=pow(.5+.5*cos(r*130.+a*2.+turbulence*.4),2.);
        float pulses=.48+.52*pow(max(0.,sin(a*5.+r*18.)),2.);
        float boundary=smoothstep(.17,.28,r)*(1.-smoothstep(.87,.99,r));
        float alpha=boundary*shear*(.25+.75*grain)*pulses*smoothstep(.18,.36,age)*.46;
        gl_FragColor=vec4(mix(vec3(.22,.025,.039),vec3(.51,.084,.095),grain),alpha);
        #include <colorspace_fragment>
      }`,
  });
  const view=new THREE.Mesh(g,m);view.name="shrine-azimuthal-wind";
  view.frustumCulled=false;view.renderOrder=4;
  return view;
}

function cutMesh(segments) {
  const xyz=[],uv=[],axis=new THREE.Vector3(),normal=new THREE.Vector3(),side=new THREE.Vector3();
  const a=new THREE.Vector3(),b=new THREE.Vector3();
  for(const s of segments.slice(0,12)){
    if(!valid(s?.a)||!valid(s?.b))continue;
    a.fromArray(s.a);b.fromArray(s.b);axis.subVectors(b,a);
    const len=axis.length();if(len<.01)continue;
    axis.divideScalar(len);
    if(valid(s.normal))normal.fromArray(s.normal).addScaledVector(axis,-normal.dot(axis));
    else normal.set(0,0,0);
    if(normal.lengthSq()<.12)normal.set(0,Math.abs(axis.y)>.87?0:1,Math.abs(axis.y)>.87?1:0);
    normal.addScaledVector(axis,-normal.dot(axis)).normalize();side.crossVectors(normal,axis).normalize();
    const w=THREE.MathUtils.clamp(len*.017,.023,.10);
    for(const [along,v] of [[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]]){
      const p=along?b:a;
      xyz.push(p.x+side.x*w*(2*v-1),p.y+side.y*w*(2*v-1),p.z+side.z*w*(2*v-1));uv.push(along,v);
    }
  }
  if(!xyz.length)return null;
  const g=new THREE.BufferGeometry();
  g.setAttribute("position",new THREE.Float32BufferAttribute(xyz,3));g.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2));
  const v=new THREE.Mesh(g,bladeMaterial());v.name="authoritative-shrine-surface-cuts";v.renderOrder=6;v.userData.age=0;
  return v;
}

function dustMesh(samples,radius) {
  const pos=[],vel=[],seeds=[];
  for(const [i,p] of samples.slice(0,8).entries()){
    if(!valid(p))continue;
    for(let j=0;j<15;j++){
      const seed=i*23+j+2, a=hash(seed)*2*Math.PI;
      const v=(.02+.065*hash(seed+4))*radius;
      pos.push(...p);vel.push(Math.cos(a)*v,(.016+hash(seed+3)*.034)*radius,Math.sin(a)*v);seeds.push(hash(seed+1));
    }
  }
  if(!pos.length)return null;
  const g=new THREE.BufferGeometry();
  g.setAttribute("position",new THREE.Float32BufferAttribute(pos,3));
  g.setAttribute("drift",new THREE.Float32BufferAttribute(vel,3));
  g.setAttribute("seed",new THREE.Float32BufferAttribute(seeds,1));
  const v=new THREE.Points(g,new THREE.ShaderMaterial({
    transparent:true,depthTest:true,depthWrite:false,toneMapped:false,
    uniforms:{age:{value:0},radius:{value:radius}},
    vertexShader:`attribute vec3 drift; attribute float seed; uniform float age,radius; varying float vSeed;
      void main(){vSeed=seed;
        vec3 p=position+drift*(1.-exp(-age*3.2))*.66;
        p.y-=radius*.045*age*age;
        vec4 mv=modelViewMatrix*vec4(p,1.);
        gl_PointSize=clamp(radius*(5.+seed*4.)/max(1.,-mv.z)*(1.+age*.8),1.5,18.);
        gl_Position=projectionMatrix*mv;
      }`,
    fragmentShader:`uniform float age; varying float vSeed;
      void main(){vec2 q=gl_PointCoord-.5;
        float d=length(q)+.08*sin(q.x*27.+vSeed*7.)*sin(q.y*31.);
        float a=(1.-smoothstep(.18,.50,d))*smoothstep(0.,.055,age)*(1.-smoothstep(.09,.72,age));
        gl_FragColor=vec4(mix(vec3(.26,.16,.16),vec3(.60,.47,.39),vSeed),a*.36);
        #include <colorspace_fragment>
      }`,
  }));
  v.name="shrine-pulverized-dust";v.userData.age=0;v.renderOrder=7;v.frustumCulled=false;
  return v;
}
function remove(map,key){
  const v=map.get(key);if(!v)return;
  v.removeFromParent();
  v.traverse(o=>{o.geometry?.dispose();o.material?.dispose();if(o.isInstancedMesh)o.dispose();});
  map.delete(key);
}

export class ShrineCutMarks {
  constructor(root){
    this.root=root;this.owners=new Map();this.storms=new Map();this.dusts=new Map();
    this.seen=new Map();this.scratch=new THREE.Object3D();
    this.microPool=null;
  }
  sync(items,scope={}){
    const list=Array.isArray(items)?items:[], live=new Set();
    for(const d of list){
      if(d?.id!=="malevolent_shrine"||!valid(d.center)||!(d.radius>0)||!(d.remaining>0))continue;
      const key=d.owner+":"+d.opened_at;live.add(key);
      let storm=this.storms.get(key);
      if(storm&&storm.userData.radius!==d.radius){remove(this.storms,key);storm=null;}
      if(!storm){storm=makeStorm(d.radius,d.center);this.root.add(storm);this.storms.set(key,storm);}
      storm.position.fromArray(d.center);storm.userData.radius=d.radius;
      if(Number.isFinite(d.age)&&d.age>storm.userData.age+.11)storm.userData.age=d.age;
      const participants=clashPair(list);
      const rival=participants.includes(d)?participants.find(x=>x!==d&&barrierType(x)==="closed_barrier"&&valid(x.center)):null;
      const un=storm.material.uniforms;
      if(rival)un.voidCenter.value.fromArray(rival.center).sub(storm.position);
      un.voidRadius.value=rival?.radius??0;
      const cut=d.environment_cut;
      if(!cut||!Number.isSafeInteger(cut.pulse)||cut.pulse<=(this.seen.get(key)??0))continue;
      const first=!this.seen.has(key);this.seen.set(key,cut.pulse);
      const age=(d.opened_at??0)+(d.age??0)-cut.at;
      if(!Number.isFinite(age)||age<-.12||age>LIFE)continue;
      if(!first||scope.authoritative===true){
        remove(this.owners,key);remove(this.dusts,key);
        const s=Array.isArray(cut.segments)?cutMesh(cut.segments):null;
        const dust=Array.isArray(cut.dust_samples)?dustMesh(cut.dust_samples,d.radius):null;
        if(s){this.root.add(s);this.owners.set(key,s);}
        if(dust){this.root.add(dust);this.dusts.set(key,dust);}
        const colored=Array.isArray(cut.shatter_samples)&&cut.shatter_samples.length;
        const bursts=colored?cut.shatter_samples:cut.dust_samples;
        if(Array.isArray(bursts)&&bursts.length){
          const pool=this.microPool??=new MicroVoxelPool();
          if(pool.emitSamples(bursts,d.center,colored?7:10)&&!pool.mesh.parent)this.root.add(pool.mesh);
        }
      }
    }
    if(!live.size)this.microPool?.clear();
    for(const map of [this.storms,this.owners,this.dusts])for(const k of map.keys())if(!live.has(k))remove(map,k);
    for(const k of this.seen.keys())if(!live.has(k))this.seen.delete(k);
  }
  update(dt){
    const step=Math.min(.12,Math.max(0,Number(dt)||0));
    if(this.microPool)this.microPool.update(step);
    for(const [map,life] of [[this.owners,LIFE],[this.dusts,DUST_LIFE]]){
      for(const [k,v] of map){
        const age=v.userData.age+=step;
        if(age>=life)remove(map,k);else v.material.uniforms.age.value=map===this.owners?age/DURATION:age;
      }
    }
    for(const v of this.storms.values()){
      const dt=v.userData,r=dt.radius,u=v.material.uniforms;
      dt.age+=step;u.radius.value=r;u.age.value=dt.age;
      // No storm before the domain is legible; always draw in world space.
      const active=dt.age>.22;u.enabled.value=active?1:0;
      v.visible=active;
      if(!active)continue;
      let changed=false;
      let i=0;
      for(const {radius,row,echo,clocks} of dt.banks){
        for(let j=0;j<BLADES;j++,i++){
          const {period,offset,delay,life}=clocks[j];
          const t=dt.age+offset-delay,c=Math.floor(t/period);
          const phase=Math.min(1,(t-c*period)/life);
          dt.phase.setX(i,phase);dt.heads.setX(i,shrineSweepTravel(phase));
          if(c===dt.buckets[i])continue;
          changed=true;dt.buckets[i]=c;
          placeBlade(this.scratch,radius,i,c,c*period-offset,row,echo);
          this.scratch.updateMatrix();
          v.setMatrixAt(i,this.scratch.matrix);
        }
      }
      dt.phase.needsUpdate=true;dt.heads.needsUpdate=true;if(changed)v.instanceMatrix.needsUpdate=true;
    }
  }
  clear(){for(const m of [this.storms,this.owners,this.dusts])for(const k of m.keys())remove(m,k);this.seen.clear();if(this.microPool)this.microPool.clear();}
}
