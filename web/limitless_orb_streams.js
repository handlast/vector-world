import * as T from "three";

const TAU=2*Math.PI;
const STEPS=28;
const spin=new T.Quaternion(), axis=new T.Vector3(), point=new T.Vector3();

function geometry(red) {
  const p=[],uv=[],meta=[],idx=[];
  for(let i=0;i<(red?11:6);i++){
    const front=red && i>=6, loop=red && i<2, arc=i*2.399963;
    axis.set(.57*Math.sin(arc),.63+.17*Math.cos(arc),.79*Math.cos(arc)).normalize();
    spin.setFromAxisAngle(axis,1.0+1.75*i);
    for(let k=0;k<=STEPS;k++){
      const s=k/STEPS, envelope=.10+.90*Math.sin(Math.PI*s)**.69;
      for(const edge of [-1,1]){
        if(!red){
          const r=1.69+.29*Math.sin(i*6.7)-(1.00+.29*Math.sin(i*6.7))*s+edge*(.064+.061*Math.sin(s*12+i)**2)*envelope;
          const theta=arc+1.72*s+.19*Math.sin(s*9+i)*envelope;
          point.set(r*Math.cos(theta),.24*Math.sin(arc+s*3.3),r*Math.sin(theta)).applyQuaternion(spin);
        }else if(front){
          // Five irregular slivers put pressure around the nose, not a
          // front beam or a complete neon hoop. Keep clear of the ball skin.
          const n=i-6;
          const theta=n*TAU/5 + (.65+.48*Math.sin(n*4.1))*s + .17*Math.cos(n*2.3);
          const r=.69+.078*Math.sin(theta*3.+n)+edge*(.064+.039*Math.sin(s*6+n)**2)*envelope;
          point.set(r*Math.cos(theta),r*Math.sin(theta),.41+.25*Math.sin(s*Math.PI)+.10*Math.cos(theta*2.3));
        }else if(loop){
          const theta=arc+(1.78+.29*i)*s;
          const r=.62+i*.15+.14*Math.sin(theta*2.1+i)+edge*(.09+i*.03)*envelope;
          point.set(r*Math.cos(theta),r*Math.sin(theta),-.57-i*.40+.25*Math.sin(theta*2.7+i));
        }else{
          const jag=Math.sin(k*1.58+i)*.066+Math.sin(k*.63)*.058;
          const r=.54+.63*s+jag*envelope;
          const theta=arc+1.08*s+edge*(.065+.091*Math.sin(s*7.+i)**2)*envelope;
          point.set(r*Math.cos(theta),r*Math.sin(theta),-.42-1.52*s);
        }
        p.push(point.x,point.y,point.z);
        uv.push(s,edge===-1?0:1);
        meta.push(i,front?2:loop?1:0);
      }
      if(k){
        const j=(i*(STEPS+1)+k)*2;
        idx.push(j-2,j-1,j,j,j-1,j+1);
      }
    }
  }
  const g=new T.BufferGeometry();
  g.setAttribute("position",new T.Float32BufferAttribute(p,3));
  g.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
  g.setAttribute("stream",new T.Float32BufferAttribute(meta,2));
  g.setIndex(idx);g.computeBoundingSphere();
  return g;
}

const VERT=`
attribute vec2 stream;
uniform float time,red;
varying vec2 st,id;
varying float lift;
void main(){
  st=uv;id=stream;
  vec3 p=position;
  if(red>.5 && id.y>1.5){
    lift=fract(time*3.2+id.x*.27);
    p.xy*=.97+.14*lift;
    p.z+=.10*lift;
  }else if(red>.5 && id.y>.5){
    lift=fract(time*2.8+id.x*.34);
    p.xy*=.93+.21*lift;
    p.z-=.54*lift;
  }else{
    lift=0.;
  }
  gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
}`;

const FRAG=`
uniform float time,red;
varying vec2 st,id;
varying float lift;
void main(){
  float ends=smoothstep(0.,.105,st.x)*(1.-smoothstep(.85,1.,st.x));
  float cut=sin(st.x*41.+id.x*12.+.7*sin(st.x*86.-id.x));
  float across=abs(st.y-.52);
  float veil=1.-smoothstep(.36,.52,across);
  float edge=exp(-across*19.);
  // Blue's highlights go from outside (u=0) to the ball (u=1).
  float head=fract(time*(.77+.067*id.x)+id.x*.19);
  float signal=1.-smoothstep(.018,.19,abs(st.x-head));
  vec3 base,shine;
  float gain;
  if(red<.5){
    base=mix(vec3(.028,.24,.98),vec3(.038,.76,1.),.54*signal+edge*.35);
    shine=vec3(.58,.92,1.);
    float scallop=smoothstep(-.50,.43,cut+signal*.94);
    gain=(.35+.60*signal)*(.32+.68*scallop);
    base=mix(base,vec3(.029,.10,.46),.44*(1.-scallop));
  }else{
    float spark=.40+.60*max(.0,sin(st.x*33.+id.x*4.-time*36.));
    base=mix(vec3(.87,.022,.08),vec3(1.,.24,.30),.38*signal+edge*.53);
    shine=vec3(1.,.78,.64);
    float torn=smoothstep(-.73,.52,cut+.48*spark);
    gain=(id.y>.5 ? .89-.57*lift : .45+.50*spark)*(.48+.52*torn);
  }
  if(id.y>1.5){
    float broken=.53+.47*smoothstep(-.66,.26,cut+signal*.5);
    gain=broken*(.97-.17*lift);
    base=mix(vec3(.89,.029,.13),vec3(1.0,.30,.26),signal*.42+.37);
    shine=vec3(1.22,.86,.70);
  }
  vec3 ink=mix(base,shine,.62*edge+.23*edge*signal);
  gl_FragColor=vec4(ink,ends*veil*gain);
}`;

export function makeOrbStreams(kind) {
  const red=kind==="red";
  const material=new T.ShaderMaterial({
    uniforms:{time:{value:0},red:{value:red?1:0}},
    side:T.DoubleSide,transparent:true,depthWrite:false,depthTest:true,toneMapped:false,
    vertexShader:VERT,fragmentShader:FRAG,
  });
  const mesh=new T.Mesh(geometry(red),material);
  mesh.name=red?"red-releasing-pressure-and-electric-forks":"blue-inward-compression-flow";
  mesh.frustumCulled=false;
  mesh.renderOrder=1;
  return mesh;
}
