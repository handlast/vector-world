import * as THREE from "three";

const coord = value => Array.isArray(value) && value.length === 3 && value.every(Number.isFinite);
const MAX_SEGMENTS = 96;
const KNIFE_STEPS = 10;
export const SPIDERWEB_BURST_AT = .30;
const SPIDERWEB_BURST_LIFE = .42;
const SPIDERWEB_VISUAL_LIFE = .76;
const clamp = THREE.MathUtils.clamp;
const WORLD_UP = new THREE.Vector3(0, 1, 0);
const INK = new THREE.Color(0x1c1519);
const CHALK = new THREE.Color(0xc3ad99);
const FACET = new THREE.Color(0x483535);
const seedFor = e=>Number.isSafeInteger(e.seq) ? e.seq >>> 0 : 0;
function cutNoise(seed, salt) {
  let h = (seed + Math.imul(salt+1,0x9e3779b9)) >>> 0;
  h = Math.imul(h ^ h >>> 16,0x85ebca6b);
  h = Math.imul(h ^ h >>> 13,0xc2b2ae35);
  return ((h ^ h >>> 16) >>> 0) / 4294967296;
}
function cornerCuts(seed) {
  const hidden = Array.from({length:4},(_,corner)=>cutNoise(seed,corner+1)<.53
    ? .23+.15*cutNoise(seed,corner+8) : 0);
  if(!hidden.some(Boolean)) hidden[Math.floor(cutNoise(seed,17)*4)]=.26;
  if(hidden.every(Boolean)) hidden[Math.floor(cutNoise(seed,18)*4)]=0;
  return hidden;
}


/** Build artwork from real spatial contacts. Never infer one from projectile flight. */
export function slashSpreadSegments(event) {
  if (!coord(event?.point)) return [];
  if (event.kind === "spiderweb" && event.skill === "cleave" && Array.isArray(event.segments)) {
    return event.segments.slice(0, MAX_SEGMENTS)
      .filter(s => Array.isArray(s) && s.length === 2 && coord(s[0]) && coord(s[1]))
      .map(([a, b]) => [a.slice(),b.slice()]);
  }
  if (event.kind !== "net_contact" || event.skill !== "dismantle" || !coord(event.direction)
      || !Number.isFinite(event.width) || !Number.isFinite(event.height)
      || !Number.isSafeInteger(event.density) || event.density < 2 || event.density > 9) return [];
  const dir = new THREE.Vector3(...event.direction).normalize();
  if (dir.lengthSq() < .5) return [];
  const center = new THREE.Vector3(...event.point);
  const side = new THREE.Vector3().crossVectors(dir, WORLD_UP);
  if (side.lengthSq() < 1e-6) side.set(1,0,0);
  else side.normalize();
  const up = side.clone().cross(dir).normalize();
  const w = clamp(event.width, .15, 40) * .5, h = clamp(event.height, .15, 40) * .5;
  const pt = (x, y) => center.clone().addScaledVector(side,x*w).addScaledVector(up,y*h).toArray();
  const count = event.density >= 7 ? 7 : event.density >= 4 ? 5 : 3;
  const seed=seedFor(event), hide=cornerCuts(seed);
  const cornerTrim=([x,y])=>Math.min(Math.abs(x),Math.abs(y))<.62 ? 0 :
    hide[(x>0?1:0)+(y>0?2:0)] * (.6+.4*Math.min(Math.abs(x),Math.abs(y)));
  const blade=(a,b,i)=>{
    // Trim independently at the four corners; the centre remains readable.
    // This seed only affects the draw and is never sent back to combat.
    const trimA=cornerTrim(a)+.055*cutNoise(seed,i+40);
    const trimB=cornerTrim(b)+.061*cutNoise(seed,i+61);
    const between=t=>pt(a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t);
    return [between(trimA),between(1-trimB)];
  };
  // Intersecting tracks follow three oblique swing families, not rows
  // and columns. Clip each to the same server rectangle in the cut plane.
  const bias=(cutNoise(seed,131)-.5)*.42, total=count*2;
  return Array.from({length:total},(_,i)=>{
    const angle=[.57,-.71,1.18][i%3]+bias+(cutNoise(seed,i+20)-.5)*.44;
    const dx=Math.cos(angle)/Math.max(.1,w),dy=Math.sin(angle)/Math.max(.1,h);
    const len=Math.hypot(dx,dy), vx=dx/len,vy=dy/len;
    const band=Math.floor(i/3), bands=Math.ceil(total/3);
    const shift=((band+.55)/bands*2-1)*.72+(cutNoise(seed,i+170)-.5)*.22;
    const ox=-vy*shift,oy=vx*shift;
    const clip=(o,v)=>Math.abs(v)<1e-6?[-Infinity,Infinity]:[(-1-o)/v,(1-o)/v].sort((a,b)=>a-b);
    const x=clip(ox,vx),y=clip(oy,vy);
    const near=Math.max(x[0],y[0]),far=Math.min(x[1],y[1]);
    return blade([ox+vx*near,oy+vy*near],[ox+vx*far,oy+vy*far],i);
  });
}

// A single batched set of small upward fracture glints. Spawn positions are
// strictly on confirmed lines; the launch is visual and sends no command.
function meshSpiderBurst(segments, event) {
  const positions=[], kicks=[], sparks=[];
  const seed=seedFor(event), center=new THREE.Vector3(...event.point);
  for(const [i,[a,b]] of segments.entries()){
    const start=new THREE.Vector3(...a), end=new THREE.Vector3(...b);
    const tangent=end.clone().sub(start);
    if(tangent.lengthSq()<.02) continue;
    const width=Math.min(.36,tangent.length()*.15);
    tangent.normalize();
    const side=tangent.clone().cross(WORLD_UP).normalize();
    for(let n=0;n<5;n++){
      const salt=31*i+5*n, dust=n>=3;
      const q=start.clone().lerp(end, .18+.61*cutNoise(seed,salt+1));
      const out=q.clone().sub(center);out.y=0;out.normalize();
      const impulse=(dust?1.4:1.1)+cutNoise(seed,salt+2)*(dust?1.8:2.5);
      const lift=(dust?.9:4.0)+cutNoise(seed,salt+3)*(dust?1.8:4.6);
      const kick=out.multiplyScalar(impulse).addScaledVector(side,(n%2?1:-1)*(dust?1.65:1.15));
      const tail=q.clone().addScaledVector(tangent,-width*(dust?2.85:1.2));
      const tip=q.clone().addScaledVector(tangent,width*(dust?1.85:1.05)); tip.y+=(dust?.24:.48)+.26*cutNoise(seed,salt+4);
      const base=q.clone().addScaledVector(side,width*(dust?1.28:.57)); base.y+=dust?.035:.13;
      for(const p of [tail,base,tip]){
        positions.push(p.x,p.y+.038,p.z);
        kicks.push(kick.x,lift,kick.z);
        sparks.push(.026*cutNoise(seed,salt+5),cutNoise(seed,salt+6),dust?1:0);
      }
    }
  }
  if(!positions.length)return null;
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute("position",new THREE.Float32BufferAttribute(positions,3));
  geometry.setAttribute("kick",new THREE.Float32BufferAttribute(kicks,3));
  geometry.setAttribute("spark",new THREE.Float32BufferAttribute(sparks,3));
  const material=new THREE.ShaderMaterial({
    transparent:true,side:THREE.DoubleSide,depthWrite:false,toneMapped:true,
    uniforms:{burstAge:{value:0}},
    vertexShader:`
      attribute vec3 kick; attribute vec3 spark; uniform float burstAge;
      varying float heat,life,dust;
      void main(){
        float t=burstAge-spark.x;
        heat=spark.y; life=t; dust=spark.z;
        float a=max(0.,t);
        vec3 p=position+kick*a;
        p.y-=mix(11.9,2.65,dust)*a*a;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
      }`,
    fragmentShader:`
      varying float heat,life,dust;
      void main(){
        if(life<0.)discard;
        float fade=1.-smoothstep(.026,mix(.19+heat*.14,.33,dust),life);
        if(fade<.02)discard;
        vec3 hot=mix(vec3(.95,.64,.36),vec3(1.,.92,.76),heat);
        vec3 c=mix(hot,vec3(.22,.15,.125),smoothstep(.017,.18,life));
        c=mix(c,vec3(.53,.45,.40),dust*.8);
        gl_FragColor=vec4(c,fade*mix(.94,.27,dust));
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`
  });
  material.forceSinglePass=true;
  const mesh=new THREE.Mesh(geometry,material);
  mesh.name="server-spiderweb-delayed-burst";
  mesh.renderOrder=23;
  mesh.frustumCulled=false; // shader lifts the originally flat fragments
  mesh.visible=false;
  return mesh;
}

function meshFor(segments, event) {
  const ground = event.kind === "spiderweb";
  const normal = ground ? WORLD_UP : new THREE.Vector3(...event.direction).normalize();
  const positions = [], colors = [], travel = [], seeds = [], across = [];
  const seed=seedFor(event);
  let count = 0;
  for (const [a,b] of segments) {
    const start = new THREE.Vector3(...a), end = new THREE.Vector3(...b);
    if (start.distanceToSquared(end) < .0004) continue;
    const span=start.distanceTo(end);
    const mainDepth=ground ? clamp(span/11.5,.35,1.65) : 1;
    const webOrigin=ground?new THREE.Vector3(...event.point):null;
    const fromPalm=ground && start.distanceToSquared(webOrigin)>end.distanceToSquared(webOrigin);
    const cross = new THREE.Vector3().subVectors(end,start).cross(normal).normalize();
    if (cross.lengthSq() < .5) continue;
    // Net strokes have one zero-thickness, asymmetric face. The shader paints a
    // knife edge and a hairline in that same face, not a second mesh.
    const lay = (lift,lip) => {
      const v = (t,sign) => {
        const q = start.clone().lerp(end,t);
        const widthFleck = cutNoise(seed, count*17+Math.round(t*32)+111);
        const grain = Math.sin(t*Math.PI) * (.46 + .54*widthFleck);
        // Fixed two rails per stroke: only the shader controls taper,
        // clipping and lighting. Neither the sharp edge nor the trace bends.
        const side = ground ? mainDepth*(sign*(lip ? .034 : .114)+(lip ? .077 : 0)) : (sign < 0 ? 0 : .17);
        q.addScaledVector(cross,side).addScaledVector(normal,lift);
        const bloom = lip ? Math.max(0,Math.sin((t-.08)*Math.PI*1.52))**2 : .35*grain;
        const c = INK.clone().lerp(lip?CHALK:FACET,bloom);
        positions.push(q.x,q.y,q.z); colors.push(c.r,c.g,c.b);
        // Horizontal and vertical lines can both cut in either direction.
        const reverse = ground ? fromPalm : ((event.seq + (count >> 1)) % 2 === 0);
        travel.push(reverse ? 1-t : t,
          ground ? cutNoise(seed,count+207)*.033 : cutNoise(seed,count+201)*.036,lip ? 1 : 0);
        seeds.push(cutNoise(seed,count+288));
        across.push((sign+1)*.5);
      };
      for(let j=0;j<KNIFE_STEPS;j++){
        const t=j/KNIFE_STEPS,u=(j+1)/KNIFE_STEPS;
        v(t,-1);v(t,1);v(u,1);v(t,-1);v(u,1);v(u,-1);
      }
    };
    lay(.028,false);
    if (ground) lay(.035,true);
    count++;
  }
  if (!count) return null;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position",new THREE.Float32BufferAttribute(positions,3));
  geometry.setAttribute("color",new THREE.Float32BufferAttribute(colors,3));
  geometry.setAttribute("cutTravel",new THREE.Float32BufferAttribute(travel,3));
  geometry.setAttribute("knifeSeed",new THREE.Float32BufferAttribute(seeds,1));
  geometry.setAttribute("bladeAcross",new THREE.Float32BufferAttribute(across,1));
  const material = new THREE.ShaderMaterial({
    vertexColors:true,transparent:true,depthWrite:false,side:THREE.DoubleSide,toneMapped:true,
    uniforms:{cutAge:{value:0}, cutAlpha:{value:.9}, cutTime:{value:.058}, burstAge:{value:-1}, minInk:{value:ground ? .81 : .34}, groundCut:{value:ground ? 1 : 0}},
    vertexShader:`
      attribute vec3 cutTravel; attribute float knifeSeed; varying vec3 vTravel,vInk;
      attribute float bladeAcross; varying float vSeed,vAcross;
      void main(){vTravel=cutTravel;vInk=color;vSeed=knifeSeed;vAcross=bladeAcross;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`
      varying vec3 vTravel,vInk; varying float vSeed,vAcross;
      uniform float cutAge,cutAlpha,cutTime,minInk,groundCut,burstAge;
      float serration(float t){
        float i=floor(t), f=fract(t);
        float a=fract(sin(i*34.71+vSeed*251.3)*4785.2);
        float b=fract(sin((i+1.)*34.71+vSeed*251.3)*4785.2);
        return mix(a,b,smoothstep(0.,1.,f));
      }
      void main(){
        float edge=(cutAge-vTravel.y)/cutTime;
        float cut=smoothstep(-.028,.06,edge-vTravel.x);
        float flash=exp(-abs(edge-vTravel.x)*25.) * step(0.,edge) * (1.-smoothstep(.97,1.15,edge));
        vec3 c=mix(vInk,vec3(.95,.83,.71),flash*.73);
        float a=cutAlpha*(vTravel.z>.5 ? (.13*cut+.91*flash) : (.86*cut+.10*flash));
        // Abraded edge: holes are tied to the cut, not rerolled per frame.
        float rough=serration(vTravel.x*53.+vSeed*8.);
        float flake=mix(minInk,1.,smoothstep(.16,.42,rough));
        a*=mix(flake,1.,flash*.76);
        if(groundCut<.5){
          // A short advancing wedge, with one hard edge and a dark back
          // taper. Once it passes, only a thin chipped line is left.
          float lag=edge-vTravel.x;
          float draw=smoothstep(-.038,.024,lag)*(1.-smoothstep(.05,.28,lag));
          float taper=.16+.82*pow(max(0.,sin(3.14159*vTravel.x)),.73);
          float outline=smoothstep(.006,.035,vAcross)*(1.-smoothstep(taper*.52,taper,vAcross));
          float sharp=1.-smoothstep(.13,.30,vAcross);
          float nick=1.-smoothstep(.065,.18,abs(vAcross-.10));
          float scar=.69*cut*nick*flake*(1.-smoothstep(.073,.166,cutAge));
          float blade=draw*outline*mix(.55,.96,sharp)*mix(.73,1.,flake);
          c=mix(vec3(.090,.054,.043),vec3(.98,.90,.75),sharp*draw);
          a=cutAlpha*max(scar,blade);
        }
        if(groundCut>.5){
          float burstIn=burstAge-vTravel.y*.76;
          float burst=step(0.,burstIn)*(1.-smoothstep(.033,.150,burstIn));
          float leading=flash*(.81+.19*flake);
          // Scratch stays visible down to ignition; bright edge is very short.
          float edgeChip=mix(.28,.49,rough);
          float core=1.-smoothstep(edgeChip*.7,edgeChip,abs(vAcross-.5));
          float bevel=1.-smoothstep(.14,.51,abs(vAcross-.38));
          float ink=cut*(vTravel.z>.5 ? .27*bevel : .97*core)*flake;
          float bright=(vTravel.z>.5 ? .94 : .28)*max(leading,burst);
          vec3 cutMaterial=vTravel.z>.5 ? vec3(.24,.208,.16) : vec3(.012,.008,.007);
          c=mix(cutMaterial,vec3(.99,.89,.74),max(leading,burst));
          a=cutAlpha*max(ink,bright);
        }
        if(a<.012)discard;
        gl_FragColor=vec4(c,a);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  material.forceSinglePass = true;
  const mesh = new THREE.Mesh(geometry,material);
  mesh.renderOrder=22;
  mesh.name=ground ? "server-spiderweb-contact" : "server-dismantle-net-contact";
  return { mesh,burst:ground?meshSpiderBurst(segments,event):null,count,event,age:0,drawn:false,burstStartedAt:null };
}

export class SlashSpreadFx {
  constructor(scene) {
    this.scene = scene;
    this.active = [];
    this.sequence = 0;
  }
  drop(effect) {
    for(const mesh of [effect.mesh,effect.burst]){
      if(!mesh)continue;
      this.scene.remove(mesh);
      mesh.geometry.dispose();
      mesh.material.dispose();
    }
  }
  reset() {
    for (const effect of this.active) this.drop(effect);
    this.active = [];
    this.sequence = 0;
  }
  sync(events) {
    if (!Array.isArray(events)) return;
    for (const event of events.filter(e=>e?.kind==="spiderweb"||e?.kind==="net_contact"||e?.kind==="spiderweb_burst")
      .sort((a,b)=>a.seq-b.seq)) {
      if (!Number.isSafeInteger(event.seq) || event.seq <= this.sequence) continue;
      if(event.kind==="spiderweb_burst"){
        this.sequence=event.seq;
        const web=this.active.find(x=>x.event.kind==="spiderweb" && x.event.seq===event.web_seq);
        if(web && web.burstStartedAt===null){
          web.burstStartedAt=Math.max(SPIDERWEB_BURST_AT,web.age);
          web.burstPainted=false;
          web.burstReceipt=event.seq;
          web.burstAffected=Number.isSafeInteger(event.affected_count)?Math.max(0,event.affected_count):0;
        }
        continue;
      }
      const segments = slashSpreadSegments(event);
      if (!segments.length) continue;
      this.sequence = event.seq;
      const item = meshFor(segments,event);
      if (!item) continue;
      while (this.active.length >= 4) this.drop(this.active.shift());
      this.active.push(item);
      this.scene.add(item.mesh);
      if(item.burst)this.scene.add(item.burst);
      item.mesh.geometry.setDrawRange(0,0);
    }
  }
  advance(dt) {
    this.active = this.active.filter(effect => {
      if(effect.burstStartedAt!==null && !effect.burstPainted){
        // The delayed server receipt already certifies that the timer ran.
        // Show ignition on the next render, even on a throttled client.
        effect.age=effect.burstStartedAt;
        effect.burstPainted=true;
      }else if(effect.drawn)effect.age+=Math.min(.05,Math.max(0,dt));
      effect.drawn=true;
      const {event,age,count,mesh,burst}=effect;
      const web=event.kind==="spiderweb";
      const endAt=effect.burstStartedAt===null?1.25:Math.max(SPIDERWEB_VISUAL_LIFE,effect.burstStartedAt+SPIDERWEB_BURST_LIFE+.13);
      const duration=web ? endAt : .24;
      if(age>=duration) {this.drop(effect);return false;}
      const reveal=web ? Math.max(1,Math.ceil(count*Math.min(1,.21+age/.085))) : count;
      mesh.geometry.setDrawRange(0,reveal*(web ? 12 : 6)*KNIFE_STEPS);
      mesh.material.uniforms.cutAge.value=age;
      const burstTime=effect.burstStartedAt===null || !effect.burstAffected ? -1 : age-effect.burstStartedAt;
      mesh.material.uniforms.burstAge.value=web ? burstTime : -1;
      if(burst){
        burst.visible=burstTime>=-1e-9 && burstTime<SPIDERWEB_BURST_LIFE;
        burst.material.uniforms.burstAge.value=Math.max(0,burstTime);
      }
      mesh.material.uniforms.cutAlpha.value = (web ? .94 : .88) *
        (1-THREE.MathUtils.smoothstep(age,web ? (effect.burstStartedAt??duration-.15)+.18 : .095,duration));
      return true;
    });
  }
  get diagnostics() {
    return this.active.map(({event,count,age,burstStartedAt,burstReceipt,burstAffected})=>({kind:event.kind,seq:event.seq,segments:count,age,
      radius:event.radius,width:event.width,height:event.height,density:event.density,point:event.point,
      ...(event.kind==="spiderweb"?{burstAt:SPIDERWEB_BURST_AT,
        burstReceipt,burstAffected,phase:age<.09 ? "slash" : burstStartedAt===null || age+1e-9<burstStartedAt ? "imprint" : burstAffected && age<burstStartedAt+SPIDERWEB_BURST_LIFE ? "burst" : "afterglow"}:{})}));
  }
}
