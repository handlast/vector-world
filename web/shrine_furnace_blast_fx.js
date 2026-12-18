import * as THREE from 'three';

// Pure presentation of the DomainManager event stream. Four batched layers per owner:
// actual damage radius (dust) and actual terrain propagation radius (fire).
const positive=n=>Number.isFinite(n)&&n>0;
const point=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite);
const clamp=(v,a=0,b=1)=>Math.min(b,Math.max(a,v));
const noise=`
float hash2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float soil(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
return mix(mix(hash2(i),hash2(i+vec2(1,0)),f.x),mix(hash2(i+vec2(0,1)),hash2(i+vec2(1)),f.x),f.y);}
`;
function paint(geometry,uniforms,vertexShader,fragmentShader){
  const m=new THREE.Mesh(geometry,new THREE.ShaderMaterial({uniforms,vertexShader,fragmentShader,
    depthWrite:false,transparent:true,side:THREE.DoubleSide,forceSinglePass:true,toneMapped:false}));
  m.frustumCulled=false;return m;
}
function ashFloor(u){
  const geo=new THREE.PlaneGeometry(2,2);geo.rotateX(-Math.PI/2);
  return paint(geo,u,`varying vec2 p;uniform float reach;
    void main(){p=position.xz*reach;gl_Position=projectionMatrix*modelViewMatrix*vec4(p.x,.055,p.y,1.);}`,
    `varying vec2 p;uniform float reach,terrainReach,front,charge,age,released,travel;
    ${noise}
    void main(){float r=length(p);if(r>reach)discard;
      float n=soil(p*.31),grain=soil(p*1.8),ash=smoothstep(.19,.71,n+.1*grain);
      float fissure=abs(sin(p.x*.68+p.y*.33+3.9*soil(p*.19)));
      float vein=(1.-smoothstep(.035,.2,fissure))*ash;
      float feather=1.-smoothstep(reach*.84,reach,r),alpha;
      vec3 col;
      if(released<.5){
        float live=smoothstep(.04,.86,charge)*(.64+.36*sin(13.*grain+charge*6.));
        alpha=live*(1.-smoothstep(reach*.16,reach,r))*(ash*.35+vein*.95);
        col=mix(vec3(.34,.027,.003),vec3(1.,.49,.058),clamp(vein*1.36,0.,1.));
      }else{
        float d=r-front;
        if(d>0.||d< -12.)discard;
        // A brief local wake clears the lane while distant cells are still
        // being hit. The actual soot belongs to the persistent scene layer.
        float wake=1.-smoothstep(2.,12.,-d);
        float ign=exp(-age*5.)*ash*(.27+.62*vein);
        float edge=exp(-abs(d)*2.)*step(age,travel);
        feather=1.;
        float swept=(1.-smoothstep(-.07,.8,d))*(1.-smoothstep(terrainReach-.29,terrainReach+.07,r))*(1.-smoothstep(travel,travel+.22,age));
        float heat=swept*(.08+.64*vein+.22*ash)*exp(-max(0.,front-r)*.17);
        float coals=swept*pow(grain,5.);
        col=mix(vec3(.057,.016,.008),vec3(.92,.125,.014),clamp(heat*2.+ign*1.7,0.,1.));
        col=mix(col,vec3(1.,.66,.23),clamp(edge+coals*.64,0.,1.));
        alpha=clamp(ign+edge*.91+wake*(swept*.18+heat+coals*.6),0.,.91);
      }
      alpha*=feather;if(alpha<.018)discard;gl_FragColor=vec4(col,alpha);
      #include <colorspace_fragment>
    }`);
}
function flameSkirt(u){
  // Sixty-four folded flame vanes, each with a bifurcated shoulder, lift out of
  // the embers. One mesh, no textures, no additive light on the whole screen.
  const g=new THREE.BufferGeometry(),pos=[],sector=[],idx=[],sectors=64,rows=8;
  for(let i=0;i<sectors;i++){
    const angle=(i+.5)*Math.PI*2/sectors,seed=(i*137+57)%97/97;
    for(let j=0;j<=rows;j++)for(let k=0;k<3;k++){
      pos.push(k-1,j/rows,0);sector.push(angle,seed);
      if(j<rows&&k<2){const o=(i*(rows+1)+j)*3+k;idx.push(o,o+1,o+4,o,o+4,o+3);}
    }
  }
  g.setAttribute('position',new THREE.Float32BufferAttribute(pos,3));g.setAttribute('sector',new THREE.Float32BufferAttribute(sector,2));g.setIndex(idx);
  return paint(g,u,`attribute vec2 sector;uniform float reach,terrainReach,front,charge,age,released,travel,heightSpan;varying vec3 brush;
  void main(){
    float h=position.y,s=position.x,seed=sector.y;
    // A serrated crown of hot tips trails the *actual* contact edge. Never
    // cover a street the simulation has not reached (including in slow-mo).
    float lift=released>.5?(1.-smoothstep(travel,travel+.29,age))*smoothstep(0.,.09,age):pow(charge,1.25);
    float wake=min(front*.36,2.+7.*seed);
    float rad=released>.5?front-wake:terrainReach*(.14+.70*seed);
    float head=mix(4.6,16.,seed)*(.9+.25*sin(3.*sector.x)+.18*sin(7.*sector.x+age*9.));
    // In an excavated street the dust is below intact road height.
    // The plume fills the column between the real ignition floor and the
    // original cast centre, instead of disappearing beneath the rim.
    float breach=clamp(heightSpan-1.5,0.,7.)*(.72+.37*seed);
    float height=(released>.5?min(head+breach,front*(.61+.41*seed)+breach):(.28+.85*seed))*lift;
    float width=released>.5?(.53+.37*seed):(.17+.16*seed);
    float a=sector.x+s*.079*width*(1.-pow(h,1.6))+.086*h*h*sin(7.*seed+age*3.);
    float curl=released>.5?wake*(.89*sin(2.9*h)-.16*h):0.;
    vec2 xz=vec2(cos(a),sin(a))*clamp(rad+curl,0.,released>.5?front:reach);
    gl_Position=projectionMatrix*modelViewMatrix*vec4(xz.x,.065+h*height*(1.-.23*abs(s)),xz.y,1.);
    brush=vec3(s,h,seed);
  }`,`varying vec3 brush;uniform float charge,released,age,travel;
  void main(){
    float s=brush.x,h=brush.y,seed=brush.z;
    float bevel=1.-smoothstep(.03,.93,abs(s+.22*sin(h*6.+seed*11.)));
    float heat=clamp((1.-h)*.68+bevel*.43,0.,1.);
    vec3 col=mix(vec3(.42,.026,.005),vec3(1.,.235,.010),smoothstep(.16,.64+.11*sin(9.*h+seed*14.+s*4.),heat));
    col=mix(col,vec3(1.,.77,.30),smoothstep(.73,1.,heat));
    // Ink red outer lobes and uneven gold tongues split with height.
    float split=sin(13.*s+seed*27.+age*7.+h*6.)*.13+.10*sin(seed*19.-h*9.);
    float cut=1.-smoothstep(.61,.93,h+split+.35*abs(s));
    col=mix(col,vec3(1.,.96,.61),smoothstep(.78,.98,heat+.22*split));
    float alpha=released>.5?(1.-smoothstep(travel,travel+.29,age))*smoothstep(0.,.06,age)*cut:charge*.82;
    alpha*=smoothstep(0.,.06,h)*(1.-smoothstep(.86,1.,h))*(.66+.33*bevel);
    if(alpha<.035)discard;gl_FragColor=vec4(col,alpha);
    #include <colorspace_fragment>
  }`);
}
function vaporPillar(u){
  const geo=new THREE.CylinderGeometry(1,1,1,48,12,true);
  geo.translate(0,.5,0);
  return paint(geo,u,`varying vec2 vUv;uniform float vaporRadius,age,released,travel,front;
  void main(){
    vUv=uv;
    float r=min(vaporRadius,front);
    float rise=released>.5?smoothstep(0.,.18,age)*(1.-smoothstep(.78,1.18,age/max(.2,travel))):0.;
    float h=mix(4.,115.,rise);
    float angle=uv.x*6.2831853;
    float crown=smoothstep(.58,1.,uv.y);
    h*=1.+crown*(.11*sin(7.*angle+age*6.)+.09*cos(11.*angle));
    float flare=.70+.16*sin(uv.y*9.-age*7.)+.085*sin(6.*angle+uv.y*7.);
    float w=min(front,r*flare);
    vec3 p=vec3(position.x*w,position.y*h,position.z*w);
    gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
  }`,`varying vec2 vUv;uniform float vaporRadius,age,released,travel,front;
  ${noise}
  void main(){
    if(released<.5||vaporRadius<.5)discard;
    float fade=smoothstep(0.,.10,age)*(1.-smoothstep(.72,1.15,age/max(.2,travel)));
    float n=soil(vec2(vUv.x*10.,vUv.y*6.-age*3.2));
    float band=smoothstep(0.,.045,vUv.y)*(1.-smoothstep(.58,1.,vUv.y));
    float plume=soil(vec2(vUv.x*32.,vUv.y*3.-age*4.));
    band*=smoothstep(.09,.53,plume+.22*n-.25*vUv.y);
    vec3 col=mix(vec3(1.,.26,.02),vec3(1.,.92,.62),clamp(.45+.55*n*(1.-.45*vUv.y),0.,1.));
    col=mix(vec3(.47,.016,.002),col,smoothstep(.18,.67,plume));
    float alpha=fade*band*(.32+.47*n);
    if(alpha<.02)discard;gl_FragColor=vec4(col,clamp(alpha,0.,.88));
    #include <colorspace_fragment>
  }`);
}
function shockwaveRing(u){
  const geo=new THREE.RingGeometry(.84,1.,192,1);
  geo.rotateX(-Math.PI/2);
  return paint(geo,u,`varying vec2 vPos;uniform float shockFront,heightSpan;
  void main(){
    vPos=position.xz;
    // A fixed-width ribbon, not 16% of a 300m radius. Its bright edge
    // must coincide with first coverage even at the far side of the ring.
    float r=max(.001,shockFront-3.*(1.-length(vPos))/.16);
    vec2 at=normalize(vPos)*r;
    gl_Position=projectionMatrix*modelViewMatrix*vec4(at.x,clamp(heightSpan-1.34,.16,6.)+1.05*smoothstep(.84,1.,length(vPos)),at.y,1.);
  }`,`varying vec2 vPos;uniform float shockAlpha,shockDist,shockLive;
  void main(){
    if(shockDist<.5||shockAlpha<.015)discard;
    float rr=length(vPos);
    float rim=.28*smoothstep(.84,.98,rr)+.72*smoothstep(.96,.999,rr)*shockLive;
    vec3 col=mix(vec3(1.,.42,.08),vec3(1.,.86,.48),smoothstep(.90,.98,rr));
    float alpha=rim*shockAlpha*.82;
    if(alpha<.015)discard;gl_FragColor=vec4(col,alpha);
    #include <colorspace_fragment>
  }`);
}
function make(owner,origin,radius){
  const u={};for(const [k,v] of Object.entries({reach:radius,terrainReach:radius,front:0,charge:0,age:0,released:0,travel:1,heightSpan:1.5,vaporRadius:0,shockDist:0,shockFront:radius,shockAlpha:0,shockLive:0}))u[k]={value:v};
  const group=new THREE.Group();group.name='domain-furnace:'+owner;
  const ash=ashFloor(u),flame=flameSkirt(u),pillar=vaporPillar(u),shock=shockwaveRing(u);
  ash.name='ember-dust-and-leading-edge';flame.name='ground-fire-front';pillar.name='vaporize-pillar';shock.name='outer-shockwave-ring';
  group.add(ash,flame,pillar,shock);
  group.position.fromArray(origin);group.position.y-=1.5; // current domain origin is caster support + 1.5
  return {group,u,stage:'charge',age:0,speed:0,shockSpeed:0,innerTravel:1,totalTravel:1,seq:0,eventAt:null,clock:null,netIdle:0};
}
// VEC1 already supplies the final displaced world position and face normal.
export function furnaceSurfaceUniforms(){
  return {uFurnaceCount:{value:0},uFurnaceAreas:{value:Array.from({length:4},()=>new THREE.Vector4())},
    uFurnaceStages:{value:Array.from({length:4},()=>new THREE.Vector4())}};
}
export const FURNACE_SURFACE_GLSL = `
uniform int uFurnaceCount; uniform vec4 uFurnaceAreas[4],uFurnaceStages[4];
vec3 furnaceOnSurface(vec3 lit,vec3 p,vec3 n){
  for(int i=0;i<4;i++){
    if(i>=uFurnaceCount)break;
    vec4 box=uFurnaceAreas[i],fx=uFurnaceStages[i];vec3 q=p-box.xyz;
    float r=length(q.xz);
    if(r>=box.w || abs(q.y)>=9.)continue;
    float low=(1.-smoothstep(5.,9.,abs(q.y)))*(1.-smoothstep(.88,1.,r/box.w));
    float fold=sin(dot(q.xz,vec2(.46,.63))+.44*q.y+1.5*sin(.73*q.z)+.75*cos(q.x*.53));
    float fissure=1.-smoothstep(.025,.16,abs(fold));
    float islands=smoothstep(-.4,.58,sin(q.x*.92+sin(q.z*.69))+cos(q.z*.76+q.x*.28));
    float cinder=fissure*(.26+.74*islands);
    float strength,hot;
    if(fx.y<.5){
      strength=low*fx.x*(.09*islands+.80*cinder)*(.55+.45*max(0.,n.y));
      hot=cinder*.85;
    }else{
      float d=r-fx.z;
      if(d>0.||d< -12.)continue;
      float behind=smoothstep(-.2,.8,-d)*(1.-smoothstep(2.,12.,-d));
      float edge=exp(-abs(d+.23*fold)*1.33);
      float wake=exp(-max(0.,-d)*.47)*smoothstep(-.45,.15,-d);
      float fade=1.-smoothstep(0.,.22,fx.w);
      strength=low*(1.35*edge+.75*wake*(.53+.47*islands)+.67*behind*cinder+.18*behind*islands)*fade;
      hot=clamp(1.21*edge+cinder*.55,0.,1.);
    }
    vec3 light=mix(vec3(.63,.050,.005),vec3(1.22,.43,.059),hot);
    if(fx.y>.5)light=mix(light,vec3(1.55,1.02,.43),smoothstep(.87,.99,hot));
    lit=mix(lit,light,clamp(strength,0.,.94));
  }
  return lit;
}
`;
export class ShrineFurnaceBlastFx {
  constructor(root){this.root=root;this.surface=null;this.views=new Map();this.lastSeq=0;this.initial=true;}
  _drop(key){const v=this.views.get(key);if(!v)return;v.group.removeFromParent();for(const m of v.group.children){m.geometry.dispose();m.material.dispose();}this.views.delete(key);}
  clear(){for(const k of this.views.keys())this._drop(k);if(this.surface)this.surface.uFurnaceCount.value=0;this.lastSeq=0;this.initial=true;}
  _get(k,p,r){let v=this.views.get(k);if(!v&&this.views.size<4){v=make(k,p,r);this.root.add(v.group);this.views.set(k,v);}return v;}
  sync(domains,events,actors,domainTime){
    if(!Array.isArray(events)||!Array.isArray(domains))return;
    const active=new Map(domains.filter(d=>d.id==='malevolent_shrine'&&point(d.center)&&positive(d.radius)).map(d=>[d.owner,d]));
    const states=new Map((actors||[]).map(a=>[a.id,a.domain_status?.furnace]));
    const latest=events.reduce((n,e)=>Number.isSafeInteger(e.seq)?Math.max(n,e.seq):n,0);
    if(this.initial){this.initial=false;this.lastSeq=latest;} // connect/reset: live charge only, no historic blast
    const ordered=events.filter(e=>Number.isSafeInteger(e.seq)&&e.seq>this.lastSeq).sort((a,b)=>a.seq-b.seq);
    for(const e of ordered){
      if(e.seq<=this.lastSeq)continue;this.lastSeq=e.seq;
      if(e.kind==='furnace_cancel'){this._drop(e.owner);continue;}
      if(e.kind!=='furnace_release'||!point(e.point)||!positive(e.radius)||!positive(e.terrain_radius)||!positive(e.terrain_speed))continue;
      const d=active.get(e.owner);
      const age=Number.isFinite(domainTime)&&Number.isFinite(e.at)?Math.max(0,domainTime-e.at):
        d&&Number.isFinite(d.age)&&Number.isFinite(d.opened_at)&&Number.isFinite(e.at)?Math.max(0,d.age+d.opened_at-e.at):0;
      const travel=Math.min(e.radius,e.terrain_radius)/e.terrain_speed;
      const shockDist=positive(e.shockwave_distance)?e.shockwave_distance:0;
      const shockSpeed=positive(e.shockwave_speed)?e.shockwave_speed:0;
      const shockTravel=(shockDist>0&&shockSpeed>0)?(shockDist/shockSpeed):0;
      const totalTravel=travel+shockTravel;
      if(age>=totalTravel+1.05)continue;
      const v=this._get(e.owner,e.point,e.radius);if(!v)continue;
      v.stage='release';v.seq=e.seq;v.eventAt=e.at;v.age=age;v.speed=e.terrain_speed;v.shockSpeed=shockSpeed;
      v.innerTravel=travel;v.totalTravel=totalTravel;v.u.travel.value=travel;
      v.group.position.fromArray(e.point);v.group.position.y=Number.isFinite(e.ground_y)?e.ground_y:e.point[1]-1.5;
      v.u.heightSpan.value=clamp(e.point[1]-v.group.position.y,1.5,10);
      v.u.reach.value=e.radius;v.u.terrainReach.value=Math.min(e.radius,e.terrain_radius);
      v.u.vaporRadius.value=(e.terrain_shape==='cylinder'&&positive(e.vaporize_size))?(e.vaporize_size*.5):0;
      v.u.shockDist.value=shockDist;
      v.u.released.value=1;v.u.charge.value=0;v.u.age.value=age;v.u.front.value=Math.min(v.u.terrainReach.value,age*v.speed);
      this._syncShockwave(v);
    }
    for(const [k,d] of active){
      const s=states.get(k);
      if(!d.clashing&&s?.state==='charging'&&s.fuel>=99.995&&positive(s.duration)&&Number.isFinite(s.remaining)){
        const radius=positive(s.radius)?s.radius:d.radius;
        const v=this._get(k,d.center,radius);if(v?.stage==='charge'){v.u.reach.value=radius;v.u.terrainReach.value=radius;v.u.charge.value=clamp(1-s.remaining/s.duration);if(Number.isFinite(s.ground_y))v.group.position.y=s.ground_y;}
      }else if(this.views.get(k)?.stage==='charge')this._drop(k);
    }
    for(const [k,v] of this.views){
      const d=active.get(k);
      if(v.stage==='charge'&&!d){this._drop(k);continue;}
      // The damaging edge is a simulation output. Never project wall time
      // ahead of its packet, even if the Shrine has already collapsed.
      if(v.stage==='release'){
        v.authoritative=Number.isFinite(domainTime)&&Number.isFinite(v.eventAt);
        if(v.authoritative){
          v.age=Math.max(0,domainTime-v.eventAt);
          this._present(k,v);
        }else{
          // Backwards compatibility with recordings without domain_time.
          v.clock=d&&Number.isFinite(d.age)&&Number.isFinite(d.opened_at)&&Number.isFinite(v.eventAt)
            ? Math.max(0,d.opened_at+d.age-v.eventAt) : null;
          if(v.clock!==null)v.age=Math.max(v.clock,Math.min(v.age,v.clock+.10));
          v.netIdle=0;
        }
      }
    }
  }
  bindSurface(material){
    const next=material?.uniforms;
    if(next && next.uFurnaceCount){
      if(this.surface && this.surface!==next)this.surface.uFurnaceCount.value=0;
      this.surface=next;
    }
    if(!this.surface)return;
    const u=this.surface;let i=0;
    for(const v of this.views.values()){
      if(v.stage==='release'&&v.age>v.innerTravel+.22)continue;
      const p=v.group.position;u.uFurnaceAreas.value[i].set(p.x,p.y,p.z,v.u.reach.value);
      u.uFurnaceStages.value[i++].set(v.u.charge.value,v.u.released.value,v.u.front.value,v.u.age.value-v.u.travel.value);
    }
    u.uFurnaceCount.value=i;
  }
  _syncShockwave(v){
    v.u.shockLive.value=0;
    if(v.u.shockDist.value<=0||v.shockSpeed<=0){v.u.shockAlpha.value=0;return;}
    // The gameplay wave has two successive phases: the outer ring starts
    // when the core finishes, not while the fire front is still inside it.
    const shockAge=v.age-v.innerTravel;
    if(shockAge<=0){v.u.shockFront.value=v.u.terrainReach.value;v.u.shockAlpha.value=0;return;}
    const p=clamp((shockAge*v.shockSpeed)/v.u.shockDist.value,0,1);
    v.u.shockFront.value=v.u.terrainReach.value+p*v.u.shockDist.value;
    // Keep the damaging rim readable through the last metre; fade only
    // after the wave reaches its authoritative maximum distance.
    const tail=Math.max(0,shockAge-v.u.shockDist.value/v.shockSpeed);
    v.u.shockLive.value=tail<=1e-6?1:0;
    v.u.shockAlpha.value=(.48+.38*Math.sin(p*Math.PI))*clamp(1-tail/.4);
  }
  _present(k,v){
    if(v.age>v.totalTravel+1.05){this._drop(k);return;}
    v.u.age.value=v.age;v.u.front.value=Math.min(v.u.terrainReach.value,v.age*v.speed);
    this._syncShockwave(v);
  }
  update(dt){for(const [k,v] of this.views)if(v.stage==='release'&&!v.authoritative){
    const step=clamp(dt,0,.20);v.netIdle+=step;v.age+=step;
    if(v.clock!==null && v.netIdle<.40)v.age=Math.min(v.age,v.clock+.10);
    this._present(k,v);
  }}
}
