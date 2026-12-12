import * as T from "three";

// Different wavelengths share a turbulence field. No time-dependent hashes:
// the front tears continuously rather than redrawing random edges every frame.
const noise = `
  float hash21(vec2 p) {
    vec3 a=fract(p.xyx*vec3(.1031,.1030,.0973));
    a+=dot(a,a.yzx+33.33);
    return fract((a.x+a.y)*a.z);
  }
  float cloud(vec2 p) {
    vec2 i=floor(p), u=fract(p);
    u=u*u*(3.-2.*u);
    return mix(mix(hash21(i),hash21(i+vec2(1,0)),u.x),
               mix(hash21(i+vec2(0,1)),hash21(i+vec2(1,1)),u.x),u.y);
  }
  float wisps(vec2 p) {
    mat2 R=mat2(1.62,1.21,-1.21,1.62);
    return .56*cloud(p)+.29*cloud(R*p+17.)+.15*cloud(R*R*p-11.);
  }
`;

// Partial lightning fractures around the front in projectile space. Each arc
// has two tapered sides, a broad afterglow and a very narrow incandescent edge.
function dischargeGeometry() {
  const pos=[],uv=[],seeds=[],indices=[];
  const steps=40;
  for(let i=0;i<9;i++){
    const phase=i*2.39996;
    for(let j=0;j<=steps;j++){
      const s=j/steps;
      const phi=phase+s*(.54+.71*Math.sin(i+1)**2);
      const r=.75+.16*Math.sin(phase)**2+.065*Math.cos(7*s+phase);
      const z=.32*Math.sin(phase*2+2*s)-s*.53;
      for(const sign of [-1,1]){
        const a=r+sign*.062;
        pos.push(a*Math.cos(phi),a*Math.sin(phi),z);
        uv.push(s,sign);seeds.push(i);
      }
      if(j){
        const k=pos.length/3-2;
        indices.push(k-2,k-1,k,k,k-1,k+1);
      }
    }
  }
  const geo=new T.BufferGeometry();
  geo.setAttribute("position",new T.Float32BufferAttribute(pos,3));
  geo.setAttribute("uv",new T.Float32BufferAttribute(uv,2));
  geo.setAttribute("seed",new T.Float32BufferAttribute(seeds,1));
  geo.setIndex(indices);
  return geo;
}

export function makePurpleShear(){
  const uniforms={time:{value:0},strength:{value:.8}};
  // A shallow rounded cap on the visible face of the packet, rather than a
  // flat screen flash. Keep normal blending for magenta against bright paving.
  const kernel=new T.Mesh(new T.PlaneGeometry(2.8,2.8,32,32),new T.ShaderMaterial({
    uniforms,transparent:true,depthWrite:false,depthTest:true,toneMapped:false,
    vertexShader:`
      varying vec2 p;varying vec2 drift;
      void main(){
        vec4 center=modelViewMatrix[3];
        float radius=length(modelViewMatrix[0].xyz);
        drift=modelViewMatrix[2].xy/radius;
        p=position.xy;
        float z=.55*sqrt(max(0.,.43-dot(p,p)));
        gl_Position=projectionMatrix*(center+vec4(p*radius,z*radius,0.));
      }`,
    fragmentShader:`
      uniform float time,strength;
      varying vec2 p;varying vec2 drift;
      ${noise}
      void main(){
        float r=length(p);
        if(r>1.39)discard;
        vec2 v=p/max(r,.01);
        vec2 pos=p+time*drift*1.2;
        float wave=wisps(pos*4.3+v*.64+time*.7);
        float rip=wisps(9.*p+v*(1.4-time*3.)+wave*1.5);
        float d=r+.15*(wave-.5)+.085*(rip-.5);
        float sun=1.-smoothstep(.387,.493+.024*strength,d);
        float overheat=1.-smoothstep(.42,.62,d+.17*(rip-.5));
        float edge=1.-smoothstep(.46,.78,d+.25*(wave-.5));
        float gas=1.-smoothstep(.57,1.32,d+.48*(wave-.5));
        float veil=exp(-3.3*max(0.,r-.60))*(1.-smoothstep(.99,1.38,r));
        float torn=1.-smoothstep(.008,.053,abs(d-.68-.22*(rip-.5)));
        vec3 haze=mix(vec3(.068,.004,.25),vec3(.46,.004,1.1),gas);
        vec3 rim=mix(haze,vec3(1.20,.000,.94),edge);
        rim+=vec3(.60,.008,.33)*(overheat+gas*rip*.4);
        rim+=vec3(1.,.44,.85)*torn*smoothstep(.44,.68,wave);
        vec3 c=mix(rim,vec3(2.94,2.4,3.1),sun);
        float alpha=max(sun,max(edge,gas*.54+veil*.51));
        gl_FragColor=vec4(c,min(1.,alpha));
        #include <colorspace_fragment>
      }`,
  }));
  kernel.name="purple-open-white-kernel";
  kernel.frustumCulled=false;
  kernel.renderOrder=3;
  const arcs=new T.Mesh(dischargeGeometry(),new T.ShaderMaterial({
    uniforms,transparent:true,depthWrite:false,depthTest:true,toneMapped:false,side:T.DoubleSide,
    vertexShader:`
      uniform float time;attribute float seed;
      varying vec2 st;varying float pulse;
      ${noise}
      void main(){
        st=uv;
        vec3 p=position;
        float n=wisps(vec2(uv.x*10.+seed*31.,time*10.+seed));
        p.xy*=1.+.29*(n-.5);
        pulse=smoothstep(-.24,.95,sin(time*(13.+seed)+seed*3.3-uv.x*2.));
        gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
      }`,
    fragmentShader:`
      varying vec2 st;varying float pulse;
      void main(){
        float d=abs(st.y);
        float s=smoothstep(0.,.18,min(st.x,1.-st.x));
        float bolt=1.-smoothstep(.0,.27*s+.001,d+.001);
        vec3 color=mix(vec3(.75,.01,1.),vec3(2.5,1.82,2.4),bolt);
        gl_FragColor=vec4(color,s*pulse*(bolt+.45*(1.-smoothstep(0.,1.,d))));
        #include <colorspace_fragment>
      }`,
  }));
  arcs.name="purple-ripping-shear-feathers";
  arcs.material.forceSinglePass=true;
  arcs.renderOrder=2;
  kernel.add(arcs);
  return kernel;
}

export function updatePurpleShear(mesh,t) {
  mesh.material.uniforms.time.value=t;
  mesh.material.uniforms.strength.value=.83+.15*Math.sin(t*19);
}

// The wake uses two halves of a single pressure channel. Vertices always sit
// on received trail samples; the shader extrudes across travel, never along it.
export function makePurpleVapour(){
  const mat=new T.ShaderMaterial({
    uniforms:{t:{value:0}},transparent:true,side:T.DoubleSide,
    depthWrite:false,depthTest:true,toneMapped:false,
    vertexShader:`
      attribute vec3 flightAxis;
      varying vec2 st;
      void main(){
        st=uv;
        vec4 p=modelViewMatrix*vec4(position,1.);
        vec3 tangent=mat3(modelViewMatrix)*flightAxis;
        vec3 side=cross(normalize(-p.xyz),tangent);
        p.xyz+=side*st.y*1.35;
        gl_Position=projectionMatrix*p;
      }`,
    fragmentShader:`
      uniform float t; varying vec2 st;
      ${noise}
      void main(){
        float s=st.x, d=abs(st.y);
        vec2 coords=vec2(9.*s-.004*t,st.y*5.);
        float n=wisps(coords);
        float a=wisps(2.*coords+3.*n);
        float ridge=d-.45-.18*s-.44*(n-.5)-.18*(a-.5);
        float vapor=1.-smoothstep(.012,.31,abs(ridge));
        float shade=1.-smoothstep(.10,.46,d+.18*n);
        float hot=smoothstep(.44,.84,a+.25*n)*vapor;
        vec3 c=mix(vec3(.014,.000,.045),vec3(.46,.026,.51),vapor);
        c=mix(c,vec3(1.26,.54,1.09),hot);
        float fade=smoothstep(0.,.12,s)*(1.-smoothstep(.45,1.,s));
        float opacity=max(.83*shade,vapor*(.49+.50*a))*(1.-smoothstep(.79,1.,d));
        gl_FragColor=vec4(c,fade*opacity);
        #include <colorspace_fragment>
      }`,
  });
  mat.forceSinglePass=true;
  return mat;
}
