import * as T from "three";

const vertex = `
varying vec2 st;
void main(){
  st=uv*2.-1.;
  vec4 center=modelViewMatrix*vec4(0.,0.,0.,1.);
  vec2 span=vec2(length(modelViewMatrix[0].xyz),length(modelViewMatrix[1].xyz));
  gl_Position=projectionMatrix*(center+vec4(position.xy*span,0.,0.));
}`;
const fragment = `
uniform float t, force, visibility, plasmaBall;
varying vec2 st;
void main(){
  vec2 p=st;
  float a=atan(p.y,p.x+.00001), r=length(p);
  float curl=sin(a*5.+t*9.-r*13.)*.55+sin(a*9.-t*11.+r*8.)*.26+sin(a*13.+r*20.+t*6.)*.19;
  float skin=r*(1.+.22*curl);
  float live=1.-smoothstep(.11,.24+.07*force,skin);
  float chroma=exp(-skin*skin*(12.-5.*force));
  float vein=pow(clamp(.50+.50*sin(a*7.-r*23.+t*7.+curl),0.,1.),5.);
  float petals=chroma*(.24+.70*vein)*(1.-smoothstep(.6,1.,r));
  float ray=pow(max(abs(cos(a+.15)),abs(sin(a+.15))),39.)*exp(-r*(3.2-1.20*force));
  float whipA=sin(a*3.-r*8.6+t*5.3+.34*sin(a*3.+r*11.));
  float whipB=sin(a*4.+r*9.8-t*4.7);
  float sheets=(pow(max(0.,whipA),12.)*.7+pow(max(0.,whipB),17.)*.38)
    *smoothstep(.17,.31,r)*(1.-smoothstep(.42,.98,r));
  float light=live+petals*.46+ray*.11;
  float polar=clamp(.5+.5*cos(a+t*5.-skin*9.),0.,1.);
  vec3 cold=vec3(.29,.036,1.0), hot=vec3(1.,.055,.65);
  vec3 edge=mix(cold,hot,polar*.58+.34);
  vec3 color=edge*(chroma*.45+petals*.68+ray*.24+sheets*.77)+vec3(1.,.79,.95)*light*1.45;
  float fade=1.-smoothstep(.72,1.,r);
  // A pressure shell blooms OUTSIDE the solid sphere. It must not turn
  // the entire silhouette into the same white patch as the centre.
  float alpha=(live+chroma*.59+petals*.24+ray*.3+sheets*.84)*fade*(.54+.46*force)*visibility;
  if(plasmaBall>.5){
    color=edge*(.32*chroma+.36*petals+.14*ray+.42*sheets);
    alpha*=.59;
  }
  gl_FragColor=vec4(color,alpha);
}`;

const BALL_VERTEX=`
varying vec3 vNormalView, vView, vBody;
void main(){
  vec4 p=modelViewMatrix*vec4(position,1.);
  vNormalView=normalize(normalMatrix*normal);
  vView=-p.xyz;vBody=normal;
  gl_Position=projectionMatrix*p;
}`;
const BALL_FRAGMENT=`
uniform float t,force;
varying vec3 vNormalView,vView,vBody;
void main(){
  vec3 n=normalize(vNormalView), eye=normalize(vView), local=normalize(vBody);
  float face=max(0.,dot(n,eye));
  float key=clamp(.50+.50*dot(n,normalize(vec3(-.47,.50,.73))),0.,1.);
  float phi=atan(local.z,local.x+.00001);
  float cell=sin(local.y*19.+phi*2.-t*6.+.9*sin(phi*5.+local.y*8.));
  float thread=pow(.50+.50*cell,8.)*(.50+.50*key);
  float rim=(1.-smoothstep(.16,.50,face))*(.58+.42*key);
  float core=smoothstep(.68,.99,face)*(.48+.52*key);
  float bend=sin(local.y*8.+phi*2.+t*3.)*.5+.5;
  vec3 shade=mix(vec3(.12,.012,.36),vec3(.48,.052,.86),key);
  shade=mix(shade,vec3(.59,.12,.87),thread*.75);
  vec3 violet=mix(vec3(.37,.08,1.),vec3(.87,.24,.91),bend);
  vec3 col=mix(shade,violet,rim*.92);
  col=mix(col,vec3(1.0,.83,1.02),core*(.37+.42*force));
  col+=vec3(.14,.028,.19)*thread*(1.-core);
  gl_FragColor=vec4(col,1.);
}`;

export function makePurpleEnergy(withShell=true) {
  const material=new T.ShaderMaterial({
    uniforms:{t:{value:0},force:{value:.8},visibility:{value:1},plasmaBall:{value:withShell?1:0}},
    vertexShader:vertex,fragmentShader:fragment,
    transparent:true,depthWrite:false,depthTest:true,blending:T.AdditiveBlending,toneMapped:false,
  });
  const mesh=new T.Mesh(new T.PlaneGeometry(3.6,3.6),material);
  mesh.name="purple-white-pressure-kernel";
  // billboard corners expand in view space beyond the transform's AABB
  mesh.frustumCulled=false;
  if(withShell){
    const ball=new T.Mesh(new T.SphereGeometry(.66,32,20),new T.ShaderMaterial({
      uniforms:{t:{value:0},force:{value:.8}},
      vertexShader:BALL_VERTEX,fragmentShader:BALL_FRAGMENT,
      depthWrite:true,depthTest:true,toneMapped:false,
    }));
    ball.name="bounded-purple-plasma-sphere";
    mesh.add(ball);
    mesh.userData.ball=ball;
  }
  return mesh;
}

export function setPurpleEnergy(mesh,time,force) {
  mesh.material.uniforms.t.value=time;
  const power=T.MathUtils.clamp(force,0,1);
  mesh.material.uniforms.force.value=power;
  const ball=mesh.userData.ball;
  if(ball){ball.material.uniforms.t.value=time;ball.material.uniforms.force.value=power;}
}

export function purpleChargeCompression(progress) {
  const p=T.MathUtils.smoothstep(progress,.64,.99);
  return {scale:1.05-.57*p, force:.56+.44*p};
}

export function purpleLightRange(radius) {
  return T.MathUtils.clamp(10*radius, 7, 34);
}

// A rolling shell under the white centre: expands sideways from confirmed
// contact, and the dark inter-band gaps keep architecture/debris readable.
function makeImpactShell() {
  const m=new T.ShaderMaterial({
    uniforms:{age:{value:0},gain:{value:0},live:{value:1}},transparent:true,depthWrite:false,depthTest:true,
    toneMapped:false,side:T.DoubleSide,
    vertexShader:`
      varying vec2 st;void main(){
        st=uv*2.-1.;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
      }`,
    fragmentShader:`
      uniform float age,gain,live;varying vec2 st;
      void main(){
        float a=atan(st.y,st.x+.0001);
        float r=length(st);
        float n=.065*sin(a*6.+age*13.)+.045*cos(a*11.-age*19.)+.021*sin(a*19.+age*21.);
        // Mark the true terrain reach with the bright ridge; keep the
        // turbulent bands behind it rather than signalling a larger hole.
        float wave=r-(.52+.08*age);
        float hot=live*exp(-pow(abs(wave)*38.,2.));
        wave-=n*.42;
        float fold=exp(-pow(abs(wave+.09+.024*sin(a*8.))*11.,2.));
        float haze=exp(-pow(abs(wave+.12)*5.,2.))*.43;
        float chips=sin(a*15.+r*27.-age*9.)+.37*sin(a*23.-r*42.);
        float gate=.60+.40*smoothstep(-.64,.45,chips);
        vec3 deep=mix(vec3(.17,.024,.48),vec3(.75,.03,.61),.52+.42*sin(a*4.+age*15.));
        vec3 color=deep*(.85*fold+.75*haze)+hot*vec3(1.08,.79,1.08);
        gl_FragColor=vec4(color,clamp((.72*hot+.29*fold+haze)*gate*gain,0.,.91));
      }`,
  });
  const shell=new T.Mesh(new T.PlaneGeometry(4.5,4.5),m);
  shell.name="purple-contact-expanding-shell";
  shell.rotation.x=-Math.PI*.43;
  return shell;
}

// One slot per arena. The server emits one burst only when the real
// flying carrier ends or its two component skills physically fuse.
export class PurpleContactAccent {
  constructor(scene) {
    this.mesh=makePurpleEnergy(false);
    this.mesh.visible=false;
    this.shell=makeImpactShell();
    this.mesh.add(this.shell);
    this.uprush=this.shell.clone();
    this.uprush.name="purple-contact-vertical-uprush";
    this.uprush.rotation.set(-.12,Math.PI*.45,-.20);
    this.uprush.position.set(0,.28,0);
    this.uprush.scale.set(.80,1.15,.80);
    this.mesh.add(this.uprush);
    // Near-surface hot plume rises immediately above the physical hit. The
    // projection still depth-tests so buildings can silhouette against it.
    this.plume=makePurpleEnergy(false);
    this.plume.name="purple-contact-uprising-core";
    this.plume.position.set(0,.64,0);
    this.plume.scale.set(.87,1.38,1.);
    this.mesh.add(this.plume);
    scene.add(this.mesh);
    this.last=-1;
    this.age=1;
    this.burst=null;
  }
  reset(contacts=[]) {
    this.mesh.visible=false;
    this.age=1;
    this.burst=null;
    this.authoritative=false;
    this.last=(contacts??[]).reduce((seq,c)=>Number.isFinite(c?.seq)?Math.max(seq,c.seq):seq,-1);
  }
  sync(contacts,worldTime) {
    for(const c of contacts??[]){
      if(c?.skill!=="hollow_purple" && c?.skill!=="unlimited_purple")continue;
      if(!["purple_burst","purple_terrain_impact","purple_actor_impact"].includes(c.kind) || !Number.isFinite(c.seq) || c.seq<=this.last)continue;
      if(!Array.isArray(c.point)||c.point.length!==3||!c.point.every(Number.isFinite))continue;
      const terminal=c.kind==="purple_burst";
      if(terminal && (!Number.isFinite(c.radius)||!Number.isFinite(c.speed)||c.radius<=0||c.speed<=0))continue;
      this.last=c.seq;
      // Contacts may merge visually; a confirmed terminal supersedes the local accents.
      if(!terminal && this.age<.15)continue;
      this.burst=terminal?{radius:c.radius,speed:c.speed,at:c.at,
        pending:Number.isFinite(worldTime)&&Number.isFinite(c.at)&&worldTime-c.at<c.radius/c.speed}:null;
      this.mesh.position.set(...c.point);
      this.age=0;
    }
    // The receipt and the destruction wave share the world simulation clock.
    // Repeated packets, hit-stop, slow motion and dropped renders must not
    // restart the contact or grow a shell ahead of the actual opening.
    this.authoritative=Number.isFinite(this.burst?.at) && Number.isFinite(worldTime);
    if(this.authoritative)this.age=Math.max(0,worldTime-this.burst.at);
  }
  update(dt) {
    if(!this.authoritative)this.age+=dt;
    if(this.burst){
      const {radius,speed}=this.burst;
      const travel=radius/speed;
      // The exact impact packet is already a hit: show a small core now,
      // even when there is no intervening render before the next snapshot.
      const impulse=.26+.74*T.MathUtils.smoothstep(this.age,0.,.075);
      const fade=1-T.MathUtils.smoothstep(this.age,travel*.85,travel+.22);
      const front=Math.min(radius,this.age*speed);
      // If rendering missed the *entire* live interval, show one dim
      // residual only. No damaging ridge, relighting, or late replay.
      const missed=this.burst.pending && fade<=.001 && this.age<travel+.8;
      this.burst.pending=false;
      const gain=missed ? .09 : impulse*fade;
      this.mesh.visible=gain>.001;
      if(!this.mesh.visible)return 0;
      // The roll of its purple outer edge grows on the same speed/radius as terrain.
      const phase=Math.min(1,this.age/Math.max(.08,travel));
      const scale=Math.max(.34,front/(2.25*(.52+.08*phase)));
      this.mesh.scale.setScalar(scale);
      setPurpleEnergy(this.mesh,this.age*2.8,1.-phase*.62);
      this.mesh.material.uniforms.visibility.value=fade*(1-T.MathUtils.smoothstep(this.age,.10,.36))*.62;
      this.shell.material.uniforms.live.value=this.age<=travel?1:0;
      this.shell.material.uniforms.age.value=phase;
      this.shell.material.uniforms.gain.value=missed ? .35 : gain*.88*Math.min(1,front/.46);
      const plume=fade*(1-T.MathUtils.smoothstep(this.age,.14,.45))*.56;
      this.plume.position.y=.26+.36*phase;
      setPurpleEnergy(this.plume,this.age*4.,plume);
      this.plume.material.uniforms.visibility.value=plume;
      return gain;
    }
    const p=T.MathUtils.clamp(this.age/.53,0,1);
    this.mesh.visible=p<1;
    if(!this.mesh.visible)return 0;
    const swell=1-Math.pow(1-p,3.5);
    this.mesh.scale.setScalar(.53+6.4*swell);
    const gain=1-T.MathUtils.smoothstep(p,.13,1);
    setPurpleEnergy(this.mesh,p*1.7,gain);
    this.mesh.material.uniforms.visibility.value=gain*(1-T.MathUtils.smoothstep(p,.13,.72));
    this.shell.material.uniforms.live.value=1;
    this.shell.material.uniforms.age.value=p;
    this.shell.material.uniforms.gain.value=gain;
    const bodyGain=gain*(1-T.MathUtils.smoothstep(p,.28,.79));
    this.plume.position.y=.33+.69*p;
    setPurpleEnergy(this.plume,p*1.95,bodyGain);
    this.plume.material.uniforms.visibility.value=bodyGain*.96;
    return gain;
  }
}
