import * as THREE from "three";
import {makeBlueCompression,updateBlueCompression} from "./blue_compression_fx.js";
import {makeRedPressure} from "./red_pressure_fx.js";
import {makePurpleShear,updatePurpleShear,makePurpleVapour} from "./purple_shear_fx.js";
import {makePurpleEnergy,setPurpleEnergy} from "./purple_energy_fx.js";
import {createCursedCore} from "./anime_shaders.js";

export const flightKind=(skill)=>({lapse_blue:"blue",reversal_red:"red",hollow_purple:"purple",unlimited_purple:"purple"})[skill];
export const fieldKind=(kind)=>({blue_persistent:"blue",red_blast:"red",red_homing:"red",unlimited_purple:"fusion"})[kind];
const DRAW={
  red: [0xb51c35,0xffdfbd,6],
  purple:[0x6726bc,0xf5e0ff,4],
  fusion:[0x6532a9,0xf2cdff,5],
};
const TAU=Math.PI*2, steps=28;
const clamp=THREE.MathUtils.clamp;

// All contours of a technique are one mesh. Width is world geometry, not a
// one-pixel GL line. UV.x runs in the direction of force: into Blue, out of Red.
function contourGeometry(kind) {
  const positions=[],uv=[],colors=[],indices=[],pen=new THREE.Color();
  const n=DRAW[kind][2], violet=new THREE.Color(0xc488ff);
  for(let i=0;i<n;i++)for(let j=0;j<=steps;j++){
    const t=j/steps,theta=i*TAU/n, taper=.016+.984*Math.sin(Math.PI*t)**.78;
    for(const side of [-1,1]){
      let x,y,z;
      if(kind==="red"){
        const a=theta+(.72*(t-.5)), r=.32+1.29*t+.17*Math.sin(Math.PI*t);
        x=Math.cos(a+side*.15*taper)*r;y=Math.sin(a+side*.15*taper)*r;
        z=.84-1.02*t*t+side*.035*taper;
      }else if(kind==="purple"){
        const a=theta+2.35*t,r=1.00-.40*t+side*.14*taper;
        x=r*Math.cos(a);y=r*Math.sin(a);z=-.49+1.17*t;
      }else{
        const a=theta+2.75*t,r=.97*(1+side*.034*taper);
        x=r*Math.cos(a);y=r*Math.sin(a)*Math.sin(i*.98+.3);z=r*Math.sin(a)*Math.cos(i*.98+.3);
      }
      positions.push(x,y,z);uv.push(t,side>0?1:0);
      if(kind==="purple"||kind==="fusion"){
        pen.setHex(i%2?0xff498a:0x67cfff).lerp(violet,t);
      }else pen.setHex(DRAW[kind][0]);
      colors.push(pen.r,pen.g,pen.b);
    }
    if(j){const k=(i*(steps+1)+j)*2; indices.push(k-2,k-1,k,k,k-1,k+1);}
  }
  const g=new THREE.BufferGeometry();
  g.setAttribute("position",new THREE.Float32BufferAttribute(positions,3));
  g.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2));g.setAttribute("color",new THREE.Float32BufferAttribute(colors,3));
  g.setIndex(indices);g.computeBoundingSphere();return g;
}
function contourMaterial(kind) {
  return new THREE.ShaderMaterial({
    side:THREE.DoubleSide,transparent:true,depthWrite:false,depthTest:true,
    uniforms:{uTime:{value:0},uSpeed:{value:kind==="red"?1.65:.66},uEdge:{value:new THREE.Color(DRAW[kind][1])}},
    vertexShader:`attribute vec3 color;varying vec3 ink;varying vec2 phase;
      void main(){ink=color;phase=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`uniform float uTime,uSpeed;uniform vec3 uEdge;varying vec3 ink;varying vec2 phase;
      void main(){float band=abs(fract(phase.x-uTime*uSpeed)-.5);
        float streak=1.-smoothstep(.065,.23,band);
        float edge=smoothstep(.66,.89,phase.y);
        vec3 col=mix(ink,uEdge,.16+streak*.64+edge*.19);
        gl_FragColor=vec4(col,(.57+.39*max(streak,edge))*smoothstep(0.,.05,min(phase.x,1.-phase.x)));
      }`,
  });
}
export function makeLimitlessFlow(kind,field=false) {
  if(kind==="blue")return makeBlueCompression(field);
  const root=new THREE.Group();root.name='limitless-'+kind+(field?'-field':'-flight');
  const violet=kind==="purple"||kind==="fusion";
  const core=kind==="purple" ? makePurpleShear() : kind==="fusion" ? makePurpleEnergy() : kind==="red" ? makeRedPressure() : new THREE.Mesh(
    new THREE.SphereGeometry(.69,24,16),createCursedCore(kind));
  if(!violet && kind!=="red")core.name="force-core";
  root.add(core);
  const strokes=new THREE.Mesh(contourGeometry(kind),contourMaterial(kind));
  strokes.name={red:"outward-pressure-petals",purple:"converging-polarities",fusion:"expanding-mass-boundary"}[kind];
  root.add(strokes);
  if(violet || kind==="red")strokes.visible=false; // volume and wake replace the decorative orbits
  return {root,core,strokes,kind,field,elapsed:0,reach:1,rate:1};
}
export function syncLimitlessField(flow,packet) {
  // A cosmetic current inside the reported influence; never depict it as an
  // extra damage boundary. Radius of expanding fusion is the server radius.
  const r=Math.max(.01,Number(packet.radius)||.01);
  const standby=flow.kind==="blue" && packet.output_mode==="standby";
  flow.root.scale.setScalar(r*(standby?.53:1));
  if(flow.kind==="blue"){
    const influence=Number(packet.influence_radius);
    flow.reach=Number.isFinite(influence)&&influence>0 ? clamp(influence/(r*3.3),.65,2.3):1;
    flow.rate=standby?.25:1+.22*(clamp(Number(packet.level)||1,1,3)-1);
  }
  if(!packet.managed_output && Number.isFinite(packet.duration)&&Number.isFinite(packet.remaining))
    flow.elapsed=Math.max(0,packet.duration-packet.remaining);
}
export function advanceLimitless(flow,dt) {
  flow.elapsed+=Math.max(0,Math.min(.08,dt));const t=flow.elapsed;
  if(flow.kind==="blue"){updateBlueCompression(flow);return;}
  if(flow.kind==="purple"){
    updatePurpleShear(flow.core,t);
  }else if(flow.kind==="fusion"){
    setPurpleEnergy(flow.core,t,.80+.16*Math.sin(t*11.));
    const beat=.98+.13*Math.sin(t*8.4);
    flow.core.scale.set(beat,beat,beat);
  }else flow.core.material.uniforms.uTime.value=t;
  flow.strokes.material.uniforms.uTime.value=t*flow.rate;
  if(flow.kind==="red"){
    flow.core.userData.sphere.material.uniforms.time.value=t;
    flow.core.userData.streams.material.uniforms.time.value=t;
    const v=t*1.8%1;flow.strokes.scale.set(.78+.32*v,.78+.32*v,1);
    flow.strokes.rotation.z=.06*Math.sin(t*5.1); // pressure fronts, not an orbiting ring
  }else flow.strokes.rotation.z=t*(flow.kind==="fusion"?.27:1.5);
}

// World-space, bounded wake follows actual surviving samples (including
// bends), never a visually invented ray to the target or beyond the shot head.
const MAX=12, lanes=2;
export function makePurpleWake(style="purple"){
  const geo=new THREE.BufferGeometry(),xyz=new Float32Array(MAX*lanes*2*3),
    rgb=new Float32Array(xyz.length),uv=new Float32Array(MAX*lanes*2*2),idx=[];
  for(let j=0;j<MAX;j++)for(let k=0;k<4;k++){const i=(j*4+k)*2;uv[i]=j/(MAX-1);uv[i+1]=k%2;}
  // Segment-major so short packets never draw stale tails.
  for(let j=1;j<MAX;j++)for(let l=0;l<lanes;l++){const k=j*4+l*2;idx.push(k-4,k-3,k,k,k-3,k+1);}
  const p=new THREE.BufferAttribute(xyz,3).setUsage(THREE.DynamicDrawUsage);
  const c=new THREE.BufferAttribute(rgb,3).setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute("position",p);geo.setAttribute(style==="red"?"color":"flightAxis",c);
  geo.setAttribute("uv",new THREE.BufferAttribute(uv,2).setUsage(THREE.DynamicDrawUsage));
  geo.setIndex(idx);geo.setDrawRange(0,0);
  const mat=style==="purple"?makePurpleVapour():new THREE.ShaderMaterial({
    uniforms:{t:{value:0}},
    side:THREE.DoubleSide,transparent:true,depthWrite:false,blending:THREE.AdditiveBlending,
    vertexShader:`attribute vec3 color;varying vec3 ink;varying vec2 phase;
       void main(){ink=color;phase=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`uniform float t;varying vec3 ink;varying vec2 phase;
       void main(){
         float wave=phase.y-.50-.17*sin(phase.x*23.+t*.008);
         float thread=exp(-abs(wave)*18.);
         float halo=exp(-abs(wave)*4.8)*(1.-smoothstep(.31,.48,abs(phase.y-.50)));
         float flow=.61+.39*sin(phase.x*49.-t*.012);
         gl_FragColor=vec4(ink*(.68+thread*.55),(.58*thread+.35*halo)*flow);
       }`,
  });
  const mesh=new THREE.Mesh(geo,mat);
  mesh.name=style==="red" ? "short-red-ion-trace" : "two-polarities-into-one-mass";
  mesh.userData.wakeStyle=style;mesh.frustumCulled=false;
  return mesh;
}
const ink=new THREE.Color();
const dir=new THREE.Vector3(),right=new THREE.Vector3(),up=new THREE.Vector3(),v=new THREE.Vector3(),w=new THREE.Vector3();
export function updatePurpleWake(mesh,item){
  const red=mesh.userData.wakeStyle==="red";
  const head=item.pos,r=Math.max(.05,item.radius||1),cap=r*(red?1.35:4.2);
  const pts=[head],ds=[0];let total=0;
  for(let k=(item.trail?.length??0)-1;k>=0&&pts.length<MAX;k--){
    const prev=pts.at(-1),q=item.trail[k];if(!Array.isArray(q)||q.length!==3||!q.every(Number.isFinite))continue;
    const d=Math.hypot(q[0]-prev[0],q[1]-prev[1],q[2]-prev[2]);if(d<.001)continue;
    if(total+d>cap){const f=(cap-total)/d;pts.push(prev.map((x,i)=>x+(q[i]-x)*f));ds.push(cap);break;}
    total+=d;pts.push(q);ds.push(total);
  }
  mesh.geometry.setDrawRange(0,Math.max(0,pts.length-1)*12);
  if(pts.length<2)return;
  const {position:p,color,flightAxis,uv}=mesh.geometry.attributes;
  for(let j=0;j<pts.length;j++){
    const s=ds[j]/cap,front=pts[Math.max(0,j-1)],back=pts[Math.min(pts.length-1,j+1)];
    dir.set(front[0]-back[0],front[1]-back[1],front[2]-back[2]).normalize();
    if(!red){
      // Store the scaled world tangent separately from the received point.
      for(let k=0;k<4;k++){
        const i=j*4+k;
        p.setXYZ(i,...pts[j]);
        flightAxis.setXYZ(i,r*dir.x,r*dir.y,r*dir.z);
        uv.setXY(i,ds[j]/ds.at(-1),k===0?-1:k===3?1:0);
      }
      continue;
    }
    up.set(0,1,0);if(Math.abs(dir.y)>.94)up.set(1,0,0);
    right.crossVectors(dir,up).normalize();up.crossVectors(right,dir).normalize();
    for(let l=0;l<2;l++){
      const phase=.65+s*3.2+l*Math.PI, offset=r*(.11+.13*s);
      v.copy(right).multiplyScalar(Math.cos(phase)).addScaledVector(up,Math.sin(phase));
      w.copy(right).multiplyScalar(-Math.sin(phase)).addScaledVector(up,Math.cos(phase));
      const width=r*(.05+.11*Math.sin(Math.PI*s)**.73)*Math.min(1,(ds.at(-1)-ds[j])/r);
      ink.setHex(l===0?0xff371f:0xff93b2);
      for(let side=0;side<2;side++){
        const i=j*4+l*2+side, a=(side?1:-1)*width;
        p.setXYZ(i,pts[j][0]+offset*v.x+a*w.x,pts[j][1]+offset*v.y+a*w.y,pts[j][2]+offset*v.z+a*w.z);
        color.setXYZ(i,ink.r,ink.g,ink.b);
      }
    }
  }
  p.needsUpdate=true;
  if(red)color.needsUpdate=true;
  else flightAxis.needsUpdate=uv.needsUpdate=true;
}
