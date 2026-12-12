// One world-space, depth-writing event horizon. No screen-space or gameplay
// singularity; streets in front occlude it and the rim samples real scene colour.
import * as THREE from "three";

const haloVertex=`
  varying vec3 p,eye;
  void main(){
    p=position;
    // Uniformly scaled sphere: express the camera in units of core radii.
    mat3 basis=mat3(modelMatrix);
    eye=(cameraPosition-modelMatrix[3].xyz)*basis/dot(basis[0],basis[0]);
    gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
  }`;
const haloFragment=`
  varying vec3 p,eye; uniform float age;
  void main(){
    // Closest approach of this ray to the opaque core, not a painted ring.
    vec3 ray=normalize(p-eye);
    vec3 impact=eye-ray*dot(eye,ray);
    float r=length(impact);
    float aa=max(.002,fwidth(r));
    if(r<.995 || dot(eye,ray)>0.)discard;
    vec3 d=impact/r;
    float t=age*.29;
    float a=atan(d.y,d.x+.14*d.z);
    float beam=pow(.5+.5*cos(a*3.+2.*d.z+t),5.);
    float striae=sin(a*117.+13.*sin(a*13.+t)+8.*r-3.*t);
    float notch=sin(69.*a+7.*sin(a*4.-t)+11.*r);
    float petal=.4+.28*striae+.22*notch+.1*sin(171.*a+5.*t);
    float x=r-1.;
    float photon=1.-smoothstep(.006,.013+aa,abs(x-.018));
    float edge=exp(-x*18.);
    float jet=exp(-x*(2.7+4.*(1.-beam)))*(.12+.88*beam)*(.52+.46*petal);
    float second=1.-smoothstep(.001,.005+aa,abs(x-.087-.013*sin(a*5.+t)));
    vec3 blue=mix(vec3(.021,.21,1.),vec3(.06,.80,1.),.5+.5*sin(2.*a+t));
    vec3 c=blue*(edge*.94+jet*.78+second*(.07+.35*beam));
    c+=vec3(.91,.98,1.)*photon+vec3(.48,.63,1.)*edge*.24;
    float fade=1.-smoothstep(1.44,1.92,r);
    gl_FragColor=vec4(c,fade);
    #include <colorspace_fragment>
  }`;

function emission(geo,time,vertexShader,fragmentShader){
  const material=new THREE.ShaderMaterial({uniforms:{age:time},vertexShader,fragmentShader,
    transparent:true,depthWrite:false,depthTest:true,toneMapped:false,side:THREE.DoubleSide,
    forceSinglePass:true,blending:THREE.AdditiveBlending});
  const mesh=new THREE.Mesh(geo,material);mesh.renderOrder=2;
  return mesh;
}

// A slightly warped annulus, not a sprite: its far side falls behind the core.
// Flowing narrow filaments share a common hot inner edge and fray towards space.
function accretion(time){
  const xyz=[],indices=[],uv=[],slices=144,rows=10;
  for(let i=0;i<=slices;i++)for(let j=0;j<=rows;j++){
    const a=i*Math.PI*2/slices,w=j/rows,r=1.01+w*1.05;
    const bend=(.12*Math.sin(2*a)+.065*Math.cos(3*a))*(.24+.76*w);
    const k=xyz.length/3,h=k-rows-1;
    xyz.push(r*Math.cos(a)*1.21,bend+.08*Math.sin(a),r*Math.sin(a));
    uv.push(i/slices,w);
    if(i&&j)indices.push(h-1,h,k-1,k-1,h,k);
  }
  const g=new THREE.BufferGeometry();
  g.setAttribute("position",new THREE.Float32BufferAttribute(xyz,3));
  g.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2));g.setIndex(indices);
  const disk=emission(g,time,`
    varying vec2 orbit;
    void main(){orbit=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}
  `,`
    varying vec2 orbit;uniform float age;
    void main(){
      float a=orbit.x*6.2831853,t=age*.52,x=orbit.y;
      float f=x+.035*sin(a*4.+t+.9*sin(x*8.))+.016*sin(9.*a-2.*t+11.*x);
      float hot=exp(-abs(f-.098)*16.);
      float stream=sin(f*81.+2.*sin(3.*a-t+9.*x)+a*2.);
      float light=pow(.5+.5*stream,7.);
      float gaps=smoothstep(-.75,.75,cos(a*3.-t+f*12.)+.4*sin(a*7.+t));
      float wisps=(.22+.78*gaps)*(1.-smoothstep(0.,1.,x))*(.15+.79*light);
      float alpha=(hot*.74+wisps)*smoothstep(0.,.07,x);
      vec3 c=mix(vec3(.015,.18,.95),vec3(.20,.92,1.),gaps);
      c=mix(c,vec3(.75,.94,1.),hot);
      gl_FragColor=vec4(c,alpha);
      #include <colorspace_fragment>
    }`);
  disk.name="void-accretion-volume";return disk;
}

export function makeVoidLens(){
  const root=new THREE.Group();root.name="void-spatial-lens";root.visible=false;
  const time=root.userData.time={value:0};
  const horizon=new THREE.Mesh(new THREE.SphereGeometry(1,80,48),
    new THREE.MeshBasicMaterial({color:0x010106,depthWrite:true,depthTest:true,toneMapped:false}));
  horizon.name="void-event-horizon";root.add(horizon);
  const halo=emission(new THREE.SphereGeometry(1.94,52,36),time,haloVertex,haloFragment);
  halo.material.side=THREE.BackSide;
  halo.name="void-photon-corona";root.add(halo);
  const plane=new THREE.Group();plane.rotation.set(.09,.28,-.24);root.add(plane);
  const glass=new THREE.Mesh(new THREE.TorusGeometry(1.085,.090,12,80),new THREE.MeshPhysicalMaterial({
    color:0xabc6ee,transmission:1,ior:1.7,thickness:1.8,roughness:.08,
    clearcoat:.08,depthWrite:false,depthTest:true,side:THREE.FrontSide
  }));glass.name="void-world-lensing-rim";plane.add(glass);
  const disk=accretion(time);disk.rotation.x=.10;plane.add(disk);
  return root;
}
