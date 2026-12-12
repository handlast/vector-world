import * as THREE from "three";

const coord = value => Array.isArray(value) && value.length === 3 && value.every(Number.isFinite);
const KNIFE_STEPS = 10;
const clamp = THREE.MathUtils.clamp;
const WORLD_UP = new THREE.Vector3(0, 1, 0);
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

export function dismantleSegments(event) {
  if (event?.skill !== "dismantle" || !coord(event.point) || !coord(event.direction)) return [];
  const net = event.kind === "net_contact";
  if (net && (!Number.isFinite(event.width) || !Number.isFinite(event.height)
      || !Number.isSafeInteger(event.density) || event.density < 2 || event.density > 9)) return [];
  if (!net && !(event.kind === "terrain_hit" ||
       (event.kind === "actor_hit" && Number.isFinite(event.damage) && event.damage > 0))) return [];
  const dir = new THREE.Vector3(...event.direction).normalize();
  if (dir.lengthSq() < .5) return [];
  const center = new THREE.Vector3(...event.point);
  const side = new THREE.Vector3().crossVectors(dir, WORLD_UP);
  if (side.lengthSq() < 1e-6) side.set(1,0,0);
  else side.normalize();
  const up = side.clone().cross(dir).normalize();
  if (!net) {
    const seed = seedFor(event);
    // One brief straight cut; no travel trace, glow sphere, or beam body.
    const angle = (cutNoise(seed, 639) < .50 ? -.53 : .53) + (cutNoise(seed, 640) - .5) * .32;
    const t = side.clone().multiplyScalar(Math.cos(angle)).addScaledVector(up, Math.sin(angle));
    const half = event.kind === "terrain_hit" ? .62 : .99;
    return [[center.clone().addScaledVector(t, -half).toArray(), center.clone().addScaledVector(t, half).toArray()]];
  }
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

function meshFor(segments, event) {
  const normal = new THREE.Vector3(...event.direction).normalize();
  const position = [], ribbon = [];
  const seed = seedFor(event);
  const net = event.kind === "net_contact";
  let count = 0;
  for (const [a,b] of segments) {
    const start = new THREE.Vector3(...a), end = new THREE.Vector3(...b);
    if (start.distanceToSquared(end) < .0004) continue;
    const cross = new THREE.Vector3().subVectors(end,start).cross(normal).normalize();
    if (cross.lengthSq() < .5) continue;
    const reverse = (event.seq + (count >> 1)) % 2 === 0;
    const delay = net ? cutNoise(seed, count+201)*.036 : 0;
    const fleck = cutNoise(seed, count+288);
    const vertex = (t, across) => {
      // Both rails are parallel and coplanar; only shading changes width.
      const q = start.clone().lerp(end, t).addScaledVector(cross, across * (net ? .17 : .085));
      q.addScaledVector(normal, -.028);
      position.push(q.x,q.y,q.z);
      ribbon.push(reverse ? 1-t : t,delay,across,fleck);
    };
    for (let j=0;j<KNIFE_STEPS;j++){
      const t=j/KNIFE_STEPS,u=(j+1)/KNIFE_STEPS;
      vertex(t,0);vertex(t,1);vertex(u,1);vertex(t,0);vertex(u,1);vertex(u,0);
    }
    count++;
  }
  if (!count) return null;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position",new THREE.Float32BufferAttribute(position,3));
  geometry.setAttribute("ribbon",new THREE.Float32BufferAttribute(ribbon,4));
  const material = new THREE.ShaderMaterial({
    transparent:true,depthWrite:false,side:THREE.DoubleSide,toneMapped:true,
    uniforms:{age:{value:0},opacity:{value:.88}},
    vertexShader:`
      attribute vec4 ribbon; varying vec4 vRibbon;
      void main(){vRibbon=ribbon;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}
    `,
    fragmentShader:`
      varying vec4 vRibbon;
      uniform float age,opacity;
      float serration(float t){
        float i=floor(t), f=fract(t);
        float a=fract(sin(i*34.71+vRibbon.w*251.3)*4785.2);
        float b=fract(sin((i+1.)*34.71+vRibbon.w*251.3)*4785.2);
        return mix(a,b,smoothstep(0.,1.,f));
      }
      void main(){
        float edge = (age-vRibbon.y)/.058;
        float lag = edge-vRibbon.x;
        float cut = smoothstep(-.028,.06,lag);
        float flake = mix(.34,1.,smoothstep(.16,.42,serration(vRibbon.x*53.+vRibbon.w*8.)));
        float draw = smoothstep(-.038,.024,lag)*(1.-smoothstep(.05,.28,lag));
        float taper = .16+.82*pow(max(0.,sin(3.14159*vRibbon.x)),.73);
        float outline = smoothstep(.006,.035,vRibbon.z)*(1.-smoothstep(taper*.52,taper,vRibbon.z));
        float sharp = 1.-smoothstep(.13,.30,vRibbon.z);
        float nick = 1.-smoothstep(.065,.18,abs(vRibbon.z-.10));
        float scar = .69*cut*nick*flake*(1.-smoothstep(.073,.166,age));
        float blade = draw*outline*mix(.55,.96,sharp)*mix(.73,1.,flake);
        vec3 c = mix(vec3(.090,.054,.043),vec3(.98,.90,.75),sharp*draw);
        float a = opacity*max(scar,blade);
        if(a<.012)discard;
        gl_FragColor=vec4(c,a);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  material.forceSinglePass = true;
  const mesh = new THREE.Mesh(geometry,material);
  mesh.renderOrder=22;
  mesh.name=net ? "server-dismantle-net-contact" : "server-dismantle-single-contact";
  return { mesh,count,event,age:0,drawn:false };
}

export class DismantleContactFx {
  constructor(scene) {
    this.scene = scene;
    this.active = [];
    this.sequence = 0;
  }
  drop(effect) {
    this.scene.remove(effect.mesh);
    effect.mesh.geometry.dispose();
    effect.mesh.material.dispose();
  }
  reset() {
    for (const effect of this.active) this.drop(effect);
    this.active = [];
    this.sequence = 0;
  }
  sync(events) {
    if (!Array.isArray(events)) return;
    const ordered=events.filter(event=>event?.skill==="dismantle" && Number.isSafeInteger(event.seq))
      .sort((a,b)=>a.seq-b.seq);
    for (const event of ordered) {
      if (event.seq <= this.sequence) continue;
      this.sequence=event.seq;
      const segments=dismantleSegments(event);
      if (!segments.length) continue;
      const item=meshFor(segments,event);
      if (!item) continue;
      while (this.active.length >= 8) this.drop(this.active.shift());
      this.active.push(item);
      this.scene.add(item.mesh);
      item.mesh.geometry.setDrawRange(0,0);
    }
  }
  advance(dt) {
    this.active = this.active.filter(effect => {
      if(effect.drawn) effect.age += Math.min(.05,Math.max(0,dt));
      effect.drawn=true;
      const {age,count,mesh}=effect;
      if(age>=.24) {this.drop(effect);return false;}
      mesh.geometry.setDrawRange(0,count*6*KNIFE_STEPS);
      mesh.material.uniforms.age.value=age;
      mesh.material.uniforms.opacity.value=.88*(1-THREE.MathUtils.smoothstep(age,.095,.24));
      return true;
    });
  }
  get diagnostics() {
    return this.active.map(({event,count,age})=>({kind:event.kind,seq:event.seq,segments:count,age,
      width:event.width,height:event.height,density:event.density,point:event.point}));
  }
}
